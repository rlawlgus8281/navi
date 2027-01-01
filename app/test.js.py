# 시험용 경로(가상)로 안내를 켜는 코드를 만든다: test.js.py job.json > test.js
import json,sys
j=json.load(open(sys.argv[1]));print("(()=>{store.set('navMap','vec');store.set('rest','test');store.set('js','test');document.querySelectorAll('.sheet').forEach(e=>e.hidden=true);KiroIn('back',{});const d="+json.dumps({'s':j['s']})+";KiroIn('resume',d);KiroIn('back',{});return nav?'안내 '+Math.round(nav.al)+'/'+Math.round(nav.rt.len):'안내 없음'})()")
