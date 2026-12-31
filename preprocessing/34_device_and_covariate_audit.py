from pathlib import Path
import json
import pandas as pd
import pyarrow.parquet as pq
from google.cloud import bigquery,bigquery_storage
out=Path('device_timing_audit_20260916');out.mkdir(exist_ok=True)
CDR='wb-silky-artichoke-2408.C2025Q4R6';bt=chr(96);c=bigquery.Client(project='wb-cutting-kale-6398')
cohort=Path('06b_linked_cohort_agebounds.py').read_text().split('sql=f"""',1)[1].split('"""',1)[0].format(CDR=CDR)
sql=f"""WITH cohort AS ({cohort}) SELECT d.person_id,d.device_date,LOWER(TRIM(d.device_type)) AS device_type,
COUNT(DISTINCT d.device_id) AS device_count,COUNT(DISTINCT d.device_version) AS version_count,
MIN(d.device_version) AS version_min,MAX(d.device_version) AS version_max,
MIN(d.src_id) AS source_min,MAX(d.src_id) AS source_max,
MAX(d.last_sync_time) AS most_recent_sync
FROM cohort c JOIN {bt}{CDR}.device{bt} d USING(person_id)
WHERE d.device_date>c.index_date AND d.device_date<=DATE_ADD(c.index_date,INTERVAL 90 DAY)
GROUP BY 1,2,3"""
dry=c.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False));n=dry.total_bytes_processed or 0
assert n<=100*1024**3,'Device audit cost limit exceeded'
(out/'device_day.sql').write_text(sql);job=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=100*1024**3));result=job.result();writer=None
try:
 for batch in result.to_arrow_iterable(bqstorage_client=bigquery_storage.BigQueryReadClient(),max_stream_count=1):
  if writer is None:writer=pq.ParquetWriter(out/'device_day_INTERNAL_ONLY.parquet',batch.schema,compression='zstd')
  writer.write_batch(batch)
finally:
 if writer:writer.close()
(out/'query_usage.json').write_text(json.dumps([{'job_id':job.job_id,'estimated_bytes':n,'billed_bytes':job.total_bytes_billed}],indent=2))
a=pd.read_csv('covariate_audit_20260916/covariate_response_audit_INTERNAL_ONLY.csv');a=a[a.valid.astype(str).str.lower().eq('true')]
summary=[]
for name,g in a.groupby('covariate'):
 n=len(g);summary.append({'covariate':name,'median_days_before_index':float(g.days_before_index.median()),'q25_days':float(g.days_before_index.quantile(.25)),'q75_days':float(g.days_before_index.quantile(.75)),'percent_more_than_365_days_old':round(100*g.days_before_index.gt(365).mean(),1),'percent_more_than_730_days_old':round(100*g.days_before_index.gt(730).mean(),1)})
(out/'COVARIATE_STALENESS_SUMMARY.json').write_text(json.dumps(summary,indent=2))
d=pd.read_parquet(out/'device_day_INTERNAL_ONLY.parquet');groups=d.groupby('device_type',dropna=False).person_id.nunique()
public={str(k):int(v) for k,v in groups.items() if v>=20};(out/'DEVICE_TYPE_SUMMARY.json').write_text(json.dumps(public,indent=2))
print('Covariate staleness:',json.dumps(summary),flush=True)
print('Device-type adult counts (overlapping; small categories omitted):',json.dumps(public),flush=True)
