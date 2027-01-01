#!/usr/bin/env python3
"""단속카메라가 어느 길의 어느 방향을 찍는지 계산해 camdir.json을 만든다.
쓰는 법: build_cam.py safety.json 단속카메라.csv 지도.osm.pbf spd폴더 새자료.json
 1) 카메라의 도로 이름과 맞는 길(표준노드링크, spd/)을 찾아 그 길의 방향을 얻고
 2) 설치장소에 적힌 'A→B'의 A, B 위치를 지도에서 찾아 두 방향 가운데 하나를 고른다.
 값: 0~359 찍는 방향(차가 가는 방향), 1000+각도(0~179) 길은 알지만 방향은 모름, -1 모름. c는 [위도 차이, 경도 차이, 종류]이고 d와 순서가 같다.
출처: 공공데이터포털 전국무인교통단속카메라표준데이터, 국토교통부 표준노드링크, © OpenStreetMap 기여자(ODbL)"""
import sys,os,json,re,csv,io,math,datetime,collections as C
KX=.905
ang=lambda dx,dy:math.degrees(math.atan2(dx*KX,dy*1.11))%360
adf=lambda a,b:abs((a-b+540)%360-180)
def spread(b):
    """spd/*.bin 읽기: (길 이름, 고속도로 여부, 점들[1e-5도, 칸 기준])"""
    i=3;n=len(b)
    def v():
        nonlocal i
        r=s=0
        while True:
            c=b[i];i+=1;r|=(c&127)<<s;s+=7
            if c<128:return r
    def z():
        q=v();return -((q+1)//2) if q&1 else q//2
    N=[]
    for _ in range(v()):
        l=v();N.append(b[i:i+l].decode());i+=l
    bx=by=0                        # 길의 첫 점은 앞 길의 첫 점에서 잰 차이다
    for _ in range(v()):
        f=b[i];i+=2;nm=N[v()];m=v();x,y=bx,by;P=[]
        for k in range(m):
            x+=z();y+=z();P.append((x,y))
            if not k:bx,by=x,y
        yield nm,f>>4&1,P
rn=lambda s:re.sub(r'\s|\(.*?\)|^(국도|지방도|국지도)?제?\d+(호선|번)|[·,/].*$','',s or '')
def same(a,b):
    a,b=rn(a),rn(b)
    return bool(a and b) and (a==b or a.startswith(b) or b.startswith(a) or re.sub(r'\d+번?길$','',a)==re.sub(r'\d+번?길$','',b))
# 장소 이름을 견주기 쉽게 다듬는다
SUB=[(r'@|아파트|APT|apt|㉵','아파트'),(r'초교$|초등$|초$','초등학교'),(r'(?<=..)중$|중교$','중학교'),(r'(?<=..)고$|고교$|여자상업고$','고등학교'),(r'(?<=..)[345]$|(?<=[가-힣])R$|(?<=..)사$','교차로'),(r'(주민센터|행정복지센터|동사무소|주민자치센터)$','주민센터'),(r'(네거리|4거리|사거리|교차로|오거리|삼거리|3거리|로터리|로타리|회전교차로)$','교차로'),(r'(나들목|IC|ic|Ic|아이씨)$','IC'),(r'(분기점|JC|JCT)$','JC'),(r'(톨게이트|TG|요금소|영업소)$','TG')]
def key(s):
    s=re.sub(r'\(.*?\)|\[.*?\]|\s|"|\'','',s);s=re.sub(r'(방면|방향|쪽|입구|정문|후문|앞|옆|뒤|인근|부근|건너편|맞은편|방|행)+$','',s)
    for a,b in SUB:s=re.sub(a,b,s)
    return s
def places(pbf):
    import osmium
    G=C.defaultdict(list);RD=C.defaultdict(list)
    def put(n,x,y):
        k=key(n)
        if len(k)>=2:G[k].append((x*1e5,y*1e5))
    class H(osmium.SimpleHandler):
        def node(s,o):
            n=o.tags.get('name')
            if n and o.tags.get('highway')!='bus_stop' or n and 'public_transport' not in o.tags:put(n,o.location.lon,o.location.lat)
        def way(s,o):
            n=o.tags.get('name')
            if n and o.tags.get('highway') and re.search('[로길]$',n):
                try:RD[rn(n)]+=[(q.lon*1e5,q.lat*1e5) for q in o.nodes]
                except osmium.InvalidLocationError:pass
            if not n or o.tags.get('highway') and not o.tags.get('bridge') and not o.tags.get('tunnel'):return
            try:P=[(q.lon,q.lat) for q in o.nodes];put(n,sum(p[0] for p in P)/len(P),sum(p[1] for p in P)/len(P))
            except osmium.InvalidLocationError:pass
    H().apply_file(pbf,locations=True);return G,RD
AR=re.compile(r'\s*(?:→|➡|⇒|⟶|➝|↔|-+>|=+>|>+|∼>|~>)\s*')
def ends(s):
    """설치장소에서 (어디서, 어디로)"""
    s=s.replace('\u3000',' ')
    for q in re.findall(r'\(([^()]*(?:\([^()]*\))?[^()]*)\)',s)[::-1]+[s]:
        p=[x for x in AR.split(q) if x.strip()]
        if len(p)>=2:
            a,b=p[0],p[-1]
            if q is s:a=re.split(r'[,(]',a)[-1].strip().split(' ')[-1] if len(a)>12 else a;b=re.split(r'[,)]',b)[0]
            return a.strip(' ()'),b.strip(' ()')
        m=re.search(r'([^\s,(]+?)\s*(?:방면|방향)',q)
        if m:return '',m[1]
    return '',''
def cams(safety,CSV):
    """safety.json 순서대로 좌표와, 같은 좌표의 원본 줄"""
    b=open(CSV,'rb').read()
    try:t=b.decode('utf-8-sig')
    except UnicodeDecodeError:t=b.decode('cp949','replace')
    G=C.defaultdict(list)
    for r in csv.DictReader(io.StringIO(t,newline='')):
        if r['단속구분'].lstrip('0').replace('+0','+') in('3','4'):continue
        try:G[(round(float(r['위도'])*1e5),round(float(r['경도'])*1e5))].append(r)
        except ValueError:pass
    q=json.load(open(safety,encoding='utf-8'))['cams'];a=b=0;O=[]
    for i in range(0,len(q),5):
        a+=q[i];b+=q[i+1];k=q[i+2];L=G.get((a,b),[]);g=lambda r:(lambda c:3 if c=='99' and r['단속구간위치구분'].lstrip('0')=='1' else 4 if c=='99' and r['단속구간위치구분'].lstrip('0')=='2' else 5 if c=='99' else 2 if '+' in c else 1 if c=='2' else 0)(r['단속구분'].lstrip('0').replace('+0','+'))
        M=[r for r in L if g(r)==k and (not q[i+3] or str(q[i+3])==str(int(float(r['제한속도'] or 0))))] or L
        O.append((b,a,k,M))
    return O
def build(safety,CSV,pbf,spd,dbg=None):
    K=cams(safety,CSV);PL,RD=places(pbf);cell={}
    def links(x,y):
        o=[]
        for u in{(x-45)//5000,(x+45)//5000}:
            for w in{(y-45)//5000,(y+45)//5000}:
                k=(int(u),int(w))
                if k not in cell:
                    g=C.defaultdict(list);f='%s/%d_%d.bin'%(spd,*k)
                    if os.path.exists(f):
                        for nm,hw,P in spread(open(f,'rb').read()):
                            P=[(p[0]+k[0]*5000,p[1]+k[1]*5000) for p in P]
                            for p,q in zip(P,P[1:]):
                                if p==q:continue
                                e=(p,q,nm,hw)
                                for c in range(min(p[0],q[0])//200,max(p[0],q[0])//200+1):
                                    for d in range(min(p[1],q[1])//200,max(p[1],q[1])//200+1):g[(c,d)].append(e)
                    cell[k]=g
                g=cell[k]
                for c in range((x-45)//200,(x+45)//200+1):
                    for d in range((y-45)//200,(y+45)//200+1):o+=g.get((c,d),())
        R=[]
        for p,q,nm,hw in set(o):
            ax,ay,dx,dy=(p[0]-x)*KX,(p[1]-y)*1.11,(q[0]-p[0])*KX,(q[1]-p[1])*1.11;L=dx*dx+dy*dy;t=max(0,min(1,-(ax*dx+ay*dy)/L));d=math.hypot(ax+t*dx,ay+t*dy)
            if d<=45:R.append((d,ang(q[0]-p[0],q[1]-p[1]),nm,hw))
        return sorted(R)
    def find(n,x,y,own=''):
        if not n:return None
        if re.search('[로길]$',rn(n)) and rn(n)!=rn(own):      # 만나는 길의 이름이면 그 길에서 가장 가까운 점
            V=RD.get(rn(n))
            if V:
                d,p=min((math.hypot((p[0]-x)*KX,(p[1]-y)*1.11),p) for p in V)
                if 40<d<3000:return d,p
        T=[key(n)];T+=[key(w) for w in re.split(r'[,/·\s]+',n) if len(w)>1]
        for k in T:
            V=PL.get(k) or ((PL.get(k+'교차로') or PL.get(k[:-3]) if k.endswith('교차로') else PL.get(k+'교차로')) or PL.get(k+'역') or PL.get(k+'동') or PL.get(k+'읍') or PL.get(k+'면') or PL.get(k+'리') or PL.get(k+'시') or PL.get(k+'군'))
            if V:
                d,p=min((math.hypot((p[0]-x)*KX,(p[1]-y)*1.11),p) for p in V)
                if 40<d<(40000 if k.endswith(('시','군')) else 9000):return d,p
        return None
    O=[];st=C.Counter()
    for x,y,k,M in K:
        L=links(x,y);r=M[0] if M else None
        if not L:O.append(-1);st['길 없음']+=1;continue
        nm=[l for l in L if r and same(l[2],r['도로노선명'])]
        if nm:st['길 이름 맞음']+=1
        else:nm=[l for l in L if l[0]<=max(12,L[0][0]+4)]
        d0=nm[0][0];U=[l for l in nm if l[0]<=d0+18];h0=U[0][1]
        V=[]                       # 표: (무게, 방향)
        if r:
            # 같은 자리의 줄들이 서로 반대 방향이면 양방향으로 본다
            for q in M[:4]:
                A,B=ends(q['설치장소']);a,b=find(A,x,y,q['도로노선명']),find(B,x,y,q['도로노선명'])
                if a:V.append((1/max(200,a[0]),ang(x-a[1][0],y-a[1][1]),'A'))
                if b:V.append((1/max(200,b[0]),ang(b[1][0]-x,b[1][1]-y),'B'))
                if a and b and a[1]!=b[1]:V.append((1/max(200,(a[0]+b[0])/2),ang(b[1][0]-a[1][0],b[1][1]-a[1][1]),'AB'))
        # 길의 두 방향 가운데 표가 많은 쪽
        s=sum(w*math.cos(math.radians(v-h0)) for w,v,_ in V);W=sum(w for w,_,_ in V);c=s/W if W else 0
        # 표준노드링크는 방향마다 선이 따로 있다. 카메라가 어느 쪽 선에 더 가까운지(m)
        R_=[l for l in nm if adf(l[1],h0)>140];m=R_[0][0]-d0 if R_ else (0 if L else 0);one=not [l for l in L if adf(l[1],h0)>140 and l[0]<40]
        two=len({ends(q['설치장소'])[1] for q in M if ends(q['설치장소'])[1]})>1 and len(M)>1
        if two:O.append(1000+round(h0)%180);st['같은 자리 두 방향']+=1
        elif abs(c)>=.3 and not(c<0 and m>7) :
            h=h0 if c>0 else (h0+180)%360;S=[l[1] for l in U if adf(l[1],h)<60];h=S[0] if S else h;O.append(round(h)%360);st['글로 앎']+=1
        elif abs(c)<.3 and m>=10:O.append(round(h0)%360);st['차로 위치로 앎']+=1
        else:O.append(1000+round(h0)%180);st['글과 위치가 다름' if abs(c)>=.3 else '방향 모름']+=1
        if dbg is not None:dbg.append((len(O)-1,x,y,k,h0,c,V,d0,bool(r and same(U[0][2],r['도로노선명'])),L,r))
    return K,O,st
if __name__=='__main__':
    K,O,st=build(*sys.argv[1:5]);n=len(O);print(n,dict(st))
    assert n>5000 and sum(0<=v<360 for v in O)>n*.4,'방향을 찾은 카메라가 너무 적습니다'
    c=[];a=b=0
    for x,y,k,_ in K:c+=[y-a,x-b,k];a,b=y,x
    json.dump(dict(v=1,date=datetime.date.today().isoformat(),c=c,d=O),open(sys.argv[5],'w'),separators=(',',':'))
