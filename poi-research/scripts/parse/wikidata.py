from pathlib import Path
import json,csv,collections
ROOT=Path(__file__).resolve().parents[2]
def main():
 rows=[]
 for p in sorted((ROOT/'data/raw/wikidata').glob('Q*.json')):
  data=json.loads(p.read_text());d=data.get('entities',{}).get(p.stem,{})
  rows.append({'qid':p.stem,'status':'MISSING' if 'missing' in d else 'OK','version':d.get('lastrevid','UNKNOWN'),'modified':d.get('modified','UNKNOWN'),'label_languages':len(d.get('labels',{})),'alias_languages':len(d.get('aliases',{})),'aliases':sum(len(a) for a in d.get('aliases',{}).values()),'zh_label':d.get('labels',{}).get('zh',{}).get('value',''),'en_label':d.get('labels',{}).get('en',{}).get('value',''),'has_P31':bool(d.get('claims',{}).get('P31')),'has_P131':bool(d.get('claims',{}).get('P131')),'has_P361':bool(d.get('claims',{}).get('P361')),'has_P625':bool(d.get('claims',{}).get('P625')),'has_P1566_geonames_id':bool(d.get('claims',{}).get('P1566')),'license':'CC0','selection_bias':'OSM-linked sample; no independent new-place or regional recall estimate'})
 if rows:
  with (ROOT/'reports/wikidata_semantic_sample.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 print('wikidata sample',len(rows))
if __name__=='__main__':main()
