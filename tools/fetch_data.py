#!/usr/bin/env python3
"""공공데이터포털에서 새 파일을 받는다. 로그인과 인증키가 필요 없는 공개 자료만 받는다.
  python tools/fetch_data.py 받을폴더 전파일폴더
전 파일과 칸 이름이 다르거나 줄 수가 20% 넘게 줄면 그 파일은 버린다. 바뀐 파일만 폴더에 남긴다."""
import csv,html,io,json,os,re,sys,time,urllib.parse as U,urllib.request as Q,http.cookiejar as J
B='https://www.data.go.kr';UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/140 Safari/537.36'
END=time.time()+20*60 # 20분이 넘으면 남은 것은 다음 번에
OP=Q.build_opener(Q.HTTPCookieProcessor(J.CookieJar()))
def get(u,ref=B,data=None,t=40,n=4):
    for i in range(n):
        if time.time()>END:raise RuntimeError('시간이 다 됨')
        try:
            r=OP.open(Q.Request(u,data,{'User-Agent':UA,'Referer':ref,'X-Requested-With':'XMLHttpRequest'}),timeout=t);b=r.read();time.sleep(1.5);return b,r.headers
        except Exception as e:
            print('  다시 시도',i+1,u.split('?')[0].split('/')[-1],e,flush=True);time.sleep([4,10,20,0][min(i,3)])
    raise RuntimeError('받지 못함 '+u.split('?')[0])
def std(pk):
    "표준데이터: 화면의 CSV 내려받기 단추와 같은 방법"
    ref=f'{B}/data/{pk}/standard.do';h=json.loads(get(f'{B}/download/columList.json?pk={pk}&ext=CSV',ref)[0]);C=[(c['columCode'],c['columNm']) for c in h['columList']];N=int(h['totalCount']);v=h['tableVO'];rows=[]
    print('  전체',N,'줄');L=v['colNmList'];L=L if isinstance(L,list) else [L]
    for p in range(1,-(-N//10000)+1):
        q=[('publicDataPk',pk)]+[('colNmList',c) for c in L]+[('totalCount',N),('svcTableNm',v['svcTableNm']),('perPage',10000),('page',p)]
        r=json.loads(get(f'{B}/download/standard.json?'+U.urlencode(q),ref)[0]);r=r if isinstance(r,list) else next(x for x in r.values() if isinstance(x,list));rows+=r
    if len(rows)<N*.98:raise RuntimeError(f'덜 받아짐 {len(rows)}/{N}')
    o=io.StringIO();w=csv.writer(o,lineterminator='\r\n');w.writerow([k for _,k in C])
    for r in rows:w.writerow(['' if r.get(c) is None else r.get(c) for c,_ in C])
    return o.getvalue().encode('cp949','replace')
def fil(pk):
    "파일데이터"
    ref=f'{B}/data/{pk}/fileData.do';t=get(ref)[0].decode('utf8','replace');m=re.search(r"fn_fileDataDown\('(\d+)', *'([^']+)', *'([^']*)', *'(\d*)', *'(\d*)'",t)
    if not m:raise RuntimeError('내려받기 단추를 찾지 못함')
    d=re.search(r'"dateModified":"([^"]*)"',t);print('  수정일',d and d[1])
    j=json.loads(get(f'{B}/tcs/dss/selectFileDataDownload.do?'+U.urlencode(dict(publicDataDetailPk=m[2],publicDataPk=pk,atchFileId=m[3],fileDetailSn=m[4],publicDataTyCode='PR0051')),ref)[0])
    if not j.get('status'):raise RuntimeError(j.get('error') or '거절')
    return get(f"{B}/cmm/cmm/fileDownload.do?"+U.urlencode(dict(atchFileId=j['atchFileId'],fileDetailSn=j['fileDetailSn'],dataNm=j['dataSetFileDetailInfo'].get('dataNm') or '')),ref)[0]
def loc(nm):
    "과속방지턱: 행정안전부 배포처(공공데이터포털에 적힌 주소)"
    return get(f'https://file.localdata.go.kr/file/download/{nm}/info',B+'/data/15028195/standard.do',t=120,n=3)[0]
def rd(b):
    try:t=b.decode('utf-8-sig')
    except UnicodeDecodeError:t=b.decode('cp949','replace')
    return [r for r in csv.reader(io.StringIO(t,newline='')) if any(r)]
# 이름, 번호, 방법, 전 파일을 알아보는 칸
SET=[('과속방지턱','speed_bump_info',loc,'과속방지턱관리번호'),('단속카메라',15028200,std,'무인교통단속카메라관리번호'),('주차장',15012896,std,'주차장관리번호'),('버스전용차로',15028197,std,'버스전용차로기점명'),('노면색깔유도선',15142480,fil,'최근 재도색 시기'),('휴게소 충전기',15164202,fil,'충전기수'),('하이패스 차로',15043760,fil,'2차로')]
def main(out,old):
    os.makedirs(out,exist_ok=True);O={}
    for f in os.listdir(old):
        if f.endswith('.csv'):
            r=rd(open(os.path.join(old,f),'rb').read())
            for nm,_,_,k in SET:
                if k in r[0]:O[nm]=(f,r)
    bad=run=0
    for nm,pk,fn,k in SET:
        print('■',nm,pk,flush=True)
        if nm not in O:print('  릴리스에 전 파일이 없어 건너뜀');continue
        if run>=2:bad+=1;print('  접속이 계속 안 돼 다음 번에 다시 함');continue
        f,a=O[nm]
        try:
            try:b=fn(pk);run=0
            except Exception:run+=fn is not loc;raise
            r=rd(b)
            if k not in r[0]:raise RuntimeError('칸 이름이 다름: '+','.join(r[0])[:200])
            miss=[c for c in a[0] if c not in r[0]]
            if miss:raise RuntimeError('없어진 칸: '+','.join(miss))
            print('  줄 수',len(a)-1,'→',len(r)-1)
            if len(r)<len(a)*.8:raise RuntimeError('20% 넘게 줄어듦')
            x=[r[0].index(c) for c in a[0]];S=lambda R,ix:sorted(tuple(q[i].strip() if i<len(q) else '' for i in ix) for q in R)
            A,Z=S(a[1:],range(len(a[0]))),S(r[1:],x)
            if A==Z:print('  내용이 그대로');continue
            print('  달라진 줄 약',len(set(Z)-set(A)));open(os.path.join(out,f),'wb').write(b);print('  새 파일',f,len(b))
        except Exception as e:bad+=1;print('  ⚠ 전 파일을 그대로 씀:',str(e)[:300])
    return bad
if __name__=='__main__':sys.exit(0 if main(sys.argv[1],sys.argv[2])<len(SET) else 1)
