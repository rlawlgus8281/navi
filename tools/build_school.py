#!/usr/bin/env python3
"""어린이보호구역 시설 위치표(school.json) 만들기.
쓰는 법: build_school.py 전자료.json 새자료.json [지도.osm.pbf]
 off: 전국어린이보호구역표준데이터(공공데이터포털 15012891)의 시설 위치. 못 받으면 전 자료를 그대로 둔다.
 osm: 오픈스트리트맵의 초등학교(특수학교 포함) 가운데 위 자료 120m 안에 없는 곳. 지도 파일을 줄 때만 다시 만든다.
 이상하면(너무 적거나 크게 줄면) 저장하지 않고 멈춘다. 출처: © OpenStreetMap 기여자(ODbL)"""
import sys,os,json,math,re,csv,io,datetime,collections as C
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
old,new=sys.argv[1:3];pbf=sys.argv[3] if len(sys.argv)>3 else ''
def un(L):
    o=[];a=b=0
    for i in range(0,len(L),2):a+=L[i];b+=L[i+1];o.append((a,b))
    return o
def pk(P):
    o=[];a=b=0
    for x,y in sorted(P):o+=[x-a,y-b];a,b=x,y
    return o
J=json.load(open(old,encoding='utf-8')) if os.path.exists(old) else {}
OFF=un(J.get('off',[]));OSM=un(J.get('osmAll',[]));date=J.get('date','')
def official():
    from fetch_release_data import standard_csv
    R=list(csv.DictReader(io.StringIO(standard_csv('15012891').decode('cp949','replace'),newline='')))
    print('열',list(R[0]));print('시설종류',C.Counter(r.get('시설종류','') for r in R).most_common(12))
    G=C.defaultdict(set);bad=0
    for r in R:
        try:a,b=float(r['위도']),float(r['경도'])
        except Exception:bad+=1;continue
        if not(33<=a<=38.7 and 124.5<=b<=131):bad+=1;continue
        G[(round(a*1e5),round(b*1e5))].add(r.get('대상시설명',''))
    P=[k for k,v in G.items() if len(v)<5]
    print('원본',len(R),'좌표 없음·오류',bad,'대표 좌표',len(G)-len(P),'최종',len(P));return P
try:
    P=official();assert len(P)>8000 and len(P)>len(OFF)*.8,'보호구역이 너무 적습니다: %d'%len(P)
    OFF=P;date=datetime.date.today().isoformat()
except Exception as e:print('공식 자료를 새로 받지 못해 전 자료를 씀:',type(e).__name__,e)
if pbf:
    import osmium
    S=[]
    class H(osmium.SimpleHandler):
        def put(s,t,P):
            n=t.get('name','');a=t.get('amenity','')
            if a in('school','kindergarten','kindergarten;school') and re.search('초등학교|초등$|특수학교',n) and not re.search('폐교|옛|구 ',n):
                X=[p[0] for p in P];Y=[p[1] for p in P];S.append((round((min(X)+max(X))/2*1e5),round((min(Y)+max(Y))/2*1e5)))
        def node(s,o):
            if 'amenity' in o.tags:s.put(o.tags,[(o.location.lat,o.location.lon)])
        def way(s,o):
            if 'amenity' in o.tags:
                try:s.put(o.tags,[(q.lat,q.lon) for q in o.nodes])
                except osmium.InvalidLocationError:pass
    H().apply_file(pbf,locations=True);S=list(set(S));print('지도 초등학교',len(S))
    assert len(S)>5000 and len(S)>len(OSM)*.9,'지도 초등학교가 너무 적습니다: %d'%len(S)
    OSM=S
assert OFF or OSM,'쓸 자료가 없습니다'
g=C.defaultdict(list)
for a,b in OFF:g[(a//200,b//200)].append((a,b))
far=lambda a,b:all(math.hypot((a-x)*1.11,(b-y)*.89)>120 for i in(-1,0,1) for j in(-1,0,1) for x,y in g.get((a//200+i,b//200+j),()))
E=[p for p in OSM if far(*p)]
print('공식',len(OFF),'지도에서 더함',len(E))
json.dump(dict(v=1,date=date,src='공공데이터포털: 전국어린이보호구역표준데이터, © OpenStreetMap 기여자(ODbL)',off=pk(OFF),osm=pk(E),osmAll=pk(OSM)),open(new,'w',encoding='utf-8'),ensure_ascii=False,separators=(',',':'))
