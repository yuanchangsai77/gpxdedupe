from probe import ROOT,OUT,fetch
import json,concurrent.futures,re
if __name__=='__main__':
 ids=[]
 for region in ['shenzhen','shenzhen_bay','wutong','west_sichuan','alps','helsinki','new_york']:
  p=ROOT/'data/normalized'/region/'osm.jsonl';local=[]
  if not p.exists():continue
  with p.open() as f:
   for line in f:
    d=json.loads(line);q=d['original_category'].get('wikidata')
    if q and re.fullmatch(r'Q[0-9]+',q) and set(d['categories'])-{'OTHER','NAMED_ROAD','ADMINISTRATIVE_AREA','SETTLEMENT'} and q not in ids:
     ids.append(q);local.append(q)
     if len(local)>=4:break
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as e:list(e.map(lambda q:fetch(f'wikidata/{q}.json',f'https://www.wikidata.org/wiki/Special:EntityData/{q}.json',5_000_000),ids))
 print(json.dumps({'sample_ids':ids,'selection':'first four linked outdoor records per available OSM region; biased linked sample, not density test'}),flush=True)
