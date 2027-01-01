import json,subprocess as S,time,threading,base64,io,urllib.request,websocket
from PIL import Image
P='kr.kiro.navi';sh=lambda c:S.run('adb '+c,shell=True,capture_output=True).stdout
pts=json.load(open('app/ios/Test/job.json'))['pts'];pos=[0];go=[False]
def feed():
    while True:
        p=pts[min(pos[0],len(pts)-1)];sh(f"emu geo fix {p['lo']:.6f} {p['la']:.6f} 20 9 {p['v']*1.944:.1f}")
        if go[0]:pos[0]+=1
        time.sleep(.9)
threading.Thread(target=feed,daemon=True).start()
pid=sh(f'shell pidof {P}').decode().strip();sh(f'forward tcp:9222 localabstract:webview_devtools_remote_{pid}')
def conn():
    global ws
    T=json.load(urllib.request.urlopen('http://127.0.0.1:9222/json'));ws=websocket.create_connection(T[0]['webSocketDebuggerUrl'],suppress_origin=True,timeout=20)
conn();n=[0]
def ev(js):
    n[0]+=1;ws.send(json.dumps({'id':n[0],'method':'Runtime.evaluate','params':{'expression':js,'returnByValue':True}}))
    while True:
        r=json.loads(ws.recv())
        if r.get('id')==n[0]:return r['result'].get('result',{}).get('value',r['result'].get('exceptionDetails'))
def ev2(js):
    try:return ev(js)
    except Exception as e:
        print('!! 웹 연결이 끊김, 다시 연결',type(e).__name__,flush=True)
        for _ in range(20):
            time.sleep(1)
            try:conn();r=ev(js);break
            except Exception:r=None
        return r
def shot(i):
    im=Image.open(io.BytesIO(sh('exec-out screencap -p'))).convert('RGB');im.thumbnail((700,700));b=io.BytesIO();im.save(b,'JPEG',quality=45);print(f'IMG{i}',base64.b64encode(b.getvalue()).decode())
st=lambda t:print(t,ev2("JSON.stringify([nav?Math.round(nav.al):-1,document.hidden,sndLog,(window.SAID||[]).length,errN,errLog,AIX.size,geoErr])"),'서비스' ,b'Drive' in sh(f'shell dumpsys activity services {P}'),'음악 줄임',b'MAY_DUCK' in sh('shell dumpsys audio') or b'GAIN_TRANSIENT' in sh('shell dumpsys audio'),flush=True)
print(ev("window.SAID=[];{const s0=say;say=(t,...a)=>{SAID.push(t);return s0(t,...a)}};HOST.p+' '+HOST.v"),ev(open('/tmp/test.js').read()));go[0]=True
for i in range(5):time.sleep(5);st('앞')
kn=ev2("JSON.stringify(KNL)");print('카카오 SDK(가짜 키)',kn,flush=True);shot(1);a0=ev('nav.al');sh('shell input keyevent KEYCODE_HOME')
for i in range(5):time.sleep(5);st('홈')
shot(2);a1=ev('nav.al');sh('shell input keyevent KEYCODE_SLEEP')
for i in range(8):time.sleep(5);st('화면 꺼짐')
a2=ev2('nav.al')
# 웹 화면을 일부러 꺼뜨려 되살아나는지 본다
ev("window.OLD=1");n[0]+=1;ws.send(json.dumps({'id':n[0],'method':'Page.crash'}));print('웹 화면을 꺼뜨림',flush=True);time.sleep(14)
b=ev2("JSON.stringify([nav?Math.round(nav.al):-1,!!window.OLD,AIX.size])");print('되살아남',b);rv=json.loads(b or '[-1,true]');time.sleep(10);b2=ev2("nav?nav.al:-1");ok3=not rv[1] and rv[0]>a2 and b2>rv[0];ev2("window.SAID=window.SAID||['x','x','x','x']");c=ev2('SAID.length');sh('shell input keyevent KEYCODE_WAKEUP');sh('shell wm dismiss-keyguard');sh('shell cmd statusbar expand-notifications');time.sleep(2);shot(3);sh('shell cmd statusbar collapse');sh(f'shell am start -n {P}/.Main');time.sleep(4);shot(4);st('돌아옴')
ok=ok3 and a1-a0>80 and a2-a1>150 and c>3;ev('stop()');time.sleep(2);print('종료 뒤 서비스',b'Drive' in sh(f'shell dumpsys activity services {P}'));sh('shell input keyevent KEYCODE_BACK');time.sleep(12);dead=not sh(f'shell pidof {P}').strip();print('뒤로가기로 완전히 꺼짐',dead);ok=ok and dead;print('통과' if ok else '실패',a0,a1,a2,'되살리기',ok3,b2);raise SystemExit(0 if ok else 1)
