from pathlib import Path
from datetime import datetime
from google.cloud import bigquery,bigquery_storage
import pyarrow.parquet as pq
import json,time
client=bigquery.Client(project='wb-cutting-kale-6398')
reader=bigquery_storage.BigQueryReadClient()
plan=sorted(Path('.').glob('full_cohort_plan_*'))[-1]
out=Path('full_sleep_input_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()
ledger=[]
for table,start in [('sleep_daily_summary_ext','sleep_start_time'),('sleep_level_short','start_datetime'),('sleep_level','start_datetime')]:
 sql=(plan/(table+'.sql')).read_text()+f' ORDER BY s.person_id,s.{start}'
 dry=client.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
 n=dry.total_bytes_processed or 0
 if n>100*1024**3 or sum(x['estimated_bytes'] for x in ledger)+n>200*1024**3: raise RuntimeError('Sleep extraction cost limit exceeded')
 (out/(table+'.sql')).write_text(sql)
 print('Starting',table,'estimated GiB',round(n/1024**3,2),flush=True)
 job=client.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=100*1024**3))
 result=job.result(); writer=None;count=0;last=time.monotonic()
 try:
  for batch in result.to_arrow_iterable(bqstorage_client=reader,max_stream_count=1):
   if writer is None: writer=pq.ParquetWriter(out/(table+'_INTERNAL_ONLY.parquet'),batch.schema,compression='zstd')
   writer.write_batch(batch);count+=batch.num_rows
   if time.monotonic()-last>30: print(table,'rows saved',count,flush=True);last=time.monotonic()
 finally:
  if writer: writer.close()
 ledger.append(dict(name=table,job_id=job.job_id,estimated_bytes=n,billed_bytes=job.total_bytes_billed,rows=count))
 (out/'query_usage.json').write_text(json.dumps(ledger,indent=2))
 print('Completed',table,'rows',count,flush=True)
print('FULL SLEEP INPUTS SAVED:',out,flush=True)
