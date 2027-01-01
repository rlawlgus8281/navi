mkdir -p shots; S=$PWD/shots; python3 app/test.js.py app/ios/Test/job.json > /tmp/test.js; python3 - <<'P' > /tmp/way
import json
p=json.load(open('app/ios/Test/job.json'))['pts'];print(' '.join(f"{q['la']:.6f},{q['lo']:.6f}" for q in p[::4]))
P
cd app/ios
D=$(xcrun simctl list devices available | grep -m1 "iPhone 16" | grep -oE '[0-9A-F-]{36}'); xcrun simctl boot $D; xcrun simctl bootstatus $D -b >/dev/null
xcodebuild -quiet -project Kiro.xcodeproj -target Kiro -configuration Debug -sdk iphonesimulator CODE_SIGNING_ALLOWED=NO ARCHS=arm64 SYMROOT=/tmp/bs build || exit 1
xcrun simctl install $D /tmp/bs/Debug-iphonesimulator/Kiro.app; xcrun simctl privacy $D grant location-always kr.kiro.navi; W=$(cut -d' ' -f1 /tmp/way); xcrun simctl location $D set $W
SIMCTL_CHILD_KIRO_TEST=/tmp/test.js xcrun simctl launch --console-pty $D kr.kiro.navi >> /tmp/app.log 2>&1 &
sleep 30; xcrun simctl location $D start --speed=14 --interval=1 $(cat /tmp/way); sleep 25; xcrun simctl io $D screenshot $S/1.png 2>/dev/null
echo "== 다른 앱으로 나감" >> /tmp/app.log; xcrun simctl launch $D com.apple.mobilesafari >/dev/null; sleep 75; xcrun simctl io $D screenshot $S/2.png 2>/dev/null
echo "== 돌아옴" >> /tmp/app.log; xcrun simctl launch $D kr.kiro.navi >/dev/null; sleep 15; xcrun simctl io $D screenshot $S/3.png 2>/dev/null
cat /tmp/app.log | cut -c1-260; for i in 1 2 3; do sips -Z 700 -s format jpeg -s formatOptions 45 $S/$i.png --out /tmp/$i.jpg >/dev/null; echo "IMG$i $(base64 -i /tmp/$i.jpg | tr -d '\n')"; done
grep -q "뒤=true 엔진=true" /tmp/app.log || { echo "백그라운드 안내 실패"; exit 1; }
