#!/usr/bin/env python3
"""이동식(박스형) 단속 위치표 box.json 만들기.
쓰는 법: build_box.py 전자료.json 새자료.json
 공공데이터포털에서 '이동식 단속' 파일데이터를 찾아 좌표가 있는 것만 모은다. 불법주정차용은 뺀다.
 못 받은 자료는 전 것을 그대로 둔다. box: [위도*1e5, 경도*1e5, 제한속도(모르면 0), 방향 글, 부스 여부(1 있음, 0 없음, -1 모름), 자료번호]"""
import sys,os,json,re,csv,io,html,datetime,urllib.parse,collections as C
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import urllib.request,http.cookiejar,time
OP=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()));B='https://www.data.go.kr'
def get(u,ref=B+'/',t=25,n=2):
    for k in range(n):
        try:
            with OP.open(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36','Referer':ref,'X-Requested-With':'XMLHttpRequest'}),timeout=t) as r:return r.read()
        except Exception as e:
            if k==n-1:raise
            time.sleep(4)
def filedata(i):
    m=json.loads(get(f'{B}/tcs/dss/selectFileDataDownload.do?publicDataPk={i}&fileDetailSn=1',f'{B}/data/{i}/fileData.do'))
    return get(f"{B}/cmm/cmm/fileDownload.do?atchFileId={m['atchFileId']}&fileDetailSn=1",f'{B}/data/{i}/fileData.do',60)
# 포털이 응답하지 않는 날이 있다. 그때는 바로 끝내고 전 자료를 그대로 쓴다
try:get(B+'/',t=20)
except Exception as e:print('공공데이터포털이 응답하지 않아 전 자료를 그대로 씁니다:',e);sys.exit(0)
old,new=sys.argv[1:3];J=json.load(open(old,encoding='utf-8')) if os.path.exists(old) else {};P0=C.defaultdict(list)
for r in J.get('box',[]):P0[str(r[5])].append(r)
IDS={'15141314':'충청북도경찰청_이동식 단속 카메라 설치장소','15141086':'제주특별자치도경찰청_이동식단속부스 현황'}
for kw in('이동식 단속','이동식단속부스','이동형 무인단속카메라','이동식 과속','이동식 무인교통단속'):
    try:
        t=get(B+'/tcs/dss/selectDataSetList.do?'+urllib.parse.urlencode(dict(dType='FILE',keyword=kw,perPage=40,currentPage=1)),B+'/').decode('utf-8','ignore')
        for i,x in re.findall(r'/data/(\d+)/fileData\.do[^>]*>(.*?)</a>',t,re.S):
            n=re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',x))).strip()
            if re.search('이동(식|형)',n):
                ok=bool(re.search('단속',n)) and not re.search('주.?정차|주차',n);print('찾음' if ok else '뺌',i,n)
                if ok:IDS.setdefault(i,n)
    except Exception as e:print('검색 실패',kw,e)
def col(H,*w):
    for k in w:
        for h in H:
            if re.search(k,h):return h
def num(s):
    try:return float(str(s).strip())
    except Exception:return None
O=[];src=[]
for i,n in IDS.items():
    try:
        b=filedata(i)
        try:t=b.decode('utf-8-sig')
        except UnicodeDecodeError:t=b.decode('cp949','replace')
        R=list(csv.DictReader(io.StringIO(t,newline='')));H=[h for h in R[0] if h];print(i,n,len(R),H,list(R[0].values())[:12])
        la,lo=col(H,'위도'),col(H,'경도');lm=col(H,'제한.?속도');dr=col(H,'방면','방향');bt=col(H,'부스.*(유무|여부)','부스');pl=col(H,'설치.?장소','장소','위치','주소');kd=col(H,'장비기능','단속.?구분','단속.?종류')
        if not la or not lo:print('  좌표가 없어 쓰지 않음');continue
        Q=[]
        for r in R:
            a,c=num(r[la]),num(r[lo])
            if a is None or c is None:continue
            if a>100 and c<50:a,c=c,a
            if not(33<=a<=38.7 and 124.5<=c<=131):continue
            if kd and re.search('주.?정차|주차',str(r[kd])):continue
            m=re.search(r'\d{2,3}',str(r[lm])) if lm else None;v=int(m[0]) if m and 20<=int(m[0])<=120 else 0
            s=str(r[bt]).strip() if bt else '';w=-1 if not bt else 0 if re.search('^(무|없|N|X|x|0|미)',s) else 1 if s else -1
            if re.search('부스',n) and w<0:w=1
            g=str(r[dr]).strip() if dr else '';q=re.search(r'[^\s(]+\s*(?:→|->|⇒|~)\s*[^\s)]+',str(r[pl])) if pl else None
            Q.append([round(a*1e5),round(c*1e5),v,(g or (q[0] if q else ''))[:24],w,int(i)])
        D={};[D.setdefault((q[0],q[1],q[3]),q) for q in Q];Q=list(D.values())
        if len(Q)<3 or len(Q)<len(P0.get(i,[]))*.6:raise ValueError('자료가 너무 적음 %d'%len(Q))
        print('  넣음',len(Q),'부스',C.Counter(q[4] for q in Q),'제한속도',C.Counter(q[2] for q in Q).most_common(5));O+=Q;src.append(n)
    except Exception as e:print('  받지 못해 전 것을 씀',i,n,type(e).__name__,e);O+=P0.get(i,[])
assert len(O)>=max(20,len(J.get('box',[]))*.6),'이동식 자료가 너무 적습니다: %d'%len(O)
O.sort();print('합계',len(O))
if O!=J.get('box'):json.dump(dict(v=1,date=datetime.date.today().isoformat(),src='공공데이터포털: '+', '.join(src),box=O),open(new,'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
