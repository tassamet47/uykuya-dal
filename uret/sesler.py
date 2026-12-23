"""Ses paketlerini üretir: python uret/sesler.py
Çıktı: ses/kadin.bin, ses/erkek.bin, ses/ortak.bin + ses/dizin.json
Her parça 24 kHz mono 40 kbps MP3'tür (kare = 120 bayt = 24 ms, bit deposu kapalı).
Böylece site, parçaları ve sessiz kareleri uç uca ekleyip tek bir uzun ses yapabilir."""
import asyncio, json, os, subprocess, sys, tempfile, hashlib
import numpy as np, edge_tts, imageio_ffmpeg
from concurrent.futures import ThreadPoolExecutor
from scipy.signal import butter, sosfilt
FF=imageio_ffmpeg.get_ffmpeg_exe(); SR=24000; FB=120
KOK=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T=json.load(open(os.path.join(KOK,'uret/metin.json'),encoding='utf8'))
ONB=os.path.join(tempfile.gettempdir(),'uykuya-dal-onbellek'); os.makedirs(ONB,exist_ok=True)
SESLER={'kadin':('tr-TR-EmelNeural','-22%','-6Hz'),'erkek':('tr-TR-AhmetNeural','-20%','-6Hz')}
def coz(b):
    r=subprocess.run([FF,'-v','error','-i','pipe:0','-f','f32le','-ar',str(SR),'-ac','1','pipe:1'],input=b,capture_output=True,check=True)
    return np.frombuffer(r.stdout,np.float32).copy()
def kodla(x):
    r=subprocess.run([FF,'-v','error','-f','f32le','-ar',str(SR),'-ac','1','-i','pipe:0','-c:a','libmp3lame','-b:a','40k','-reservoir','0','-write_xing','0','-id3v2_version','0','-write_id3v1','0','-f','mp3','pipe:1'],input=x.astype(np.float32).tobytes(),capture_output=True,check=True).stdout
    assert len(r)%FB==0 and all(r[i]==0xFF for i in range(0,len(r),FB)),'kare hizası bozuk'
    return r
def isle(x):
    esik=0.012; a=np.where(np.abs(x)>esik)[0]
    x=x[max(0,a[0]-int(.04*SR)):a[-1]+int(.16*SR)]
    x=sosfilt(butter(2,6500,fs=SR,output='sos'),x); x=sosfilt(butter(2,70,'high',fs=SR,output='sos'),x)
    n=SR//50; k=x[:len(x)//n*n].reshape(-1,n); e=np.sqrt((k**2).mean(1)); e=e[e>e.max()*.15]
    g=10**(-23/20)/np.sqrt((e**2).mean()); x=np.tanh(x*g/.6)*.6
    f=int(.03*SR); x[:f]*=np.linspace(0,1,f); f=int(.12*SR); x[-f:]*=np.linspace(1,0,f)**2
    return np.concatenate([np.zeros(int(.05*SR)),x,np.zeros(int(.08*SR))])
async def konus(sem,ses,t):
    v,r,p=SESLER[ses]; y=os.path.join(ONB,hashlib.md5(f'{v}{r}{p}{t}'.encode()).hexdigest()+'.mp3')
    if not os.path.exists(y):
        async with sem:
            for d in range(4):
                try:
                    b=b''
                    async for c in edge_tts.Communicate(t,v,rate=r,pitch=p).stream():
                        if c['type']=='audio': b+=c['data']
                    assert b; open(y,'wb').write(b); break
                except Exception:
                    if d==3: raise
                    await asyncio.sleep(1+d*2)
    return open(y,'rb').read()
def paketle(ad,parca,dizin):
    o=0; d={}; h=b''
    for k,b in parca: d[k]=[o,len(b)//FB]; o+=len(b)//FB; h+=b
    open(os.path.join(KOK,'ses',ad+'.bin'),'wb').write(h); dizin[ad]=d; print(ad,len(h)//1024,'KB',len(d),'parça')
def gurultu(n,lo,hi,tohum):
    return sosfilt(butter(2,[lo,hi],'band',fs=SR,output='sos'),np.random.default_rng(tohum).standard_normal(n))
def nefes():
    n1,n2=int(4*SR),int(6*SR); n=n1+n2; t=np.arange(n)/SR
    f=np.concatenate([np.linspace(0,1,n1),np.linspace(1,0,n2)]); f=f*f*(3-2*f)
    hz=131*2**(f*7/12); ph=2*np.pi*np.cumsum(hz)/SR
    zarf=np.concatenate([np.sin(np.linspace(0,np.pi/2,n1))**1.4,np.cos(np.linspace(0,np.pi/2,n2))**1.6])
    x=(np.sin(ph)+.35*np.sin(ph*2)+.4*np.sin(ph*.5)+.12*np.sin(ph*3))*.055
    return (x+gurultu(n,250,900,1)*.05)*zarf
def dalga():
    p=[]
    for i,(s,k) in enumerate([(11,1),(9,.8),(13,1.05),(10,.85)]):
        n=int(s*SR); u=np.linspace(0,1,n); z=np.where(u<.38,np.sin(u/.38*np.pi/2)**2,np.cos((u-.38)/.62*np.pi/2)**1.7)
        x=gurultu(n,60,420,10+i)*.16+gurultu(n,300,1500,20+i)*.05*z
        p.append(x*z*k*.8)
    return np.concatenate(p)
async def main():
    sem=asyncio.Semaphore(14); dizin={'kelime':{k:v.split(',') for k,v in T['kelime'].items()}}
    kel=[w for v in dizin['kelime'].values() for w in v]
    async def biri(ses):
        ad=list(T['cumle'])+kel; met=list(T['cumle'].values())+[w[0].replace('i','İ').upper()+w[1:]+'.' for w in kel]
        ham=await asyncio.gather(*[konus(sem,ses,t) for t in met])
        with ThreadPoolExecutor(8) as ex: sesl=list(ex.map(lambda b:isle(coz(b)),ham)); mp=list(ex.map(kodla,sesl))
        su=[(len(x)/SR,k) for x,k in zip(sesl,ad)][len(T['cumle']):]
        print(ses,'en kısa',sorted(su)[:4],'en uzun',sorted(su)[-4:],'tepe',max(np.abs(x).max() for x in sesl))
        paketle(ses,list(zip(ad,mp)),dizin)
    await asyncio.gather(*[biri(s) for s in SESLER])
    s=kodla(np.zeros(SR)); paketle('ortak',[('sus',s[10*FB:11*FB]),('nefes',kodla(nefes())),('dalga',kodla(dalga()))],dizin)
    json.dump(dizin,open(os.path.join(KOK,'ses/dizin.json'),'w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
asyncio.run(main())
