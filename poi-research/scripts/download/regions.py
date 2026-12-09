from probe import fetch,ROOT,OUT
import requests,json,time,concurrent.futures,sys
REG=json.loads((ROOT/'configs/regions.yaml').read_text())['regions']
def osm(r):
    key=f"osm/{r['id']}.json";p=OUT/key
    if p.exists():return
    w,s,e,n=r['bbox']
    # Outdoor, settlement, road and low-relevance POI source universe explicitly retained.
    query=f'[out:json][timeout:160][maxsize:268435456];nwr[~"^(name|natural|leisure|tourism|historic|sport|boundary|place|route|amenity|shop|waterway|landuse|highway)$"~"."]({s},{w},{n},{e});out body geom;'
    from probe import LOG
    rec={'key':key,'query':query,'retrieved_at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
    for endpoint in ['https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter']:
        t=time.time()
        try:
            resp=requests.post(endpoint,data={'data':query},timeout=(20,210));resp.raise_for_status();data=resp.json()
            if data.get('remark'):raise ValueError(data['remark'])
            p.parent.mkdir(exist_ok=True);p.write_text(json.dumps(data));rec.update(status='OK',url=endpoint,bytes=p.stat().st_size,sha256=__import__('hashlib').sha256(p.read_bytes()).hexdigest(),elements=len(data['elements']),source_version=data.get('osm3s',{}).get('timestamp_osm_base'));break
        except Exception as ex:rec.update(status='FAILED',url=endpoint,error=str(ex))
        rec['elapsed_seconds']=round(time.time()-t,2)
    with LOG.open('a') as f:f.write(json.dumps(rec)+'\n')
    print(json.dumps(rec),flush=True)
if __name__=='__main__':
    if '--overture' in sys.argv:
        c=json.loads((OUT/'overture/catalog.json').read_text());v=c['latest'];fetch(f'overture/{v}/catalog.json',f'https://stac.overturemaps.org/{v}/catalog.json')
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:list(ex.map(osm,REG))
