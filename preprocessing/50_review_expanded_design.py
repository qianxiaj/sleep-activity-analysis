from pathlib import Path
import pandas as pd,numpy as np,json,importlib.util
out=Path('model_preparation_20260916')
spec=importlib.util.spec_from_file_location('design','30_check_model_design.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
d=pd.read_parquet(out/'primary_prepared_INTERNAL_ONLY.parquet')
d['age_midpoint']=(d.age_years_lower+d.age_years_upper)/2
validsex=[45880669,45878463,46273637,1585849]
d['sex_model']=d.sex_at_birth_concept_id.where(d.sex_at_birth_concept_id.isin(validsex))
d['education_model']=d.education_level.where(d.education_level.gt(4),1).where(d.education_level.notna())
employment=[f'employment_{x}' for x in range(1585953,1585961)]
weights=1/d.groupby('person_id').person_id.transform('size');knots={v:m.weighted_quantile(d[v],weights,[.05,.35,.65,.95]).tolist() for v in ['tst_deviation_hours','onset_deviation_hours']}
(out/'FROZEN_PREPARED_SPLINE_KNOTS.json').write_text(json.dumps(knots,indent=2))
p=d.drop_duplicates('person_id');mods={v:{'mean':float(p[v].mean()),'sd':float(p[v].std()),'p25':float(p[v].quantile(.25)),'p75':float(p[v].quantile(.75))} for v in ['safety','walking_support']}
(out/'PREPARED_MODIFIER_SCALING.json').write_text(json.dumps(mods,indent=2))
needed=['sex_model','education_model','income_level','age_midpoint','mean_tst']+employment
x=d.dropna(subset=needed).copy().reset_index(drop=True);p=x.drop_duplicates('person_id')
x['weight']=1/x.groupby('person_id').person_id.transform('size');w=x.weight.to_numpy();parts=[];names=[]
def add(a,n):parts.append(np.asarray(a));names.extend(n)
b=m.rcs(x.tst_deviation_hours,knots['tst_deviation_hours']);add(b,['duration'+str(i) for i in range(3)])
add(m.rcs(x.onset_deviation_hours,knots['onset_deviation_hours']),['onset'+str(i) for i in range(3)])
for v in ['safety','walking_support','age_midpoint','mean_tst']+employment:
 scale=mods[v]['sd'] if v in mods else p[v].std();center=mods[v]['mean'] if v in mods else p[v].mean()
 assert scale>0,v
 add(b*((x[v]-center)/scale).to_numpy()[:,None],[v+'_duration'+str(i) for i in range(3)])
for v in ['sex_model','education_model','income_level']:
 dummy=pd.get_dummies(x[v].astype(str),prefix=v,drop_first=True,dtype=float)
 for col in dummy:add(b*dummy[col].to_numpy()[:,None],[col+'_duration'+str(i) for i in range(3)])
# Retain device categories with >=20 unique adults; pool rarer device labels only.
a=x[['person_id','tracker_category']].drop_duplicates().groupby('tracker_category').size();rare=set(a[a<20].index)
x['device_model']=x.tracker_category.where(~x.tracker_category.isin(rare),'other_recorded_device')
wake=pd.to_datetime(x.sleep_offset)
for v,prefix in [(wake.dt.dayofweek,'weekday'),(wake.dt.to_period('M').astype(str),'month'),(x.device_model,'device')]:
 z=pd.get_dummies(v,prefix=prefix,drop_first=True,dtype=float);add(z,z.columns.tolist())
add(((wake.dt.normalize()-pd.to_datetime(x.index_date)).dt.days.to_numpy())[:,None],['day_since_index']);add(x.observed_minutes.to_numpy()[:,None]/720,['hr_coverage'])
X=np.column_stack(parts);del parts
g,ids=pd.factorize(x.person_id,sort=True);sw=np.bincount(g,weights=w);sums=np.zeros((len(ids),X.shape[1]));np.add.at(sums,g,X*w[:,None]);X-=sums[g]/sw[g,None]
A=X.T@(X*w[:,None]);scale=np.sqrt(np.maximum(np.diag(A),0));active=scale>1e-10
G=A[np.ix_(active,active)]/scale[active,None]/scale[None,active];eig=np.linalg.eigvalsh(G);rank=int((eig>eig.max()*1e-10).sum())
report={'scope':'Expanded complete-case design review only; no outcomes fitted','columns_before_absorption':len(names),'active_columns':int(active.sum()),'rank':rank,'absorbed_columns':[names[i] for i in np.flatnonzero(~active)],'scaled_gram_condition':float(eig.max()/eig.min()) if eig.min()>0 else None,'full_rank':bool(rank==active.sum()),'adult_count':len(ids),'pair_count':len(x),'clock_alignment_confirmed':False}
(out/'EXPANDED_DESIGN_REVIEW.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
