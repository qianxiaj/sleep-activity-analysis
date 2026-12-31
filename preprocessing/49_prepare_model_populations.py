from pathlib import Path
import pandas as pd,numpy as np,json
src=sorted(Path('.').glob('full_activity_*'))[-1]
out=Path('model_preparation_20260916');out.mkdir(exist_ok=True)
d=pd.read_parquet(src/'primary_with_quality_flags_INTERNAL_ONLY.parquet')
def eligible(x):
 x=x.copy();wake=pd.to_datetime(x.sleep_offset);x['wake_date']=wake.dt.normalize();x['weekend']=wake.dt.dayofweek.ge(5)
 a=x.groupby('person_id').agg(n=('window_id','size'),first=('wake_date','min'),last=('wake_date','max'),weekends=('weekend','sum'))
 keep=a.index[a.n.ge(30)&((a['last']-a['first']).dt.days+1).ge(30)&a.weekends.ge(4)]
 x=x[x.person_id.isin(keep)].copy();x['participant_weight']=1/x.groupby('person_id').person_id.transform('size');return x
base=~d.potential_us_dst_interval
stable=d.onset_concentration.ge(.5)
criteria={'primary_prepared':base&stable,'duration_only_prepared':base,'hr95_prepared':base&stable&d.observed_minutes.ge(684),'without_subsequent_sleep_prepared':base&stable&~d.subsequent_recorded_sleep_starts_within_12h,'recent_employment_prepared':base&stable&d.recent_employment}
rows=[]
for name,mask in criteria.items():
 x=eligible(d[mask]);x.to_parquet(out/(name+'_INTERNAL_ONLY.parquet'),index=False)
 rows.append({'population':name,'adults':x.person_id.nunique(),'pairs':len(x),'median_pairs':float(x.groupby('person_id').size().median())})
r=pd.DataFrame(rows);r.to_csv(out/'POPULATION_COUNTS_INTERNAL_ONLY.csv',index=False)
# Guard cross-branch differences as well as baseline complements.
public=r.copy()
for col,total in [('adults',d.person_id.nunique()),('pairs',len(d))]:
 values=[int(total)]+r[col].astype(int).tolist()
 if any(0<abs(a-b)<20 for a in values for b in values):public[col]='withheld: small differences between populations'
public.to_csv(out/'POPULATION_COUNTS_DISCLOSURE_CHECKED.csv',index=False)
(out/'PREPARATION_SPECIFICATION.md').write_text('''# Prepared model populations: conditional on clock verification
Before association fitting, set circular onset concentration R >= 0.5 for timing-adjusted analyses; retain lower-concentration adults in the duration-only population. This feasibility-stage choice screens poorly defined circular means and will be checked against R >= 0.75 sensitivity. It is not a validated biological cutoff.

Exclude intervals marked by the conservative potential-US-DST rule. This cannot verify individual timezone or travel history, so these files remain provisional until source clock alignment is confirmed. Reapply >=30 pairs, >=30 inclusive calendar days, and >=4 weekend days after each exclusion. Recompute equal-person weights in each population. Sleep reference means remain based on otherwise-valid sleep episodes before activity availability and these outcome-window exclusions.

Primary safety contrast: score 4 versus 3, following the documented outcome-blind ceiling-effect amendment. Walking-support contrast remains P75 versus P25. Recompute modifier standardization and record quantiles in the eventual primary modeling population. Freeze primary spline knots for same-sample sensitivity comparisons.

Education is proposed as less than high school (codes 1-4), high school/GED (5), some college (6), college graduate (7), advanced degree (8), verified against observed concept labels. Preserve all eight employment indicators; do not silently replace them with binary employment in final adjustment. Preserve recorded sex-at-birth categories internally and review rare-category stability rather than deleting participants or relabeling identities.

No association model or imputation is run by this script. Files contain participant records and must remain inside Workbench.
''')
print('Prepared model populations and disclosure-checked counts saved. Clock gate remains unresolved.')
