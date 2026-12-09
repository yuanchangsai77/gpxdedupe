from pathlib import Path
import json,csv,collections
from shapely.geometry import shape,box
from shapely.prepared import prep
ROOT=Path(__file__).resolve().parents[2]
def main():
 result=[]
 for region in json.loads((ROOT/'configs/regions.yaml').read_text())['regions']:
  p=ROOT/'data/normalized'/region['id']/'overture_places.jsonl'
  if not p.exists():continue
  links=collections.defaultdict(set);study=prep(shape(region['geometry']) if region.get('geometry') else box(*region['bbox']))
  with p.open() as f:
   for line in f:
    d=json.loads(line)
    if d['geometry'] and not study.intersects(shape(d['geometry'])):continue
    for s in d.get('source_provenance',[]):
     if s.get('record_id') and s.get('dataset','').lower()!='overture':links[(s.get('dataset','UNKNOWN'),s['record_id'])].add(d['entity_id'])
  for (ds,rid),ids in links.items():
   if len(ids)>1:result.append({'region':region['id'],'source':'overture_places','upstream_dataset':ds,'upstream_record_id':rid,'distinct_overture_ids':len(ids),'entity_ids':'|'.join(sorted(ids)),'interpretation':'same upstream record links multiple output IDs; review duplicate/revision/multipart semantics; not confirmed real-place duplicate'})
 with (ROOT/'reports/upstream_id_fanout.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['region','source','upstream_dataset','upstream_record_id','distinct_overture_ids','entity_ids','interpretation']);w.writeheader();w.writerows(result)
 print('upstream identity fanout groups',len(result),flush=True)
if __name__=='__main__':main()
