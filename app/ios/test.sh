set -x; mkdir -p shots; cd app/ios
D=$(xcrun simctl list devices available | grep -m1 "iPhone 16" | grep -oE '[0-9A-F-]{36}'); xcrun simctl boot $D; xcrun simctl bootstatus $D -b >/dev/null
xcodebuild -quiet -project Kiro.xcodeproj -target Kiro -configuration Debug -sdk iphonesimulator CODE_SIGNING_ALLOWED=NO ARCHS=arm64 SYMROOT=/tmp/bs build
xcrun simctl install $D /tmp/bs/Debug-iphonesimulator/Kiro.app; xcrun simctl privacy $D grant location kr.kiro.navi; xcrun simctl location $D set 35.2280,128.6811
xcrun simctl launch $D kr.kiro.navi; sleep 25; xcrun simctl io $D screenshot ../../shots/1.png
xcrun simctl spawn $D launchctl list | grep kiro || { echo "앱이 꺼짐"; exit 1; }
xcrun simctl openurl $D "kiro://go?x=128.69&y=35.23&name=test" || true; sleep 4; xcrun simctl io $D screenshot ../../shots/2.png
