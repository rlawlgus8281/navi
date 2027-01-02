# 겸용 차로(오픈스트리트맵 turn:lanes)와 버스전용차로(전국버스전용차로정보표준데이터)를 앱용 작은 파일로 만든다
# 쓰는 법: python3 build_lane.py kr.osm.pbf bus.csv 저장할파일 [전파일]
# 전 파일을 주면 견주어 보고, 자료가 크게 줄었으면 저장하지 않고 멈춘다(끝남 값 2)
import osmium,csv,io,json,math,os,re,sys,collections as C
PBF,BUS,OUT=sys.argv[1:4];OLD=sys.argv[4] if len(sys.argv)>4 else ''
DATE=(osmium.io.Reader(PBF).header().get('osmosis_replication_timestamp') or '')[:10]
B={'left':1,'sharp_left':1,'through':2,'right':4,'sharp_right':4,'reverse':8,'slight_left':16,'slight_right':32,'merge_to_left':2,'merge_to_right':2,'none':0,'':0}
def lanes(v):
    o=[]
    for q in v.split('|'):
        b=0
        for x in re.split('[;:]',q.strip()):
            x=x.strip()
            if x not in B:return None
            b|=B[x]
        o.append(b)
    return o if 1<=len(o)<=8 and any(o) and any(b&~2 for b in o) else None   # 모두 직진뿐이면 쓸 일이 없다
def hd(a,b):
    k=math.cos(math.radians(a[1]));return round(math.degrees(math.atan2((b[0]-a[0])*k,b[1]-a[1]))%360)
def tail(p):   # 끝에서 15m쯤 떨어진 점을 찾아 끝부분의 방향을 구한다
    e=p[-1];k=math.cos(math.radians(e[1]))
    for q in reversed(p[:-1]):
        if math.hypot((q[0]-e[0])*k,q[1]-e[1])*111000>12:return q
    return p[0]
T=[];BL=[];W1=[];LK=[];L1=[];MN=set();BN=set();n=C.Counter()
for o in osmium.FileProcessor(PBF).with_locations().with_filter(osmium.filter.KeyFilter('highway')):
    if not o.is_way():continue
    t=o.tags;h=t.get('highway')
    if not re.match('(motorway|trunk|primary|secondary|tertiary|unclassified|residential)',h):continue
    if h.endswith('_link'):
        if str(t.get('lanes','')).isdigit() and 2<=int(t['lanes'])<=3 and (t.get('oneway')=='yes' or h=='motorway_link') and len(o.nodes)>1:LK.append((o.nodes[0].ref,[(x.lon,x.lat) for x in o.nodes]))
        elif str(t.get('lanes',''))=='1' and len(o.nodes)>1 and t.get('oneway')=='yes':L1.append((o.nodes[0].ref,[(x.lon,x.lat) for x in o.nodes]))
    elif re.match('motorway|trunk|primary|secondary',h):MN.update(x.ref for x in o.nodes)
    nm=t.get('name','')
    if any(t.get(k)=='lane' for k in('busway','busway:right','busway:both')):BN.add(nm)
    if nm=='원이대로':W1.append([(x.lon,x.lat) for x in o.nodes])
    if not any(k in t for k in('turn:lanes','turn:lanes:forward','turn:lanes:backward','bus:lanes')):continue
    p=[(x.lon,x.lat) for x in o.nodes]
    if len(p)<2:continue
    ow=t.get('oneway')
    J=[]
    if 'turn:lanes' in t:
        if ow=='yes':J.append((t['turn:lanes'],p,t.get('lanes')))
        elif ow=='-1':J.append((t['turn:lanes'],p[::-1],t.get('lanes')))
        else:n['방향 모름']+=1
    if 'turn:lanes:forward' in t:J.append((t['turn:lanes:forward'],p,t.get('lanes:forward')))
    if 'turn:lanes:backward' in t:J.append((t['turn:lanes:backward'],p[::-1],t.get('lanes:backward')))
    for v,q,c in J:
        L=lanes(v)
        if not L:n['못 씀']+=1;continue
        if c and c.isdigit() and int(c)!=len(L):n['차로 수 다름']+=1;continue
        e=q[-1];T.append([round(e[0]*1e5),round(e[1]*1e5),hd(tail(q),e),''.join('0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'[b] if b<62 else '0' for b in L)]);n['겸용 있음']+=any(bin(b).count('1')>1 for b in L);n['쓴 길']+=1
    v=t.get('bus:lanes','')
    if v and ow=='yes':
        q=v.split('|')
        if len(q)>=3 and q[0]=='designated' and q[-1]!='designated':BL.append([round(p[-1][0]*1e5),round(p[-1][1]*1e5),hd(tail(p),p[-1])])
print(dict(n),'중앙버스(OSM)',len(BL))
def tm(x):
    m=re.findall(r'(\d{1,2}):(\d{2})',x)
    return [int(a)*60+int(b) for a,b in m]
def rng(a,b):
    A,Z=tm(a),tm(b);R=[[x,1440 if y==1439 else y] for x,y in zip(A,Z)]
    return [r for r in R if r[1]>r[0]]
S=[];w=C.Counter();V=('중앙대로','가야대로','구덕로')   # 부산시 발표로 중앙차로임을 확인한 곳(자료에는 가로변으로 적힘)
for r in csv.DictReader(io.StringIO(open(BUS,encoding='cp949').read())):
    k=r['버스전용차로종류'].lstrip('0')
    # 대구는 모든 줄이 지정 '아님'으로 적혀 있다. 오픈스트리트맵에도 버스차로가 있는 도로만 쓴다
    dg=r['시도명']=='대구광역시' and r['도로노선명'] in BN
    if (r['버스전용차로지정여부']!='Y' and not dg) or k not in('1','2'):w['뺌: 지정 해제·종류 없음']+=1;continue
    wd=rng(r['평일시작시각'],r['평일종료시각']);sa=rng(r['토요일시작시각'],r['토요일종료시각']);ho=rng(r['공휴일시작시각'],r['공휴일종료시각'])
    al=wd==[[0,1440]]
    if k=='1' and not wd:wd=[[0,1440]];al=True
    if k=='1' and al:sa=ho=wd
    if k=='2' and al:
        if r['시도명']=='부산광역시' and r['도로노선명'] in V:k='1';sa=ho=wd;w['가로변을 중앙으로 바로잡음']+=1
        else:w['뺌: 위치가 모호함']+=1;continue
    if not wd:w['뺌: 시간 없음']+=1;continue
    N=[x for x in re.split(r'[+,]',r['도로노선명'].replace(' ','')) if x]
    S.append(dict(n=N,a=[float(r['버스전용차로기점경도']),float(r['버스전용차로기점위도'])],b=[float(r['버스전용차로종점경도']),float(r['버스전용차로종점위도'])],k=k,t=[wd,sa,ho],km=float(r['버스전용차로총연장'] or 0)));w['쓴 구간 '+k]+=1;w['대구']+=dg
# 창원 원이대로 S-BRT: 도계광장~가음정사거리 9.3km 중앙버스전용차로 (부산일보 2024-05-26, 창원시). 표준데이터에는 없다
P=[q for l in W1 for q in l]
if P:A=min(P,key=lambda q:q[0]);Z=max(P,key=lambda q:q[0])
else:A,Z=(128.63088,35.2616),(128.69704,35.21214)
d=[[0,1440]];S.append(dict(n=['원이대로'],a=list(A),b=list(Z),k='1',t=[d,d,d],km=9.3))
def key(s):return tuple(s['n']),tuple(round(x,3) for x in s['a']),tuple(round(x,3) for x in s['b'])
K={key(s):s for s in S}
for s in S:
    r=K.get((tuple(s['n']),key(s)[2],key(s)[1]));s['d']=1 if r and r['t']!=s['t'] else 0   # 반대 방향이 다른 시간으로 따로 적혀 있으면 한 방향만
Q=[[ '/'.join(s['n']),*[round(x*1e4) for x in s['a']+s['b']],s['k'],s['d'],s['t'][0],*( [s['t'][1],s['t'][2]] if s['t'][1] or s['t'][2] else [])] for s in S]
EX=lambda K:sorted([round(p[0][0]*1e5),round(p[0][1]*1e5),hd(p[0],next((q for q in p[1:] if math.hypot((q[0]-p[0][0])*.8,q[1]-p[0][1])*111000>40),p[-1]))] for a,p in K if a in MN)
print(dict(w));T.sort();BL.sort();J=dict(v=1,date=DATE,src='© OpenStreetMap 기여자(ODbL), 경찰청·지방자치단체 전국버스전용차로정보표준데이터',t=T,c=BL,b=Q,
    x=EX(LK),y=EX(L1))   # 본선에서 갈라지는 2차로 이상 연결로
print('2차로 연결로',len(J['x']),'1차로 연결로',len(J['y']))
# ---- 검사 ----
bad=[]
if not re.fullmatch(r'20\d\d-\d\d-\d\d',DATE):bad.append('오픈스트리트맵 날짜를 읽지 못함')
if len(T)<900 or len(Q)<100:bad.append('자료가 너무 적음 %d %d'%(len(T),len(Q)))
if any(not(12400000<=a[0]<=13200000 and 3300000<=a[1]<=3900000) for a in T+BL) or any(not(1240000<=x[1]<=1320000 and 330000<=x[2]<=390000) for x in Q):bad.append('좌표가 한국 밖')
O=json.load(open(OLD)) if OLD and os.path.exists(OLD) else None
if O:
    for k,nm in(('t','겸용 차로'),('c','중앙버스(OSM)'),('b','버스전용차로')):
        print(nm,len(O[k]),'→',len(J[k]))
        if len(J[k])<len(O[k])*.8:bad.append(nm+' 자료가 20% 넘게 줄어듦')
    if DATE<O['date']:bad.append('전 자료보다 오래된 파일')
if bad:print('저장하지 않음:',' / '.join(bad));sys.exit(2)
if O and all(O.get(k)==J[k] for k in 'tcbxy'):print('내용이 그대로라 저장하지 않음');sys.exit(0)
json.dump(J,open(OUT,'w'),ensure_ascii=False,separators=(',',':'));print('저장',OUT,os.path.getsize(OUT),DATE)
