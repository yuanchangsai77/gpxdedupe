"""Source-isolated coverage, conservative candidate matching, review queues."""
import sys,json,csv,collections,math,re,itertools,random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
from pyproj import Geod,Transformer
from shapely.ops import transform
from shapely.strtree import STRtree
SOURCES=['osm','overture_places','overture_base','overture_transportation','foursquare','geonames'];G=Geod(ellps='WGS84')
OUT=ROOT/'reports'
TARGET_REGION=sys.argv[sys.argv.index('--region')+1] if '--region' in sys.argv else None
def writecsv(name,rows,fields=None):
 if TARGET_REGION and (OUT/name).exists():
  previous=list(csv.DictReader((OUT/name).open()));rows=[r for r in previous if r.get('region')!=TARGET_REGION]+rows
 if not rows and fields is None:return
 fields=fields or list(dict.fromkeys(k for row in rows for k in row))
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 return rows
SUMMARY={}
def load(r,s):
 p=ROOT/'data/normalized'/r/f'{s}.jsonl'
 if not p.exists():return None
 valid=[];stats=collections.Counter();signatures=set();region_config=next(a for a in REG if a['id']==r);study=region_shape(region_config)
 from shapely.prepared import prep
 study=prep(study)
 import hashlib
 with p.open() as f:
  for line in f:
   x=json.loads(line)
   if region_config.get('geometry') and x['geometry'] and not study.intersects(shape(x['geometry'])):continue
   stats['total_records']+=1;stats['named_records']+=bool(x['name'].strip());stats['missing_geometry']+=not x['geometry']
   gt=x['geometry_type'] or '';stats['point_count']+=gt in ['Point','MultiPoint'];stats['line_count']+=gt in ['LineString','MultiLineString'];stats['polygon_count']+=gt in ['Polygon','MultiPolygon']
   sig=json.dumps([norm_name(x['name']),x['geometry'],x['categories']],sort_keys=True).encode();signatures.add(hashlib.sha256(sig).digest())
   if effective(x) or (s=='osm' and x['geometry'] and (x['name'].strip() or set(x['categories'])-{'OTHER'})):valid.append(x)
 stats['exact_duplicate_records']=stats['total_records']-len(signatures);SUMMARY[(r,s)]=stats
 return valid
def effective(x):return bool(x['name'].strip() and x['geometry'] and set(x['categories'])-{'OTHER'} and x['original_category'].get('operating_status') not in ['permanently_closed'])
def names(x):return {norm_name(v) for v in [x['name'],*x['names'].values(),*x['aliases']] if norm_name(v)}
def matcher(base,reg):
 lat=(reg['bbox'][1]+reg['bbox'][3])/2;lon=(reg['bbox'][0]+reg['bbox'][2])/2
 proj=Transformer.from_crs('EPSG:4326',f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m',always_xy=True).transform
 gg=[transform(proj,shape(x['geometry'])) for x in base];tree=STRtree(gg) if gg else None;nn=[names(x) for x in base];byid={x['entity_id']:i for i,x in enumerate(base)}
 nameindex=collections.defaultdict(set)
 for i,values in enumerate(nn):
  for value in values:nameindex[value].add(i)
 def match(e):
  g=transform(proj,shape(e['geometry']));en=names(e);out=[]
  if tree is None:return []
  for upstream in e.get('source_provenance',[]):
   if upstream.get('dataset')=='OpenStreetMap' and upstream.get('record_id'):
    ref=re.fullmatch(r'([nwr])(\d+)(?:@\d+)?',upstream['record_id'])
    if ref:
     sid='osm:'+{'n':'node/','w':'way/','r':'relation/'}[ref[1]]+ref[2]
     if sid in byid:return [(byid[sid],'PROBABLE_MATCH',g.distance(gg[byid[sid]]))]

  candidate_ids={int(i) for i in tree.query(g,predicate='dwithin',distance=30)}
  for name in en:candidate_ids.update(nameindex.get(name,[]))
  for i in candidate_ids:
   b=base[i];samecat=bool(set(e['categories'])&set(b['categories']));equal=bool(en&nn[i])
   if not (samecat or equal):continue
   d=g.distance(gg[i]);largecat=bool(set(e['categories'])&{'MOUNTAIN','PEAK','VALLEY','SETTLEMENT','ADMINISTRATIVE_AREA','LAKE','ISLAND'})
   threshold=300 if largecat else 100
   if equal and samecat and d<=threshold:out.append((i,'PROBABLE_MATCH',d))
   elif equal and d<=500:out.append((i,'AMBIGUOUS',d))
   elif samecat and d<=30:out.append((i,'AMBIGUOUS',d))
  return sorted(out,key=lambda z:(z[1]!='PROBABLE_MATCH',z[2]))
 return match

def main():
 regional=[];category=[];increment=[];overlap=[];pairs=[];review=[];features=[];rnd=random.Random(20261204)
 for r in [r for r in REG if TARGET_REGION is None or r['id']==TARGET_REGION]:
  print('COMPARE_REGION '+r['id'],flush=True)
  features=[]
  w,s,e,n=r['bbox'];area=abs(G.geometry_area_perimeter(region_shape(r))[0])/1e6;data={src:load(r['id'],src) for src in SOURCES}
  baseline=[x for x in data['osm'] or [] if x['geometry']];mt=matcher(baseline,r) if data['osm'] is not None else None
  for src,items in data.items():
   status='VERIFIED' if items is not None else 'UNAVAILABLE';statusfile=ROOT/'data/normalized'/r['id']/f'{src}.status.json'
   if statusfile.exists() and not json.loads(statusfile.read_text())['complete']:status='PARTIAL_TYPES'
   row={'region':r['id'],'source':src,'status':status,'area_km2':round(area,6),'boundary':r.get('boundary_source','researcher_bbox_v1'),'total_records':SUMMARY[(r['id'],src)]['total_records'] if items is not None else 'UNKNOWN','count_unit':'source records; not distinct real-world places','source_universe':'selected tag-key OSM objects' if src=='osm' else 'all source records within theme/types'}
   if items is None:
    row.update({k:'UNKNOWN' for k in ['named_records','effective_entities','core_outdoor_entities','effective_per_km2','point_count','line_count','polygon_count','effective_point_count','effective_line_count','effective_polygon_count','chinese_name_fraction','local_language_fraction','multilingual_fraction','alias_fraction','missing_geometry_fraction','duplicate_record_fraction']});regional.append(row)
    for cat in CATEGORIES:category.append({'region':r['id'],'source':src,'category':cat,'count':'UNKNOWN','fraction_effective':'UNKNOWN','status':status})
    if src!='osm':overlap.append({'region':r['id'],'source_a':'osm','source_b':src,'effective_a':sum(effective(b) for b in baseline) if data['osm'] is not None else 'UNKNOWN','effective_b':'UNKNOWN','probable_match_records_b':'UNKNOWN','ambiguous_records_b':'UNKNOWN','confirmed_shared_entities':'UNKNOWN','method':'one or both sources unavailable'})
    if src!='osm':increment.append({'region':r['id'],'source':src,'status':'SOURCE_UNAVAILABLE','effective_entities':'UNKNOWN','confirmed_new_places':'UNKNOWN','unmatched_candidates':'UNKNOWN','probable_matches':'UNKNOWN','ambiguous':'UNKNOWN','name_or_alias_gain_candidates':'UNKNOWN','category_gain_candidates':'UNKNOWN','geometry_gain_candidates':'UNKNOWN','hierarchy_gain_candidates':'UNKNOWN','manually_confirmed_new':0})
    continue
   valid=[x for x in items if effective(x)];N=SUMMARY[(r['id'],src)]['total_records'];den=len(valid)
   row.update(named_records=sum(bool(x['name'].strip()) for x in items),effective_entities=den,core_outdoor_entities=sum(bool(set(x['categories'])-{'SETTLEMENT','ADMINISTRATIVE_AREA','NAMED_ROAD','OTHER'}) for x in valid),effective_per_km2=round(den/area,6),point_count=sum(x['geometry_type'] in ['Point','MultiPoint'] for x in items),line_count=sum(x['geometry_type'] in ['LineString','MultiLineString'] for x in items),polygon_count=sum(x['geometry_type'] in ['Polygon','MultiPolygon'] for x in items),effective_point_count=sum(x['geometry_type'] in ['Point','MultiPoint'] for x in valid),effective_line_count=sum(x['geometry_type'] in ['LineString','MultiLineString'] for x in valid),effective_polygon_count=sum(x['geometry_type'] in ['Polygon','MultiPolygon'] for x in valid))
   row['chinese_name_fraction']=sum(any(re.search('[\u3400-\u9fff]',v) for v in [x['name'],*x['names'].values(),*x['aliases']]) for x in valid)/den if den else 'UNKNOWN'
   row['local_language_fraction']='UNKNOWN' if src=='geonames' else sum(any(k==r['local_language'] or k.startswith(r['local_language']+'-') for k in x['names']) for x in valid)/den if den else 'UNKNOWN'
   row['multilingual_fraction']='UNKNOWN' if src=='geonames' else sum(len({k.split('-')[0] for k in x['names']})>=2 for x in valid)/den if den else 'UNKNOWN'
   row['local_language_tagged_lower_bound']=row['local_language_fraction'];row['local_language_fraction']='UNKNOWN'
   row['multilingual_tagged_lower_bound']=row['multilingual_fraction'];row['multilingual_fraction']='UNKNOWN'
   row['alias_fraction']=sum(bool(x['aliases']) for x in valid)/den if den else 'UNKNOWN'
   audit=SUMMARY[(r['id'],src)]
   for key in ['named_records','point_count','line_count','polygon_count']:row[key]=audit[key]
   row['low_relevance_or_unnamed_records']=N-den
   row['named_record_fraction']=audit['named_records']/N if N else 'UNKNOWN'
   row['missing_geometry_fraction']=audit['missing_geometry']/N if N else 'UNKNOWN'
   row['duplicate_record_fraction']=audit['exact_duplicate_records']/N if N else 'UNKNOWN'
   row['duplicate_definition']='exact normalized name+geometry+categories only; real-world duplicate rate UNKNOWN';regional.append(row)
   cc=collections.Counter(cat for x in valid for cat in x['categories'])
   for cat in CATEGORIES:category.append({'region':r['id'],'source':src,'category':cat,'count':cc[cat],'fraction_effective':cc[cat]/den if den else 'UNKNOWN','status':status})
   counts=collections.Counter();srcpairs=[]
   if src=='osm':
    for x in valid:x['match_status']='OSM_BASELINE'
   elif mt is not None:
    for x in valid:
     matches=mt(x);best=matches[0] if matches else None
     if best and best[1]=='PROBABLE_MATCH' and sum(a[1]=='PROBABLE_MATCH' for a in matches)>1:best=(best[0],'AMBIGUOUS',best[2])
     st=best[1] if best else 'UNMATCHED_CANDIDATE';x['match_status']=st;counts[st]+=1
     if any(u.get('dataset')=='OpenStreetMap' and u.get('record_id') for u in x.get('source_provenance',[])):counts['osm_upstream_records']+=1
     if best:
      b=baseline[best[0]];pr={'region':r['id'],'source':src,'entity_id':x['entity_id'],'name':x['name'],'osm_id':b['entity_id'],'osm_name':b['name'],'status':st,'geometry_distance_m':round(best[2],2),'source_categories':'|'.join(x['categories']),'osm_categories':'|'.join(b['categories']),'review_status':'PENDING'};srcpairs.append(pr)
      if st=='PROBABLE_MATCH':
       counts['name_gain']+=bool(names(x)-names(b));counts['category_gain']+=bool(set(x['categories'])-set(b['categories']));counts['geometry_gain']+=x['geometry_type'] in ['Polygon','MultiPolygon','LineString','MultiLineString'] and b['geometry_type'] in ['Point','MultiPoint'];counts['hierarchy_gain']+=bool(x['administrative_hierarchy']) and not b['administrative_hierarchy']
     else:srcpairs.append({'region':r['id'],'source':src,'entity_id':x['entity_id'],'name':x['name'],'osm_id':'','osm_name':'','status':st,'geometry_distance_m':'','source_categories':'|'.join(x['categories']),'osm_categories':'','review_status':'PENDING'})
    increment.append({'region':r['id'],'source':src,'status':status,'effective_entities':den,'confirmed_new_places':'UNKNOWN','unmatched_candidates':counts['UNMATCHED_CANDIDATE'],'probable_matches':counts['PROBABLE_MATCH'],'ambiguous':counts['AMBIGUOUS'],'name_or_alias_gain_candidates':counts['name_gain'],'category_gain_candidates':counts['category_gain'],'geometry_gain_candidates':counts['geometry_gain'],'hierarchy_gain_candidates':counts['hierarchy_gain'],'manually_confirmed_new':0,'osm_upstream_id_present':counts['osm_upstream_records']})
    pairs+=srcpairs
    for st in ['PROBABLE_MATCH','AMBIGUOUS','UNMATCHED_CANDIDATE']:
     pool=[p for p in srcpairs if p['status']==st];review+=rnd.sample(pool,min(3,len(pool)))
    overlap.append({'region':r['id'],'source_a':'osm','source_b':src,'effective_a':sum(effective(b) for b in baseline),'effective_b':den,'probable_match_records_b':counts['PROBABLE_MATCH'],'ambiguous_records_b':counts['AMBIGUOUS'],'confirmed_shared_entities':'UNKNOWN','method':'name+category+metric geometry distance; not one-to-one deduplicated'})
   else:increment.append({'region':r['id'],'source':src,'status':'OSM_UNAVAILABLE','effective_entities':den,'confirmed_new_places':'UNKNOWN','unmatched_candidates':'UNKNOWN','probable_matches':'UNKNOWN','ambiguous':'UNKNOWN','name_or_alias_gain_candidates':'UNKNOWN','category_gain_candidates':'UNKNOWN','geometry_gain_candidates':'UNKNOWN','hierarchy_gain_candidates':'UNKNOWN','manually_confirmed_new':0})
   if src!='osm' and mt is None:overlap.append({'region':r['id'],'source_a':'osm','source_b':src,'effective_a':'UNKNOWN','effective_b':den,'probable_match_records_b':'UNKNOWN','ambiguous_records_b':'UNKNOWN','confirmed_shared_entities':'UNKNOWN','method':'OSM unavailable'})
   for x in valid:
    features.append({'type':'Feature','geometry':x['geometry'],'properties':{**{k:v for k,v in x.items() if k!='geometry'},'region':r['id']}})
  (ROOT/'visualization'/f"data_{r['id']}.js").write_text('window.REGION_DATA='+json.dumps({'type':'FeatureCollection','features':features},ensure_ascii=False,default=str)+';',encoding='utf-8')
  # Non-OSM pairwise comparison, same rules and same region; no source counts added.
  for sa,sb in itertools.combinations([x for x in SOURCES if x!='osm'],2):
   aa=[x for x in data[sa] or [] if effective(x)];bb=[x for x in data[sb] or [] if effective(x)]
   if data[sa] is None or data[sb] is None:overlap.append({'region':r['id'],'source_a':sa,'source_b':sb,'effective_a':len(aa) if data[sa] is not None else 'UNKNOWN','effective_b':len(bb) if data[sb] is not None else 'UNKNOWN','probable_match_records_b':'UNKNOWN','ambiguous_records_b':'UNKNOWN','confirmed_shared_entities':'UNKNOWN','method':'one or both sources unavailable'});continue
   match=matcher(aa,r);cnt=collections.Counter()
   for x in bb:
    mm=match(x);cnt[mm[0][1] if mm else 'UNMATCHED']+=1
   overlap.append({'region':r['id'],'source_a':sa,'source_b':sb,'effective_a':len(aa),'effective_b':len(bb),'probable_match_records_b':cnt['PROBABLE_MATCH'],'ambiguous_records_b':cnt['AMBIGUOUS'],'confirmed_shared_entities':'UNKNOWN','method':'name+category+metric geometry distance; not one-to-one deduplicated'})
 for rows in [regional,increment,overlap]:
  fields={k for row in rows for k in row}
  for row in rows:
   for key in fields:row.setdefault(key,'UNKNOWN')
 regional=writecsv('regional_coverage.csv',regional);writecsv('category_coverage.csv',category);writecsv('incremental_coverage_vs_osm.csv',increment);writecsv('source_overlap.csv',overlap);writecsv('candidate_matches.csv',pairs,['region','source','entity_id','name','osm_id','osm_name','status','geometry_distance_m','source_categories','osm_categories','review_status']);writecsv('manual_review_queue.csv',review,['region','source','entity_id','name','osm_id','osm_name','status','geometry_distance_m','source_categories','osm_categories','review_status'])
 (ROOT/'visualization/data.js').write_text('window.REGIONS='+json.dumps(REG,ensure_ascii=False)+';window.COVERAGE='+json.dumps(regional,ensure_ascii=False)+';',encoding='utf-8')
 print(json.dumps({'regional_rows':len(regional),'features_last_region':len(features),'candidate_pairs':len(pairs),'manual_review_queue':len(review)}),flush=True)
if __name__=='__main__':main()
