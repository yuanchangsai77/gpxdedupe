"""Finalize only after the current coverage run reports success."""
from pathlib import Path
import time,subprocess,sys,json
ROOT=Path(__file__).resolve().parents[1]
started=time.monotonic();log=ROOT/'reports/compare.log'
expected_rows=len(json.loads((ROOT/'configs/regions.yaml').read_text())['regions'])*6
while True:
 text=log.read_text() if log.exists() else ''
 if f'"regional_rows": {expected_rows}' in text:break
 if 'Traceback (most recent call last)' in text:raise RuntimeError('Coverage failed: see reports/compare.log')
 if time.monotonic()-started>1200:raise TimeoutError('Coverage still running; finalize after checking its status')
 time.sleep(5)
for script in ['visualize/compact.py','research_catalog.py','build_reports.py']:
 result=subprocess.run([sys.executable,str(ROOT/'scripts'/script)],capture_output=True,text=True,cwd=ROOT)
 (ROOT/'reports'/('final_'+script.replace('/','_')+'.log')).write_text(result.stdout+result.stderr)
 print(script,'returncode',result.returncode,flush=True)
 if result.returncode:sys.exit(result.returncode)
result=subprocess.run([sys.executable,'-m','unittest','discover','-s',str(ROOT/'tests'),'-v'],capture_output=True,text=True,cwd=ROOT)
(ROOT/'reports/test_results.txt').write_text(result.stdout+result.stderr);print('tests returncode',result.returncode,flush=True)
sys.exit(result.returncode)
