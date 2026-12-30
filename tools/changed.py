#!/usr/bin/env python3
"""릴리스의 첨부 파일이 지난번 만들 때와 달라졌는지 확인한다. --save면 지금 상태를 적어 둔다."""
import json,os,sys
F=os.path.join(os.path.dirname(os.path.abspath(__file__)),'sources.json')
A=json.load(open(sys.argv[1]))['assets']
now={k:sorted([a['name'],a['size'],a['id']] for a in A if a['name'].lower().endswith(e)) for k,e in(('csv','.csv'),('node','.zip'))}
if '--save' in sys.argv:json.dump(now,open(F,'w'),ensure_ascii=False,indent=1);sys.exit()
old=json.load(open(F)) if os.path.exists(F) else {}
c=now['csv']!=old.get('csv') and bool(now['csv']);n=now['node']!=old.get('node') and bool(now['node'])
print('any='+('1' if c or n else '0'));print('what='+' '.join((['--csv'] if c else [])+(['--node'] if n else [])));print('pat='+' '.join((["-p '*.csv'"] if c else [])+(["-p '*.zip'"] if n else [])))
