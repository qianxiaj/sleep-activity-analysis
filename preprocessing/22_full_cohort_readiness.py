from pathlib import Path
import json
import numpy as np
import pandas as pd
out=sorted(Path('.').glob('full_activity_*'))[-1]
assert (out/'ACTIVITY_COMPLETE.txt').exists()
w=pd.read_parquet(out/'analysis_windows_INTERNAL_ONLY.parquet')
for name in ['heart_rate','steps']:
 w=w.merge(pd.read_parquet(out/(name+'_window_features_INTERNAL_ONLY.parquet')),on='window_id',validate='one_to_one')
w['hr_valid']=w.observed_minutes.ge(648)&w[['block1','block2','block3','block4']].ge(135).all(axis=1)
w['steps_valid']=w.step_covered_minutes.sub(720).abs().lt(1e-6)&w.step_rows.eq(w.step_timestamps)&w.step_rows.eq(w.step_minutes)&w.negative_steps.eq(0)&w.missing_values.eq(0)&w.nonminute_timestamps.eq(0)
w['valid_pair']=w.hr_valid&w.steps_valid
w['steps_12h']=w.weighted_step_sum.where(w.valid_pair)
w['wake_date']=pd.to_datetime(w.sleep_offset).dt.normalize();w['weekend']=w.wake_date.dt.dayofweek.ge(5)
w.to_parquet(out/'all_window_features_INTERNAL_ONLY.parquet',index=False)
reports=[];support=[]
sup=lambda n:int(n) if n>=20 else '<20'
for definition in ['typical','default']:
 refs=pd.read_parquet(out/(definition+'_sleep_reference_INTERNAL_ONLY.parquet'))
 refs=refs[refs.primary_sleep_range].copy()
 refs['onset_hour']=pd.to_datetime(refs.sleep_onset).dt.hour+pd.to_datetime(refs.sleep_onset).dt.minute/60+pd.to_datetime(refs.sleep_onset).dt.second/3600
 refs['onset_sin']=np.sin(refs.onset_hour*2*np.pi/24);refs['onset_cos']=np.cos(refs.onset_hour*2*np.pi/24)
 person=refs.groupby('person_id').agg(mean_tst=('total_sleep_time','mean'),onset_sin=('onset_sin','mean'),onset_cos=('onset_cos','mean'),reference_n=('person_id','size'))
 person['onset_mean_hour']=np.arctan2(person.onset_sin,person.onset_cos)*24/(2*np.pi)%24
 person['onset_concentration']=np.hypot(person.onset_sin,person.onset_cos)
 for rule in ['selected_primary','selected_all_schedules','selected_wide_duration']:
  candidates=w[(w.definition==definition)&w[rule]]
  d=candidates[candidates.valid_pair].copy()
  eligibility=d.groupby('person_id').agg(n=('window_id','size'),first=('wake_date','min'),last=('wake_date','max'),weekends=('weekend','sum'))
  eligibility['span_days']=(eligibility['last']-eligibility['first']).dt.days+1
  good=eligibility.index[eligibility.n.ge(30)&eligibility.span_days.ge(30)&eligibility.weekends.ge(4)]
  d=d[d.person_id.isin(good)].merge(person,on='person_id',validate='many_to_one')
  d['tst_deviation_hours']=(d.total_sleep_time-d.mean_tst)/60
  onset=pd.to_datetime(d.sleep_onset);hours=onset.dt.hour+onset.dt.minute/60+onset.dt.second/3600
  d['onset_deviation_hours']=(hours-d.onset_mean_hour+12)%24-12
  d['participant_weight']=1/d.groupby('person_id').person_id.transform('size')
  d.to_parquet(out/(definition+'_'+rule+'_analytic_INTERNAL_ONLY.parquet'),index=False)
  row={'definition':definition,'rule':rule,'candidate_windows':sup(len(candidates)),'recording_valid_windows':sup(int(candidates.valid_pair.sum())),'eligible_adults':sup(len(good)),'final_pairs':sup(len(d))}
  if len(good)>=20:
   p=d.drop_duplicates('person_id');row['median_pairs_per_adult']=float(d.groupby('person_id').size().median())
   row['safety_IQR']=list(p.safety.quantile([.25,.75]).astype(float));row['walking_support_IQR']=list(p.walking_support.quantile([.25,.75]).astype(float))
   for modifier in ['safety','walking_support']:
    q=p[modifier].quantile([.25,.75]);groups={'lower_quartile':p.loc[p[modifier]<=q.iloc[0],'person_id'],'upper_quartile':p.loc[p[modifier]>=q.iloc[1],'person_id']}
    for label,persons in groups.items():
     subset=d[d.person_id.isin(persons)]
     # Count distinct adults supporting a neighborhood of each planned contrast.
     counts=[subset.loc[subset.tst_deviation_hours.between(v-.25,v+.25),'person_id'].nunique() for v in [-1,0]]
     support.append({'definition':definition,'rule':rule,'modifier':modifier,'group':label,'adults_near_minus_1h':sup(counts[0]),'adults_near_usual_sleep':sup(counts[1])})
  reports.append(row)
(out/'COHORT_READINESS_SUMMARY.json').write_text(json.dumps(reports,indent=2))
(out/'CONTRAST_SUPPORT_SUMMARY.json').write_text(json.dumps(support,indent=2))
(out/'READINESS_STATUS.md').write_text('''# Full-cohort processing status
Sleep reconstruction and activity-recording eligibility completed. Aggregate cohort/support summaries are saved beside this report; participant files remain internal.

This does not establish model readiness. Remaining review: source clock alignment and DST handling; age boundary sensitivity; covariate definitions and missingness; spline support and numerical conditioning; design-based precision simulations; final frozen analysis specification. No association model has been fitted.

The 12-hour step outcome requires unique minute-aligned records spanning 720 minutes (partial boundary minutes weighted by overlap) with no invalid values, plus at least 90% heart-rate minute coverage and 75% in each 3-hour block. Missing steps were not set to zero. Sleep references use eligible sleep episodes regardless of activity availability. The broad-duration sensitivity currently uses the primary 3–14-hour sleep reference and must be explicitly confirmed before inference.
''')
print('COHORT READINESS SUMMARIES SAVED:',out,flush=True)
