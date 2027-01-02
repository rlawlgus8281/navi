#!/usr/bin/env python3
"""릴리스(data)에 올린 공공데이터로 내비 자료를 만든다.

  python tools/build_data.py --src <내려받은 폴더> --out <저장소> [--csv] [--node] [--date YYYY-MM-DD]

파일 이름이 아니라 열 제목으로 종류를 알아보므로 이름은 아무래도 좋다.
  단속카메라 + 과속방지턱        -> safety.json
  노면색깔유도선 + 휴게소 충전기  -> road.json
  영업소별 하이패스차로 운영현황  -> hipass.json
  표준노드링크 zip               -> spd/*.bin (도로별 제한속도와 차로 수)
"""
import argparse,csv,collections as C,glob,io,json,math,os,re,shutil,struct,sys,tempfile,zipfile

def rd(f):
    b=open(f,'rb').read()
    try:t=b.decode('utf-8-sig')
    except UnicodeDecodeError:t=b.decode('cp949','replace')
    return list(csv.DictReader(io.StringIO(t,newline='')))
def head(f):
    b=open(f,'rb').read(4000).split(b'\n')[0]
    try:return b.decode('utf-8-sig')
    except UnicodeDecodeError:return b.decode('cp949','replace')
KIND={'cam':'무인교통단속카메라관리번호','bump':'과속방지턱관리번호','line':'최근 재도색 시기','ev':'충전기수','park':'주차장관리번호','hipass':'1차로,2차로','gex':'분기형태,좌,우','gse':'자치구,도로구분'}
def find(src):
    F={}
    for f in sorted(glob.glob(src+'/**/*',recursive=True),key=os.path.getmtime):
        if f.lower().endswith('.csv'):
            h=head(f)
            for k,w in KIND.items():
                if w in h:F[k]=f
        elif f.lower().endswith('.zip'):
            try:
                if any(n.endswith('MOCT_LINK.dbf') for n in zipfile.ZipFile(f).namelist()):F['node']=f
            except zipfile.BadZipFile:print('열 수 없는 zip:',f)
    return F
def ok(a,b): return 33<=a<=38.7 and 124.5<=b<=131
def num(s):
    try: return float(s)
    except: return None
def dump(p,o):json.dump(o,open(p,'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))

def safety(CAM,BUMP,out,date):
    st=C.Counter()
    rows=[]
    for x in CAM:
        st['원본']+=1
        k=x['단속구분'].lstrip('0').replace('+0','+')
        if k in('3','4'): st['주차·버스차로 제외']+=1;continue
        a,b=num(x['위도']),num(x['경도'])
        if a is None or b is None or not ok(a,b): st['좌표 오류']+=1;continue
        rows.append(dict(id=x['무인교통단속카메라관리번호'],k=k,a=a,b=b,l=int(num(x['제한속도']) or 0),s=x['설치장소'],d=x['데이터기준일자'],p=x['단속구간위치구분'].lstrip('0'),m=num(x['과속단속구간길이']) or 0,z=x['보호구역구분'].lstrip('0'),t=x['도로종류'],n=x['도로노선명']))
    # 같은 관리번호(문자+숫자)는 가장 최근 기록만
    new={}
    for r in rows:
        if re.match(r'[A-Za-z]+\d',r['id']) and (r['id'] not in new or r['d']>new[r['id']]['d']): new[r['id']]=r
    q=[r for r in rows if not re.match(r'[A-Za-z]+\d',r['id']) or new[r['id']] is r]; st['같은 번호 중복']=len(rows)-len(q)
    # 서로 다른 장소가 한 좌표에 4곳 이상 = 대표 좌표
    place=lambda s:re.sub(r'\(.*|\s|\d+(,\d+)*차로','',s)
    g=C.defaultdict(set)
    for r in q:g[(r['a'],r['b'])].add(place(r['s']))
    q2=[r for r in q if len(g[(r['a'],r['b'])])<4]; st['대표 좌표']=len(q)-len(q2)
    seen={};cams=[]
    for r in q2:
        if r['k']=='99' and r['p'] in('1','2'): kind=3 if r['p']=='1' else 4
        elif r['k']=='99': kind=5
        elif '+' in r['k']: kind=2
        elif r['k']=='2': kind=1
        else: kind=0
        hw=1 if r['t'].startswith('고속') or '고속도로' in r['n'] or '고속도로' in r['s'] else 0
        c=[round(r['a']*1e5),round(r['b']*1e5),kind,r['l'] if 20<=r['l']<=120 else 0,hw|(2 if r['z']=='2' else 4 if r['z']=='1' else 0)]
        if tuple(c) in seen: st['완전 중복']+=1;continue
        seen[tuple(c)]=1;m=r['m'];m=m if m>=100 else m*1000;cams.append(c+[round(m) if kind in(3,4) and 200<=m<=40000 else 0])
    st['카메라 최종']=len(cams)
    bp=[]
    for x in BUMP:
        st['방지턱 원본']+=1
        a,b=num(x['WGS84위도']),num(x['WGS84경도'])
        if a is None or b is None or not ok(a,b): st['방지턱 좌표 오류']+=1;continue
        if len(x['WGS84위도'].split('.')[-1])<4 or len(x['WGS84경도'].split('.')[-1])<4: st['방지턱 좌표 부정확']+=1;continue
        bp.append((round(a*1e5),round(b*1e5)))
    c=C.Counter(bp);st['방지턱 대표 좌표']=sum(v for v in c.values() if v>=5)
    bs=sorted(k for k,v in c.items() if v<5);st['방지턱 최종']=len(bs)
    flat=[];pa=pb=0
    for a,b in bs: flat+=[a-pa,b-pb];pa,pb=a,b
    cams.sort();fc=[];pa=pb=0
    sec={}
    for i,c_ in enumerate(cams):
        fc+=[c_[0]-pa,c_[1]-pb]+c_[2:5];pa,pb=c_[0],c_[1]
        if c_[5]: sec[i]=c_[5]
    assert len(cams)>5000 and len(bs)>20000,'자료가 너무 적습니다. 파일을 확인해 주세요'
    dump(out+'/safety.json',dict(v=1,date=date,src='공공데이터포털: 전국무인교통단속카메라표준데이터, 행정안전부 과속방지턱정보',cams=fc,sec=sec,bumps=flat))
    for k,v in st.items():print(' ',k,v)

HERE=os.path.dirname(os.path.abspath(__file__))
def rcsv(f):
    f=os.path.join(HERE,f)
    return list(csv.DictReader(open(f,encoding='utf-8-sig'))) if os.path.exists(f) else []
# 받은 유도선 파일이 쓸 만한지. 괜찮으면 '', 아니면 이유. 저장소에 둔 파일(tools/guide_*.csv)과 견준다
GF={'gex':'guide_ex.csv','gse':'guide_seoul.csv'};GSRC={}
def guide_ok(k,R):
    B=rcsv(GF[k]);need={'gex':['노선명','시설물 명칭','방향','분기형태','좌','우','비고'],'gse':['자치구','X좌표','Y좌표']}[k]
    if not R or any(c not in R[0] for c in need):return '항목 이름이 바뀌었거나 빈 파일입니다'
    if len(R)<len(B)*.8:return f'행이 {len(B)}개에서 {len(R)}개로 크게 줄었습니다'
    if k=='gex':n=sum(bool(re.match('분|연|녹|청|주황',((x['좌'] or '')+(x['우'] or '')).replace(' ',''))) for x in R)
    else:n=sum(1 for x in R if 170000<(num(x['X좌표']) or 0)<225000 and 530000<(num(x['Y좌표']) or 0)<575000)
    return '' if n>=len(R)*.85 else f'읽을 수 있는 행이 {len(R)}개 중 {n}개뿐입니다'
def guide_rows(k):return GSRC.get(k) or rcsv(GF[k])
# 새 현황(2026-08-11, 색·방향·분기형태만 있음)에 재도색 현황(2024-06)의 바닥 글자(방면)를 짝지어 합친다
def merge_ex(rows,line,fac,col,form,GL=()):
    N=guide_rows('gex')
    if not N:return rows,None,C.Counter()
    dk=lambda s:'/'.join(sorted(x.strip() for x in re.split('[,/·]',s) if x.strip()));st=C.Counter()
    kind=lambda s:'J' if s.startswith('분기점') else 'I' if s.startswith('나들목') else {'졸음':'S','휴게':'R','영업':'T'}.get(s[:2],'')
    old=C.defaultdict(list)
    for x in rows:old[x[0],x[1],dk(x[8])].append(x)
    # 휴게소 입구가 두 색이면 바닥 글자에 '소형'이라고 적힌 쪽(승용차)을 쓴다. 모르면 비운다
    small={}
    for x in GL:
        a,b=x['노면문자 좌'],x['노면문자 우']
        a,b=[z if '대형' not in z else '' for z in(a,b)]
        if ('소형' in a)!=('소형' in b):small[line(x['노선명']),re.sub(r'(졸음쉼터|쉼터|휴게소|\(.*?\)|\s)','',x['시설물 명칭'])]=col(x['색상 좌'] if '소형' in a else x['색상 우'])
    R=[];ncol=C.defaultdict(set);nkey=set();FL=[]
    for x in N:
        l,k,d,fm=line(x['노선명']),kind(x['비고'].strip()),x['방향'].strip().replace(',','/'),form(x['분기형태']);a,b=col(x['좌']),col(x['우'])
        nm=x['시설물 명칭'].replace('톨게이트','영업소');nn=[re.sub(r'(졸음쉼터|쉼터|휴게소|\(.*?\)|\s)','',y) for y in nm.split('/')] if k in('R','S') else fac(nm)
        for f in nn:
            if len(f)<2:continue
            if k in('J','I') and '하이패스' not in x['시설물 명칭']:
                if not(a or b) or re.search('진입|진출',d):continue
                nkey.add((l,f,dk(d)));ncol[l,f].add((a,b))
                q=[o for o in old.get((l,f,dk(d)),[]) if (o[3],o[4])==(a,b)];q=[o for o in q if o[2]==k] or q
                if q:
                    for o in q:R.append([l,f,k,a,b,o[5],o[6],fm or o[7],d]);
                    st['방면 있음']+=1
                else:R.append([l,f,k,a,b,'','',fm,d]);st['방면 없음']+=1
            elif k in('R','S','T'):
                t=x['좌']+'/'+x['우'];c1=a or b
                if k=='T':
                    c='b' if '청' in t else '';c2='o' if '주황' in t else 'p' if '분홍' in t and c else ''
                    if c or c2:FL.append((l,f,k,c,c2,d))
                elif (a or b):FL.append((l,f,k,a if not b else b if not a else (lambda z:z if z in(a,b) else '')(small.get((l,f),'')),'',d))
    for o in rows:
        if (o[0],o[1],dk(o[8])) in nkey:continue
        if (o[3],o[4]) in ncol.get((o[0],o[1]),()):R.append(list(o));st['전 자료에서 유지']+=1
        else:st['새 자료에 없어 뺌']+=1
    return [x for x in {'|'.join(x):x for x in R}.values()],sorted({'|'.join(x) for x in FL}),st
# 서울시 노면색깔유도선 위치(색·방면 없음): 경위도 1e-5도로 바꿔 차이값으로 적는다
def seoul():
    S=guide_rows('gse')
    if not S:return []
    from pyproj import Transformer
    T=Transformer.from_crs(5186,4326,always_xy=True);P=sorted({tuple(round(v*1e5) for v in T.transform(float(x['X좌표']),float(x['Y좌표']))) for x in S if num(x['X좌표']) and num(x['Y좌표'])})
    o=[];a=b=0
    for x,y in P:
        if 12670000<x<12725000 and 3740000<y<3775000:o+=[x-a,y-b];a,b=x,y
    return o

def road(GL,EV,out,date):
    def col(s):
        s=s.replace(' ','')
        if '/' in s or not s:return ''
        if s.startswith('분'):return 'p'
        if s.startswith('연'):return 'l'
        if s.startswith('녹'):return 'g'
        if s.startswith('청'):return 'b'
        if s.startswith('주황'):return 'o'
        return ''
    fac=lambda s:[x for x in (re.sub(r'(JCT|JC|IC|분기점|나들목|하이패스|영업소|\(.*?\)|\s)','',y) for y in s.split('/')) if len(x)>=2 and '휴게소' not in x and '쉼터' not in x]
    line=lambda s:re.sub(r'(고속도로|\(.*?\)|제|\s)','',s).removesuffix('선')
    # 분기형태: 1 한 출구에 한 줄, 2 한 출구가 좌우 두 색으로 나뉨, D 출구가 따로 둘, Y 본선이 둘로 갈라짐
    form=lambda s:(lambda z:'2' if re.match('1점[23]분기',z) else '1' if re.match('1[점정]1분기',z) else 'D' if re.match('2점[23]분기',z) else 'Y' if z.startswith('Y') else '')(s.replace(' ',''))
    # 휴게소·쉼터 유도선이 있는 방향
    FD=sorted({'|'.join([line(x['노선명']),f,k,x['방향'].strip()]) for x in GL for k in [{'졸음쉼터':'S','휴게소':'R'}.get(x['구분'].split('(')[0].strip())] if k and (col(x['색상 좌']) or col(x['색상 우'])) for f in [re.sub(r'(졸음쉼터|쉼터|휴게소|\(.*?\)|\s)','',x['시설물 명칭'])] if len(f)>=2 and not re.search('진입|진출',x['방향'])})
    out_=[];st=C.Counter()
    for x in GL:
        k=x['구분']
        if not re.match('분기점|나들목',k):st['분기점·나들목 아님']+=1;continue
        if re.search('진입|진출',x['방향']) :st['방향 없음']+=1;continue
        a,b=col(x['색상 좌']),col(x['색상 우']);ta,tb=[re.sub(r'\s+',' ',x[n]).strip() for n in('노면문자 좌','노면문자 우')]
        if not((a and ta) or (b and tb)):st['색이나 방면 글자 없음']+=1;continue
        for f in fac(x['시설물 명칭']):out_.append('|'.join([line(x['노선명']),f,'J' if k.startswith('분기점') else 'I',a,b,ta.replace('|',''),tb.replace('|',''),form(x['분기형태']),x['방향'].strip().replace('|','')]))

    M,FL,ms=merge_ex([x.split('|') for x in sorted(set(out_))],line,fac,col,form,GL);print('  합치기',dict(ms));out_=['|'.join(x) for x in M]
    gl='\n'.join(sorted(set(out_))).replace('\\','').replace('`','')
    Q=C.OrderedDict()
    for r in EV:
        m=re.match(r'^(.+?)(?:\((.+)\))?$',r['시설명'].strip());n=int(r['충전기수'] or 0)
        k=(m[1],m[2] or '',{'휴게소':'R','졸음쉼터':'S'}.get(r['시설구분'],'R'));q=Q.setdefault(k,[0,0]);q[0]+=n
        if r['설치(운영)기관']=='테슬라':q[1]+=n
    A='\n'.join(f'{a}|{b}|{k}|{q[0]}|{q[1] or ""}' for (a,b,k),q in Q.items() if q[0])

    assert gl.count('\n')>300 and A.count('\n')>50,'자료가 너무 적습니다. 파일을 확인해 주세요'
    dump(out+'/road.json',dict(v=1,date=date,src='한국도로공사: 노면색깔유도선 현황·재도색 현황, 고속도로 휴게소 전기차 충전기 현황, 서울특별시: 노면색깔유도선 위치 현황',gl=gl,ev=A,fd='\n'.join(FD),**(dict(fl='\n'.join(FL)) if FL else {}),sg=seoul()));print('  유도선',gl.count('\n')+1,'휴게소·쉼터',A.count('\n')+1)

# 표준노드링크 읽기: 선 좌표(경위도 1e-5도)와 속성
import numpy as np,struct
# 전국주차장정보표준데이터 -> parking.json
# 한 줄: [위도*1e5, 경도*1e5, 이름, 주소, 지번주소(주소와 다를 때), 유형(0 노상,1 노외,2 부설), 공영, 칸 수, 요금(0 무료,1 유료,2 일부 무료,3 확인 필요), 기본분, 기본요금, 추가분, 추가요금, 1일권, 시간표 번호, 기준년월]
SKIP=re.compile('전용|화물|차고지|거주자|입주민|직원|캠핑카|대형(차|버스)|전세버스|버스 ?(공영|주차)|이륜|자전거')
def parking(RW,out,date):
    G=C.defaultdict(list);A=[]
    for r in RW:
        la,lo=num(r['위도']),num(r['경도'])
        if la is None or lo is None or not ok(la,lo):la=lo=None
        else:G[r['제공기관명']].append((la,lo))
        A.append((r,la,lo))
    mid={k:(sorted(a for a,_ in v)[len(v)//2],sorted(b for _,b in v)[len(v)//2]) for k,v in G.items()}
    H={};L=[];seen=set();cnt=C.Counter()
    n0=lambda s:num((s or '').strip().replace(',','') or '0')
    for r,la,lo in A:
        nm=re.sub(r'\s+',' ',r['주차장명']).strip()
        if SKIP.search(nm):cnt['전용']+=1;continue
        if la is None:cnt['좌표 없음']+=1;continue
        m=mid[r['제공기관명']]
        if '옹진' not in r['제공기관명'] and math.hypot((la-m[0])*111,(lo-m[1])*89)>60:cnt['좌표 이상']+=1;continue
        k=(round(la,4),round(lo,4),nm.replace(' ',''))
        if k in seen:cnt['겹침']+=1;continue
        seen.add(k)
        fee={'무료':0,'유료':1}.get(r['요금정보'].strip(),2);bt,bf,at,af,dy=[n0(r[c]) for c in('주차기본시간','주차기본요금','추가단위시간','추가단위요금','1일주차권요금')]
        if fee==0:
            if bf or af:fee=3
            bt=bf=at=af=dy=0
        elif None in(bt,bf,at,af):bt=bf=at=af=0;cnt['요금 글자']+=1
        else:
            if 0<at<1 or 0<bt<1:bt*=60;at*=60;cnt['시간 단위를 분으로']+=1   # 0.5, 0.25처럼 시간으로 적은 곳
            if at and af/at*60>12000:fee=3;bt=bf=at=af=0;cnt['요금 확인 필요']+=1
        dy=dy or 0
        day=r['운영요일'];T=[]
        for w,c in(('평일','평일'),('토요일','토요일'),('공휴일','공휴일')):
            a,b=r[c+'운영시작시각'].strip(),r[c+'운영종료시각'].strip()
            T.append('' if w not in day or a==b else '24' if a in('00:00','00:01') and b in('23:59','24:00') else a+'-'+('24:00' if b=='23:59' else b))
        road,jb=[re.sub(r'\s+',' ',r[c]).strip() for c in('소재지도로명주소','소재지지번주소')]
        L.append([round(la*1e5),round(lo*1e5),nm,road or jb,jb if road else '',{'노상':0,'노외':1}.get(r['주차장유형'].strip(),2),int(r['주차장구분'].strip()=='공영'),int(n0(r['주차구획수']) or 0),fee,*[int(v) for v in(bt,bf,at,af,dy)],H.setdefault('|'.join(T),len(H)),int(r['데이터기준일자'][2:4]+r['데이터기준일자'][5:7])])
    dump(out+'/parking.json',dict(v=1,src='전국주차장정보표준데이터(지방자치단체, 공공데이터포털)',date=date,h=list(H),p=L));print('  주차장',len(L),'뺀 것',dict(cnt),'시간표',len(H),'크기 %.2fMB'%(os.path.getsize(out+'/parking.json')/1e6))

# 한국도로공사 영업소별 하이패스차로 운영현황 -> hipass.json
# h 하이패스, t 일반(유인·정산기), b 둘 다, v 화물차 하이패스+일반, y 화물차 하이패스, w 화물차 일반, x 쓰지 않음
def hipass(RW,out,date):
    L=[c for c in RW[0] if c and re.fullmatch(r'\d+차로',c.strip())];T={};bad=set();W=set()
    def code(v):
        v=v.strip()
        if not v or '미운영' in v:return 'x'
        hp='하이패스' in v or v.startswith('다차로');tc='TCS' in v or '정산기' in v
        if not hp and not tc:W.add(v);return 'x'
        return ('v' if hp and tc else 'y' if hp else 'w') if '화물' in v else 'b' if hp and tc else 'h' if hp else 't'
    for r in RW:
        k=re.sub(r'\(.*?\)|_|\s','',r['영업소']);q={'입구':'i','출구':'o','상행':'u','하행':'d'}.get(r['방향'].strip());c=''.join(code(r[i] or '') for i in L).rstrip('x')
        if not k or not q or not c:continue
        e=T.setdefault(k,{})
        if e.get(q,c)!=c:bad.add((k,q))
        e[q]=c
    for k,q in bad:T[k].pop(q,None)
    T={k:v for k,v in sorted(T.items()) if v};dump(out+'/hipass.json',dict(v=1,src='한국도로공사 영업소별 하이패스차로 운영현황',date=date,t=T));print('  하이패스 영업소',len(T),'이름이 겹쳐 뺀 것',sorted(bad),'모르는 값',W)

def load(d,tol=3.0):
    from pyproj import Transformer
    f=open(d+'/MOCT_LINK.dbf','rb');h=f.read(32);n,hl,rl=struct.unpack('<IHH',h[4:12]);F={};o=1
    while 1:
        q=f.read(32)
        if q[0]==13:break
        F[q[:11].split(b'\0')[0].decode()]=(o,q[16]);o+=q[16]
    a=np.memmap(d+'/MOCT_LINK.dbf',np.uint8,'r',hl,(n,rl));col=lambda k:np.char.strip(np.ascontiguousarray(a[:,F[k][0]:F[k][0]+F[k][1]]).view('S%d'%F[k][1]).ravel())
    spd=np.array([int(float(x or 0)) for x in col('MAX_SPD')]);rank=col('ROAD_RANK');use=col('ROAD_USE');name=col('ROAD_NAME');con=col('CONNECT');typ=col('ROAD_TYPE');lan=np.array([min(15,int(float(x or 0))) for x in col('LANES')])
    s=open(d+'/MOCT_LINK.shp','rb').read();ix=np.frombuffer(open(d+'/MOCT_LINK.shx','rb').read(),'>i4',offset=100).reshape(-1,2)
    P=[];L=[]
    for off,_ in ix:
        b=int(off)*2+8;t,=struct.unpack_from('<i',s,b)
        if t==0:P.append(np.zeros((0,2)));continue
        np_,m=struct.unpack_from('<ii',s,b+36);P.append(np.frombuffer(s,'<f8',m*2,b+44+4*np_).reshape(-1,2))
    def dp(p):
        if len(p)<3:return p
        k=np.zeros(len(p),bool);k[0]=k[-1]=True;st=[(0,len(p)-1)]
        while st:
            i,j=st.pop()
            if j-i<2:continue
            v=p[j]-p[i];l=np.hypot(*v);q=p[i+1:j]-p[i];d_=np.abs(q[:,0]*v[1]-q[:,1]*v[0])/l if l>0 else np.hypot(q[:,0],q[:,1]);m=int(d_.argmax())
            if d_[m]>tol:k[i+1+m]=True;st+=[(i,i+1+m),(i+1+m,j)]
        return p[k]
    P=[dp(p) for p in P];c=np.concatenate(P);T=Transformer.from_crs('+proj=tmerc +lat_0=38 +lon_0=127 +k=1 +x_0=200000 +y_0=600000 +ellps=GRS80 +units=m','EPSG:4326',always_xy=True)
    x,y=T.transform(c[:,0],c[:,1]);q=np.stack([np.round(x*1e5),np.round(y*1e5)],1).astype(np.int64);cut=np.cumsum([len(p) for p in P])[:-1]
    return np.split(q,cut),spd,rank,use,name,con,lan,typ

CELL=5000   # 0.05도
def speed(z,out,date):
    import numpy as np
    tmp=tempfile.mkdtemp()
    with zipfile.ZipFile(z) as q:
        for n in q.namelist():
            if os.path.basename(n).startswith('MOCT_LINK.'):
                with q.open(n) as a,open(tmp+'/'+os.path.basename(n),'wb') as b:shutil.copyfileobj(a,b)
    P,spd,rank,use,name,con,lan,typ=load(tmp);shutil.rmtree(tmp);T=C.defaultdict(list)
    for i,p in enumerate(P):
        if use[i]==b'1' or len(p)<2 or not 10<=spd[i]<=120:continue
        for c in {(int(x)//CELL,int(y)//CELL) for x,y in p}:T[c].append(i)
    d=out+'/spd';shutil.rmtree(d,ignore_errors=True);os.makedirs(d);tot=0
    def vi(b,v):
        while v>127:b.append(v&127|128);v>>=7
        b.append(v)
    zz=lambda v:v*2 if v>=0 else -v*2-1
    for (cx,cy),L in T.items():
        L.sort(key=lambda i:(int(P[i][0][1])//200,int(P[i][0][0])));N={b'':0};b=bytearray();x0,y0=cx*CELL,cy*CELL
        for i in L:
            n=name[i];n=b'' if n==b'-' else n;k=N.setdefault(n,len(N));p=P[i];b.append(int(spd[i])//10|(16 if rank[i] in(b'101',b'102') else 0)|(32 if con[i]!=b'0' else 0)|{b'001':64,b'002':128}.get(typ[i],0));b.append(int(lan[i]));vi(b,k);vi(b,len(p));x,y=x0,y0
            for j,(u,v) in enumerate(p):
                u,v=int(u),int(v);vi(b,zz(u-x));vi(b,zz(v-y));x,y=u,v
                if j==0:x0,y0=u,v
        h=bytearray(b'SP2');vi(h,len(N))
        for n in N:
            t=n.decode('cp949','replace').encode();vi(h,len(t));h+=t
        vi(h,len(L));open(f'{d}/{cx}_{cy}.bin','wb').write(h+b);tot+=len(h)+len(b)
    dump(d+'/index.json',dict(v=2,date=date,src='국토교통부 표준노드링크',cell=CELL,n=len(P),t=sorted(f'{a}_{b}' for a,b in T)));print('  도로 구간',len(P),'칸',len(T),'크기 %.1fMB'%(tot/1e6))

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--src',required=True);a.add_argument('--out',required=True);a.add_argument('--csv',action='store_true');a.add_argument('--node',action='store_true');a.add_argument('--date',default=__import__('datetime').date.today().isoformat());a=a.parse_args();F=find(a.src);print('찾은 파일',{k:os.path.basename(v) for k,v in F.items()});al=not(a.csv or a.node)
    if a.csv or al:
        for k in GF:
            if k in F:
                w=guide_ok(k,rd(F[k]))
                if w:print('유도선 파일을 쓰지 않습니다:',F[k],w)
                else:GSRC[k]=rd(F[k])
        if 'cam' in F and 'bump' in F:safety(rd(F['cam']),rd(F['bump']),a.out,a.date)
        else:print('단속카메라 또는 과속방지턱 CSV가 없어 safety.json은 그대로 둡니다')
        # 재도색 현황(2024-06)은 바닥 글자(방면)에만 쓴다. 릴리스에 없으면 저장소에 둔 tools/guide_text.csv를 쓴다
        GL=rd(F['line']) if 'line' in F else rcsv('guide_text.csv')
        if GL and 'ev' in F:road(GL,rd(F['ev']),a.out,a.date)
        else:print('유도선 또는 휴게소 충전기 CSV가 없어 road.json은 그대로 둡니다')
        if 'park' in F:parking(rd(F['park']),a.out,a.date)
        else:print('주차장 CSV가 없어 parking.json은 그대로 둡니다')
        if 'hipass' in F:hipass(rd(F['hipass']),a.out,a.date)
    if a.node or al:
        if 'node' in F:speed(F['node'],a.out,a.date)
        else:print('표준노드링크 zip이 없어 spd는 그대로 둡니다')
