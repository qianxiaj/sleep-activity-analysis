from pathlib import Path
from datetime import datetime, timezone
import csv, json
from google.cloud import bigquery
CDR = 'wb-silky-artichoke-2408.C2025Q4R6'
client = bigquery.Client(project='wb-cutting-kale-6398')
limit = 10 * 1024**3
out = Path('schema_audit_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
out.mkdir(exist_ok=False)
ledger = []
def query(name, sql):
    dry = client.query(sql, job_config=bigquery.QueryJobConfig(dry_run=True, use_query_cache=False))
    estimate = dry.total_bytes_processed or 0
    if estimate > limit or sum(x['estimated_bytes'] for x in ledger) + estimate > 30 * 1024**3:
        raise RuntimeError('Query byte limit exceeded')
    (out / (name + '.sql')).write_text(sql)
    job = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=limit))
    result = job.result()
    rows = list(result)
    with (out / (name + '.csv')).open('w', newline='') as f:
        w = csv.writer(f)
        w.writerow([x.name for x in result.schema])
        w.writerows([list(r.values()) for r in rows])
    ledger.append(dict(name=name, job_id=job.job_id, estimated_bytes=estimate, billed_bytes=job.total_bytes_billed, cache_hit=job.cache_hit))
    (out / 'query_usage.json').write_text(json.dumps(ledger, indent=2))
    print(name, len(rows), 'metadata rows; billed bytes:', job.total_bytes_billed, flush=True)
    return rows
query('table_inventory', f'SELECT table_name, table_type FROM `{CDR}.INFORMATION_SCHEMA.TABLES` ORDER BY table_name')
columns = query('selected_columns', f"""SELECT table_name,column_name,data_type FROM `{CDR}.INFORMATION_SCHEMA.COLUMNS` WHERE table_name IN ('person','observation','survey_conduct','ds_survey','sleep_daily_summary','sleep_daily_summary_ext','sleep_level','sleep_level_short','steps_intraday','heart_rate_intraday','heart_rate_minute_level','device','activity_summary','wear_study') ORDER BY table_name,ordinal_position""")
concepts = query('neighborhood_concepts', f"""SELECT concept_id,concept_name,vocabulary_id,concept_code,standard_concept,invalid_reason FROM `{CDR}.concept` WHERE concept_id IN (40192414,40192492,40192436,40192440,40192437,40192431,40192410,40192422,40192527,40192478,40192514,1585845) ORDER BY concept_id""")
query('candidate_demographic_questions', f"""SELECT concept_id,concept_name,vocabulary_id,concept_code,standard_concept,invalid_reason FROM `{CDR}.concept` WHERE vocabulary_id='PPI' AND REGEXP_CONTAINS(LOWER(concept_name),r'education|employment|annual income|household income|sex at birth') ORDER BY concept_id""")
report = ['# Live v9 schema audit', CDR, 'Metadata and vocabulary only; no participant records selected.']
report += [f"{r['table_name']}.{r['column_name']}: {r['data_type']}" for r in columns]
report += [f"{r['concept_id']}: {r['concept_name']}" for r in concepts]
(out / 'AUDIT_REPORT.md').write_text('\n'.join(report))
print('AUDIT COMPLETE:', out, flush=True)
