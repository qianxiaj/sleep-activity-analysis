from pathlib import Path
from google.cloud import bigquery
import csv,json
out=Path('covariate_audit_20260916');CDR='wb-silky-artichoke-2408.C2025Q4R6';bt=chr(96)
cohort=Path('06b_linked_cohort_agebounds.py').read_text().split('sql=f"""',1)[1].split('"""',1)[0].format(CDR=CDR)
sql=f"""WITH cohort AS ({cohort}), occasions AS (
SELECT c.person_id,c.index_date,o.observation_datetime,o.questionnaire_response_id,o.observation_source_concept_id AS question_id,ARRAY_AGG(DISTINCT o.value_source_concept_id IGNORE NULLS) AS answers
FROM cohort c JOIN {bt}{CDR}.observation{bt} o USING(person_id)
WHERE o.observation_source_concept_id IN (1585952,1585940,1585375) AND DATE(o.observation_datetime)<=c.index_date
GROUP BY 1,2,3,4,5
HAVING COUNTIF(o.value_source_concept_id IS NULL)=0 AND LOGICAL_AND(
(o.observation_source_concept_id=1585952 AND o.value_source_concept_id BETWEEN 1585953 AND 1585960) OR
(o.observation_source_concept_id=1585940 AND o.value_source_concept_id BETWEEN 1585941 AND 1585948) OR
(o.observation_source_concept_id=1585375 AND o.value_source_concept_id BETWEEN 1585376 AND 1585384))
AND (question_id=1585952 OR COUNT(DISTINCT o.value_source_concept_id)=1)), latest AS (
SELECT * FROM occasions QUALIFY DENSE_RANK() OVER(PARTITION BY person_id,question_id ORDER BY observation_datetime DESC)=1)
SELECT * EXCEPT(answers),answer_id FROM latest,UNNEST(answers) answer_id"""
c=bigquery.Client(project='wb-cutting-kale-6398');dry=c.query(sql,job_config=bigquery.QueryJobConfig(dry_run=True,use_query_cache=False));assert (dry.total_bytes_processed or 0)<=100*1024**3
job=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=100*1024**3));result=job.result()
with (out/'baseline_valid_responses_INTERNAL_ONLY.csv').open('w') as f:
 w=csv.writer(f);w.writerow([x.name for x in result.schema]);w.writerows(tuple(r) for r in result)
(out/'latest_valid_responses.sql').write_text(sql)
ledger=json.loads((out/'query_usage.json').read_text());ledger.append({'job_id':job.job_id,'estimated_bytes':dry.total_bytes_processed,'billed_bytes':job.total_bytes_billed});(out/'query_usage.json').write_text(json.dumps(ledger,indent=2))
print('Latest valid baseline responses saved; latest-recorded source file retained.')
