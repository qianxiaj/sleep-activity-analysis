from pathlib import Path
import json
import numpy as np
import pandas as pd

def weighted_quantile(x,w,probs):
 order=np.argsort(x);x=np.asarray(x)[order];w=np.asarray(w)[order]
 return np.interp(probs,(np.cumsum(w)-w/2)/w.sum(),x)
def rcs(x,k):
 x=np.asarray(x);pos=lambda z:np.maximum(z,0)**3
 def raw(z):
  return np.column_stack([z]+[(pos(z-k[j])-(k[3]-k[j])/(k[3]-k[2])*pos(z-k[2])+(k[2]-k[j])/(k[3]-k[2])*pos(z-k[3]))/(k[3]-k[0])**2 for j in [0,1]])
 assert np.all(np.diff(k)>0),'Distinct spline knots required'
 return raw(x)-raw(np.zeros(1))
def inspect_design(d,return_design=False):
 d=d.copy().reset_index(drop=True);d['weight']=1/d.groupby('person_id').person_id.transform('size')
 w=d.weight.to_numpy();parts=[];names=[];knots={}
 for variable,prefix in [('tst_deviation_hours','duration'),('onset_deviation_hours','onset')]:
  k=weighted_quantile(d[variable],w,[.05,.35,.65,.95]);knots[prefix]=k.tolist();basis=rcs(d[variable],k)
  parts.append(basis);names.extend([prefix+str(i) for i in range(3)])
 duration=parts[0];p=d.drop_duplicates('person_id')
 for variable in ['safety','walking_support','age_midpoint','employed_any','mean_tst']:
  scale=p[variable].std();assert scale>0,'No variation in '+variable
  z=(d[variable]-p[variable].mean())/scale;parts.append(duration*z.to_numpy()[:,None]);names.extend([variable+'_duration'+str(i) for i in range(3)])
 sex=pd.get_dummies(d.sex_at_birth_concept_id.astype(str),prefix='sex',drop_first=True,dtype=float)
 for col in sex:
  parts.append(duration*sex[col].to_numpy()[:,None]);names.extend([col+'_duration'+str(i) for i in range(3)])
 wake=pd.to_datetime(d.sleep_offset)
 for v,prefix in [(wake.dt.dayofweek,'weekday'),(wake.dt.to_period('M').astype(str),'year_month')]:
  dummy=pd.get_dummies(v,prefix=prefix,drop_first=True,dtype=float);parts.append(dummy.to_numpy());names.extend(dummy.columns)
 days=(wake.dt.normalize()-pd.to_datetime(d.index_date)).dt.days.to_numpy();parts.append(days[:,None]);names.append('day_since_index')
 parts.append((d.observed_minutes.to_numpy()/720)[:,None]);names.append('hr_coverage')
 X=np.column_stack(parts);del parts
 g,unique=pd.factorize(d.person_id,sort=True);sw=np.bincount(g,weights=w)
 sums=np.zeros((len(unique),X.shape[1]));np.add.at(sums,g,X*w[:,None]);X-=sums[g]/sw[g,None]
 gram=X.T@(X*w[:,None]);scales=np.sqrt(np.maximum(np.diag(gram),0));active=scales>1e-10
 scaled=gram[np.ix_(active,active)]/scales[active,None]/scales[None,active]
 eig=np.linalg.eigvalsh(scaled);rank=int(np.sum(eig>max(eig.max(),1)*1e-10))
 report={'scope':'Provisional complete-case design; no outcome values used; no effects fitted','adults':len(unique),'pairs':len(d),'columns':len(names),'rank':rank,'zero_within_variation_columns':[names[i] for i in np.flatnonzero(~active)],'condition_number':float(eig.max()/eig.min()) if eig.min()>0 else None,'knots_hours':knots,'columns_in_order':names,'requires_review':bool(rank<len(names))}
 if return_design:return report,X,w,g,d
 return report
if __name__=='__main__':
 out=sorted(Path('.').glob('full_activity_*'))[-1]
 d=pd.read_parquet(out/'typical_selected_primary_analytic_INTERNAL_ONLY.parquet')
 covdir=Path('covariate_audit_20260916');cov=pd.read_parquet(covdir/'baseline_covariates_INTERNAL_ONLY.parquet')
 labels=pd.read_csv(covdir/'observed_answer_labels.csv');validsex=labels.loc[labels.concept_name.str.lower().str.split(':').str[-1].str.strip().isin(['male','female','intersex','sex at birth none of these']),'concept_id']
 cols=['person_id','sex_at_birth_concept_id','age_years_lower','age_years_upper','employed_any']
 d=d.merge(cov[cols],on='person_id',validate='many_to_one');d=d[d.sex_at_birth_concept_id.isin(validsex)].dropna(subset=cols)
 d['age_midpoint']=(d.age_years_lower+d.age_years_upper)/2
 assert d.person_id.nunique()>=20,'Insufficient complete cases for aggregate design report'
 report=inspect_design(d)
 (out/'PROVISIONAL_DESIGN_CHECK.json').write_text(json.dumps(report,indent=2))
 print('Provisional design checked; no effect model fitted.',flush=True)
