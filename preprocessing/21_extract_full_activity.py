from pathlib import Path
import json,math
from google.cloud import bigquery,bigquery_storage
import pyarrow.parquet as pq
out=sorted(Path('.').glob('full_activity_*'))[-1]
client=bigquery.Client(project='wb-cutting-kale-6398');reader=bigquery_storage.BigQueryReadClient()
plan=json.loads((out/'ACTIVITY_COST_PLAN.json').read_text())
assert sum(r['estimated_usd'] for r in plan)<=75,'Activity queries exceed $75 stage allowance'
seen={}
for p in Path('.').glob('*/query_usage.json'):
 for r in json.loads(p.read_text()):
  if r.get('job_id'):seen[r['job_id']]=r.get('billed_bytes') or 0
prior_usd=sum(seen.values())/1024**4*6.25
assert prior_usd+sum(r['estimated_usd'] for r in plan)<=90,'Reserve $10 of total budget for app compute'
ledger=[]
for item in plan:
 name=item['name'];sql=(out/(name+'.sql')).read_text()
 job_id='sleep_'+out.name+'_'+name
 try:job=client.get_job(job_id,location='us-central1')
 except Exception as e:
  from google.api_core.exceptions import NotFound
  if not isinstance(e,NotFound):raise
  dry=client.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
  n=dry.total_bytes_processed or 0
  assert n<=item['estimated_bytes']*1.01+1024**3,'Cost changed; review required'
  cap=math.ceil(n/1024**3)*1024**3
  job=client.query(sql,job_id=job_id,location='us-central1',job_config=bigquery.QueryJobConfig(maximum_bytes_billed=cap))
 (out/(name+'_job_id.txt')).write_text(job.job_id)
 print('Query submitted:',name,job.job_id,flush=True)
 result=job.result();writer=None;count=0
 try:
  for batch in result.to_arrow_iterable(bqstorage_client=reader,max_stream_count=1):
   if writer is None:writer=pq.ParquetWriter(out/(name+'_window_features_INTERNAL_ONLY.parquet'),batch.schema,compression='zstd')
   writer.write_batch(batch);count+=batch.num_rows
 finally:
  if writer:writer.close()
 ledger.append(dict(name=name,job_id=job.job_id,estimated_bytes=item['estimated_bytes'],billed_bytes=job.total_bytes_billed,rows=count))
 (out/'query_usage.json').write_text(json.dumps(ledger,indent=2))
 print('Saved window features:',name,flush=True)
(out/'ACTIVITY_COMPLETE.txt').write_text('Window features saved; no association model fitted.')
