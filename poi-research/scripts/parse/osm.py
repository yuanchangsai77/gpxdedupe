import sys,json,time,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
import osmium
from shapely import from_wkb
GROUPS={'guangdong':['shenzhen','shenzhen_bay','dasha','wutong'],'sichuan':['chengdu','mengding','west_sichuan'],'new-york':['new_york'],'finland':['helsinki'],'rhone-alpes':['alps']}
KEYS={'name','natural','leisure','tourism','historic','sport','boundary','place','route','amenity','shop','waterway','landuse','highway'}
def main():
 for fn,ids in GROUPS.items():
  path=ROOT/'data/raw/osm'/f'{fn}.osm.pbf'
  if not path.exists():continue
  if all((ROOT/'data/normalized'/r/'osm.jsonl').exists() for r in ids):continue
  regs=[r for r in REG if r['id'] in ids];boxes={r['id']:box(*r['bbox']) for r in regs};out={r: {} for r in ids};factory=osmium.geom.WKBFactory();bad=0;seen=0;t=time.time()
  index=ROOT/'data/raw/osm'/f'{fn}.locations'
  # Disk-backed location cache avoids keeping country node indexes in RAM.
  fp=osmium.FileProcessor(str(path)).with_locations('sparse_file_array,'+str(index)).with_areas()
  version=fp.header.get('osmosis_replication_timestamp') or 'UNKNOWN'
  print('START OSM '+fn+' '+version,flush=True)
  for o in fp:
   tags=dict(o.tags)
   if not KEYS.intersection(tags):continue
   seen+=1
   try:
    if o.is_node():
     x,y=o.location.lon,o.location.lat
     if not any(r['bbox'][0]<=x<=r['bbox'][2] and r['bbox'][1]<=y<=r['bbox'][3] for r in regs):continue
     g=from_wkb(factory.create_point(o));sid='node/'+str(o.id)
    elif o.is_way():
     if len(o.nodes)<2:continue
     # Bounding box rejection before serialising line geometry.
     xs=[n.lon for n in o.nodes];ys=[n.lat for n in o.nodes]
     if not any(min(xs)<=r['bbox'][2] and max(xs)>=r['bbox'][0] and min(ys)<=r['bbox'][3] and max(ys)>=r['bbox'][1] for r in regs):continue
     g=from_wkb(factory.create_linestring(o));sid='way/'+str(o.id)
    elif o.is_area():
     sid=('way/' if o.from_way() else 'relation/')+str(o.orig_id());g=from_wkb(factory.create_multipolygon(o))
    else:continue
    if g.is_empty:continue
    hit=[r for r in ids if boxes[r].intersects(g)]
    if not hit:continue
    names={k[5:]:v for k,v in tags.items() if k.startswith('name:')};aliases=[]
    for k in ['alt_name','old_name','loc_name','short_name']:
     aliases.extend(tags.get(k,'').split(';') if tags.get(k) else [])
    attrs=dict(tags);attrs['updated_at']=str(o.timestamp);attrs['osm_version']=o.version
    e=entity('osm',sid,tags.get('name',''),names,aliases,osm_categories(tags),mapping(g),attrs,version,'ODbL-1.0')
    for r in hit:out[r][sid]=e
   except (RuntimeError,ValueError,osmium.InvalidLocationError):bad+=1
  for r in ids:write_entities(r,'osm',out[r].values())
  rec={'extract':fn,'version':version,'selected_tagged_objects_scanned':seen,'geometry_errors_all_extract':bad,'regions':{r:len(out[r]) for r in ids},'elapsed_seconds':round(time.time()-t,2),'scope':'tag-key candidate universe; not all OSM objects; areas replace same-ID closed ways; route relations without areas not assembled'}
  with (ROOT/'reports/osm_parse.jsonl').open('a') as f:f.write(json.dumps(rec)+'\n')
  print(json.dumps(rec),flush=True)
  if index.exists():index.unlink()
if __name__=='__main__':main()
