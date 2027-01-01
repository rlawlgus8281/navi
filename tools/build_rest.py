#!/usr/bin/env python3
"""고속도로 휴게소·졸음쉼터 방향표(rest.json) 만들기.
쓰는 법: build_rest.py 지도.osm.pbf rest_base.json 전자료.json 새자료.json
 바탕 표(rest_base.json): 한국도로공사 전국휴게소정보·전국졸음쉼터표준데이터와 지도로 한 번 확인한 표
 여기에 오픈스트리트맵에 새로 생긴 곳을 더하고, 지도로만 넣었던 곳이 지도에서 없어지면 뺀다.
 이상하면(너무 많이 늘거나 줄면) 저장하지 않고 멈춘다. 출처: © OpenStreetMap 기여자(ODbL)"""
import sys,json,math,re,heapq,datetime,collections as C
pbf,basef,old,new=sys.argv[1:5]
adf=lambda a,b:abs((a-b+540)%360-180)
km=lambda a,b:math.hypot((a[0]-b[0])*89,(a[1]-b[1])*111)
def load():
    import osmium
    S=[];W=[]
    class H(osmium.SimpleHandler):
        def way(s,o):
            t=o.tags.get('highway','')
            if not t:return
            n=o.tags.get('name','')
            try:
                if t.startswith('motorway') or t in('service','trunk','trunk_link','unclassified'):W.append((t,n,o.tags.get('oneway','')=='yes' or t.startswith('motorway'),[(q.ref,q.lon,q.lat) for q in o.nodes]))
                elif t in('services','rest_area') and n:S.append((n,[(q.lon,q.lat) for q in o.nodes]))
            except osmium.InvalidLocationError:pass
        def node(s,o):
            if o.tags.get('highway') in('services','rest_area') and o.tags.get('name'):S.append((o.tags['name'],[(o.location.lon,o.location.lat)]))
    H().apply_file(pbf,locations=True);return S,W
def inside(p,P):
    r=False;j=len(P)-1
    for i in range(len(P)):
        if (P[i][1]>p[1])!=(P[j][1]>p[1]) and p[0]<(P[j][0]-P[i][0])*(p[1]-P[i][1])/(P[j][1]-P[i][1]+1e-15)+P[i][0]:r=not r
        j=i
    return r
def places(S,W):
    """휴게소마다 실제로 들어갈 수 있는 고속도로 본선과 그 진행 방향"""
    RG=C.defaultdict(list);XY={};MW={};cell=C.defaultdict(set);G=C.defaultdict(list)
    for t,n,ow,P in W:
        for a,b in zip(P,P[1:]):
            XY[a[0]]=a[1:];XY[b[0]]=b[1:];d=math.hypot((a[1]-b[1])*89000,(a[2]-b[2])*111000);RG[b[0]].append((a[0],d))
            if not ow:RG[a[0]].append((b[0],d))
            if t=='motorway':
                h=math.degrees(math.atan2((b[1]-a[1])*89000,(b[2]-a[2])*111000))%360;MW[a[0]]=(h,n)
                for k in{(int(a[1]*100),int(a[2]*100)),(int(b[1]*100),int(b[2]*100))}:G[k].append((a[1:],b[1:],h,n))
        if t in('service','motorway_link'):
            for q in P:cell[(int(q[1]*200),int(q[2]*200))].add(q[0])
    def right(x,y):
        b=None
        for i in(-1,0,1):
            for j in(-1,0,1):
                for p,q,h,n in G.get((int(x*100)+i,int(y*100)+j),()):
                    ax,ay,dx,dy=(p[0]-x)*89000,(p[1]-y)*111000,(q[0]-p[0])*89000,(q[1]-p[1])*111000;t=max(0,min(1,-(ax*dx+ay*dy)/(dx*dx+dy*dy or 1)));d=math.hypot(ax+t*dx,ay+t*dy)
                    if (b is None or d<b[0]) and dy*ax-dx*ay<0:b=(d,round(h),n)
        return b
    O=[]
    for n,P in S:
        if not re.search('휴게소|쉼터|만남의',n):continue
        x=sum(p[0] for p in P)/len(P);y=sum(p[1] for p in P)/len(P);X=[p[0] for p in P];Y=[p[1] for p in P];D={}
        for u in range(int(min(X)*200)-1,int(max(X)*200)+2):
            for v in range(int(min(Y)*200)-1,int(max(Y)*200)+2):
                for q in cell.get((u,v),()):
                    a=XY[q]
                    if len(P)>3 and inside(a,P) or math.hypot((a[0]-x)*89000,(a[1]-y)*111000)<60:D[q]=0
        Q=[(0,q) for q in D];heapq.heapify(Q);E=[]
        while Q:
            d,q=heapq.heappop(Q)
            if d>D[q] or d>1500:continue
            if q in MW:E.append((d,*MW[q]));continue
            for a,w in RG.get(q,()):
                if d+w<D.get(a,1e9):D[a]=d+w;heapq.heappush(Q,(d+w,a))
        H=[]
        for d,h,r in sorted(E):
            if all(adf(h,z[0])>60 for z in H):H.append((round(h),r))
        if not H and re.search('방향|방면',n):       # 진출입로가 안 그려진 곳은 이름에 방향이 있고 길에 바로 붙었을 때만
            b=right(x,y)
            if b and b[0]<150:H=[(b[1],b[2])]
        elif H and '쉼터' in n:                     # 쉼터는 늘 길 오른쪽에 붙어 있다. 반대편 길로 잘못 이어진 것은 뺀다
            b=right(x,y);H=[z for z in H if b and adf(z[0],b[1])<70]
        O.append((n,x,y,H))
    return O
def base(n):
    m=re.match(r'(.*?)(만남의광장|휴게소|졸음쉼터|쉼터)',re.sub(r'\(.*?\)|\s','',n))
    return (re.sub(r'(복합|복지|자연|간이|프리미엄|하이패스|임시)$','',m[1]),'S' if '쉼터' in m[2] else 'R') if m else ('','')
def main():
    B=json.load(open(basef));T=[]
    for s in B['t'].split(';'):
        q=s.split('|');T.append([q[0][0],q[0][1:],q[1],int(q[2])/1e4,int(q[3])/1e4,[int(h) for h in q[4].split('/')]])
    S,W=load();O=places(S,W);print('지도의 휴게소·쉼터',len(O));mk={tuple(k) for k in B['map']};out=[];gone=[]
    if len(O)<300:sys.exit('지도에 휴게소가 너무 적습니다. 저장하지 않습니다.')
    for t in T:
        if (t[0]+t[1],t[2]) in mk and not any(km(t[3:5],o[1:3])<1 for o in O):gone.append(t);continue
        out.append(t)
    add=[]
    for n,x,y,H in O:
        b,k=base(n)
        if not b:continue
        for h,road in H:
            if '고속' not in road or any(km((x,y),t[3:5])<(1.3 if t[0]==k else .4) and any(adf(h,q)<70 for q in t[5]) for t in out+add):continue
            if any(km((x,y),z[:2])<.7 and adf(h,z[2])<70 for z in B['skip']):continue
            m=re.search(r'(?:\(|\s|휴게소|쉼터)([가-힣]+)(?:방향|방면)',n);add.append([k,b,m[1] if m else '',x,y,[h]])
    print('새로 생긴 곳',[(t[0]+t[1],t[2],t[5]) for t in add]);print('없어진 곳',[(t[0]+t[1],t[2]) for t in gone])
    if '--list' in sys.argv:json.dump([[round(t[3],4),round(t[4],4),t[5][0],t[0]+t[1]+' '+t[2]] for t in add],open('/tmp/rest_add.json','w'),ensure_ascii=False)
    if len(add)>40 or len(gone)>8 or len(out+add)<480:sys.exit('한꺼번에 너무 많이 바뀌었습니다. 저장하지 않습니다.')
    s=';'.join('|'.join([t[0]+t[1],t[2],str(round(t[3]*1e4)),str(round(t[4]*1e4)),'/'.join(map(str,t[5]))]) for t in out+add)
    try:
        if json.load(open(old)).get('t')==s:print('바뀐 곳이 없습니다.');return
    except (OSError,ValueError):pass
    json.dump({'v':1,'date':datetime.date.today().isoformat(),'t':s},open(new,'w'),ensure_ascii=False,separators=(',',':'));print('저장',len(out+add),'곳')
if __name__=='__main__':main()
