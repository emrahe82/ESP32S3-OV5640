#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "esp_camera.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_rom_crc.h"
#include "driver/usb_serial_jtag.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/* Conservative VCO estimate; actual clock tree and sensor temperature must be measured. */
#define XCLK_HZ 8000000
#define GAIN 21
#define RUN_US (5LL * 1000000LL)

typedef struct __attribute__((packed)) {
    char magic[4];
    uint32_t len, seq, age_us, crc, wait_us, crc_us;
    int64_t frame_us, sample_us, got_us;
    int32_t edges[4];
} header_t;
typedef struct __attribute__((packed)) {
    char magic[4];
    uint32_t seq, write_us, ret_us, work_us;
} tail_t;
_Static_assert(sizeof(header_t)==68 && sizeof(tail_t)==20, "wire size");
#define NOW esp_timer_get_time()

typedef struct {
    uint8_t command;
    const char *name;
    int sys_div;
    int exposure_lines;
    int pclk_div;
    int multiplier;
    int hts;
    int vts;
} profile_t;
static const profile_t PROFILES[] = {
    {'J',"f1300",2,142,4,150,1920,300},
    {'K',"f1350",2,142,4,150,1920,350},
    {'L',"f1400",2,142,4,150,1920,400},
    {'M',"f1520",2,142,4,150,1920,520},
};
static int64_t deadline;
static bool send_all(const void *data, size_t n) {
    const uint8_t *p = data;
    while (n) {
        if (deadline && esp_timer_get_time() >= deadline+100000) return false;
        int k = usb_serial_jtag_write_bytes(p, n > 1024 ? 1024 : n, pdMS_TO_TICKS(100));
        if (k <= 0) return false;
        p += k; n -= k;
    }
    return true;
}
static void line(const char *s) { send_all(s, strlen(s)); }
static bool stop_requested(void) {
    uint8_t cmd;
    while (usb_serial_jtag_read_bytes(&cmd, 1, 0) == 1)
        if (cmd == 'X') return true;
    return false;
}
static bool set_clock(sensor_t *s, const profile_t *p) {
    /* Matches the known DVP driver's predivider/root configuration.
       Refuse unexpected readback; do not silently reprogram undocumented clock-tree bits. */
    int r37 = s->get_reg(s, 0x3037, 0xff);
    if (r37 != 0x02) return false;
    if (s->set_reg(s, 0x3824, 0x1f, 8) ||
        s->set_reg(s, 0x3035, 0xf0, 0x40) ||
        s->set_reg(s, 0x3036, 0xff, p->multiplier)) return false;
    vTaskDelay(pdMS_TO_TICKS(25));
    if (s->set_reg(s, 0x3035, 0xf0, p->sys_div << 4) ||
        s->set_reg(s, 0x3824, 0x1f, p->pclk_div)) return false;
    vTaskDelay(pdMS_TO_TICKS(150));
    return s->get_reg(s,0x3037,0xff)==0x02 &&
           s->get_reg(s,0x3035,0xf0)==(p->sys_div<<4) &&
           s->get_reg(s,0x3036,0xff)==p->multiplier &&
           s->get_reg(s,0x3824,0x1f)==p->pclk_div;
}
static int reg16(sensor_t *s,int addr) {
    int a=s->get_reg(s,addr,255), b=s->get_reg(s,addr+1,255);
    return a<0 || b<0 ? -1 : (a<<8)|b;
}
static bool apply_hts(sensor_t *s,const profile_t *p) {
    int hts=reg16(s,0x380c),vts=reg16(s,0x380e);
    if (hts!=2060 || vts!=984 || reg16(s,0x3808)!=320 || reg16(s,0x380a)!=240) return false;
    return p->hts<=hts && p->hts>=1280;
}
static bool shutdown_camera(sensor_t *s) {
    bool standby=false;
    if (s && !s->set_reg(s,0x3008,0x40,0x40)) {
        vTaskDelay(pdMS_TO_TICKS(20));
        standby=s->get_reg(s,0x3008,0x40)==0x40;
    }
    bool deinit=esp_camera_deinit()==ESP_OK;
    return standby && deinit;
}
#include "driver/pulse_cnt.h"
static pcnt_unit_handle_t u96[4];
static bool channels96(void) {
    const int pin[]={6,7,13,13};
    for(int j=0;j<4;j++){
        pcnt_unit_config_t uc={.low_limit=-30000,.high_limit=30000,.flags.accum_count=1};
        pcnt_channel_handle_t ch;
        pcnt_chan_config_t cc={.edge_gpio_num=pin[j],.level_gpio_num=(j==3?7:-1)};
        if(pcnt_new_unit(&uc,&u96[j])!=ESP_OK ||
           pcnt_new_channel(u96[j],&cc,&ch)!=ESP_OK ||
           pcnt_channel_set_edge_action(ch,PCNT_CHANNEL_EDGE_ACTION_INCREASE,PCNT_CHANNEL_EDGE_ACTION_HOLD)!=ESP_OK ||
           pcnt_channel_set_level_action(ch,PCNT_CHANNEL_LEVEL_ACTION_KEEP,j==3?PCNT_CHANNEL_LEVEL_ACTION_HOLD:PCNT_CHANNEL_LEVEL_ACTION_KEEP)!=ESP_OK ||
           pcnt_unit_add_watch_point(u96[j],30000)!=ESP_OK ||
           pcnt_unit_enable(u96[j])!=ESP_OK || pcnt_unit_clear_count(u96[j])!=ESP_OK ||
           pcnt_unit_start(u96[j])!=ESP_OK) return false;
    }
    return true;
}
static bool geometry99(sensor_t *s, const profile_t *p){
    const bool native=true;
    const int inc=native?0xf1:0x71;
    const int vts=p->vts;
    if(s->get_reg(s,0x3814,255)!=0x31 || s->get_reg(s,0x3815,255)!=0x31 ||
       reg16(s,0x3810)!=16 || reg16(s,0x3812)!=8 ||
       s->get_reg(s,0x3821,1)!=1 || s->get_reg(s,0x5001,0x20)!=0x20) return false;
    if(s->set_reg(s,0x3811,255,native?0:8) || s->set_reg(s,0x3813,255,native?0:4) ||
       s->set_reg(s,0x3814,255,inc) || s->set_reg(s,0x3815,255,inc)) return false;
    if(native && (s->set_reg(s,0x3809,255,0x40) || s->set_reg(s,0x380b,255,0xf0) ||
                  s->set_reg(s,0x5001,0x20,0))) return false;
    vTaskDelay(pdMS_TO_TICKS(150));
    if(s->get_reg(s,0x3814,255)!=inc || s->get_reg(s,0x3815,255)!=inc ||
       reg16(s,0x3810)!=(native?0:8) || reg16(s,0x3812)!=(native?0:4) ||
       reg16(s,0x3808)!=(native?320:320) || reg16(s,0x380a)!=(native?240:240) ||
       reg16(s,0x3800)!=0 || reg16(s,0x3802)!=0 ||
       reg16(s,0x3804)!=2623 || reg16(s,0x3806)!=1951 ||
       s->get_reg(s,0x5001,0x20)!=(native?0:0x20))return false;
    if(s->set_reg(s,0x380f,255,vts&255) || s->set_reg(s,0x380e,255,vts>>8))return false;
    // Write low byte first so the intermediate HTS is never below target.
    if(p->hts!=2060){
        if(s->set_reg(s,0x380d,255,p->hts & 255) ||
           s->set_reg(s,0x380c,31,p->hts >> 8)) return false;
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    return reg16(s,0x380e)==vts && reg16(s,0x380c)==p->hts;
}

static bool run_test(const profile_t *p) {
    camera_config_t c = {
        .pin_pwdn=-1,.pin_reset=-1,.pin_xclk=15,.pin_sccb_sda=4,.pin_sccb_scl=5,
        .pin_d0=11,.pin_d1=9,.pin_d2=8,.pin_d3=10,.pin_d4=12,.pin_d5=18,.pin_d6=17,.pin_d7=16,
        .pin_vsync=6,.pin_href=7,.pin_pclk=13,
        .xclk_freq_hz=XCLK_HZ,.ledc_timer=LEDC_TIMER_0,.ledc_channel=LEDC_CHANNEL_0,
        .pixel_format=PIXFORMAT_JPEG,.frame_size=FRAMESIZE_QVGA,.jpeg_quality=12,
        .fb_count=2,.fb_location=CAMERA_FB_IN_PSRAM,.grab_mode=CAMERA_GRAB_LATEST
    };
    int64_t begin=NOW;
    if (esp_camera_init(&c)!=ESP_OK) { line("T9C ERROR INIT\n"); return false; }
    int64_t init_end=NOW;
    sensor_t *s=esp_camera_sensor_get();
    if (!s || s->id.PID!=0x5640 || !set_clock(s,p)) {
        shutdown_camera(s);
        line("T9C ERROR SENSOR_OR_PLL; unplug\n"); return false;
    }
    int64_t pll_end=NOW;
    if (!apply_hts(s,p)) {
        shutdown_camera(s); line("T9C ERROR HTS_GEOMETRY; unplug\n"); return false;
    }
    if(!geometry99(s,p)) {
        shutdown_camera(s);line("T9C ERROR GEOMETRY_CHECK\n"); return false;
    }
    /* Preserve v0.9 image configuration and comparable estimated exposure time. */
    if (s->set_exposure_ctrl(s,0) || s->set_aec2(s,0) ||
        s->set_aec_value(s,p->exposure_lines) || s->set_gain_ctrl(s,0) ||
        s->set_agc_gain(s,GAIN) || s->set_lenc(s,0)) {
        shutdown_camera(s); line("T9C ERROR IQ; unplug\n"); return false;
    }
    vTaskDelay(pdMS_TO_TICKS(250));
    const uint16_t regs[]={0x3500,0x3501,0x3502,0x3503,0x350a,0x350b,0x503d,0x5000,0x5001};
    int v[sizeof(regs)/sizeof(regs[0])];
    for (size_t i=0;i<sizeof(regs)/sizeof(regs[0]);++i) {
        v[i]=s->get_reg(s,regs[i],255);
        if (v[i]<0) { shutdown_camera(s); line("T9C ERROR REGISTER_READ; unplug\n"); return false; }
    }
    int exp_act=((v[0]&15)<<12)|(v[1]<<4)|(v[2]>>4);
    int gain_raw=((v[4]&3)<<8)|v[5];
    char msg[850];
    snprintf(msg,sizeof(msg),"T9C OK PROFILE=%s XCLK=%d R3034=%02X R3035=%02X R3036=%02X R3037=%02X R3108=%02X R3824=%02X HTS=%d VTS=%d EXP=%d GAIN=%d EXP_ACT=%d GAIN_RAW=%d AE=%02X PATTERN_RAW=%02X ISP0=%02X ISP1=%02X XS=%d YS=%d XE=%d YE=%d XINC=%02X YINC=%02X OUTW=%d OUTH=%d LIMIT=5\n",
        p->name,XCLK_HZ,s->get_reg(s,0x3034,255),s->get_reg(s,0x3035,255),
        s->get_reg(s,0x3036,255),s->get_reg(s,0x3037,255),s->get_reg(s,0x3108,255),
        s->get_reg(s,0x3824,255),
        256*s->get_reg(s,0x380c,255)+s->get_reg(s,0x380d,255),
        256*s->get_reg(s,0x380e,255)+s->get_reg(s,0x380f,255),p->exposure_lines,GAIN,
        exp_act,gain_raw,v[3],v[6],v[7],v[8],
        reg16(s,0x3800),reg16(s,0x3802),reg16(s,0x3804),reg16(s,0x3806),
        s->get_reg(s,0x3814,255),s->get_reg(s,0x3815,255),reg16(s,0x3808),reg16(s,0x380a));
    esp_log_level_set("*",ESP_LOG_NONE);
    snprintf(msg+strlen(msg)-1,sizeof(msg)-strlen(msg)+1,
        " INIT_US=%lld PLL_US=%lld SETUP_US=%lld\n",
        (long long)(init_end-begin),(long long)(pll_end-init_end),(long long)(NOW-begin));
    int64_t stable=NOW;
    const int adr[]={0x3810,0x3811,0x3812,0x3813,0x3820,0x3821,0x460c,0x4713,0x3f0a,0x3039,0x4740};
    for(unsigned j=0;j<sizeof(adr)/sizeof(*adr);j++){
        int val=s->get_reg(s,adr[j],255);
        if(val<0){shutdown_camera(s);line("T9C ERROR READBACK\n");return false;}
        size_t pos=strlen(msg)-1;
        snprintf(msg+pos,sizeof(msg)-pos," R%04X=%02X\n",adr[j],val);
    }
    if(!channels96()){shutdown_camera(s);line("T9C ERROR PCNT\n");return false;}
    deadline=NOW+RUN_US;
    line(msg);
    uint32_t seq=0, rejected=0;
    bool ok=true;
    while (NOW<deadline && !stop_requested()) {
        int64_t t0=NOW;
        camera_fb_t *fb=esp_camera_fb_get();
        int64_t t1=NOW;
        if (!fb) { ok=false; break; }
        if (t1>=deadline || stop_requested()) { esp_camera_fb_return(fb); break; }
        int64_t stamp=(int64_t)fb->timestamp.tv_sec*1000000+fb->timestamp.tv_usec;
        if (fb->len<4 || fb->len>65536 || stamp>t1 || stamp<stable) {
            rejected++; esp_camera_fb_return(fb); continue;
        }
        int counts[4]={0};
        for(int j=0;j<4;j++) if(pcnt_unit_get_count(u96[j], &counts[j])!=ESP_OK)ok=false;
        int64_t a=NOW;
        if(!ok){esp_camera_fb_return(fb);break;}
        uint32_t crc=esp_rom_crc32_le(0,fb->buf,fb->len);
        int64_t b=NOW;
        header_t h={{'S','9','6','!'},fb->len,++seq,b-stamp,crc,t1-t0,b-a,stamp,a,t1,{counts[0],counts[1],counts[2],counts[3]}};
        int64_t tx=NOW;
        ok=send_all(&h,sizeof(h)) && send_all(fb->buf,fb->len);
        int64_t sent=NOW;
        esp_camera_fb_return(fb);
        int64_t done=NOW;
        if (!ok) break;
        tail_t tail={{'E','9','6','!'},seq,sent-tx,done-sent,done-t0};
        if (!send_all(&tail,sizeof(tail))) { ok=false; break; }
    }
    deadline=0;
    bool standby=shutdown_camera(s);
    for(int j=0;j<4;j++)pcnt_unit_stop(u96[j]);
    snprintf(msg,sizeof(msg),"\nT9C STOPPED OFF=%d OK=%d REJECT=%u SEQ=%u\n",
        standby,ok,(unsigned)rejected,(unsigned)seq);
    line(msg);
    return standby;
}
void app_main(void) {
    usb_serial_jtag_driver_config_t usb={.rx_buffer_size=256,.tx_buffer_size=4096};
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    uint8_t cmd;
    for (;;) {
        if (usb_serial_jtag_read_bytes(&cmd,1,pdMS_TO_TICKS(100))!=1) continue;
        if (cmd!='?') continue;
        line("T9C READY\n");
        if (usb_serial_jtag_read_bytes(&cmd,1,pdMS_TO_TICKS(1000))!=1) continue;
        for (size_t i=0;i<sizeof(PROFILES)/sizeof(PROFILES[0]);i++) {
            if (cmd==PROFILES[i].command) {
                run_test(&PROFILES[i]);
                line("T9C LOCKED UNPLUG\n");
                return;
            }
        }
    }
}
