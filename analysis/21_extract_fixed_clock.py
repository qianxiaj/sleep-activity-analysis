"""Extract the predeclared 12:00–15:00 recorded-clock sensitivity outcome.
Run only in the authorized Workbench. Participant records never leave it.
Reuse a completed cached extraction; persist the job ID before waiting so an
interruption can resume the same job without paying for a second query.
"""
from pathlib import Path
import json
import pandas as pd
from google.cloud import bigquery
from google.api_core.exceptions import NotFound
r=Path('/home/jupyter/Sleep Study'); o=r/'revision_20261228'
c=bigquery.Client(project='wb-cutting-kale-6398')
f=o/'clock_noon_INTERNAL_ONLY.parquet'; status=o/'fixed_clock_extraction_status.json'
cap=int(20/6.25*1024**4)
if f.exists():
    print('Cached fixed-clock extraction exists; no new query.',flush=True)
    raise SystemExit(0)
old=json.loads(status.read_text()) if status.exists() else {}
if old.get('job_id'):
    job=c.get_job(old['job_id'],location=old['location'])
    print('Resuming existing job',job.job_id,flush=True)
else:
    stage='wb-cutting-kale-6398.Sleep_Study_Analysissleep_study_analysis_20260916.revision_20261228_days'
    try: c.get_table(stage)
    except NotFound:
        x=pd.read_parquet(r/'activity_timing_20260918/timing_prepared_INTERNAL_ONLY.parquet',columns=['person_id','sleep_offset'])
        x['wake_date']=pd.to_datetime(x.sleep_offset).dt.date
        keys=x[['person_id','wake_date']].drop_duplicates()
        c.load_table_from_dataframe(keys,stage,job_config=bigquery.LoadJobConfig(write_disposition='WRITE_EMPTY')).result()
        table=c.get_table(stage);table.expires=(pd.Timestamp.now(tz='UTC')+pd.Timedelta(days=7)).to_pydatetime();c.update_table(table,['expires'])
    sql=(o/'code/clock_noon.sql').read_text()
    dry=c.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
    old={'dry_run_bytes':dry.total_bytes_processed,'estimated_usd_at_6_25_per_TiB':dry.total_bytes_processed/1024**4*6.25,'maximum_bytes_billed':cap,'window':'12:00 inclusive to 15:00 exclusive in recorded timestamp coordinates'}
    status.write_text(json.dumps(old,indent=2));print(old,flush=True)
    if dry.total_bytes_processed>cap:raise SystemExit('Query exceeds $20 scan cap; not executed.')
    job=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=cap,labels={'analysis':'sleep_fixed_clock_revision'}))
    old.update(job_id=job.job_id,location=job.location)
    status.write_text(json.dumps(old,indent=2));print('Submitted',job.job_id,flush=True)
data=job.result().to_dataframe(create_bqstorage_client=False)
assert not data.duplicated(['person_id','wake_date','hour']).any()
assert data.hour.isin([12,13,14]).all()
data.to_parquet(f,index=False)
old.update(state=job.state,total_bytes_billed=job.total_bytes_billed,hourly_rows=len(data),completed=True)
status.write_text(json.dumps(old,indent=2));print('COMPLETE',json.dumps(old),flush=True)
