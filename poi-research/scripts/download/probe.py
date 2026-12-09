"""Public source discovery; bounded retries, byte budgets, atomic cached artifacts."""
from pathlib import Path
import requests,json,time,hashlib,concurrent.futures,datetime,sys,fcntl
ROOT=Path(__file__).resolve().parents[2]; OUT=ROOT/'data/raw'; LOG=ROOT/'reports/download_manifest.jsonl'
OUT.mkdir(parents=True,exist_ok=True)
def fetch(key,url,limit=250_000_000):
    p=OUT/key;p.parent.mkdir(parents=True,exist_ok=True)
    started=time.time(); rec={'key':key,'url':url,'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if p.exists(): return {'key':key,'status':'CACHED','bytes':p.stat().st_size}
    for attempt in range(3):
        try:
            with requests.get(url,stream=True,timeout=(20,120),headers={'User-Agent':'OutdoorEntityResearch/0.1 (public-data research)'}) as r:
                rec.update(http_status=r.status_code,last_modified=r.headers.get('Last-Modified'),etag=r.headers.get('ETag'),content_length=r.headers.get('Content-Length'))
                r.raise_for_status()
                if int(r.headers.get('Content-Length',0))>limit: raise ValueError('BYTE_BUDGET_EXCEEDED')
                n=0;h=hashlib.sha256()
                with p.with_suffix(p.suffix+'.part').open('wb') as f:
                    for b in r.iter_content(1024*1024):
                        n+=len(b)
                        if n>limit:raise ValueError('BYTE_BUDGET_EXCEEDED')
                        f.write(b);h.update(b)
                p.with_suffix(p.suffix+'.part').replace(p)
                rec.update(status='OK',bytes=n,sha256=h.hexdigest());break
        except Exception as e:
            rec.update(status='FAILED',error=str(e),attempt=attempt+1)
            if attempt<2:time.sleep(2**attempt)
    rec['elapsed_seconds']=round(time.time()-started,2)
    with LOG.open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX);f.write(json.dumps(rec)+'\n');f.flush();fcntl.flock(f,fcntl.LOCK_UN)
    print(json.dumps(rec),flush=True);return rec
URLS={
'geonames/readme.txt':'https://download.geonames.org/export/dump/readme.txt',
'geonames/featureCodes_en.txt':'https://download.geonames.org/export/dump/featureCodes_en.txt',
'overture/catalog.json':'https://stac.overturemaps.org/catalog.json',
'fsq/list.xml':'https://fsq-os-places-us-east-1.s3.amazonaws.com/?list-type=2&delimiter=%2F&prefix=release%2F',
'fsq/access.html':'https://docs.foursquare.com/data-products/docs/access-fsq-os-places',
'fsq/schema.html':'https://docs.foursquare.com/data-products/docs/places-os-data-schema',
'overture/attribution.html':'https://docs.overturemaps.org/attribution/',
'osm/guangdong.html':'https://download.geofabrik.de/asia/china/guangdong.html',
}
if __name__=='__main__':
    if '--countries' in sys.argv:URLS={f'geonames/{c}.zip':f'https://download.geonames.org/export/dump/{c}.zip' for c in ['CN','US','FI','FR','IT','CH']}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:list(ex.map(lambda kv:fetch(*kv),URLS.items()))
