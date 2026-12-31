from pathlib import Path
import json
from google.cloud import bigquery

root = Path('activity_timing_20260918')
plan = json.loads((root / 'COST_DRYRUN.json').read_text())
assert plan['status'] == 'dry_run_only_no_billable_query'
cap = 3_200_000_000_000
assert plan['estimated_bytes'] <= cap
sql = (root / 'blocks_3h_dryrun.sql').read_text()
client = bigquery.Client(project='wb-cutting-kale-6398')
config = bigquery.QueryJobConfig(maximum_bytes_billed=cap, use_query_cache=False, labels={'study':'sleep_timing_20260918'})
job = client.query(sql, job_config=config)
print('JOB_ID', job.job_id, flush=True)
try:
    result = job.result()
finally:
    job.reload()
    metadata = {'job_id':job.job_id, 'state':job.state, 'error_result':job.error_result, 'total_bytes_processed':job.total_bytes_processed, 'total_bytes_billed':job.total_bytes_billed, 'maximum_bytes_billed':cap}
    (root / 'EXTRACTION_JOB_INTERNAL_ONLY.json').write_text(json.dumps(metadata, indent=2, default=str))
print('BILLED_BYTES', job.total_bytes_billed, flush=True)
df = result.to_dataframe(create_bqstorage_client=False)
assert df.window_id.is_unique and len(df) > 0
out = root / 'blocks_3h_INTERNAL_ONLY.parquet'
df.to_parquet(out, index=False)
print('ROWS', len(df), 'OUTPUT', out, flush=True)
