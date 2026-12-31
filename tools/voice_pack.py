# 조각 음성: 앞뒤 무음 자르기, 긴 멈춤 줄이기, 음량 맞추기 -> 한 파일로
import json,subprocess,numpy as np,concurrent.futures as c
A=json.load(open('an.json'));R=24000;BASE=583
def f(a):
    b=subprocess.run(['ffmpeg','-v','error','-i','raw/'+a['f'],'-ac','1','-ar',str(R),'-af','highpass=f=60','-f','f32le','-'],capture_output=True).stdout
    d=np.frombuffer(b,np.float32).copy();s=max(0,int((a['a']-.03)*R));z=min(len(d),int((a['z']+.06)*R));d=d[s:z]
    w=240;n=len(d)//w;e=np.sqrt((d[:n*w].reshape(n,w)**2).mean(1));th=max(.003,e.max()*.025);on=np.where(e>th)[0]
    j=np.argmax(np.diff(on)) if len(on)>1 else 0;g=on[j+1]-on[j] if len(on)>1 else 0
    if g>22:  # 0.22초가 넘는 멈춤은 0.16초로
        p=(on[j]+4)*w;q=(on[j+1]-12)*w;d=np.concatenate([d[:p],d[q:]])
    v=e[e>th];g=10**(-14/20)/np.sqrt((v**2).mean());g=min(g,1.9);d=d*g
    d=np.where(abs(d)>.8,np.sign(d)*(.8+.18*np.tanh((abs(d)-.8)/.18)),d)
    k=int(.006*R);d[:k]*=np.linspace(0,1,k);k=int(.02*R);d[-k:]*=np.linspace(1,0,k)
    m=subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(R),'-ac','1','-i','-','-c:a','libmp3lame','-b:a','48k','-map_metadata','-1','-id3v2_version','0','-write_xing','0','-f','mp3','-'],input=d.astype(np.float32).tobytes(),capture_output=True).stdout
    return a['k'],m,len(d)/R
with c.ThreadPoolExecutor() as p:O=list(p.map(f,A))
idx={}
for n,(nm,L) in enumerate([('voice.bin',O[:BASE]),('voice-names.bin',O[BASE:])]):
    B=b'';I=[]
    for k,m,t in L:I.append([k,len(m),round(t*1000)]);B+=m
    h=json.dumps(I,ensure_ascii=False,separators=(',',':')).encode();B=len(h).to_bytes(4,'little')+h+B;open(nm,'wb').write(B);print(nm,len(L),len(B)/1e6,'MB',sum(x[2] for x in L),'초')
