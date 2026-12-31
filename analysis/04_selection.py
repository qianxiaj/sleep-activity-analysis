from pathlib import Path
import json
import numpy as np
import pandas as pd
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228'
x=pd.read_parquet(r/'activity_timing_20260918/timing_prepared_INTERNAL_ONLY.parquet')
e=[f'employment_{v}' for v in range(1585953,1585961)]
x['sex_model']=x.sex_at_birth_concept_id.where(x.sex_at_birth_concept_id.isin([45880669,45878463,46273637,1585849]))
x['education_model']=x.education_level.where(x.education_level.gt(4),1).where(x.education_level.notna())
x['age_midpoint']=(x.age_years_lower+x.age_years_upper)/2
needed=['sex_model','education_model','income_level','age_midpoint','mean_tst','timing_contrast_steps','safety','walking_support']+e
z=x.dropna(subset=needed);included=set(z.person_id)
p=x.drop_duplicates('person_id').copy()
labels=pd.read_csv(r/'covariate_audit_20260916/observed_answer_labels.csv')
sexlabels=labels[labels.concept_id.isin([45880669,45878463,46273637,1585849])][['concept_id','concept_name']].drop_duplicates().to_dict('records')
female_ids=labels.loc[labels.concept_name.str.lower().str.split(':').str[-1].str.strip().eq('female'),'concept_id'].tolist()
p['female']=p.sex_at_birth_concept_id.isin(female_ids).where(p.sex_model.notna())
p['college_or_higher']=p.education_level.ge(7).where(p.education_level.notna())
p['high_safety']=p.safety.eq(4)
p['mean_pairs']=p.person_id.map(x.groupby('person_id').size())
def summary(a):
 out={'adults':len(a)}
 for v in ['age_midpoint','mean_tst','walking_support','safety','mean_pairs','female','college_or_higher','high_safety','income_level']:
  b=pd.to_numeric(a[v],errors='coerce').dropna().astype(float)
  out[v]={'n':int(len(b)),'mean':float(b.mean()),'sd':float(b.std())} if len(b)>=20 else {'suppressed':True}
 return out
selection={'included':summary(p[p.person_id.isin(included)]),'excluded_complete_case':summary(p[~p.person_id.isin(included)])}
def n(a):return {'adults':int(a.person_id.nunique()),'pairs_or_rows':int(len(a))}
c=pd.read_csv(r/'linked_cohort_agebounds_20260916T184138Z/candidate_cohort_INTERNAL_ONLY.csv')
w=pd.read_parquet(r/'full_activity_20260916T201908Z/all_window_features_INTERNAL_ONLY.parquet',columns=['person_id','window_id','definition','selected_primary','primary_sleep_range','valid_pair'])
a=w[w.definition.eq('typical')&w.selected_primary&w.primary_sleep_range]
v=a[a.valid_pair.fillna(False)]
repeated=pd.read_parquet(r/'full_activity_20260916T201908Z/typical_selected_primary_analytic_INTERNAL_ONLY.parquet',columns=['person_id'])
flow={'linked_adult_candidates':n(c),'eligible_primary_sleep_windows':n(a),'valid_coverage_pairs':n(v),'repeated_observation_eligible':n(repeated),'onset_concentration_and_DST_prepared':n(x),'complete_case_final':n(z)}
basecov=pd.read_parquet(r/'covariate_audit_20260916/baseline_covariates_INTERNAL_ONLY.parquet')
# Broader candidate comparison uses baseline covariates where available.
b=c[['person_id','safety','walking_support']].drop_duplicates('person_id').merge(basecov,on='person_id',how='left',validate='one_to_one',suffixes=('','_cov'))
for q in ['age_years_lower','age_years_upper']:
 if q not in b:b[q]=np.nan
b['age_midpoint']=(b.age_years_lower+b.age_years_upper)/2
b['female']=b.sex_at_birth_concept_id.isin(female_ids).where(b.sex_at_birth_concept_id.isin([45880669,45878463,46273637,1585849]))
b['college_or_higher']=b.education_level.ge(7).where(b.education_level.notna());b['high_safety']=b.safety.eq(4)
for q in ['mean_tst','mean_pairs']:
 b[q]=np.nan
selection['candidate_excluded']=summary(b[~b.person_id.isin(included)])
result={'flow':flow,'selection':selection,'sex_labels':sexlabels,'year_counts':z.sleep_offset.dt.year.value_counts().sort_index().to_dict(),'waso_missing_pairs':int(z.wake_after_sleep_onset.isna().sum()),'coverage95_pairs_before_reeligibility':int(z.observed_minutes.ge(684).sum()),'candidate_covariate_columns':basecov.columns.tolist()}
(o/'selection_results.json').write_text(json.dumps(result,indent=2,default=str))
(o/'selection_results.txt').write_text(json.dumps(result,indent=2,default=str))
print('SELECTION AUDIT COMPLETE',flush=True)
