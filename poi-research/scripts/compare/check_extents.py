"""Audit study masks against cached Geofabrik extract definitions, with explicit numerical tolerance."""
from pathlib import Path
import sys,json,datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
from pyproj import Geod
GROUPS={'chengdu':'sichuan','shenzhen':'guangdong','shenzhen_bay':'guangdong','dasha':'guangdong','wutong':'guangdong','mengding':'sichuan','west_sichuan':'sichuan','new_york':'new-york','alps':'rhone-alpes','helsinki':'finland'}
def main():
 result=[];geod=Geod(ellps='WGS84')
 for r in REG:
  p=ROOT/'data/raw/osm'/(GROUPS[r['id']]+'.geojson')
  if not p.exists():result.append({'region':r['id'],'status':'UNKNOWN_MISSING_EXTENT','current_mask_outside_km2':'UNKNOWN'});continue
  d=json.loads(p.read_text());g=shape(d.get('geometry',d));roi=region_shape(r);outside=abs(geod.geometry_area_perimeter(roi.difference(g))[0])/1e6
  result.append({'region':r['id'],'extent_file':p.name,'current_mask_outside_km2':outside,'covers':g.covers(roi),'passes_area_tolerance_1m2':outside<=1e-6,'extent_file_mtime_utc':datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat(),'caveat':'retrieval-day extent; PBF source timestamp is recorded separately; not authoritative administrative boundary'})
 (ROOT/'reports/evidence/all_region_extract_extent_checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print('extent audit',len(result),'regions')
if __name__=='__main__':main()
