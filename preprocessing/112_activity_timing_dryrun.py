from pathlib import Path
import json
from google.cloud import bigquery
root=Path('activity_timing_20260918'); root.mkdir(exist_ok=True)
source=Path('full_activity_20260916T201908Z/steps.sql').read_text().strip()
assert source.startswith('SELECT w.window_id,') and ' FROM ' in source and source.endswith('GROUP BY w.window_id')
tail=source[source.index('FROM '+chr(96)):]
cols=[]
for k in range(4):
    a=f'DATETIME_ADD(w.wake_exact, INTERVAL {3*k} HOUR)'
    b=f'DATETIME_ADD(w.wake_exact, INTERVAL {3*(k+1)} HOUR)'
    overlap=f'GREATEST(0.0,DATETIME_DIFF(LEAST(DATETIME_ADD(s.datetime,INTERVAL 1 MINUTE),{b}),GREATEST(s.datetime,{a}),MICROSECOND)/60000000.0)'
    cols.append(f'SUM(IF(s.datetime IS NOT NULL,{overlap},0.0)) AS block{k}_covered_minutes')
    cols.append(f'SUM(IF(s.steps IS NOT NULL,s.steps*{overlap},0.0)) AS block{k}_steps')
sql='SELECT w.window_id,'+','.join(cols)+' '+tail
(root/'blocks_3h_dryrun.sql').write_text(sql)
client=bigquery.Client(project='wb-cutting-kale-6398')
job=client.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False))
bytes_=int(job.total_bytes_processed or 0)
result={'estimated_bytes':bytes_,'estimated_usd_at_6_25_per_tib':bytes_/1024**4*6.25,'source_query':'full_activity_20260916T201908Z/steps.sql','status':'dry_run_only_no_billable_query'}
(root/'COST_DRYRUN.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))