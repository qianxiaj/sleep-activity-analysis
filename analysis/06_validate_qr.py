from pathlib import Path
import json, importlib.util
import numpy as np
import pandas as pd
from scipy import linalg
from scipy.stats import t

root=Path('/home/jupyter/Sleep Study')
prep=root/'model_preparation_20260916'
out=root/'activity_timing_20260918'
x=pd.read_parquet(out/'timing_prepared_INTERNAL_ONLY.parquet')
spec=importlib.util.spec_from_file_location('design',root/'30_check_model_design.py')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
knots=json.loads((prep/'FROZEN_PREPARED_SPLINE_KNOTS.json').read_text())
mods=json.loads((prep/'PREPARED_MODIFIER_SCALING.json').read_text())
employment=[f'employment_{v}' for v in range(1585953,1585961)]
validsex=[45880669,45878463,46273637,1585849]
x['sex_model']=x.sex_at_birth_concept_id.where(x.sex_at_birth_concept_id.isin(validsex))
x['education_model']=x.education_level.where(x.education_level.gt(4),1).where(x.education_level.notna())
x['age_midpoint']=(x.age_years_lower+x.age_years_upper)/2
needed=['sex_model','education_model','income_level','age_midpoint','mean_tst','timing_contrast_steps','safety','walking_support']+employment
x=x.dropna(subset=needed).reset_index(drop=True)
x['participant_weight']=1/x.groupby('person_id').person_id.transform('size')
p=x.drop_duplicates('person_id').copy()
rare=set(x[['person_id','tracker_category']].drop_duplicates().groupby('tracker_category').size().loc[lambda z:z<20].index)
x['device_model']=x.tracker_category.where(~x.tracker_category.isin(rare),'other_recorded_device')
n=len(x); person,g=pd.factorize(x.person_id,sort=True); G=len(g)
w=x.participant_weight.to_numpy(float)
y=x.timing_contrast_steps.to_numpy(float)
weight_sum=np.bincount(person,weights=w,minlength=G)
y=y-np.bincount(person,weights=w*y,minlength=G)[person]/weight_sum[person]
base=m.rcs(x.tst_deviation_hours,knots['tst_deviation_hours'])
columns={}
for i in range(3): columns[f'duration{i}']=base[:,i]
onset=m.rcs(x.onset_deviation_hours,knots['onset_deviation_hours'])
for i in range(3): columns[f'onset{i}']=onset[:,i]
scale_info={}
for v in ['safety','walking_support','age_midpoint','branch_mean_duration']+employment:
    values=x.mean_tst if v=='branch_mean_duration' else x[v]
    adult_values=p.mean_tst if v=='branch_mean_duration' else p[v]
    center=float(mods[v]['mean']) if v in mods else float(adult_values.mean())
    scale=float(mods[v]['sd']) if v in mods else float(adult_values.std())
    scale_info[v]=(center,scale)
    z=(values.to_numpy(float)-center)/scale
    for i in range(3): columns[f'{v}_duration{i}']=base[:,i]*z
categories={}
for v in ['sex_model','education_model','income_level']:
    dum=pd.get_dummies(x[v].astype(str),prefix=v,drop_first=True,dtype=float)
    categories[v]=list(dum.columns)
    for col in dum.columns:
        for i in range(3): columns[f'{col}_duration{i}']=base[:,i]*dum[col].to_numpy(float)
wake=pd.to_datetime(x.sleep_offset)
for values,prefix in [(wake.dt.dayofweek,'weekday'),(wake.dt.to_period('M').astype(str),'month'),(x.device_model,'device')]:
    dum=pd.get_dummies(values,prefix=prefix,drop_first=True,dtype=float)
    for col in dum.columns: columns[col]=dum[col].to_numpy(float)
columns['day_since_index']=(wake.dt.normalize()-pd.to_datetime(x.index_date)).dt.days.to_numpy(float)
columns['hr_coverage']=x.observed_minutes.to_numpy(float)/720
names=list(columns)
X=np.column_stack([columns[v] for v in names])
print('BUILD',n,G,X.shape[1],flush=True)
del columns
for k in range(X.shape[1]):
    X[:,k]-=np.bincount(person,weights=w*X[:,k],minlength=G)[person]/weight_sum[person]
norm=np.sqrt(np.sum(w[:,None]*X*X,axis=0))
active=norm>1e-9
A=X[:,active]*np.sqrt(w[:,None])/norm[active]
b=y*np.sqrt(w)
print('FIT',A.shape,flush=True)
coef_scaled,_,rank,_=linalg.lstsq(A,b,lapack_driver='gelsy',check_finite=False)
coef=np.zeros(len(names)); coef[active]=coef_scaled/norm[active]
r=y-X@coef
score=np.column_stack([np.bincount(person,weights=w*X[:,k]*r,minlength=G) for k in range(X.shape[1])])
score=score[:,active]/norm[active]
bread=linalg.inv(A.T@A,check_finite=False)
vc_scaled=bread@(score.T@score)@bread*(G/(G-1))*((n-1)/(n-G-rank))
vc=vc_scaled/np.outer(norm[active],norm[active])
full_vc=np.zeros((len(names),len(names)))
full_vc[np.ix_(active,active)]=vc
bd=m.rcs(np.array([-1.0,0.0]),knots['tst_deviation_hours'])
diff=bd[0]-bd[1]
c=np.zeros(len(names)); idx={v:i for i,v in enumerate(names)}
for i in range(3): c[idx[f'duration{i}']]=diff[i]
for v,(center,scale) in scale_info.items():
    vals=p.mean_tst if v=='branch_mean_duration' else p[v]
    z=float(((vals.to_numpy(float)-center)/scale).mean())
    for i in range(3): c[idx[f'{v}_duration{i}']]=diff[i]*z
for v,catcols in categories.items():
    dp=pd.get_dummies(p[v].astype(str),prefix=v,drop_first=True,dtype=float)
    for col in catcols:
        prob=float(dp[col].mean()) if col in dp else 0.0
        for i in range(3): c[idx[f'{col}_duration{i}']]=diff[i]*prob
estimate=float(c@coef); se=float(np.sqrt(c@full_vc@c))
crit=t.ppf(.975,G-1)
result={'adults':G,'pairs':n,'design_columns':len(names),'active_columns':int(active.sum()),'rank':int(rank),'estimate':estimate,'se':se,'ci95':[estimate-crit*se,estimate+crit*se],'original_estimate':-106.5809849,'absolute_difference':abs(estimate+106.5809849),'solver':'scipy.linalg.lstsq gelsy pivoted QR','standardization':'direct adult-mean counterfactual contrast','covariance_correction':'G/(G-1)*(N-1)/(N-G-K)'}
(root/'revision_20261228/qr_validation.json').write_text(json.dumps(result,indent=2))
print('RESULT',json.dumps(result),flush=True)
