from probe import fetch,ROOT
import csv,concurrent.futures
if __name__=='__main__':
 rows=list(csv.DictReader((ROOT/'reports/data_source_comparison.csv').open()))
 urls=[(f"evidence/{r['source']}_{i}.html",u.strip()) for r in rows for i,u in enumerate(r['official_evidence'].split('|'))]
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as e:list(e.map(lambda x:fetch(*x,limit=5_000_000),urls))
