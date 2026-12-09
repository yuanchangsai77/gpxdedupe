import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
import pyarrow.parquet as pq
from shapely import from_wkb

def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--region');args=ap.parse_args()
 version=json.loads((ROOT/'data/raw/overture/catalog.json').read_text())['latest']
 from shapely.prepared import prep
 for r in REG:
  if args.region and r['id']!=args.region:continue
  b=prep(region_shape(r))
  for source,types in [('overture_places',['place']),('overture_base',['land','land_use','water','infrastructure']),('overture_transportation',['segment'])]:
   available=[typ for typ in types if (ROOT/'data/raw/overture/regions'/r['id']/f'{typ}.parquet').exists()]
   if not available:continue
   count=[0]
   def records():
    for typ in available:
     p=ROOT/'data/raw/overture/regions'/r['id']/f'{typ}.parquet'
     for batch in pq.ParquetFile(p).iter_batches(batch_size=2000):
      for d in batch.to_pylist():
       rawgeom=d.pop('geometry',None)
       try:g=from_wkb(rawgeom) if rawgeom else None
       except Exception:g=None
       if g and not b.intersects(g):continue
       nn=d.get('names') or {};name=nn.get('primary','');common=nn.get('common') or [];names=dict(common) if not isinstance(common,dict) else common;aliases=[]
       for val in nn.get('rules') or []:
        if val.get('language') and val.get('value'):names.setdefault(val['language'],val['value'])
        if val.get('variant') in ['alternate','short'] and val.get('value'):aliases.append(val['value'])
       count[0]+=1
       yield entity(source,d['id'],name,names,aliases,ov_categories(d,typ,name),mapping(g) if g else None,d,version,'CDLA-Permissive-2.0 + per-source terms' if source=='overture_places' else 'ODbL-1.0')
   write_entities(r['id'],source,records())
   (ROOT/'data/normalized'/r['id']/f'{source}.status.json').write_text(json.dumps({'types_present':available,'types_expected':types,'complete':set(types)==set(available)}))
   print(r['id'],source,count[0],available,flush=True)
if __name__=='__main__':main()
