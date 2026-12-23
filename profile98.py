"""SO101 timing profiler. Hardware only."""
import argparse, csv, json, struct, threading, time, zlib
from pathlib import Path
from datetime import datetime
import cv2
import numpy as np
PROFILES={'sub71v520': ('F', 2060, 132), 'h1920': ('A', 1920, 142), 'h1800': ('B', 1800, 151), 'h1600': ('C', 1600, 170), 'h1440': ('D', 1440, 189), 'h1280': ('E', 1280, 212)}
H=struct.Struct('<4s6I3q4i')
T=struct.Struct('<4s4I')
clock=time.perf_counter
def read(s,n,limit,stop):
    data=bytearray()
    while len(data)<n:
        if stop.is_set() or clock()>limit: raise TimeoutError('Read interrupted')
        chunk=s.read(n-len(data))
        data.extend(chunk)
    return bytes(data)
def packet(s,limit,stop):
    take=lambda n:read(s,n,limit,stop)
    first=take(1)
    t0=clock()
    if first==b'\n':
        return (take(1)+s.readline()).decode('ascii','replace').strip(),None
    raw=first+take(H.size-1)
    t1=clock()
    magic,n,seq,age,crc,wait,cc,stamp,sample,got,vs,href,pclk,active=H.unpack(raw)
    if magic!=b'S96!' or not 4<=n<=65536:raise ValueError('Invalid header')
    jpg=take(n)
    t2=clock()
    good=zlib.crc32(jpg)==crc
    t3=clock()
    r=dict(seq=seq,device_us=stamp,jpeg_bytes=n,age_ms=age/1000,fb_wait_ms=wait/1000,
           esp_crc_ms=cc/1000,header_ms=(t1-t0)*1000,jpeg_read_ms=(t2-t1)*1000,
           rx_span_ms=(t2-t0)*1000,rx_s=t2,pc_crc_ms=(t3-t2)*1000,crc_ok=int(good),decoded=0)
    r.update(sample_us=sample,got_us=got,stamp_to_get_ms=(got-stamp)/1000,
             vs=vs,href=href,pclk=pclk,active=active)
    image=None
    if good:
        a=clock()
        try:image=cv2.imdecode(np.frombuffer(jpg,np.uint8),cv2.IMREAD_COLOR)
        except cv2.error: image=None
        b=clock()
        r.update(decode_ms=(b-a)*1000,bgr_s=b)
        if image is not None:
            h,w=image.shape[:2]
            r.update(width=w,height=h)
            y=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            center=y[h//4:3*h//4,w//4:3*w//4]
            intensity=float(center.mean())
            detected=clock()
            r.update(decoded=1,luma=intensity,detected_s=detected,roi_ms=(detected-b)*1000,
                     gray_std=float(y.std()),flat=int(y.std()<2),clipped_pct=float(100*(y>=250).mean()))
            a=clock()
            small=cv2.resize(image,(224,224),interpolation=cv2.INTER_AREA)
            b=clock()
            arr=np.ascontiguousarray(small[:,:,::-1].transpose(2,0,1),dtype=np.float32)
            arr/=255.
            end=clock()
            r.update(resize_ms=(b-a)*1000,rgb_chw_ms=(end-b)*1000,ready_s=end,
                     pc_after_rx_ms=(end-t2)*1000)
    tag,k,wr,ret,work=T.unpack(take(T.size))
    if tag!=b'E96!' or k!=seq:raise ValueError('Missing or mismatched trailer')
    r.update(usb_write_ms=wr/1000,fb_return_ms=ret/1000,work_ms=work/1000)
    return r,image
def append(rows,r):
    if rows:
        last=rows[-1]
        if r['seq']<=last['seq']:raise ValueError('Sequence reset')
        r.update(rx_gap_ms=1000*(r['rx_s']-last['rx_s']),
                 device_gap_ms=(r['device_us']-last['device_us'])/1000)
        dt=r['sample_us']-last['sample_us']
        counts={k:r[k]-last[k] for k in ['vs','href','pclk','active']}
        r.update({k+'_delta':v for k,v in counts.items()})
        r['get_relative_to_next_stamp_ms']=(last['got_us']-r['device_us'])/1000
        r['valid_interval']=int(dt>0 and counts['vs']==1 and counts['href']>0 and
             counts['pclk']>=counts['active']>0 and r['seq']==last['seq']+1)
        if r['valid_interval']:
            r['pclk_edges_per_us']=counts['pclk']/dt
            r['active_ratio']=counts['active']/counts['pclk']
            r['active_per_jpeg_byte']=counts['active']/r['jpeg_bytes']
    rows.append(r)
def transitions(rows,events):
    valid=[r for r in rows if r['decoded']]
    hits=[]
    for i,(t,white) in enumerate(events[1:],1):
        end=min(t+.35,events[i+1][0] if i+1<len(events) else t+.35)
        d=dict(command_s=t,white=white,status='miss')
        hits.append(d)
        prior=[r for r in valid if t-.24<r['rx_s']<t]
        if not prior: d['status']='no baseline';continue
        base=float(np.median([r['luma'] for r in prior]))
        for r in valid:
            if t<=r['rx_s']<end and (r['luma']-base)*(1 if white else -1)>=60:
                d.update(status='hit',seq=r['seq'],delta=r['luma']-base)
                for name in ['rx','bgr','detected','ready']:
                    d['screen_to_'+name+'_ms']=1000*(r[name+'_s']-t)
                break
    return hits
def save(out,rows,events,meta):
    out.mkdir(parents=True,exist_ok=True)
    hits=transitions(rows,events)
    summary=[]
    for group,data in [('frames',rows),('flashes',hits),('events',[dict(command_s=t,white=l) for t,l in events])]:
        if not data:continue
        keys=list(dict.fromkeys(k for r in data for k in r))
        with (out/(group+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(data)
        for k in keys:
            if k.endswith(('_ms','_delta')) or k in ('active_ratio','pclk_edges_per_us','active_per_jpeg_byte') or k in ('jpeg_bytes','luma','gray_std','clipped_pct'):
                v=[r[k] for r in data if k in r]
                stats=np.percentile(v,[0,50,95,100])
                summary.append(dict(metric=k,n=len(v),**dict(zip(['min','p50','p95','max'],map(float,stats)))))
    with (out/'summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['metric','n','min','p50','p95','max'])
        w.writeheader();w.writerows(summary)
    meta.update(frames=len(rows),crc_errors=sum(1-r['crc_ok'] for r in rows),
        decode_errors=sum(r['crc_ok']-r['decoded'] for r in rows),
        flat_frames=sum(r.get('flat',0) for r in rows),
        missing_seq=rows[-1]['seq']-len(rows) if rows else None,
        transitions=len(hits),hits=sum(d['status']=='hit' for d in hits))
    for key,scale,name in [('rx_s',1,'arrival_fps'),('device_us',1e6,'delivered_device_fps'),('bgr_s',1,'decoded_fps')]:
        v=[r[key] for r in rows if r['decoded'] or key!='bgr_s']
        meta[name]=(len(v)-1)*scale/(v[-1]-v[0]) if len(v)>1 and v[-1]>v[0] else None
    meta['valid_intervals']=sum(r.get('valid_interval',0) for r in rows)
    meta['qvga_frames']=sum((r.get('width'),r.get('height'))==(320,240) for r in rows)
    meta['clock_median']=float(np.median([r['pclk_edges_per_us'] for r in rows if r.get('valid_interval')])) if meta['valid_intervals'] else None
    (out/'report.json').write_text(json.dumps(meta,indent=2))
    print(out,meta)
    print('metric                      n       min       p50       p95       max')
    for d in summary:
        print('{metric:25} {n:4} {min:9.3f} {p50:9.3f} {p95:9.3f} {max:9.3f}'.format(**d))
    return hits
def hardware(a,out):
    import serial
    rows=[];events=[];stop=threading.Event();finished=threading.Event()
    meta=vars(a).copy();meta.update(mode='hardware',shutdown_confirmed=False)
    s=serial.Serial(None,460800,timeout=.04,write_timeout=.25)
    s.dtr=False;s.rts=False;s.port=a.port
    def line(seconds):
        data=bytearray();until=clock()+seconds
        while clock()<until:
            data.extend(s.read(1))
            if data.endswith(b'\n'):
                msg=data.decode('ascii','replace').strip()
                if msg.startswith('T98 '):return msg
                data.clear()
        raise TimeoutError('No T98 handshake')
    samples={}
    def worker():
        try:
            limit=clock()+9
            while not stop.is_set():
                r,im=packet(s,limit,stop)
                if isinstance(r,str):
                    meta['terminal']=r
                    meta['shutdown_confirmed']=r.startswith('T98 STOPPED OFF=1')
                    break
                append(rows,r)
                if len(rows)>=5 and all((not f['decoded'] or (not a.flash and f.get('flat')) or (f.get('width'),f.get('height'))!=(320,240)) for f in rows[-5:]):
                    meta['error']='Five consecutive bad or flat frames'
                    s.write(b'X')
                if im is not None:
                    if len(rows) in (5,30):samples[str(len(rows))]=im
                    samples['last']=im
                if a.preview and im is not None:
                    t=clock();cv2.imshow('SO101',im);key=cv2.waitKey(1)
                    r['gui_call_ms']=(clock()-t)*1000
                    if (key&255) in (27,113):s.write(b'X');a.preview=False
        except Exception as e:meta['error']=str(e)
        finally:finished.set()
    thread=threading.Thread(target=worker,daemon=True)
    try:
        if a.flash:
            screens=[np.full((720,1280),x,np.uint8) for x in [0,255]]
            cv2.namedWindow('flash',cv2.WINDOW_NORMAL)
            cv2.setWindowProperty('flash',cv2.WND_PROP_FULLSCREEN,cv2.WINDOW_FULLSCREEN)
            cv2.imshow('flash',screens[0]);cv2.waitKey(100)
        s.open();s.reset_input_buffer();s.write(b'?')
        if line(2)!='T98 READY':raise ValueError('Firmware mismatch')
        cmd,hts,exp=PROFILES[a.profile]
        s.write(cmd.encode('ascii'))
        msg=line(5);meta['startup']=msg
        if not msg.startswith('T98 OK PROFILE='+a.profile+' '):raise ValueError(msg)
        fields=dict(v.split('=',1) for v in msg.split()[2:])
        for k in ['INIT','PLL','SETUP']:meta[k.lower()+'_ms']=int(fields[k+'_US'])/1000
        expected=dict(XCLK='8000000',HTS=str(hts),VTS='520',R3037='02',R3036='96',R3035='21',OUTW='320',OUTH='240',EXP_ACT=str(exp),GAIN='21',R3824='04',R3034='1A',R3108='26')
        inc='71'
        expected.update(XINC=inc,YINC=inc)
        meta['registers']=fields
        if any(fields[k]!=v for k,v in expected.items()):raise ValueError('Clock mismatch')
        if a.flash:events.append((clock(),0))
        thread.start()
        due=clock()+.6
        while not finished.wait(.002):
            if a.flash:
                if clock()>=due and clock()-events[0][0]<4.45:
                    level=1-events[-1][1]
                    events.append((clock(),level))
                    cv2.imshow('flash',screens[level]);due=clock()+.48
                if cv2.waitKey(1)&255 in (27,113):s.write(b'X');break
    except (KeyboardInterrupt,Exception) as e:meta['error']=repr(e)
    finally:
        if s.is_open:
            if not meta['shutdown_confirmed']:
                try:s.write(b'X')
                except serial.SerialException:pass
            if thread.ident is not None:
                thread.join(1);stop.set();thread.join()
            s.close()
        print('Disconnect all camera power now. Standby readback:',meta['shutdown_confirmed'])
        if a.flash or meta['preview']:cv2.destroyAllWindows()
        if a.flash and not meta.get('error') and not any(d['status']=='hit' for d in transitions(rows,events)):
            meta['error']='No optical transitions detected. Aim at the center of the display.'
        hits=save(out,rows,events,meta)
        if 'error' in meta:
            print('Test error:',meta['error'])
            if 'handshake' in meta['error']:
                raise SystemExit('Disconnect all board power, reconnect and wait for COM port before retrying.')
        if a.flash:
            print('Optical hits:',meta['hits'],'/',len(hits))
        for name,im in samples.items():cv2.imwrite(str(out/('frame_'+name+'.png')),im)
        if not rows or not meta['qvga_frames'] or (not a.flash and meta['flat_frames']>len(rows)/2):
            raise SystemExit("No usable image. Do not advance to a faster profile.")
        if not meta['shutdown_confirmed'] or 'error' in meta or 'OK=1' not in meta.get('terminal',''):raise SystemExit('Incomplete run. See report.json')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',required=True)
    ap.add_argument('--profile',choices=list(PROFILES),default='sub71v520')
    choice=ap.add_mutually_exclusive_group()
    choice.add_argument('--flash',action='store_true')
    choice.add_argument('--preview',action='store_true')
    a=ap.parse_args()
    out=Path('hardware98_'+a.profile+'_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    try:hardware(a,out)
    finally:
        if out.is_dir():
            import shutil
            print(shutil.make_archive(str(out),'zip',out))
