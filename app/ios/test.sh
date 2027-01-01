mkdir -p shots; S=$PWD/shots; python3 app/test.js.py app/ios/Test/job.json > /tmp/test.js; python3 - <<'P' > /tmp/way
import json
p=json.load(open('app/ios/Test/job.json'))['pts'];print(' '.join(f"{q['la']:.6f},{q['lo']:.6f}" for q in p))
P
cd app/ios
D=$(xcrun simctl list devices available | grep -m1 "iPhone 16" | grep -oE '[0-9A-F-]{36}'); xcrun simctl boot $D; xcrun simctl bootstatus $D -b >/dev/null
xcodebuild -quiet -project Kiro.xcodeproj -scheme Kiro -configuration Debug -destination "id=$D" -derivedDataPath /tmp/dd CODE_SIGNING_ALLOWED=NO ARCHS=arm64 build || exit 1
xcrun simctl install $D /tmp/dd/Build/Products/Debug-iphonesimulator/Kiro.app; xcrun simctl privacy $D grant location-always kr.kiro.navi; W=$(cut -d' ' -f1 /tmp/way); xcrun simctl location $D set $W
SIMCTL_CHILD_KIRO_TEST=/tmp/test.js xcrun simctl launch --console-pty $D kr.kiro.navi >> /tmp/app.log 2>&1 &
for i in $(seq 60); do grep -q '시험 시작' /tmp/app.log && break; sleep 3; done; sleep 5;  sleep 25; xcrun simctl io $D screenshot $S/1.png 2>/dev/null
echo "== 다른 앱으로 나감" >> /tmp/app.log; xcrun simctl launch $D com.apple.mobilesafari >/dev/null; sleep 75; xcrun simctl io $D screenshot $S/2.png 2>/dev/null
echo "== 돌아옴" >> /tmp/app.log; xcrun simctl launch $D kr.kiro.navi >/dev/null; sleep 15; xcrun simctl io $D screenshot $S/3.png 2>/dev/null
cat /tmp/app.log | cut -c1-600; for i in 1 2 3; do sips -Z 700 -s format jpeg -s formatOptions 45 $S/$i.png --out /tmp/$i.jpg >/dev/null; echo "IMG$i $(base64 -i /tmp/$i.jpg | tr -d '\n')"; done
grep -q "뒤=true 엔진=true" /tmp/app.log || { echo "백그라운드 안내 실패"; exit 1; }
python3 - <<'P'
import re
L=open("/tmp/app.log",errors="ignore").read();a=[int(x) for x in re.findall(r"뒤=true 엔진=true v\d+ 엔진쪽\[(\d+)m",L)];c=[int(x) for x in re.findall(r"뒤=true.*?소리 (\d+)",L)];w=L.split("== 돌아옴")[-1];b=[int(x) for x in re.findall(r"웹쪽\[(\d+)m",w)]
print("뒤에서",a[:1],a[-1:],"소리",c[:1],c[-1:],"돌아온 뒤 웹",b[:1],b[-1:]);ok=a and a[-1]-a[0]>150 and c[-1]>c[0] and b and b[-1]>=a[-1]-60;print("통과" if ok else "실패");raise SystemExit(0 if ok else 1)
P
