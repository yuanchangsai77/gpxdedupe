from pathlib import Path
import json,re,unicodedata
from shapely.geometry import shape,mapping,box
ROOT=Path(__file__).resolve().parents[2]
CONFIG=json.loads((ROOT/'configs/regions.yaml').read_text());REG=CONFIG['regions']
CATEGORIES='PARK SCENIC_AREA NATURE_RESERVE FOREST MOUNTAIN PEAK VALLEY LAKE RIVER BEACH ISLAND WATERFALL GREENWAY TRAIL NAMED_ROAD VIEWPOINT TRAILHEAD LANDMARK HISTORICAL_SITE RELIGIOUS_SITE SPORTS_FACILITY TOURIST_CENTER SETTLEMENT ADMINISTRATIVE_AREA OTHER'.split()
def region_shape(r):return shape(r['geometry']) if r.get('geometry') else box(*r['bbox'])
def osm_categories(t):
 c=set();n=t.get('natural');le=t.get('leisure');tour=t.get('tourism');h=t.get('highway');lu=t.get('landuse')
 if le=='park' or t.get('boundary')=='national_park':c.add('PARK')
 if le=='nature_reserve' or t.get('boundary')=='protected_area':c.add('NATURE_RESERVE')
 if lu=='forest' or n=='wood':c.add('FOREST')
 for k,v in {'peak':'PEAK','mountain_range':'MOUNTAIN','valley':'VALLEY','beach':'BEACH','waterfall':'WATERFALL'}.items():
  if n==k:c.add(v)
 if t.get('place') in ['island','islet']:c.add('ISLAND')
 if n=='water' and t.get('water','lake') in ['lake','reservoir','pond']:c.add('LAKE')
 if t.get('waterway') in ['river','stream'] or t.get('water')=='river':c.add('RIVER')
 if h in ['path','footway','bridleway','steps'] or (t.get('route') in ['hiking','foot','walking']):c.add('TRAIL')
 if t.get('route')=='bicycle' and any(x in str(t.get('name','')).lower() for x in ['greenway','绿道']):c.add('GREENWAY')
 if h and h not in ['path','footway','bridleway','steps','bus_stop','traffic_signals','crossing','street_lamp','turning_circle'] and t.get('name'):c.add('NAMED_ROAD')
 if any(x in t.get('name','').lower() for x in ['绿道','greenway']) and (h or t.get('route')):c.add('GREENWAY')
 if tour=='viewpoint':c.add('VIEWPOINT')
 if h=='trailhead':c.add('TRAILHEAD')
 if tour=='attraction':c.add('LANDMARK')
 if t.get('historic'):c.add('HISTORICAL_SITE')
 if t.get('amenity')=='place_of_worship':c.add('RELIGIOUS_SITE')
 if le in ['pitch','sports_centre','stadium','track','fitness_station','golf_course','swimming_pool']:c.add('SPORTS_FACILITY')
 if tour=='information' and t.get('information') in ['office','visitor_centre']:c.add('TOURIST_CENTER')
 if t.get('place') in ['city','town','village','hamlet','suburb','neighbourhood','locality','quarter']:c.add('SETTLEMENT')
 if t.get('boundary')=='administrative':c.add('ADMINISTRATIVE_AREA')
 return sorted(c) or ['OTHER']
GEONAMES={
'PARK':['PARK'],'RESN':['NATURE_RESERVE'],'RESF':['FOREST'],'FRST':['FOREST'],'MT':['MOUNTAIN'],'MTS':['MOUNTAIN'],'PK':['PEAK'],'PKS':['PEAK'],'HLL':['MOUNTAIN'],'HLLS':['MOUNTAIN'],'VAL':['VALLEY'],'VALS':['VALLEY'],'LK':['LAKE'],'LKS':['LAKE'],'RSV':['LAKE'],'STM':['RIVER'],'STMS':['RIVER'],'BCH':['BEACH'],'BCHS':['BEACH'],'ISL':['ISLAND'],'ISLS':['ISLAND'],'FLLS':['WATERFALL'],'TRL':['TRAIL'],'RD':['NAMED_ROAD'],'MNMT':['LANDMARK'],'HSTS':['HISTORICAL_SITE'],'RUIN':['HISTORICAL_SITE'],'TMPL':['RELIGIOUS_SITE'],'CH':['RELIGIOUS_SITE'],'MSQE':['RELIGIOUS_SITE'],'MSTY':['RELIGIOUS_SITE'],'STDM':['SPORTS_FACILITY'],'ATHF':['SPORTS_FACILITY']}
def gn_categories(fc,code):
 if fc=='P':return ['SETTLEMENT']
 if code.startswith('ADM') or code in ['PCLI','PCLD','PCLF','PCLS']:return ['ADMINISTRATIVE_AREA']
 return GEONAMES.get(code,['OTHER'])
OVERTURE={'park':['PARK'],'national_park':['PARK','NATURE_RESERVE'],'nature_reserve':['NATURE_RESERVE'],'forest':['FOREST'],'wood':['FOREST'],'mountain':['MOUNTAIN'],'mountain_range':['MOUNTAIN'],'peak':['PEAK'],'valley':['VALLEY'],'lake':['LAKE'],'reservoir':['LAKE'],'river':['RIVER'],'stream':['RIVER'],'beach':['BEACH'],'island':['ISLAND'],'islet':['ISLAND'],'waterfall':['WATERFALL'],'trail':['TRAIL'],'hiking_trail':['TRAIL'],'trail_head':['TRAILHEAD'],'trailhead':['TRAILHEAD'],'scenic_lookout':['VIEWPOINT'],'viewpoint':['VIEWPOINT'],'scenic_area':['SCENIC_AREA'],'tourist_attraction':['LANDMARK'],'landmark':['LANDMARK'],'monument':['HISTORICAL_SITE'],'historic_site':['HISTORICAL_SITE'],'historical_landmark':['HISTORICAL_SITE'],'temple':['RELIGIOUS_SITE'],'buddhist_temple':['RELIGIOUS_SITE'],'church':['RELIGIOUS_SITE'],'mosque':['RELIGIOUS_SITE'],'place_of_worship':['RELIGIOUS_SITE'],'sports_center':['SPORTS_FACILITY'],'sports_centre':['SPORTS_FACILITY'],'stadium':['SPORTS_FACILITY'],'visitor_center':['TOURIST_CENTER'],'tourist_information':['TOURIST_CENTER'],'recreation_ground':['SPORTS_FACILITY'],'protected_area':['NATURE_RESERVE'],'hiking_area':['TRAIL'],'recreation_center':['SPORTS_FACILITY'],'athletic_field':['SPORTS_FACILITY'],'public_beach':['BEACH'],'christian_place_of_worship':['RELIGIOUS_SITE'],'recreational_trail_or_path':['TRAIL'],'sport_or_fitness_facility':['SPORTS_FACILITY'],'sport_court':['SPORTS_FACILITY'],'sport_field':['SPORTS_FACILITY'],'buddhist_place_of_worship':['RELIGIOUS_SITE'],'hindu_place_of_worship':['RELIGIOUS_SITE'],'islamic_place_of_worship':['RELIGIOUS_SITE'],'greenway':['GREENWAY']}
def ov_categories(t,typ,name):
 cats=t.get('categories') or {}; vals=[]
 if isinstance(cats,dict):vals=[cats.get('primary')]+(cats.get('alternate') or [])
 taxonomy=t.get('taxonomy') or {}; vals += [t.get('basic_category'),taxonomy.get('primary')] + (taxonomy.get('hierarchy') or []) + (taxonomy.get('alternates') or []); vals+=[t.get('subtype'),t.get('class')];out=set()
 for v in vals:
  if isinstance(v,str):out.update(OVERTURE.get(v,[]))
 if typ=='segment' and name:
  if t.get('class') in ['path','footway','steps','bridleway']:out.add('TRAIL')
  elif t.get('subtype')=='road':out.add('NAMED_ROAD')
 if typ=='segment' and name and any(x in name.lower() for x in ['绿道','greenway']):out.add('GREENWAY')
 return sorted(out) or ['OTHER']
def norm_name(v):return ''.join(x for x in unicodedata.normalize('NFKC',v or '').casefold() if x.isalnum())
def entity(source,sid,name,names,aliases,cats,geom,attrs,version,license):
 g=shape(geom) if geom else None
 if g and (g.is_empty or not g.is_valid):geom=None;g=None
 return {'entity_id':source+':'+str(sid),'source':source,'source_entity_id':str(sid),'name':name or '', 'names':names,'aliases':aliases,'categories':cats,'category':cats[0],'original_category':attrs,'geometry':geom,'geometry_type':g.geom_type if g else None,'geometry_accuracy':'SOURCE_UNSPECIFIED','centroid':list(g.centroid.coords[0]) if g else None,'country_code':attrs.get('country_code'),'administrative_hierarchy':attrs.get('administrative_hierarchy',[]),'parent_entity_ids':[],'confidence':attrs.get('confidence'),'importance':None,'source_version':version,'source_license':license,'source_provenance':attrs.get('sources',[]),'updated_at':attrs.get('updated_at'),'match_status':'NOT_COMPARED'}
def write_entities(region,source,items):
 p=ROOT/'data/normalized'/region/f'{source}.jsonl';p.parent.mkdir(parents=True,exist_ok=True)
 tmp=p.with_suffix('.part')
 with tmp.open('w') as f:
  for x in items:f.write(json.dumps(x,ensure_ascii=False,default=str)+'\n')
 tmp.replace(p)
