"""Cached HTTP Range GeoParquet reader; STAC file and row-group bbox pruning."""
from probe import ROOT,OUT
import io,json,time,hashlib,requests,pyarrow as pa,pyarrow.parquet as pq
V=json.loads((OUT/'overture/catalog.json').read_text())['latest'];BASE=OUT/'overture'/V
REG=json.loads((ROOT/'configs/regions.yaml').read_text())['regions']; TYPES=['place','land','land_use','water','infrastructure','segment']
class RangeFile(io.RawIOBase):
 transferred=0; budget=2_000_000_000
 def __init__(self,url,size):self.url=url;self.size=size;self.pos=0;self.session=requests.Session();self.cache=OUT/'overture/ranges'/hashlib.sha256(url.encode()).hexdigest();self.cache.mkdir(parents=True,exist_ok=True)
 def readable(self):return True
 def seekable(self):return True
 def tell(self):return self.pos
 def seek(self,offset,whence=0):
  self.pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
  return self.pos
 def read(self,n=-1):
  if n<0:n=self.size-self.pos
  n=min(n,self.size-self.pos)
  if n<=0:return b''
  start=self.pos;end=start+n;chunks=[];block=1024*1024
  for idx in range(start//block,(end-1)//block+1):
   lo=idx*block;hi=min(lo+block,self.size)-1;p=self.cache/f'{idx}.bin'
   cached=p.read_bytes() if p.exists() else None
   if cached is not None and len(cached)==hi-lo+1:b=cached
   else:
    if RangeFile.transferred+hi-lo+1>self.budget:raise RuntimeError('RANGE_BYTE_BUDGET_EXCEEDED')
    err=None
    for attempt in range(3):
     try:
      r=self.session.get(self.url,headers={'Range':f'bytes={lo}-{hi}'},timeout=(20,90));r.raise_for_status()
      if r.status_code!=206 or len(r.content)!=hi-lo+1:raise RuntimeError('RANGE_NOT_HONORED')
      b=r.content;RangeFile.transferred+=len(b);temporary=p.with_suffix('.part');temporary.write_bytes(b);temporary.replace(p);err=None;break
     except Exception as ex:err=ex;time.sleep(attempt+1)
    if err:raise err
   chunks.append(b[max(start-lo,0):min(end-lo,len(b))])
  self.pos=end;return b''.join(chunks)
 def readinto(self,b):d=self.read(len(b));b[:len(d)]=d;return len(d)
def intersects(b,q):
 w,s,e,n=q;return b['xmin']<=e and b['xmax']>=w and b['ymin']<=n and b['ymax']>=s

def main():
 import argparse
 ap=argparse.ArgumentParser();ap.add_argument('--region');args=ap.parse_args()
 regions=[r for r in REG if not args.region or r['id']==args.region]
 if not regions:raise ValueError('Unknown region')
 rows=pq.read_table(BASE/'collections.parquet').to_pylist();summ=[]
 for typ in TYPES:
  rr=[x for x in rows if x['collection']==typ];summ.append({'type':typ,'files':len(rr),'records':sum(x['num_rows'] for x in rr),'compressed_bytes':sum(x['assets']['aws']['file:size'] for x in rr)})
 (ROOT/'reports/overture_global_inventory.json').write_text(json.dumps(summ,indent=2))
 for typ in TYPES:
  rr=[x for x in rows if x['collection']==typ]
  opened={}
  for reg in regions:
   dst=OUT/'overture/regions'/reg['id']/f'{typ}.parquet';dst.parent.mkdir(parents=True,exist_ok=True)
   if dst.exists():continue
   t=time.time();w,s,e,n=reg['bbox'];rec={'source':'overture','type':typ,'region':reg['id'],'version':V};before=RangeFile.transferred
   print('START '+typ+' '+reg['id'],flush=True)
   try:
    tables=[];nr=0;nf=0;schema=None
    for item in rr:
     if not intersects(item['bbox'],reg['bbox']):continue
     a=item['assets']['aws'];url=a['href'];nf+=1
     if url not in opened:
      f=RangeFile(url,a['file:size']);pf=pq.ParquetFile(f);opened[url]=(f,pf)
     f,pf=opened[url];schema=pf.schema_arrow
     (ROOT/'reports/evidence'/f'overture_{typ}_schema.txt').write_text(str(schema))
     for i in range(pf.metadata.num_row_groups):
      rg=pf.metadata.row_group(i);st={rg.column(j).path_in_schema:rg.column(j).statistics for j in range(rg.num_columns)}
      needed={'bbox.xmin':('min',e,'le'),'bbox.xmax':('max',w,'ge'),'bbox.ymin':('min',n,'le'),'bbox.ymax':('max',s,'ge')}
      reject=False
      for key,(agg,threshold,op) in needed.items():
       ss=st.get(key)
       if ss and ss.has_min_max:
        val=getattr(ss,agg)
        if (op=='le' and val>threshold) or (op=='ge' and val<threshold):reject=True;break
      if reject:continue
      tab=pf.read_row_group(i);nr+=1
      # row-level bbox filter before combining; preserve all raw fields.
      import pyarrow.compute as pc
      bb=tab['bbox'];mask=None
      for field,op,bound in [('xmin',pc.less_equal,e),('xmax',pc.greater_equal,w),('ymin',pc.less_equal,n),('ymax',pc.greater_equal,s)]:
       m=op(pc.struct_field(bb,field),bound);mask=m if mask is None else pc.and_(mask,m)
      tab=tab.filter(mask)
      if len(tab):tables.append(tab)
    if tables:table=pa.concat_tables(tables)
    elif schema is not None:table=pa.Table.from_batches([],schema=schema)
    else:raise ValueError('NO_PARTITION')
    pq.write_table(table,dst,compression='zstd');rec.update(status='OK',records=len(table),bytes=dst.stat().st_size,files=nf,row_groups=nr)
   except Exception as ex:rec.update(status='FAILED',error=repr(ex))
   rec.update(elapsed_seconds=round(time.time()-t,2),network_bytes=RangeFile.transferred-before)
   with (ROOT/'reports/overture_queries.jsonl').open('a') as f:f.write(json.dumps(rec)+'\n')
   print(json.dumps(rec),flush=True)
if __name__=='__main__':main()
