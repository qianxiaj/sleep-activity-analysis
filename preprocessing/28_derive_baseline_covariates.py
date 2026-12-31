from pathlib import Path
import json
import pandas as pd
from google.cloud import bigquery
out=Path('covariate_audit_20260916');d=pd.read_csv(out/'demographics_INTERNAL_ONLY.csv');r=pd.read_csv(out/'baseline_valid_responses_INTERNAL_ONLY.csv');r['index_date']=pd.to_datetime(r.index_date);r['observation_datetime']=pd.to_datetime(r.observation_datetime,utc=True)
d['index_date']=pd.to_datetime(d.index_date);d['age_years_upper']=d.index_date.dt.year-d.year_of_birth
d['age_years_lower']=d.age_years_upper-1
# The latest possible birthday is December 31 under birth-year generalization.
d.loc[(d.index_date.dt.month==12)&(d.index_date.dt.day==31),'age_years_lower']=d.age_years_upper
assert d.age_years_lower.ge(18).all()
rows=[];features={}
valid={1585952:set(range(1585953,1585961)),1585940:set(range(1585941,1585949)),1585375:set(range(1585376,1585385))}
names={1585952:'employment',1585940:'education',1585375:'income'}
for (pid,q),g in r.groupby(['person_id','question_id']):
 ans=set(g.answer_id.dropna().astype(int));allowed=valid[int(q)];name=names[int(q)]
 ambiguous=g.questionnaire_response_id.nunique(dropna=False)>1
 good=bool(ans) and ans.issubset(allowed) and not ambiguous and (q==1585952 or len(ans)==1)
 item={'person_id':pid,'covariate':name,'valid':good,'ambiguous_instance':ambiguous,'answer_codes':','.join(map(str,sorted(ans))),'days_before_index':(g.index_date.iloc[0]-g.observation_datetime.iloc[0].tz_localize(None).normalize()).days}
 rows.append(item)
 if good:
  f=features.setdefault(pid,{})
  if q==1585952:
   for code in allowed:f['employment_'+str(code)]=int(code in ans)
   f['employed_any']=int(bool(ans & {1585953,1585954}))
  elif q==1585940:f['education_level']=next(iter(ans))-1585940
  else:f['income_level']=next(iter(ans))-1585375
d=d.merge(pd.DataFrame.from_dict(features,orient='index').rename_axis('person_id').reset_index(),on='person_id',how='left',validate='one_to_one')
pd.DataFrame(rows).to_csv(out/'covariate_response_audit_INTERNAL_ONLY.csv',index=False)
d.to_parquet(out/'baseline_covariates_INTERNAL_ONLY.parquet',index=False)
summary={'population':'Candidate sleep-linked adults, not final analytic cohort','adults':len(d),'covariates':{}}
def sup(n):return int(n) if n>=20 else '<20'
for name,column in [('employment','employed_any'),('education','education_level'),('income','income_level')]:
 n=int(d[column].notna().sum());summary['covariates'][name]={'valid':sup(n),'missing_or_unresolved':sup(len(d)-n)}
(out/'BASELINE_MISSINGNESS_SUMMARY.json').write_text(json.dumps(summary,indent=2))
# Make all completed covariate query jobs visible to the shared budget guard.
ledger=json.loads((out/'query_usage.json').read_text())+json.loads((out/'baseline_query_usage.json').read_text())
ids=sorted(set(r.answer_id.dropna().astype(int))|set(d.sex_at_birth_concept_id.dropna().astype(int)))
bt=chr(96);c=bigquery.Client(project='wb-cutting-kale-6398')
sql=f"SELECT concept_id,concept_name FROM {bt}wb-silky-artichoke-2408.C2025Q4R6.concept{bt} WHERE concept_id IN ("+','.join(map(str,ids))+')'
j=c.query(sql,job_config=bigquery.QueryJobConfig(maximum_bytes_billed=1024**3));labels=pd.DataFrame([dict(x) for x in j.result()]);labels.to_csv(out/'observed_answer_labels.csv',index=False)
ledger.append({'job_id':j.job_id,'billed_bytes':j.total_bytes_billed});(out/'query_usage.json').write_text(json.dumps(ledger,indent=2))
print(json.dumps(summary,indent=2))
