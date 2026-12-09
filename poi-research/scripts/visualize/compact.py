"""Keep geometry and filters ready; load original property chunks only on demand (file:// safe)."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
KEEP={'entity_id','source','source_entity_id','name','names','aliases','categories','category','geometry_type','geometry_accuracy','confidence','importance','source_version','source_license','match_status','region'}
def main():
 for region in json.loads((ROOT/'configs/regions.yaml').read_text())['regions']:
  p=ROOT/'visualization'/f"data_{region['id']}.js"
  if not p.exists():continue
  content=p.read_text();data=json.loads(content.split('=',1)[1].rstrip(';\n'));ff=data['features']
  if ff and 'detail_file' in ff[0]['properties']:continue
  for start in range(0,len(ff),500):
   name=f"data_{region['id']}_detail{start//500}.js";details={}
   for f in ff[start:start+500]:
    props=f['properties'];details[props['entity_id']]=props;f['properties']={k:v for k,v in props.items() if k in KEEP};f['properties']['detail_file']=name
   (p.parent/name).write_text('window.POI_DETAILS=window.POI_DETAILS||{};window.POI_DETAILS['+json.dumps(name)+']='+json.dumps(details,ensure_ascii=False,default=str)+';')
  p.write_text('window.REGION_DATA='+json.dumps(data,ensure_ascii=False,default=str)+';')
  print(region['id'],len(ff),'initial_map_bytes',p.stat().st_size,flush=True)
if __name__=='__main__':main()
