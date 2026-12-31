# 구간단속 시점-종점 짝 표(sec.json). 단속카메라 CSV + 표준노드링크(a_*.pkl)
import json,pickle,glob,math,heapq,csv,re,sys,collections as C
for enc in('utf-8-sig','cp949'):
    try:ROW=list(csv.DictReader(open('/home/claude/rel/default.csv',encoding=enc)));break
    except UnicodeDecodeError:pass
num=lambda x:float(x) if re.fullmatch(r'\s*-?[\d.]+\s*',x or '') else None
P={}
for r in ROW:
    if r['단속구분'].lstrip('0')!='99':continue
    w=r['단속구간위치구분'].lstrip('0');tx=r['설치장소'];y,x=num(r['위도']),num(r['경도']);lim=int(num(r['제한속도']) or 0)
    if w not in('1','2') or not y or not x or not 20<=lim<=120:continue
    a,b='시점' in tx,'종점' in tx
    if re.search(r'종점\s*[\d,]*\s*차로?선?',tx) and re.search(r'(시점|종점)[\s\d,차로선]*$',tx.split('(')[0]):a=tx.split('(')[0].rfind('시점')>tx.split('(')[0].rfind('종점');b=not a
    k='s' if a and not b else 'e' if b and not a else 's' if w=='1' else 'e'
    m=num(r['과속단속구간길이']) or 0;m=m if m>=100 else m*1000;q=re.match(r'([A-Za-z]+)(\d+)',r['무인교통단속카메라관리번호'])
    key=(round(y*1e5),round(x*1e5),lim);o=P.setdefault((key,k),dict(y=y,x=x,lim=lim,k=k,key=key,id=set(),dir=set(),nm=set(),W=set(),tx=tx))
    if q:o['id'].add((q[1].upper(),int(q[2])))
    d=r['도로노선방향'].lstrip('0')
    if d in('1','2'):o['dir'].add(d)
    o['nm'].add(re.sub(r'\s|\(.*','',r['도로노선명']));
    if 300<=m<=40000:o['W'].add(m)
S=[o for o in P.values() if o['k']=='s'];E=[o for o in P.values() if o['k']=='e'];print('시점',len(S),'종점',len(E))
OUT={}
for f in sorted(glob.glob('/home/claude/rel/a_*.pkl'),key=lambda f:'hw' not in f):
    L=pickle.load(open(f,'rb'));KX0=math.cos(math.radians(L[0]['p'][0][1]))*111320;KY=110574
    G=C.defaultdict(set);O=C.defaultdict(list)
    for i,l in enumerate(L):
        kx=l['kx']=111320*math.cos(math.radians(l['p'][0][1]));l['L']=sum(math.hypot((u[0]-v[0])*kx,(u[1]-v[1])*KY) for u,v in zip(l['p'],l['p'][1:]));O[l['f']].append(i)
        for u,v in zip(l['p'],l['p'][1:]):
            m=int(math.hypot((u[0]-v[0])*kx,(u[1]-v[1])*KY)//150)+1
            for t in range(m+1):G[int((u[0]+(v[0]-u[0])*t/m)*400),int((u[1]+(v[1]-u[1])*t/m)*400)].add(i)
    def near(c):
        o=[]
        for dx in(-1,0,1):
            for dy in(-1,0,1):
                for i in G.get((int(c['x']*400)+dx,int(c['y']*400)+dy),()):
                    p=L[i]['p'];kx=L[i]['kx'];best=(1e9,0);s=0
                    for u,v in zip(p,p[1:]):
                        X,Y=(v[0]-u[0])*kx,(v[1]-u[1])*KY;D=X*X+Y*Y or 1;q=math.sqrt(D);t=max(0,min(1,((c['x']-u[0])*kx*X+(c['y']-u[1])*KY*Y)/D));z=math.hypot((c['x']-u[0])*kx-t*X,(c['y']-u[1])*KY-t*Y)
                        if z<best[0]:best=(z,s+t*q)
                        s+=q
                    if best[0]<25:o.append((round(best[0],1),i,best[1]))
        return sorted(set(o))
    byl=C.defaultdict(list)
    for e in E:
        for z,i,a in near(e):byl[i].append((e,a,z))
    for s in S:
        I=near(s)
        cand={}
        for z,s0,a0 in I:
            H=[(-a0,0,s0)];D=set();NT={}
            while H:
                d,tn,e=heapq.heappop(H)
                if e in D:continue
                D.add(e)
                if d>30500:break
                for x,a,z2 in byl.get(e,()):
                    g=d+a
                    if x['lim']==s['lim'] and x['key']!=s['key'] and g>350:
                        if x['key'] not in cand or g<cand[x['key']][0]:cand[x['key']]=(g,x,z+z2)
                for k in O[L[e]['t']]:
                    if k not in D and L[k]['t']!=L[e]['f']:heapq.heappush(H,(d+L[e]['L'],0,k))
        R=[]
        for g,x,z in cand.values():
            idd=min([abs(a[1]-b[1]) for a in s['id'] for b in x['id'] if a[0]==b[0]] or [999]);same=bool(s['dir']&x['dir']);opp=bool(s['dir'] and x['dir']) and not same;W=s['W']|x['W'];err=min([abs(g-w)/w for w in W] or [9]);nm=bool(s['nm']&x['nm'])
            sc=None
            A=[re.findall(r'\(([^()→]+)→([^()]+)\)',q['tx'].replace(' ','')) for q in(s,x)]
            if A[0] and A[1] and A[0][-1][0][:3]==A[1][-1][1][:3] and A[0][-1][0]!=A[0][-1][1]:continue
            if idd>8 and not nm and err>.04:continue
            if opp and idd>4:continue
            if idd<=8 and not opp and (not W or err<.5 or (idd<=2 and same and g<3000 and err<1.2)):sc=0+idd*.02+(min(err,1))*.5
            elif err<.12:sc=.6+err+(0 if nm else .1)
            elif idd<=8 and (not W or err<.2):sc=1+idd*.02
            elif err<.25 and (same or nm):sc=1.2+err
            elif not W and nm and same and g>900:sc=2+g/30000
            if sc is not None:R.append((sc,g,x,idd,err,z))
        if R:
            R.sort(key=lambda r:r[0]);b=R[0];o=OUT.get(s['key'])
            if not o or b[0]<o[0]-1e-6:OUT[s['key']]=(b[0],b[1],b[2],b[3],b[4],s)
# 한 종점에 여러 시점이 걸리면 점수가 가장 좋은 것(같은 자리 25m 이내는 함께 둔다)
BE=C.defaultdict(list)
for k,o in OUT.items():BE[o[2]['key']].append((o[0],k,o))
F=[];drop=0
for ek,v in BE.items():
    v.sort(key=lambda t:t[0]);b=v[0]
    for t in v:
        c=math.hypot((t[2][5]['x']-b[2][5]['x'])*90000,(t[2][5]['y']-b[2][5]['y'])*KY)
        if c<400 or t[0]<1:F.append(t[2])
        else:drop+=1
print('짝',len(F),'버림',drop,C.Counter(int(o[0]*2)/2 for o in F),'시점 중 짝 없음',len(S)-len(OUT))
AR=lambda t:(lambda a:[q[:4] for q in a[-1]] if a else None)(re.findall(r'([^()→>:,\s]+)(?:→|->)([^()→>:,]+)',t.replace(' ','')))
PA=[[*o[5]['key'][:2],*o[2]['key'][:2],o[5]['lim'],round(o[1])] for o in F];n0=len(PA);EX=[]
done=[o[5] for o in F];far=lambda a,b:math.hypot((a['x']-b['x'])*111320*math.cos(math.radians(a['y'])),(a['y']-b['y'])*KY)
for s in S:
    if s['key'] in OUT or any(far(s,d)<120 and s['lim']==d['lim'] and (AR(s['tx'])==AR(d['tx'])) for d in done):continue
    R=[]
    for e in E:
        if e['lim']!=s['lim']:continue
        idd=min([abs(a[1]-b[1]) for a in s['id'] for b in e['id'] if a[0]==b[0]] or [999]);D=far(s,e)
        if idd>8 or D<450 or D>25000:continue
        a,b=AR(s['tx']),AR(e['tx']);sa=bool(a and b and a==b);op=bool(a and b and a==b[::-1])
        if op or (s['dir'] and e['dir'] and not s['dir']&e['dir'] and not sa):continue
        if a and b and not sa and not(s['dir']&e['dir']):continue
        W=s['W']|e['W']
        if W and not any(.45*w<=D<=1.15*w+150 for w in W):continue
        if not W and not sa and idd>3:continue
        R.append((idd-(3 if sa else 0),D,e,W))
    if R:
        R.sort(key=lambda r:r[:2]);i,D,e,W=R[0];ok=[w for w in W if .45*w<=D<=1.15*w+150];l=round(max(D*1.05,min(ok) if ok else 0));PA.append([*s['key'][:2],*e['key'][:2],s['lim'],-l]);EX.append((s['tx'][:26],e['tx'][:26],round(D),l))
print('도로 거리로 확인',n0,'직선거리·번호로 확인',len(PA)-n0)
for x in EX:print('   ',x)
F_=F
json.dump(dict(v=1,date='2026-12-30',src='전국무인교통단속카메라표준데이터 + 표준노드링크',p=PA),open('sec.json','w'),separators=(',',':'))
pickle.dump(F,open('/tmp/secF.pkl','wb'))
for o in sorted(F,key=lambda o:-o[0])[:25]:print(round(o[0],2),round(o[1]),'id차',o[3],'오차',round(o[4],2),o[5]['tx'][:34],'→',o[2]['tx'][:34],o[5]['W'],o[2]['W'])

