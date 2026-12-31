#!/usr/bin/env python3
"""공공데이터 원본을 받아 GitHub 릴리스 data의 자산을 교체한다.

내용(sha256)이 기존 자산과 같으면 건너뛰고, 파일 하나가 실패해도
나머지는 계속 진행한 뒤 마지막에 실패 목록을 보고한다.
"""

import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import http.cookiejar

REPO = os.environ["GITHUB_REPOSITORY"]
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# (릴리스 자산명, 고정 다운로드 주소, 추가 헤더)
FIXED = [
    # 과속방지턱: Referer가 없으면 403으로 거절된다
    ("_.csv", "https://file.localdata.go.kr/file/download/speed_bump_info/info",
     {"Referer": "https://file.localdata.go.kr/file/speed_bump_info/info"}),
]

# (릴리스 자산명, 공공데이터포털 데이터 ID) - 표준데이터는 JSON을 받아 CSV로 합친다
STANDARD = [
    ("default.csv", "15028200"),  # 단속카메라
    ("parking.csv", "15012896"),  # 주차장
    ("bus.csv", "15028197"),      # 버스전용차로
]

# (릴리스 자산명, 공공데이터포털 데이터 ID) - 최신 atchFileId를 매번 조회한다
FILEDATA = [
    ("_._._.csv", "15142480"),    # 노면색깔유도선
    ("_._._._.csv", "15164202"),  # 휴게소 충전소
    ("hipass.csv", "15043760"),   # 하이패스차로
]


def fetch(url, opener=None, data=None, headers=None, timeout=120):
    # 공공데이터포털이 접속을 끊는 날이 있어 몇 번 다시 시도한다.
    # 끝내 실패하면 예외가 올라가고, 기존 릴리스 자산은 그대로 남아
    # 앱은 전 자료로 계속 작동한다.
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})})
            open_fn = opener.open if opener else urllib.request.urlopen
            with open_fn(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            print(f"받기 실패({attempt + 1}/3): {url} - {e}")
            time.sleep(10 * (attempt + 1))
    raise last


def existing_assets():
    out = subprocess.run(
        ["gh", "api", f"repos/{REPO}/releases/tags/data", "--jq", ".assets"],
        capture_output=True, text=True, check=True,
    ).stdout
    return {a["name"]: a for a in json.loads(out)}


def upload_if_changed(name, blob, assets):
    digest = "sha256:" + hashlib.sha256(blob).hexdigest()
    old = assets.get(name, {}).get("digest", "")
    old_size = assets.get(name, {}).get("size", 0)
    if old_size and len(blob) < old_size * 0.5:
        raise ValueError(
            f"크기가 기존 {old_size}바이트에서 {len(blob)}바이트로 크게 줄었습니다. "
            "일부만 받아진 것으로 보고 교체하지 않습니다."
        )
    print(f"{name}: {len(blob)}바이트, 해시 {digest}")
    if digest == old:
        print(f"{name}: 내용이 같아 건너뜁니다.")
        return "same"
    with open(name, "wb") as f:
        f.write(blob)
    for attempt in range(3):
        try:
            subprocess.run(
                ["gh", "release", "upload", "data", name, "--clobber", "-R", REPO],
                check=True,
            )
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            print(f"올리기 실패({attempt + 1}/3): {name}, 다시 시도합니다.")
            time.sleep(10 * (attempt + 1))
    print(f"{name}: 릴리스에 올렸습니다.")
    return "updated"


def check_csv(name, blob):
    if len(blob) < 1000:
        raise ValueError(f"파일이 너무 작습니다({len(blob)}바이트)")
    head = blob[:2000].lower()
    if b"<html" in head or b"<!doctype" in head:
        raise ValueError("CSV가 아니라 HTML 오류 페이지입니다")
    if b"," not in blob[:5000]:
        raise ValueError("CSV 형식이 아닙니다")


def standard_csv(data_id):
    """표준데이터 JSON을 페이지 단위로 받아 기존 CSV 형식(CP949, 한글 헤더)으로 합친다."""
    meta = json.loads(fetch(
        f"https://www.data.go.kr/download/columList.json?pk={data_id}&ext=CSV"
    ))
    table = meta["svcTableNm"]
    cols = meta["colNmList"]
    names = [c["colNm"] for c in cols]
    print(f"데이터 {data_id}: 테이블 {table}, 열 {len(names)}개")
    rows = []
    page = 1
    while True:
        params = [("publicDataPk", data_id), ("svcTableNm", table)]
        params += [("colNmList", n) for n in names]
        params += [("page", page), ("perPage", 1000), ("totalCount", 100000)]
        url = "https://www.data.go.kr/download/standard.json?" + urllib.parse.urlencode(params)
        resp = json.loads(fetch(url))
        data = resp.get("data") or []
        rows.extend(data)
        print(f"데이터 {data_id}: {page}페이지 {len(data)}행 (누적 {len(rows)}행)")
        if not data or page >= resp.get("totalPage", page):
            break
        page += 1
        if page > 200:
            raise ValueError("페이지가 너무 많습니다")
    if not rows:
        raise ValueError("받은 행이 없습니다")
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([c["colNmKor"] for c in cols])
    for row in rows:
        writer.writerow(["" if row.get(n) is None else row.get(n) for n in names])
    return buf.getvalue().encode("cp949", "replace")


def filedata_url(data_id):
    meta = json.loads(fetch(
        f"https://www.data.go.kr/tcs/dss/selectFileDataDownload.do"
        f"?publicDataPk={data_id}&fileDetailSn=1"
    ))
    atch = meta["atchFileId"]
    print(f"데이터 {data_id}: 최신 atchFileId={atch}")
    return f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={atch}&fileDetailSn=1"


def nodelink(assets):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    html = fetch("https://www.its.go.kr/nodelink/nodelinkRef", opener, timeout=30).decode("utf-8", "ignore")
    m = re.search(r'name="_csrf"\s+content="([^"]+)"', html) or \
        re.search(r'content="([^"]+)"\s+name="_csrf"', html)
    if not m:
        raise ValueError("CSRF 토큰을 찾지 못했습니다")
    body = json.dumps({"body": {"data": {
        "searchType": -1, "workingDirectory": "/nodeLink",
        "startDate": "2020-01-01", "endDate": "2099-12-31",
    }}}).encode()
    resp = json.loads(fetch(
        "https://www.its.go.kr/opendata/getNodeLinkDataFileList", opener,
        data=body,
        headers={"Content-Type": "application/json", "X-CSRF-TOKEN": m.group(1)}, timeout=30,
    ))
    files = resp["body"]["data"]["fileVOList"]
    latest = max(files, key=lambda f: f.get("regDt", ""))
    orig = latest["nodeOrginlFileNm"]
    print(f"표준노드링크 최신: {orig} ({latest.get('regDt')}, {latest['atchFileId']})")
    name = re.sub(r"\[(\d{4}-\d{2}-\d{2})\]", r"\1.", orig)
    url = (f"https://www.its.go.kr/opendata/nodelinkFileSDownload"
           f"/{latest['atchFileId']}/{latest['nodeFileSeq']}")
    blob = fetch(url, opener, timeout=300)
    if len(blob) < 200_000_000 or not blob.startswith(b"PK"):
        raise ValueError(f"zip 파일이 아닙니다({len(blob)}바이트)")
    result = upload_if_changed(name, blob, assets)
    # 새 버전을 올렸으면 옛 zip 자산은 지운다
    for old_name in list(assets):
        if old_name.endswith(".zip") and old_name != name:
            subprocess.run(
                ["gh", "release", "delete-asset", "data", old_name, "-y", "-R", REPO],
                check=True,
            )
            print(f"옛 표준노드링크 자산 삭제: {old_name}")
    return result


def main():
    # --only nodelink: 표준노드링크만 / --skip-nodelink: 표준노드링크 제외
    # 표준노드링크는 its.go.kr이 GitHub에서 응답하지 않을 수 있어 따로 돌린다.
    only_nodelink = "--only" in sys.argv and "nodelink" in sys.argv
    skip_nodelink = "--skip-nodelink" in sys.argv
    assets = existing_assets()
    failures = []
    if only_nodelink:
        try:
            nodelink(assets)
        except Exception as e:
            print(f"실패 표준노드링크: {e}")
            sys.exit(1)
        return
    for name, url, headers in FIXED:
        try:
            blob = fetch(url, headers=headers)
            check_csv(name, blob)
            upload_if_changed(name, blob, assets)
        except Exception as e:
            failures.append(f"{name}: {e}")
            print(f"실패 {name}: {e}")
    for name, data_id in STANDARD:
        try:
            blob = standard_csv(data_id)
            check_csv(name, blob)
            upload_if_changed(name, blob, assets)
        except Exception as e:
            failures.append(f"{name}: {e}")
            print(f"실패 {name}: {e}")
    for name, data_id in FILEDATA:
        try:
            blob = fetch(filedata_url(data_id))
            check_csv(name, blob)
            upload_if_changed(name, blob, assets)
        except Exception as e:
            failures.append(f"{name}: {e}")
            print(f"실패 {name}: {e}")
    if not skip_nodelink:
        try:
            nodelink(assets)
        except Exception as e:
            failures.append(f"표준노드링크: {e}")
            print(f"실패 표준노드링크: {e}")
    if failures:
        print("실패한 파일:")
        for f in failures:
            print("-", f)
        sys.exit(1)
    print("모든 파일 확인 완료")


if __name__ == "__main__":
    main()
