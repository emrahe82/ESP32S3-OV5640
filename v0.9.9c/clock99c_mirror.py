"""ESP32-S3 T9C | python clock99c_mirror.py --port COM12
Üst sayacı kameraya gösterin. Alttaki görüntüde okuduğunuz rakamları girin.
Kayıt RAM'dedir. S yalnızca seçili kare ve zamanını PNG olarak saklar.
"""
import argparse
from pathlib import Path
import threading
import time
import struct
import zlib
from datetime import datetime

clock = time.perf_counter
PROFILES = {'f1300': ('J',300), 'f1350': ('K',350), 'f1400': ('L',400), 'f1520': ('M',520)}
H = struct.Struct('<4s6I3q4i')
T = struct.Struct('<4s4I')
WINDOW = 'SO101 | T9C | Optical latency'
PERIOD = 100000

def ticks(t, origin):
    return int((t-origin)*1000) % PERIOD

def difference(pc, seen):
    return (pc-seen) % PERIOD

def receive(args, origin, frames, stop, done, status):
    s = serial.Serial(None,460800,timeout=.04,write_timeout=.25)
    s.dtr = s.rts = False
    s.port = args.port
    confirmed = False
    started = False

    def line(seconds):
        deadline = clock()+seconds
        buf = bytearray()
        while clock()<deadline and not stop.is_set():
            buf.extend(s.read(1))
            if buf.endswith(b'\n'):
                msg = buf.decode('ascii','replace').strip()
                buf.clear()
                if msg.startswith('T9C '):
                    return msg
        raise TimeoutError('T9C yaniti yok. Gucu kesip tekrar baglayin.')

    def take(n):
        data = bytearray()
        while len(data)<n:
            if stop.is_set() or clock()>limit:
                raise TimeoutError('Okuma durdu')
            data.extend(s.read(n-len(data)))
        return data

    try:
        s.open()
        s.reset_input_buffer()
        s.write(b'?')
        if line(2)!='T9C READY':
            raise ValueError('v0.9.9c gerekli')
        cmd,vts = PROFILES[args.profile]
        s.write(cmd.encode('ascii'))
        started = True
        msg = line(5)
        print(msg)
        if not msg.startswith('T9C OK PROFILE='+args.profile+' '):
            raise ValueError(msg)
        regs = dict(v.split('=',1) for v in msg.split()[2:])
        expected = dict(XCLK='8000000',HTS='1920',VTS=str(vts),OUTW='320',OUTH='240',
                        XINC='F1',YINC='F1',EXP_ACT='142',GAIN='21',R3034='1A',
                        R3035='21',R3036='96',R3037='02',R3108='26',R3824='04',
                        XS='0',YS='0',XE='2623',YE='1951',R3810='00',R3811='00',
                        R3812='00',R3813='00')
        if any(regs.get(k)!=v for k,v in expected.items()) or int(regs['ISP1'],16)&32:
            raise ValueError('Register uyusmazligi')
        limit=clock()+9
        status[0]='KAYIT'
        while not stop.is_set():
            first=take(1)
            if first==b'\n':
                msg=line(2)
                print(msg)
                confirmed=msg.startswith('T9C STOPPED OFF=1')
                if not confirmed or 'OK=1' not in msg:
                    raise ValueError(msg)
                if not frames:
                    raise ValueError('Gecerli kare yok')
                status[0]='BITTI | Gucu kesin'
                return
            magic,n,seq,age,crc,*_=H.unpack(first+take(H.size-1))
            if magic!=b'S96!' or not 4<=n<=65536:
                raise ValueError('Paket basligi bozuk')
            jpg=take(n)
            if zlib.crc32(jpg)!=crc:
                raise ValueError('CRC hatasi')
            im=cv2.imdecode(np.frombuffer(jpg,np.uint8),cv2.IMREAD_COLOR)
            decoded=clock()
            tag,k,*_=T.unpack(take(T.size))
            if tag!=b'E96!' or k!=seq:
                raise ValueError('Paket sonu bozuk')
            if im is None or im.shape[:2]!=(240,320):
                raise ValueError('JPEG hatasi')
            frames.append((seq,ticks(decoded,origin),im))
    except Exception as exc:
        print('Test:',exc)
        status[0]='DURDU | Konsola bak'
    finally:
        if started and not confirmed and s.is_open:
            try:
                s.write(b'X')
            except serial.SerialException:
                pass
        s.close()
        print('Kare:',len(frames),'Standby:',confirmed,'Kartin tum gucunu kesin.')
        done.set()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',default='COM12')
    ap.add_argument('--profile',choices=PROFILES,default='f1300')
    args=ap.parse_args()
    global cv2,np,serial
    import cv2, numpy as np, serial
    frames=[]
    done=threading.Event()
    stop=threading.Event()
    status=['ENTER | Baslat']
    worker=None
    mirror=True
    selected=None
    digits=''
    origin=clock()
    cv2.namedWindow(WINDOW,cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW,cv2.WND_PROP_FULLSCREEN,cv2.WINDOW_FULLSCREEN)
    screen=np.zeros((720,1280,3),np.uint8)
    white=(255,255,255)
    mint=(165,233,85)
    def label(text,x,y,size=1,color=white,thick=2):
        cv2.putText(screen,text,(x,y),cv2.FONT_HERSHEY_SIMPLEX,size,color,thick,cv2.LINE_AA)
    try:
        while True:
            screen[:]=(24,18,12)
            if done.is_set() and selected is None and frames:
                selected=len(frames)-1
            count=len(frames)
            item=frames[selected if selected is not None else count-1] if count else None
            if item:
                seq,pc,im=item
                if mirror:
                    im=cv2.flip(im,1)
                screen[306:690,32:544]=cv2.resize(im,(512,384),interpolation=cv2.INTER_NEAREST)
                label('PC  /  JPEG cozuldu  (ms)',580,386,.92)
                label(f'{pc:05d}',573,478,3.0,mint,5)
                label('Kamerada okunan: '+(digits or '_____'),580,536,.95)
                if len(digits)==5:
                    delta=difference(pc,int(digits))
                    label(f'Fark: {delta} ms' if delta<5000 else 'Rakamlari kontrol edin',580,601,1.25,mint,3)
                label(f'Kare {seq}   /   '+('SABIT' if selected is not None else 'CANLI'),580,646,.82)
            else:
                label('Kamerayi ustteki 5 rakama yoneltin.',75,430,1.35)
                label('ENTER ile 5 saniyelik kaydi baslatin.',75,505,1.35,mint)
            label(status[0],580,334,.91,mint)
            label('M: ayna   SPACE: tut   A/D: kare   S: PNG   Q: cik',580,688,.68)
            screen[:280]=0
            now=ticks(clock(),origin)
            for j,ch in enumerate(f'{now:05d}'):
                label(ch,105+j*220,235,8.7,white,16)
            cv2.imshow(WINDOW,screen)
            key=cv2.waitKey(1)&255
            if key in (27,113,81) or cv2.getWindowProperty(WINDOW,cv2.WND_PROP_VISIBLE)<1:
                break
            if key in (10,13) and worker is None:
                status[0]='Baglaniyor...'
                worker=threading.Thread(target=receive,args=(args,origin,frames,stop,done,status))
                worker.start()
            if key in (109,77):
                mirror=not mirror
            if not item:
                continue
            if key==32:
                selected=count-1 if selected is None else (len(frames)-1 if done.is_set() else None)
                digits=''
            elif key in (97,65,100,68):
                step=-1 if key in (97,65) else 1
                selected=max(0,min(count-1,(count-1 if selected is None else selected)+step))
                digits=''
            elif 48<=key<=57:
                if selected is None:
                    selected=count-1
                digits=('' if len(digits)==5 else digits)+chr(key)
            elif key==8:
                digits=digits[:-1]
            elif key in (115,83):
                out=Path(datetime.now().strftime('clock_%Y%m%d_%H%M%S_')+f'{seq}_{pc:05d}.png')
                print('PNG:',out,cv2.imwrite(str(out),screen[280:]))
    finally:
        stop.set()
        if worker is not None:
            worker.join()
        cv2.destroyAllWindows()

if __name__=='__main__':
    main()
