"""Reviewer revision: preserve the primary model, add declared sensitivity analyses.
Participant records stay in Workbench. Only aggregate coefficients/results are saved.
"""
from pathlib import Path
import json,sys,subprocess
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228';code=o/'code'
src=(r/'121_fit_timing_final.py').read_text().split('branches=')[0]
src=src.replace('Association estimates are provisional until clock provenance and imputation are resolved.','Revision models use recorded-time coordinates; timezone provenance remains a limitation.')
prepare='''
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
'''
needle="x=x.dropna(subset=needed).reset_index(drop=True)"
assert src.count(needle)==1
src=src.replace(needle,needle+'\n'+prepare+'\n# VARIANT_FILTER\nx=x.reset_index(drop=True)')
extra='''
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
'''
needle="    return {'branch':label"
assert src.count(needle)==1
src=src.replace(needle,extra+"    return {'revision':revision,'branch':label")
filters={
 'primary':'',
 'wake_adjusted':'',
 'no_onset':'',
 'hr95':"x=eligibility(x[x.observed_minutes>=684])",
 'no_subsequent_sleep':"x=eligibility(x[~x.subsequent_recorded_sleep_starts_within_12h.fillna(False)])",
 'context_matched':"x=eligibility(x.dropna(subset=['waso_hours','previous_steps_1000']))",
 'context_adjusted':"x=eligibility(x.dropna(subset=['waso_hours','previous_steps_1000']))",
 'weekday':"x=x[x.sleep_offset.dt.dayofweek<5];x=x[x.groupby('person_id').person_id.transform('size')>=2]",
 'weekend':"x=x[x.sleep_offset.dt.dayofweek>=5];x=x[x.groupby('person_id').person_id.transform('size')>=2]"}
outcomes=['timing_contrast_steps','block0_steps','block1_steps','block2_steps','block3_steps','steps_12h']
for variant,filter_code in filters.items():
 s=src.replace('# VARIANT_FILTER',filter_code)
 if variant=='no_onset':s=s.replace("    add(m.rcs(onset,knots['onset_deviation_hours']),[f'onset{i}' for i in range(3)])",'')
 if variant=='wake_adjusted':s=s.replace("add(m.rcs(onset,knots['onset_deviation_hours']),[f'onset{i}' for i in range(3)])","add(m.rcs(x.wake_hour,knots['wake_hour']),[f'wake{i}' for i in range(3)])")
 if variant=='context_adjusted':
  s=s.replace("add(x.observed_minutes.to_numpy()/720,['hr_coverage'])","add(x.observed_minutes.to_numpy()/720,['hr_coverage'])\n    add(x.waso_hours.to_numpy(),['waso_hours'])\n    add(x.previous_steps_1000.to_numpy(),['previous_steps_1000'])")
 selected=outcomes if variant in ['primary','wake_adjusted'] else ['timing_contrast_steps']
 tail='''
for outcome in OUTCOMES:
    y=x[outcome].to_numpy(dtype=float)
    ybar=np.bincount(g,weights=w*y,minlength=G)/sw
    yd=y-ybar[g]
    result=fit(VARIANT,x.tst_deviation_hours,x.onset_deviation_hours,x.mean_tst)
    result['outcome']=outcome
    target=root/'revision_20261228/results';target.mkdir(exist_ok=True)
    (target/(VARIANT+'__'+outcome+'.json')).write_text(json.dumps(result,indent=2))
    print(VARIANT,outcome,G,N,result['duration_primary']['adult_standardized_one_hour_shorter_steps'],flush=True)
'''.replace('OUTCOMES',repr(selected)).replace('VARIANT',repr(variant))
 (code/('fit_'+variant+'.py')).write_text(s+tail)
if '--run' in sys.argv:
 chosen=sys.argv[sys.argv.index('--run')+1:] or list(filters)
 for variant in chosen:
  subprocess.run([sys.executable,str(code/('fit_'+variant+'.py'))],check=True)
