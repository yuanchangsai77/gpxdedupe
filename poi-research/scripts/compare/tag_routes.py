"""Read final selected routes and original evidence, emit isolated local research artifacts."""
import argparse,collections,csv,datetime,hashlib,json,sqlite3,sys,time,zlib
from pathlib import Path
import shapely
from shapely.geometry import shape,mapping,box,MultiLineString
from shapely.ops import transform
from shapely.strtree import STRtree
from pyproj import Transformer
from route_relations import Trace,classify,evidence_status,VERSION,PARAMETERS,EXCLUDED

ROOT=Path(__file__).resolve().parents[2]
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def writejs(p,variable,data):
    tmp=p.with_suffix('.part');tmp.write_text(variable+'='+json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)+';');tmp.replace(p)
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--routes',type=Path,default=ROOT.parent/'work/v4.2-audit/from-original/routes.geojson');ap.add_argument('--original-database',type=Path,default=Path('/tmp/gpxdedupe-before-cleanup-20261203/gpx_dedupe_project/outputs/chengdu-city/city.sqlite3'));a=ap.parse_args()
    started=time.time();out=ROOT/'data/normalized/route-labels';out.mkdir(parents=True,exist_ok=True)
    viz=ROOT/'visualization';report=ROOT/'reports'
    state=json.loads((a.routes.parent/'run-state.json').read_text())
    if state.get('state')!='succeeded':raise ValueError('Selected route export must have succeeded')
    features=json.loads(a.routes.read_text())['features']
    reg=next(r for r in json.loads((ROOT/'configs/regions.yaml').read_text())['regions'] if r['id']=='chengdu')
    fw=Transformer.from_crs('EPSG:4326','EPSG:32648',always_xy=True).transform
    back=Transformer.from_crs('EPSG:32648','EPSG:4326',always_xy=True).transform
    roi_geo=box(*reg['bbox']);roi=transform(fw,roi_geo);entities=[];geoms=[];bad=0
    for src in ['osm','overture_places','overture_base','overture_transportation','geonames']:
        p=ROOT/'data/normalized/chengdu'/f'{src}.jsonl'
        if not p.exists():continue
        with p.open() as f:
            for line in f:
                e=json.loads(line)
                if not e['name'].strip() or not e['geometry'] or not set(e['categories'])-EXCLUDED:continue
                if e['original_category'].get('operating_status')=='permanently_closed':continue
                g=shape(e['geometry'])
                if not g.is_valid or g.is_empty:bad+=1;continue
                if not box(*reg['bbox']).intersects(g):continue
                entities.append(e);geoms.append(transform(fw,g))
    tree=STRtree(geoms);db=sqlite3.connect(a.original_database.resolve().as_uri()+'?mode=ro',uri=True) if a.original_database.exists() else None
    counts=collections.Counter();relations=collections.Counter();rows=[];route_records=[];overview=[];used={};original_errors=[]
    print('START',len(features),'selected routes;',len(entities),'named outdoor source records',flush=True)
    for index,f in enumerate(features):
        p=f['properties'];g=transform(fw,shape(f['geometry']));rebuilt=p['geometry_kind']=='rebuilt';trace=Trace(g,original=not rebuilt)
        raw_geometry=shape(f['geometry'])
        coverage='INSIDE' if roi_geo.covers(raw_geometry) else 'PARTIAL' if roi_geo.intersects(raw_geometry) else 'OUTSIDE'
        original=None;verified=False;og=None
        if db:
            row=db.execute('select parts,content_sha256 from routes where id=?',(p['route_id'],)).fetchone()
            if row and row[1]==p['source_sha256']:
                parts=json.loads(zlib.decompress(row[0]));og=MultiLineString([[q[:2] for q in part] for part in parts if len(part)>=2])
                if not og.is_empty:original=Trace(transform(fw,og),original=True);verified=True
            else:original_errors.append(p['route_id'])
        elif not rebuilt:original=trace;verified=True
        matches=[]
        if coverage!='OUTSIDE':
            candidates=tree.query(g,predicate='dwithin',distance=PARAMETERS['point_candidate_m'])
            for i in candidates:
                i=int(i);e=entities[i];eg=geoms[i];current=classify(trace,eg,e['categories'])
                if not current:continue
                original_matches=classify(original,eg,e['categories']) if original is not None and rebuilt else current if verified else []
                om={m['relation']:m for m in original_matches}
                for m in current:
                    status=evidence_status(m['relation'],om,verified,rebuilt)
                    record={**m,'entity_id':e['entity_id'],'name':e['name'],'source':e['source'],'categories':e['categories'],'source_license':e['source_license'],'source_version':e['source_version'],'geometry_type':e['geometry_type'],'evidence_status':status,'original_evidence':om.get(m['relation']),'manually_verified':False,'geometry_complete_in_study':roi.covers(eg)}
                    matches.append(record);relations[(m['relation'],status)]+=1
                    used[e['entity_id']]={'type':'Feature','geometry':e['geometry'],'properties':{k:e[k] for k in ['entity_id','name','source','categories','source_license','source_version']}}
        priority={'MAIN_PLACE':0,'START_PLACE':1,'END_PLACE':2,'PASS_THROUGH':3,'NEARBY_CANDIDATE':4}
        matches.sort(key=lambda x:(priority[x['relation']],x['evidence_status']!='TRACE_SUPPORTED',-x.get('fraction',0),x['name'],x['source']))
        supported=[m for m in matches if m['evidence_status']=='TRACE_SUPPORTED'];main=[m['name'] for m in supported if m['relation']=='MAIN_PLACE']
        title=' / '.join(dict.fromkeys(main)) or '尚无轨迹支持的主要地点'
        record=dict(route_id=p['route_id'],routeid=p['routeid'],geometry_kind=p['geometry_kind'],selection_reason=p['reason'],source_sha256=p['source_sha256'],length_m=round(trace.total,2),poi_coverage=coverage,original_evidence_verified=verified,original_excluded_gap_m=round(original.excluded_gap_m,2) if original else None,excluded_gap_m=round(trace.excluded_gap_m,2),main_place_summary=title,matches=matches,algorithm_version=VERSION,review_status='PENDING')
        route_records.append(record)
        row=dict(route_id=p['route_id'],routeid=p['routeid'],geometry_kind=p['geometry_kind'],poi_coverage=coverage,length_m=record['length_m'],original_evidence_verified=verified,main_place_summary=title,trace_supported_relations=len(supported),nearby_candidates=sum(m['relation']=='NEARBY_CANDIDATE' for m in matches),rebuilt_only_relations=sum(m['evidence_status']=='REBUILT_ONLY' for m in matches),has_main=bool(main),has_endpoint=any(m['relation'] in ['START_PLACE','END_PLACE'] for m in supported),has_passage=any(m['relation']=='PASS_THROUGH' for m in supported));rows.append(row)
        counts[coverage]+=1;counts[p['geometry_kind']]+=1;counts['with_trace_supported_relation']+=bool(supported);counts['with_main_place']+=bool(main);counts['original_verified']+=verified
        # Simplification only for the overview; full unchanged route is loaded on selection.
        overview.append({'type':'Feature','geometry':mapping(transform(back,g.simplify(8,preserve_topology=False))),'properties':{**row,'detail_chunk':index//40}})
        if (index+1)%100==0:print('ROUTES',index+1,'elapsed',round(time.time()-started),flush=True)
    if db:db.close()
    with (out/'relations.jsonl').open('w') as f:
        for r in route_records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    for start in range(0,len(features),40):
        data={}
        for i in range(start,min(start+40,len(features))):
            analysis=route_records[i]
            data[str(analysis['route_id'])]={'route':features[i],'analysis':analysis}
        writejs(viz/f'routes_chengdu_detail{start//40}.js',f'window.ROUTE_DETAILS[{start//40}]',data)
    writejs(viz/'routes_chengdu.js','window.ROUTE_OVERVIEW',{'type':'FeatureCollection','features':overview})
    writejs(viz/'routes_chengdu_places.js','window.ROUTE_PLACES',{'type':'FeatureCollection','features':list(used.values())})
    with (report/'route_label_coverage.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    summary=dict(algorithm_version=VERSION,generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),route_file=str(a.routes.resolve()),route_sha256=digest(a.routes),run_state=state,region_bbox=reg['bbox'],parameters=PARAMETERS,counts=counts,relations=[{'relation':k[0],'evidence_status':k[1],'source_record_relations':v} for k,v in sorted(relations.items())],original_hash_mismatches=original_errors,invalid_entity_geometries=bad,source_record_candidates=len(entities),elapsed_seconds=round(time.time()-started,2),independent_accuracy='UNKNOWN',manual_review='PENDING',external_requests=0)
    (report/'route_label_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
