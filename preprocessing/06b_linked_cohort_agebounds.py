from pathlib import Path
exec(compile(Path('01_schema_audit.py').read_text().split("query('table_inventory'")[0].replace("'schema_audit_'","'linked_cohort_agebounds_'"),'helpers','exec'))
sql=f"""WITH item AS (
SELECT o.person_id,o.questionnaire_response_id,s.survey_end_datetime,
o.observation_source_concept_id AS question,
ANY_VALUE(o.value_source_concept_id) AS answer,
COUNT(DISTINCT o.value_source_concept_id) AS na,
COUNTIF(o.value_source_concept_id IS NULL) AS null_answers
FROM `{CDR}.observation` o JOIN `{CDR}.survey_conduct` s
ON o.person_id=s.person_id AND o.questionnaire_response_id=s.survey_conduct_id
WHERE o.observation_source_concept_id IN (40192414,40192436,40192440,40192437)
AND (s.survey_concept_id=40192389 OR s.survey_source_concept_id=40192389)
GROUP BY 1,2,3,4
), complete AS (
SELECT person_id,questionnaire_response_id,DATE(survey_end_datetime) AS index_date,
MAX(IF(question=40192414,CASE answer WHEN 40192514 THEN 1 WHEN 40192478 THEN 2 WHEN 40192527 THEN 3 WHEN 40192422 THEN 4 END,NULL)) AS safety,
AVG(IF(question<>40192414,CASE answer WHEN 40192514 THEN 4 WHEN 40192478 THEN 3 WHEN 40192527 THEN 2 WHEN 40192422 THEN 1 END,NULL)) AS walking_support
FROM item GROUP BY 1,2,3
HAVING COUNT(*)=4 AND COUNTIF(na=1 AND null_answers=0 AND answer IN (40192514,40192478,40192527,40192422))=4
), adults AS (
SELECT c.* FROM complete c JOIN `{CDR}.person` p USING(person_id)
WHERE c.index_date>=DATE(p.year_of_birth+18,12,31)
AND DATE_ADD(c.index_date,INTERVAL 90 DAY)<=DATE '2025-01-01'
QUALIFY ROW_NUMBER() OVER(PARTITION BY person_id ORDER BY index_date,questionnaire_response_id)=1
), sleep_counts AS (
SELECT a.person_id,COUNT(DISTINCT s.sleep_date) AS sleep_dates
FROM adults a JOIN `{CDR}.sleep_daily_summary` s ON a.person_id=s.person_id
AND s.sleep_date>a.index_date AND s.sleep_date<=DATE_ADD(a.index_date,INTERVAL 90 DAY) GROUP BY 1
) SELECT a.*,s.sleep_dates FROM adults a JOIN sleep_counts s USING(person_id)
ORDER BY person_id"""
rows=query('candidate_cohort_INTERNAL_ONLY',sql)
print('Candidate cohort saved internally; not final activity-qualified cohort.')
quality=f"""WITH o AS (SELECT DISTINCT person_id,questionnaire_response_id,observation_datetime FROM `{CDR}.observation` WHERE observation_source_concept_id IN (40192414,40192436,40192440,40192437)), c AS (SELECT COUNTIF(o.observation_datetime=s.survey_end_datetime) AS exact_end_match,COUNTIF(o.observation_datetime<>s.survey_end_datetime) AS end_mismatch,COUNTIF(s.survey_end_datetime IS NULL) AS missing_end FROM o JOIN `{CDR}.survey_conduct` s ON o.person_id=s.person_id AND o.questionnaire_response_id=s.survey_conduct_id) SELECT IF(exact_end_match<20,'<20',CAST(exact_end_match AS STRING)) AS exact_end_match,IF(end_mismatch<20,'<20',CAST(end_mismatch AS STRING)) AS end_mismatch,IF(missing_end<20,'<20',CAST(missing_end AS STRING)) AS missing_end FROM c"""
for r in query('survey_end_alignment',quality): print(dict(r))
print('Saved:',out)
