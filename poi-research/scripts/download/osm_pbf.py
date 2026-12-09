from probe import fetch,ROOT,OUT
import requests,concurrent.futures,json
URLS={'guangdong':'https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf','sichuan':'https://download.geofabrik.de/asia/china/sichuan-latest.osm.pbf','new-york':'https://download.geofabrik.de/north-america/us/new-york-latest.osm.pbf','finland':'https://download.geofabrik.de/europe/finland-latest.osm.pbf','rhone-alpes':'https://download.geofabrik.de/europe/france/rhone-alpes-latest.osm.pbf'}
def run(kv):
 k,u=kv
 fetch(f'osm/{k}.geojson',u.replace('-latest.osm.pbf','.geojson'),5_000_000)
 try:
  r=requests.head(u,timeout=30,allow_redirects=True); print(json.dumps({'preflight':k,'status':r.status_code,'bytes':r.headers.get('Content-Length'),'last_modified':r.headers.get('Last-Modified')}),flush=True)
  if r.status_code==200: return fetch(f'osm/{k}.osm.pbf',u,1_000_000_000)
  return fetch(f'osm/{k}.osm.pbf',u,1_000_000_000)
 except Exception as e:print(str(e),flush=True)
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:list(ex.map(run,URLS.items()))
