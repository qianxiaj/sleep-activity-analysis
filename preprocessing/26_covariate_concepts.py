from pathlib import Path
import csv,json
from google.cloud import bigquery
c=bigquery.Client(project='wb-cutting-kale-6398');out=Path('covariate_audit_20260916');out.mkdir(exist_ok=True)
bt=chr(96)
sql=f"SELECT concept_id,concept_name FROM {bt}wb-silky-artichoke-2408.C2025Q4R6.concept{bt} WHERE vocabulary_id='PPI' AND (LOWER(concept_name) LIKE '%income%' OR LOWER(concept_name) LIKE '%education%' OR LOWER(concept_name) LIKE '%employment status%') ORDER BY concept_id"
j=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=1024**3));rs=list(j.result())
with (out/'concepts.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['concept_id','concept_name']);w.writerows((r.concept_id,r.concept_name) for r in rs)
(out/'query_usage.json').write_text(json.dumps([{'job_id':j.job_id,'billed_bytes':j.total_bytes_billed}],indent=2))
for r in rs:
 if 1585000<=r.concept_id<=1590000:print(r.concept_id,r.concept_name)
