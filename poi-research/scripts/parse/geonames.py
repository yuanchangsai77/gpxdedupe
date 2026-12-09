import sys,json,zipfile,csv,io,collections,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'normalize'))
from common import *
FIELDS='geonameid name asciiname alternatenames latitude longitude feature_class feature_code country_code cc2 admin1_code admin2_code admin3_code admin4_code population elevation dem timezone modification_date'.split()
def main():
 results={r['id']:[] for r in REG};audit=[]
 metadata={}
 for line in (ROOT/'reports/download_manifest.jsonl').read_text().splitlines():
  m=json.loads(line)
  if m.get('status')=='OK':metadata[m['key']]=m
 for path in sorted((ROOT/'data/raw/geonames').glob('??.zip')):
  count=0;invalid=0;z=zipfile.ZipFile(path)
  with z.open(path.stem+'.txt') as f:
   for row in csv.reader(io.TextIOWrapper(f,encoding='utf-8'),delimiter='\t'):
    count+=1
    if len(row)!=19:invalid+=1;continue
    d=dict(zip(FIELDS,row))
    try:x,y=float(d['longitude']),float(d['latitude'])
    except ValueError:invalid+=1;continue
    if not (-180<=x<=180 and -90<=y<=90):invalid+=1;continue
    matched=[r for r in REG if r['bbox'][0]<=x<=r['bbox'][2] and r['bbox'][1]<=y<=r['bbox'][3]]
    if not matched:continue
    attrs=dict(d);attrs['administrative_hierarchy']=[d[k] for k in ['admin1_code','admin2_code','admin3_code','admin4_code'] if d[k]];attrs['updated_at']=d['modification_date']
    e=entity('geonames',d['geonameid'],d['name'],{},[a for a in d['alternatenames'].split(',') if a],gn_categories(d['feature_class'],d['feature_code']),{'type':'Point','coordinates':[x,y]},attrs,metadata.get('geonames/'+path.name,{}).get('last_modified','UNKNOWN'),'CC-BY-4.0')
    for r in matched:results[r['id']].append(e)
  audit.append({'country':path.stem,'records':count,'invalid_rows_or_coordinates':invalid,'compressed_bytes':path.stat().st_size,'uncompressed_bytes':sum(x.file_size for x in z.infolist())})
 required={r:['CN'] for r in ['chengdu','shenzhen','shenzhen_bay','dasha','wutong','mengding','west_sichuan']}
 required.update(new_york=['US'],helsinki=['FI'],alps=['FR','IT','CH'])
 available={p.stem for p in (ROOT/'data/raw/geonames').glob('??.zip')}
 for r in REG:
  missing=set(required.get(r['id'],[]))-available
  if missing:
   print('GEONAMES_UNAVAILABLE '+r['id']+' missing countries '+','.join(sorted(missing))+'; existing normalized cache, if any, retained',flush=True)
   continue
  write_entities(r['id'],'geonames',results[r['id']])
 (ROOT/'reports/geonames_inventory.json').write_text(json.dumps({'fields':FIELDS,'countries':audit,'alternate_names_language_labels':'UNKNOWN: main dump aliases have no language code; separate alternateNamesV2 required'},indent=2));print(json.dumps(audit),flush=True)
if __name__=='__main__':main()
