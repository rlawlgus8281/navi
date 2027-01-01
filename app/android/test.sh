mkdir -p shots; P=kr.kiro.navi; pip install -q websocket-client pillow; gunzip -kf app/ios/Test/job.json.gz; python3 app/test.js.py app/ios/Test/job.json > /tmp/test.js
adb install -r -g app/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
adb logcat -c; adb shell am start -W -n $P/.Main; sleep 15; python3 app/android/test.py; R=$?
adb logcat -d | grep -iE "AndroidRuntime|FATAL|Kiro  *:|Fatal signal|crash_dump|lowmemorykiller|Process kr.kiro.* died|Killing .*kiro|sandboxed_process" | tail -40; exit $R
