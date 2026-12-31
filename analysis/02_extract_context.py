from pathlib import Path
import json,sys
import pandas as pd
from google.cloud import bigquery
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228'
c=bigquery.Client(project='wb-cutting-kale-6398')
stage='wb-cutting-kale-6398.Sleep_Study_Analysissleep_study_analysis_20260916.revision_20261228_days'
x=pd.read_parquet(r/'activity_timing_20260918/timing_prepared_INTERNAL_ONLY.parquet',columns=['person_id','sleep_offset'])
x['wake_date']=pd.to_datetime(x.sleep_offset).dt.date
keys=x[['person_id','wake_date']].drop_duplicates()
c.load_table_from_dataframe(keys,stage,job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE')).result()
t=c.get_table(stage);t.expires=pd.Timestamp.now(tz='UTC').to_pydatetime()+pd.Timedelta(days=7);c.update_table(t,['expires'])
q1='''SELECT k.person_id,k.wake_date,COUNT(a.steps) source_rows,COUNT(DISTINCT a.steps) distinct_values,MIN(a.steps) previous_day_steps FROM ~STAGE~ k LEFT JOIN ~wb-silky-artichoke-2408.C2025Q4R6.activity_summary~ a ON k.person_id=a.person_id AND a.date=DATE_SUB(k.wake_date,INTERVAL 1 DAY) GROUP BY 1,2'''.replace('~',chr(96)).replace('STAGE',stage)
q2='''WITH minute AS (SELECT k.person_id,k.wake_date,s.datetime,MIN(s.steps) steps,COUNT(*) n,COUNT(DISTINCT s.steps) distinct_values FROM ~STAGE~ k JOIN ~wb-silky-artichoke-2408.C2025Q4R6.steps_intraday~ s ON k.person_id=s.person_id AND DATE(s.datetime)=k.wake_date AND EXTRACT(HOUR FROM s.datetime)>=12 AND EXTRACT(HOUR FROM s.datetime)<15 GROUP BY 1,2,3) SELECT person_id,wake_date,EXTRACT(HOUR FROM datetime) hour,COUNT(*) minutes,COUNTIF(n!=1 OR distinct_values!=1 OR steps<0 OR steps IS NULL OR EXTRACT(SECOND FROM datetime)!=0) bad_minutes,SUM(steps) steps FROM minute GROUP BY 1,2,3'''.replace('~',chr(96)).replace('STAGE',stage)
plans={}
for label,sql in [('previous_day',q1),('clock_noon',q2)]:
 (o/'code'/(label+'.sql')).write_text(sql)
 dry=c.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
 plans[label]={'bytes':dry.total_bytes_processed,'estimated_usd_at_6_25_per_TiB':dry.total_bytes_processed/1024**4*6.25}
 if '--run-daily' in sys.argv and label=='previous_day':
  job=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=10*1024**3))
  data=job.result().to_dataframe(create_bqstorage_client=False);data.to_parquet(o/(label+'_INTERNAL_ONLY.parquet'),index=False)
  plans[label]['billed_bytes']=job.total_bytes_billed;plans[label]['rows']=len(data)
 # Fixed-clock execution intentionally omitted: user declined this extraction.
(o/'extraction_costs.json').write_text(json.dumps(plans,indent=2));print(plans,flush=True)
