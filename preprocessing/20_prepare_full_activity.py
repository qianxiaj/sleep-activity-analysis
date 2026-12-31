from pathlib import Path
from datetime import datetime,timezone,timedelta
import json
from bisect import bisect_left
import pandas as pd
from google.cloud import bigquery
root=Path.cwd();inp=sorted(root.glob('full_sleep_reconstruction_*'))[-1]
assert (inp/'COMPLETE.txt').exists(),'Sleep reconstruction must complete first'
out=root/('full_activity_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()
cohort=pd.read_csv(sorted(root.glob('linked_cohort_agebounds_*/candidate_cohort_INTERNAL_ONLY.csv'))[-1])
cohort['index_date']=pd.to_datetime(cohort.index_date)
bad=pd.read_csv(inp/'all_excluded_dates_INTERNAL_ONLY.csv');bad.sleep_date=pd.to_datetime(bad.sleep_date).dt.date
badmap=bad.groupby('person_id').sleep_date.apply(set).to_dict()
frames=[]
for definition,filename in [('typical','typical_sleep_metrics_INTERNAL_ONLY.csv'),('default','fitbit_main_metrics_INTERNAL_ONLY.csv')]:
 d=pd.read_csv(inp/filename).merge(cohort,on='person_id',validate='many_to_one')
 for c in ['sleep_onset','sleep_offset']:d[c]=pd.to_datetime(d[c],utc=True).dt.tz_localize(None)
 d['span_hours']=(d.sleep_offset-d.sleep_onset).dt.total_seconds()/3600
 d=d[d.internal_valid.astype(str).str.lower().eq('true') & d.total_sleep_time.between(120,960) & d.span_hours.gt(0)&d.span_hours.le(16)].copy()
 d['window_start']=d.sleep_offset.dt.ceil('min');d['window_end']=d.window_start+pd.Timedelta(hours=12)
 d=d[(d.sleep_onset>=d.index_date+pd.Timedelta(days=1))&(d.sleep_offset<d.index_date+pd.Timedelta(days=91))].copy()
 keep=[]
 for r in d.itertuples():
  lo=(r.sleep_onset-pd.Timedelta(days=1)).date();hi=(r.sleep_offset+pd.Timedelta(days=1)).date()
  keep.append(not any(lo<=day<=hi for day in badmap.get(r.person_id,set())))
 d=d.loc[keep].copy();d['definition']=definition
 d['primary_sleep_range']=d.total_sleep_time.between(180,840)
 d['primary_wake_schedule']=d.sleep_offset.dt.hour.between(3,11)
 # Save every broad-quality sleep episode for exposure references and sensitivity choices.
 d.to_parquet(out/(definition+'_sleep_reference_INTERNAL_ONLY.parquet'),index=False)
 d=d[d.window_end<d.index_date+pd.Timedelta(days=91)].copy()
 d=d.sort_values(['person_id','total_sleep_time','sleep_offset'],ascending=[True,False,True])
 d['_start_ns']=d.window_start.astype('int64');d['_end_ns']=d.window_end.astype('int64')
 rules={'selected_primary':d.primary_sleep_range & d.primary_wake_schedule,'selected_all_schedules':d.primary_sleep_range,'selected_wide_duration':d.primary_wake_schedule}
 for flag,mask in rules.items():
  chosen=[]
  for pid,g in d.loc[mask].groupby('person_id',sort=False):
   starts=[];ends=[]
   for i,a,b in zip(g.index,g['_start_ns'],g['_end_ns']):
    pos=bisect_left(starts,a)
    if (pos>0 and ends[pos-1]>a) or (pos<len(starts) and starts[pos]<b):continue
    starts.insert(pos,a);ends.insert(pos,b);chosen.append(i)
  d[flag]=d.index.isin(chosen)
 frames.append(d.loc[d[list(rules)].any(axis=1)])
w=pd.concat(frames,ignore_index=True);w['window_id']=range(1,len(w)+1)
w.to_parquet(out/'analysis_windows_INTERNAL_ONLY.parquet',index=False)
client=bigquery.Client(project='wb-cutting-kale-6398')
dataset_id=client.project+'.Sleep_Study_Analysissleep_study_analysis_20260916'
ds=bigquery.Dataset(dataset_id);ds.location='us-central1';ds.default_table_expiration_ms=30*24*3600*1000
managed=client.get_dataset(dataset_id)
assert managed.location.lower()=='us-central1'
# Managed dataset-wide settings are controlled by Workbench; set expiry per table.
table_id=dataset_id+'.windows_'+out.name.removeprefix('full_activity_').lower()
stage=w[['person_id','window_id','window_start','window_end']].copy()
stage['wake_exact']=pd.to_datetime(w.sleep_offset)
stage['end_exact']=stage.wake_exact+pd.Timedelta(hours=12)
config=bigquery.LoadJobConfig(schema=[bigquery.SchemaField('person_id','INTEGER'),bigquery.SchemaField('window_id','INTEGER'),bigquery.SchemaField('window_start','DATETIME'),bigquery.SchemaField('window_end','DATETIME'),bigquery.SchemaField('wake_exact','DATETIME'),bigquery.SchemaField('end_exact','DATETIME')],write_disposition='WRITE_EMPTY',clustering_fields=['person_id'])
client.load_table_from_dataframe(stage,table_id,job_config=config).result()
table=client.get_table(table_id);table.expires=datetime.now(timezone.utc)+timedelta(days=30)
client.update_table(table,['expires'])
CDR='wb-silky-artichoke-2408.C2025Q4R6'
sqls={}
bt=chr(96)
def overlap(minute,start,end):
 return f"GREATEST(0,DATETIME_DIFF(LEAST(DATETIME_ADD({minute},INTERVAL 1 MINUTE),{end}),GREATEST({minute},{start}),MICROSECOND))/60000000.0"
hr_weight=overlap('m.minute','w.wake_exact','w.end_exact')
blocks=[]
for i in range(4):
 weight=overlap('m.minute',f'DATETIME_ADD(w.wake_exact,INTERVAL {3*i} HOUR)',f'DATETIME_ADD(w.wake_exact,INTERVAL {3*(i+1)} HOUR)')
 blocks.append(f'SUM({weight}) AS block{i+1}')
sqls['heart_rate']=f"""WITH minutes AS (
SELECT w.window_id,DATETIME_TRUNC(h.datetime,MINUTE) AS minute,MIN(h.src_id) AS source_min,MAX(h.src_id) AS source_max
FROM {bt}{table_id}{bt} w JOIN {bt}{CDR}.heart_rate_intraday{bt} h ON w.person_id=h.person_id
AND h.datetime>=DATETIME_TRUNC(w.wake_exact,MINUTE) AND h.datetime<w.window_end AND h.heart_rate_value>0
GROUP BY w.window_id,minute)
SELECT w.window_id,COALESCE(SUM({hr_weight}),0) AS observed_minutes,
{','.join(blocks)},COUNTIF(m.minute>=w.window_start AND m.minute<w.window_end) AS observed_minutes_rounded,
MIN(m.source_min) AS hr_source_min,MAX(m.source_max) AS hr_source_max
FROM {bt}{table_id}{bt} w LEFT JOIN minutes m USING(window_id) GROUP BY w.window_id"""
step_weight=overlap('s.datetime','w.wake_exact','w.end_exact')
sqls['steps']=f"""SELECT w.window_id,COUNT(s.datetime) AS step_rows,COUNT(DISTINCT s.datetime) AS step_timestamps,
COUNT(DISTINCT DATETIME_TRUNC(s.datetime,MINUTE)) AS step_minutes,
COALESCE(SUM({step_weight}),0) AS step_covered_minutes,
COUNTIF(s.steps<0) AS negative_steps,COUNTIF(s.datetime IS NOT NULL AND s.steps IS NULL) AS missing_values,
COUNTIF(s.steps=0) AS zero_rows,SUM(s.steps*({step_weight})) AS weighted_step_sum,
SUM(IF(s.datetime>=w.window_start AND s.datetime<w.window_end,s.steps,NULL)) AS rounded_step_sum,
COUNT(DISTINCT s.src_id) AS step_source_count,COUNTIF(EXTRACT(SECOND FROM s.datetime)!=0 OR EXTRACT(MICROSECOND FROM s.datetime)!=0) AS nonminute_timestamps
FROM {bt}{table_id}{bt} w LEFT JOIN {bt}{CDR}.steps_intraday{bt} s ON w.person_id=s.person_id
AND s.datetime>=DATETIME_TRUNC(w.wake_exact,MINUTE) AND s.datetime<w.window_end GROUP BY w.window_id"""
plan=[]
for name,sql in sqls.items():
 (out/(name+'.sql')).write_text(sql)
 dry=client.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
 n=dry.total_bytes_processed or 0;plan.append(dict(name=name,estimated_bytes=n,estimated_usd=n/1024**4*6.25))
(out/'ACTIVITY_COST_PLAN.json').write_text(json.dumps(plan,indent=2))
(out/'PROVENANCE.json').write_text(json.dumps({'sleep_input':str(inp),'windows_table':table_id,'table_expiration_days':30,'budget_total_usd':100,'activity_stage_query_cap_usd':75,'status':'prepared_not_executed'},indent=2))
print('ACTIVITY QUERY PLAN:',json.dumps(plan),flush=True)
print('SAVED:',out,flush=True)
