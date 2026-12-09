from probe import ROOT,OUT,fetch
import json,requests,pyarrow.parquet as pq,duckdb,time,sys
V=json.loads((OUT/'overture/catalog.json').read_text())['latest'];BASE=OUT/'overture'/V
REG=json.loads((ROOT/'configs/regions.yaml').read_text())['regions']
TYPES=['place','land','land_use','water','infrastructure','segment']
def main():
 c=duckdb.connect();c.execute("SET memory_limit='700MB'; SET threads=2;")
 # HTTP extension is installed separately if absent, HTTPS fallback used for extension retrieval.
 try:c.execute('LOAD httpfs')
 except Exception:
  c.execute("SET custom_extension_repository='https://extensions.duckdb.org'; INSTALL httpfs; LOAD httpfs")
 rows=pq.read_table(BASE/'collections.parquet').to_pylist();summ=[]
 for typ in TYPES:
  rr=[x for x in rows if x['collection']==typ]
  summ.append({'type':typ,'files':len(rr),'records':sum(x['num_rows'] for x in rr),'compressed_bytes':sum(x['assets']['aws']['file:size'] for x in rr)})
 (ROOT/'reports/overture_global_inventory.json').write_text(json.dumps(summ,indent=2))
 for typ in TYPES:
  rr=[x for x in rows if x['collection']==typ]
  for r in REG:
   path=OUT/'overture/regions'/r['id']/f'{typ}.parquet'; path.parent.mkdir(parents=True,exist_ok=True)
   if path.exists():continue
   w,s,e,n=r['bbox'];candidates=[x for x in rr if x['bbox']['xmin']<=e and x['bbox']['xmax']>=w and x['bbox']['ymin']<=n and x['bbox']['ymax']>=s]
   urls=[x['assets']['aws']['href'] for x in candidates]
   rec={'source':'overture','type':typ,'region':r['id'],'version':V,'candidate_files':len(urls),'status':'STARTED'};t=time.time()
   print(json.dumps(rec),flush=True)
   try:
    if not urls:raise ValueError('NO_PARTITION_IN_INDEX')
    c.execute("CREATE OR REPLACE VIEW region_source AS SELECT * FROM read_parquet([" + ','.join("'"+u.replace("'","''")+"'" for u in urls) + "])")
    schema=c.execute('DESCRIBE region_source').fetchall();(ROOT/'reports/evidence'/f'overture_{typ}_schema.json').write_text(json.dumps(schema,indent=2))
    # bbox pushdown reads all columns only for intersecting row groups and rows. Exact geometry intersects done downstream.
    sql=f"COPY (SELECT * FROM region_source WHERE bbox.xmin <= {e} AND bbox.xmax >= {w} AND bbox.ymin <= {n} AND bbox.ymax >= {s}) TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    c.execute(sql);rec.update(status='OK',bytes=path.stat().st_size,records=pq.ParquetFile(path).metadata.num_rows)
   except Exception as ex:rec.update(status='FAILED',error=str(ex))
   rec['elapsed_seconds']=round(time.time()-t,2)
   with (ROOT/'reports/overture_queries.jsonl').open('a') as f:f.write(json.dumps(rec)+'\n')
   print(json.dumps(rec),flush=True)
if __name__=='__main__':main()
