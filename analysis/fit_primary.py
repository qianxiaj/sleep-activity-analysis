"""Exploratory same-sample FE fits for sleep-definition sensitivity.
Revision models use recorded-time coordinates; timezone provenance remains a limitation.
Participant-level inputs and outputs remain within Workbench.
"""
from pathlib import Path
import json, importlib.util
import numpy as np
import pandas as pd
from scipy.stats import f, t

root=Path('/home/jupyter/Sleep Study')
prep=root/'model_preparation_20260916'
out=root/'activity_timing_20260918';out.mkdir(exist_ok=True)
x=pd.read_parquet(out/'timing_prepared_INTERNAL_ONLY.parquet')
sp=importlib.util.spec_from_file_location('design',root/'30_check_model_design.py')
m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
knots=json.loads((prep/'FROZEN_PREPARED_SPLINE_KNOTS.json').read_text())
mods=json.loads((prep/'PREPARED_MODIFIER_SCALING.json').read_text())
employment=[f'employment_{v}' for v in range(1585953,1585961)]
validsex=[45880669,45878463,46273637,1585849]
x['sex_model']=x.sex_at_birth_concept_id.where(x.sex_at_birth_concept_id.isin(validsex))
x['education_model']=x.education_level.where(x.education_level.gt(4),1).where(x.education_level.notna())
x['age_midpoint']=(x.age_years_lower+x.age_years_upper)/2
needed=['sex_model','education_model','income_level','age_midpoint','mean_tst','timing_contrast_steps','safety','walking_support']+employment
x=x.dropna(subset=needed).reset_index(drop=True)

x['wake_hour']=x.sleep_offset.dt.hour+x.sleep_offset.dt.minute/60+x.sleep_offset.dt.second/3600
x['waso_hours']=pd.to_numeric(x.wake_after_sleep_onset,errors='coerce')/60
x['wake_date']=x.sleep_offset.dt.normalize()
import db_dtypes
lag=pd.read_parquet(root/'revision_20261228/previous_day_INTERNAL_ONLY.parquet')
lag['wake_date']=pd.to_datetime(lag.wake_date)
lag['previous_steps_1000']=pd.to_numeric(lag.previous_day_steps,errors='coerce')/1000
lag.loc[(lag.source_rows!=1)|(lag.distinct_values!=1)|(lag.previous_steps_1000<0),'previous_steps_1000']=np.nan
x=x.merge(lag[['person_id','wake_date','previous_steps_1000']],on=['person_id','wake_date'],how='left',validate='many_to_one')
def eligibility(d):
    w=pd.to_datetime(d.sleep_offset)
    a=d.assign(wake_date=w.dt.normalize(),weekend=w.dt.dayofweek.ge(5)).groupby('person_id').agg(n=('window_id','size'),first=('wake_date','min'),last=('wake_date','max'),weekends=('weekend','sum'))
    ids=a.index[(a.n>=30)&((a['last']-a['first']).dt.days+1>=30)&(a.weekends>=4)]
    return d[d.person_id.isin(ids)].copy()
# Frozen awakening-hour knots derived with equal-participant weights in the original complete-case cohort.
wk=root/'revision_20261228/wake_knots.json'
if not wk.exists():
    ww=1/x.groupby('person_id').person_id.transform('size')
    wk.write_text(json.dumps(m.weighted_quantile(x.wake_hour,ww,[.05,.35,.65,.95]).tolist()))
knots['wake_hour']=json.loads(wk.read_text())


x=x.reset_index(drop=True)
x['participant_weight']=1/x.groupby('person_id').person_id.transform('size')
# Complete-case prepared primary sample; no new BigQuery scans.
p=x.drop_duplicates('person_id')
rare=set(x[['person_id','tracker_category']].drop_duplicates().groupby('tracker_category').size().loc[lambda z:z<20].index)
x['device_model']=x.tracker_category.where(~x.tracker_category.isin(rare),'other_recorded_device')
w=x.participant_weight.to_numpy(dtype=float)
y=x.timing_contrast_steps.to_numpy(dtype=float)
g,ids=pd.factorize(x.person_id,sort=True)
G=len(ids);N=len(x)
assert G>=20 and N>G+200
sw=np.bincount(g,weights=w,minlength=G)
assert np.allclose(sw,1)
ybar=np.bincount(g,weights=w*y,minlength=G)/sw
yd=y-ybar[g]
wake=pd.to_datetime(x.sleep_offset)
results={}

def fit(label,duration,onset,mean_duration):
    pieces=[];names=[]
    def add(a,n):
        q=np.asarray(a,dtype=float)
        if q.ndim==1:q=q[:,None]
        pieces.append(q);names.extend(n)
    b=m.rcs(duration,knots['tst_deviation_hours'])
    add(b,[f'duration{i}' for i in range(3)])
    add(m.rcs(onset,knots['onset_deviation_hours']),[f'onset{i}' for i in range(3)])
    d=x.copy(deep=False)
    d['branch_mean_duration']=mean_duration
    for v in ['safety','walking_support','age_midpoint','branch_mean_duration']+employment:
        center=mods[v]['mean'] if v in mods else float(p[v].mean()) if v!='branch_mean_duration' else float(mean_duration.groupby(x.person_id).first().mean())
        scale=mods[v]['sd'] if v in mods else float(p[v].std()) if v!='branch_mean_duration' else float(mean_duration.groupby(x.person_id).first().std())
        assert scale>0,v
        add(b*((d[v].to_numpy()-center)/scale)[:,None],[f'{v}_duration{i}' for i in range(3)])
    for v in ['sex_model','education_model','income_level']:
        dummy=pd.get_dummies(x[v].astype(str),prefix=v,drop_first=True,dtype=float)
        for col in dummy:add(b*dummy[col].to_numpy()[:,None],[f'{col}_duration{i}' for i in range(3)])
    for v,prefix in [(wake.dt.dayofweek,'weekday'),(wake.dt.to_period('M').astype(str),'month'),(x.device_model,'device')]:
        z=pd.get_dummies(v,prefix=prefix,drop_first=True,dtype=float)
        add(z,z.columns.tolist())
    add((wake.dt.normalize()-pd.to_datetime(x.index_date)).dt.days.to_numpy(),'day_since_index'.split())
    add(x.observed_minutes.to_numpy()/720,['hr_coverage'])
    X=np.column_stack(pieces);del pieces
    assert np.isfinite(X).all() and np.isfinite(y).all()
    for j in range(X.shape[1]):
        X[:,j]-=np.bincount(g,weights=w*X[:,j],minlength=G)[g]/sw[g]
    A=X.T@(X*w[:,None]);norm=np.sqrt(np.maximum(np.diag(A),0))
    active=norm>1e-9
    X=X[:,active];names=[n for n,a in zip(names,active) if a];norm=norm[active]
    B=A[np.ix_(active,active)]/norm[:,None]/norm[None,:]
    eig=np.linalg.eigvalsh(B);condition=float(eig.max()/eig.min()) if eig.min()>0 else None
    assert eig.min()>eig.max()*1e-11,(label,condition)
    rhs=(X.T@(w*yd))/norm
    Binv=np.linalg.inv(B)
    beta=(Binv@rhs)/norm
    resid=yd-X@beta
    score=np.column_stack([np.bincount(g,weights=w*X[:,j]*resid,minlength=G) for j in range(X.shape[1])])
    bread=Binv/norm[:,None]/norm[None,:]
    V=bread@(score.T@score)@bread*(G/(G-1))*((N-1)/(N-G-X.shape[1]))
    delta=m.rcs(np.array([-1.,0.]),knots['tst_deviation_hours'])
    delta=delta[0]-delta[1]
    estimates={}
    pvals=[]
    for v,lo,hi in [('safety',3.,4.),('walking_support',mods['walking_support']['p25'],mods['walking_support']['p75'])]:
        ix=[names.index(f'{v}_duration{i}') for i in range(3)]
        cb=np.zeros(len(names));cb[ix]=delta*(hi-lo)/mods[v]['sd']
        est=float(cb@beta);se=float(np.sqrt(cb@V@cb))
        vbeta=beta[ix];vv=V[np.ix_(ix,ix)]
        pv=float(f.sf((vbeta@np.linalg.solve(vv,vbeta))/3,3,G-1))
        pvals.append(pv)
        estimates[v]={'levels':[lo,hi],'minus_1h_vs_usual_difference_steps':est,'se':se,'ci95':[float(est-t.ppf(.975,G-1)*se),float(est+t.ppf(.975,G-1)*se)],'omnibus_p_unadjusted':pv}
    order=np.argsort(pvals);adj=np.zeros(2);adj[order[0]]=min(1,2*pvals[order[0]]);adj[order[1]]=min(1,max(adj[order[0]],pvals[order[1]]))
    for i,v in enumerate(['safety','walking_support']):estimates[v]['omnibus_p_holm']=float(adj[i])
    idx=[names.index(f'duration{i}') for i in range(3)]
    b3=beta[idx]; v3=V[np.ix_(idx,idx)]
    primary_f=float(b3@np.linalg.solve(v3,b3)/3)
    primary_p=float(f.sf(primary_f,3,G-1))
    contrast=m.rcs(np.array([-1.0]),knots['tst_deviation_hours'])[0]-m.rcs(np.array([0.0]),knots['tst_deviation_hours'])[0]
    point=float(contrast@b3)
    se=float(np.sqrt(contrast@v3@contrast))
    crit=float(t.ppf(.975,G-1))
    primary={'outcome':'steps_0_3h_minus_steps_9_12h','duration_spline_f_3df':primary_f,'duration_spline_p_3df':primary_p,'one_hour_shorter_vs_usual_steps':point,'one_hour_shorter_vs_usual_se':se,'one_hour_shorter_vs_usual_ci95':[point-crit*se,point+crit*se],'one_hour_shorter_vs_usual_p':float(2*t.sf(abs(point/se),G-1))}
    # Population-standardized contrast over unique adults; main spline coefficients
    # alone correspond to the reference survey category.
    adult=x.drop_duplicates('person_id')
    std=np.zeros(len(names),dtype=float)
    M=np.zeros((3,len(names)),dtype=float)
    std[idx]=contrast
    for i in range(3): M[i,idx[i]]=1.0
    for v in ['safety','walking_support','age_midpoint','branch_mean_duration']+employment:
        if v=='branch_mean_duration':
            val=adult['mean_tst'].to_numpy(dtype=float)
            center=float(mean_duration.groupby(x.person_id).first().mean())
            scale=float(mean_duration.groupby(x.person_id).first().std())
        else:
            val=adult[v].to_numpy(dtype=float)
            center=mods[v]['mean'] if v in mods else float(p[v].mean())
            scale=mods[v]['sd'] if v in mods else float(p[v].std())
        fac=float(np.mean((val-center)/scale))
        for i in range(3):
            n=f'{v}_duration{i}'
            if n in names:
                std[names.index(n)]=contrast[i]*fac
                M[i,names.index(n)]=fac
    for v in ['sex_model','education_model','income_level']:
        all_dummies=pd.get_dummies(x[v].astype(str),prefix=v,drop_first=True,dtype=float)
        dummies=pd.get_dummies(adult[v].astype(str),prefix=v,drop_first=True,dtype=float)
        for col in all_dummies.columns:
            prop=float(dummies[col].mean()) if col in dummies else 0.0
            for i in range(3):
                n=f'{col}_duration{i}'
                if n in names:
                    std[names.index(n)]=contrast[i]*prop
                    M[i,names.index(n)]=prop
    std_point=float(std@beta)
    std_se=float(np.sqrt(std@V@std))
    primary['adult_standardized_one_hour_shorter_steps']=std_point
    primary['adult_standardized_se']=std_se
    primary['adult_standardized_ci95']=[std_point-crit*std_se,std_point+crit*std_se]
    primary['adult_standardized_p']=float(2*t.sf(abs(std_point/std_se),G-1))
    sb=M@beta; sv=M@V@M.T
    standardized_f=float(sb@np.linalg.solve(sv,sb)/3)
    primary['adult_standardized_duration_spline_f_3df']=standardized_f
    primary['adult_standardized_duration_spline_p_3df']=float(f.sf(standardized_f,3,G-1))

    # Aggregate-only payload for curves, subgroup contrasts and numerical verification.
    grid=np.linspace(float(x.tst_deviation_hours.quantile(.01)),float(x.tst_deviation_hours.quantile(.99)),101)
    curve_basis=m.rcs(grid,knots['tst_deviation_hours'])
    curve_c=curve_basis@M
    curve_est=curve_c@beta
    curve_se=np.sqrt(np.maximum(np.einsum('ij,jk,ik->i',curve_c,V,curve_c),0))
    ref_mean=float(pd.DataFrame({'person_id':x.person_id,'outcome':y}).groupby('person_id').outcome.mean().mean())
    hist_edges=np.linspace(-4,4,33)
    hist_n=np.histogram(x.tst_deviation_hours,bins=hist_edges)[0]
    def group_matrix(a):
        Q=np.zeros((3,len(names)));Q[:,idx]=np.eye(3)
        for v in ['safety','walking_support','age_midpoint','branch_mean_duration']+employment:
            vals=a.mean_tst if v=='branch_mean_duration' else a[v]
            center=mods[v]['mean'] if v in mods else float(p.mean_tst.mean()) if v=='branch_mean_duration' else float(p[v].mean())
            scale=mods[v]['sd'] if v in mods else float(p.mean_tst.std()) if v=='branch_mean_duration' else float(p[v].std())
            fac=float(((vals-center)/scale).mean())
            for j in range(3):
                name=f'{v}_duration{j}'
                if name in names: Q[j,names.index(name)]=fac
        for v in ['sex_model','education_model','income_level']:
            dum=pd.get_dummies(a[v].astype(str),prefix=v,dtype=float)
            for col in dum:
                for j in range(3):
                    name=f'{col}_duration{j}'
                    if name in names:Q[j,names.index(name)]=float(dum[col].mean())
        return Q
    groups={
      'Age <50':adult[adult.age_midpoint<50],
      'Age 50-64':adult[(adult.age_midpoint>=50)&(adult.age_midpoint<65)],
      'Age >=65':adult[adult.age_midpoint>=65],
      'Usual sleep <7 h':adult[adult.mean_tst<420],
      'Usual sleep 7-<8 h':adult[(adult.mean_tst>=420)&(adult.mean_tst<480)],
      'Usual sleep >=8 h':adult[adult.mean_tst>=480]}
    for value in sorted(adult.sex_model.unique()):groups['Sex concept '+str(int(value))]=adult[adult.sex_model==value]
    subgroup={}
    for label_g,a in groups.items():
        if len(a)<20:continue
        gc=contrast@group_matrix(a);ge=float(gc@beta);gs=float(np.sqrt(gc@V@gc))
        subgroup[label_g]={'adults':len(a),'estimate':ge,'se':gs,'ci95':[ge-crit*gs,ge+crit*gs]}
    revision={'recorded_wake_knots':knots['wake_hour'],'reference_mean_steps':ref_mean,'curve':{'deviation':grid.tolist(),'estimate':curve_est.tolist(),'lower':(curve_est-crit*curve_se).tolist(),'upper':(curve_est+crit*curve_se).tolist()},'exposure_histogram':{'edges':hist_edges.tolist(),'counts':[int(n) if n>=20 else None for n in hist_n]},'subgroups':subgroup,'coefficient_names':names,'coefficients':beta.tolist(),'covariance':V.tolist(),'standardization_matrix':M.tolist(),'cluster_df':G-1,'covariance_correction':'G/(G-1) * (N-1)/(N-G-K)'}
    return {'revision':revision,'branch':label,'adults':G,'pairs':N,'terms_after_person_absorption':len(names),'scaled_condition':condition,'estimates':estimates,'duration_primary':primary}


for outcome in ['timing_contrast_steps', 'block0_steps', 'block1_steps', 'block2_steps', 'block3_steps', 'steps_12h']:
    y=x[outcome].to_numpy(dtype=float)
    ybar=np.bincount(g,weights=w*y,minlength=G)/sw
    yd=y-ybar[g]
    result=fit('primary',x.tst_deviation_hours,x.onset_deviation_hours,x.mean_tst)
    result['outcome']=outcome
    target=root/'revision_20261228/results';target.mkdir(exist_ok=True)
    (target/('primary'+'__'+outcome+'.json')).write_text(json.dumps(result,indent=2))
    print('primary',outcome,G,N,result['duration_primary']['adult_standardized_one_hour_shorter_steps'],flush=True)
