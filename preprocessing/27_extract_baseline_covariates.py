from pathlib import Path
import csv,json
from google.cloud import bigquery
c=bigquery.Client(project='wb-cutting-kale-6398');CDR='wb-silky-artichoke-2408.C2025Q4R6';bt=chr(96)
out=Path('covariate_audit_20260916');out.mkdir(exist_ok=True)
cohort=Path('06b_linked_cohort_agebounds.py').read_text().split('sql=f"""',1)[1].split('"""',1)[0].format(CDR=CDR)
queries={
'demographics_INTERNAL_ONLY':f"WITH cohort AS ({cohort}) SELECT c.person_id,c.index_date,p.year_of_birth,p.sex_at_birth_concept_id,p.race_concept_id,p.ethnicity_concept_id FROM cohort c JOIN {bt}{CDR}.person{bt} p USING(person_id)",
'baseline_responses_INTERNAL_ONLY':f"""WITH cohort AS ({cohort}), matched AS (
SELECT c.person_id,c.index_date,o.observation_datetime,o.questionnaire_response_id,o.observation_source_concept_id AS question_id,o.value_source_concept_id AS answer_id
FROM cohort c JOIN {bt}{CDR}.observation{bt} o USING(person_id)
WHERE o.observation_source_concept_id IN (1585952,1585940,1585375) AND DATE(o.observation_datetime)<=c.index_date)
SELECT DISTINCT * FROM matched QUALIFY DENSE_RANK() OVER(PARTITION BY person_id,question_id ORDER BY observation_datetime DESC)=1""",
'education_answer_concepts':f"SELECT concept_id,concept_name FROM {bt}{CDR}.concept{bt} WHERE concept_id BETWEEN 1585940 AND 1585950 ORDER BY concept_id"
}
ledger=[]
for name,sql in queries.items():
 dry=c.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False));n=dry.total_bytes_processed or 0
 assert n<=100*1024**3,'Covariate query exceeds ~$0.61 limit'
 (out/(name+'.sql')).write_text(sql)
 job=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=100*1024**3));result=job.result()
 with (out/(name+'.csv')).open('w') as f:
  w=csv.writer(f);w.writerow([x.name for x in result.schema]);w.writerows(tuple(r) for r in result)
 ledger.append({'name':name,'job_id':job.job_id,'estimated_bytes':n,'billed_bytes':job.total_bytes_billed})
 (out/'baseline_query_usage.json').write_text(json.dumps(ledger,indent=2))
 print('Saved:',name,flush=True)
