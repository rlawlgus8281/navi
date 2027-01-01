set -x; mkdir -p shots; P=kr.kiro.navi
adb install -r -g app/android/app/build/outputs/apk/release/app-release.apk || exit 1
adb emu geo fix 128.6811 35.2280; adb shell am start -W -n $P/.Main; sleep 25; adb emu geo fix 128.6812 35.2281; sleep 5
adb exec-out screencap -p > shots/1.png; adb shell pidof $P || { adb logcat -d | tail -80; exit 1; }
adb shell am start -W -a android.intent.action.VIEW -d "'kiro://go?x=128.69&y=35.23&name=test'"; sleep 4; adb exec-out screencap -p > shots/2.png
adb logcat -d | grep -iE "AndroidRuntime|FATAL|Kiro|chromium.*kr.kiro" | tail -40 > shots/log.txt; cat shots/log.txt; ! grep -q FATAL shots/log.txt
