from pathlib import Path
import json,collections,csv,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
from shapely.prepared import prep

def main():
 rows=[];cats=collections.Counter()
 for r in REG:
  b=prep(region_shape(r))
  for src in ['overture_places','overture_base','overture_transportation']:
   p=ROOT/'data/normalized'/r['id']/f'{src}.jsonl'
   if not p.exists():continue
   counts=collections.Counter()
   with p.open() as f:
    for line in f:
     d=json.loads(line)
     if d['geometry'] and not b.intersects(shape(d['geometry'])):continue
     eligible=bool(d['name'] and d['geometry'] and set(d['categories'])-{'OTHER'})
     datasets={u.get('dataset','UNKNOWN') for u in d['source_provenance'] if u.get('dataset','').lower()!='overture'} or {'UNKNOWN'}
     for ds in datasets:counts[(ds,'all_records')]+=1;counts[(ds,'mapped_named_candidates')]+=eligible
     if src=='overture_places':
      tax=d['original_category'].get('taxonomy') or {};cats[(tax.get('primary','UNKNOWN'),d['original_category'].get('basic_category','UNKNOWN'),'|'.join(d['categories']))]+=1
   for (ds,scope),n in counts.items():rows.append({'region':r['id'],'source':src,'upstream_dataset':ds,'scope':scope,'records_with_upstream':n,'note':'records may have multiple upstreams; do not sum as distinct entities; upstream present does not prove every field independent'})
 if rows:
  with (ROOT/'reports/provenance_summary.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 with (ROOT/'reports/observed_overture_taxonomy.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['primary','basic_category','mapped_categories','record_occurrences_overlapping_regions_not_unique']);w.writerows([(*k,n) for k,n in cats.most_common()])
 print('provenance rows',len(rows))
if __name__=='__main__':main()
