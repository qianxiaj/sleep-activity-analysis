from pathlib import Path
import calendar,json
import numpy as np,pandas as pd
out=sorted(Path('.').glob('full_activity_*'))[-1]
d=pd.read_parquet(out/'typical_selected_primary_analytic_INTERNAL_ONLY.parquet')
cov=pd.read_parquet('covariate_audit_20260916/baseline_covariates_INTERNAL_ONLY.parquet').drop(columns='index_date')
d=d.merge(cov,on='person_id',how='left',validate='many_to_one')
a=pd.read_csv('covariate_audit_20260916/covariate_response_audit_INTERNAL_ONLY.csv')
a=a[a.valid.astype(str).str.lower().eq('true')]
wide=a.pivot(index='person_id',columns='covariate',values='days_before_index').add_suffix('_age_days').reset_index()
d=d.merge(wide,on='person_id',how='left',validate='many_to_one')
d['recent_employment']=d.employment_age_days.le(365)
d['recent_all_three_covariates']=d[['employment_age_days','education_age_days','income_age_days']].le(365).all(axis=1)
v=pd.read_parquet('device_timing_audit_20260916/device_day_INTERNAL_ONLY.parquet');v=v[v.device_type.eq('tracker')].copy()
v['wake_date']=pd.to_datetime(v.device_date)
v['tracker_category']=np.where(v.device_count.eq(1)&v.version_count.eq(1)&v.version_min.notna(),v.version_min,'multiple_or_unresolved')
d['wake_date']=pd.to_datetime(d.sleep_offset).dt.normalize()
d=d.merge(v[['person_id','wake_date','tracker_category','device_count','version_count']],on=['person_id','wake_date'],how='left',validate='many_to_one')
d['tracker_category']=d.tracker_category.fillna('not_recorded_that_day')
d['potential_us_dst_interval']=False
lo=pd.to_datetime(d.sleep_onset);hi=pd.to_datetime(d.sleep_offset)+pd.Timedelta(hours=12)
for year in range(lo.dt.year.min(),hi.dt.year.max()+1):
 for month,nth in [(3,2),(11,1)]:
  day=[day for day in range(1,calendar.monthrange(year,month)[1]+1) if calendar.weekday(year,month,day)==6][nth-1]
  transition=pd.Timestamp(year=year,month=month,day=day,hour=2)
  d['potential_us_dst_interval']|=(lo<=transition)&(hi>=transition)
sf=pd.read_parquet(out/'subsequent_sleep_flags_INTERNAL_ONLY.parquet')
d=d.merge(sf,on='window_id',how='left',validate='one_to_one')
assert d.subsequent_recorded_sleep_starts_within_12h.notna().all()
d.to_parquet(out/'primary_with_quality_flags_INTERNAL_ONLY.parquet',index=False)
summary={'scope':'Primary eligible records; quality flags only, not final model exclusions','tracker_recorded_percent_of_pairs':round(100*d.tracker_category.ne('not_recorded_that_day').mean(),1),'recent_employment_percent_of_adults':round(100*d.drop_duplicates('person_id').recent_employment.mean(),1),'recent_all_three_percent_of_adults':round(100*d.drop_duplicates('person_id').recent_all_three_covariates.mean(),1),'potential_US_DST_pairs':int(d.potential_us_dst_interval.sum()) if d.potential_us_dst_interval.sum()>=20 else '<20','timezone_alignment_confirmed':False}
(out/'QUALITY_FLAG_SUMMARY.json').write_text(json.dumps(summary,indent=2))
print('Quality flags saved; DST dates are conservative flags, not confirmed participant time-zone changes.')
