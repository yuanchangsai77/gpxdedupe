"""Reproduce cached offline analyses or explicitly acquire public data first."""
from pathlib import Path
import subprocess,sys,argparse,time,json,datetime,resource
ROOT=Path(__file__).resolve().parents[1]
def run(script,*args):
 t=time.time()
 log=ROOT/'reports'/('run_'+script.replace('/','_')+'.log')
 with log.open('w') as stream:result=subprocess.run([sys.executable,str(ROOT/'scripts'/script),*args],cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT)
 rec={'script':script,'args':list(args),'finished_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'seconds':round(time.time()-t,2),'returncode':result.returncode,'children_maxrss_kib':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}
 with (ROOT/'reports/execution_log.jsonl').open('a') as f:f.write(json.dumps(rec)+'\n')
 print(json.dumps(rec),flush=True)
 if result.returncode:print('Phase failed, continuing independent sources',flush=True)
 return result.returncode
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--download',action='store_true');a=ap.parse_args()
 if a.download:
  for s,args in [('download/probe.py',[]),('download/probe.py',['--countries']),('download/regions.py',['--overture']),('download/osm_pbf.py',[])]:run(s,*args)
  # Fetch release theme catalogs and collections index before Range queries.
  sys.path.insert(0,str(ROOT/'scripts/download'));from probe import fetch,OUT
  v=json.loads((OUT/'overture/catalog.json').read_text())['latest']
  fetch(f'overture/{v}/collections.parquet',f'https://stac.overturemaps.org/{v}/collections.parquet')
  run('download/overture_ranges.py')
 for s in ['parse/geonames.py','parse/osm.py','parse/overture.py','parse/wikidata.py','compare/check_extents.py','compare/coverage.py','compare/provenance.py','compare/upstream_duplicates.py','visualize/compact.py','research_catalog.py','build_reports.py']:
  result=run(s)
  if s=='compare/coverage.py' and result:sys.exit(result)
