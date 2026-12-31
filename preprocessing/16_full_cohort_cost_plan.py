from pathlib import Path
from datetime import datetime
from google.cloud import bigquery
import json
CDR='wb-silky-artichoke-2408.C2025Q4R6'
client=bigquery.Client(project='wb-cutting-kale-6398')
out=Path('full_cohort_plan_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()
cohort_sql=Path('06b_linked_cohort_agebounds.py').read_text().split('sql=f"""',1)[1].split('"""',1)[0].format(CDR=CDR)
specs=[('sleep_level','s.person_id,s.sleep_date,s.is_main_sleep,s.level,s.start_datetime,s.duration_in_min,s.src_id','start_datetime'),('sleep_level_short','s.person_id,s.sleep_log_id,s.sleep_date,s.is_main_sleep,s.level,s.start_datetime,s.duration_in_min,s.src_id','start_datetime'),('sleep_daily_summary_ext','s.person_id,s.sleep_log_id,s.sleep_date,s.is_main_sleep,s.sleep_start_time,s.sleep_end_time,s.total_minute_asleep,s.sleep_type,s.sleep_log_type,s.sleep_info_code,s.src_id','sleep_start_time'),('heart_rate_intraday','s.person_id,s.datetime,s.heart_rate_value,s.src_id','datetime'),('steps_intraday','s.person_id,s.datetime,s.steps,s.src_id','datetime')]
plan=[]
for table,fields,start in specs:
 sql=f"WITH cohort AS ({cohort_sql}) SELECT {fields} FROM `{CDR}.{table}` s JOIN cohort c USING(person_id) WHERE DATE(s.{start})>=DATE_SUB(c.index_date,INTERVAL 2 DAY) AND DATE(s.{start})<=DATE_ADD(c.index_date,INTERVAL 92 DAY)"
 (out/(table+'.sql')).write_text(sql)
 dry=client.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
 n=dry.total_bytes_processed or 0
 plan.append(dict(table=table,estimated_bytes=n,estimated_on_demand_usd_before_discounts=round(n/1024**4*6.25,4)))
 print(plan[-1],flush=True)
(out/'COST_PLAN.json').write_text(json.dumps(plan,indent=2))
seen={}
for p in Path('.').glob('*/query_usage.json'):
 for r in json.loads(p.read_text()): seen[r['job_id']]=r.get('billed_bytes') or 0
print('Previously logged query GiB:',round(sum(seen.values())/1024**3,2))
print('This is a query estimate, not actual cloud billing. VM, storage, failed-unlogged attempts and other projects excluded.')
print('Saved:',out)
