"""Build and run fixed-recorded-clock sensitivity models in authorized Workbench.
Preserves original fixed effects, weighting, knots, interactions and clustered SE.
12:00–15:00 was selected before viewing results and is inside every eligible
post-awakening window. Hour-specific estimates are exploratory, pointwise.
"""
from pathlib import Path
import json,subprocess,sys,hashlib
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228';code=o/'code'
source=(code/'fit_primary.py').read_text().split('\nfor outcome in ')[0]
join='''
# Fixed-clock complete-minute qualification; never impute missing steps to zero.
clock=pd.read_parquet(root/'revision_20261228/clock_noon_INTERNAL_ONLY.parquet')
clock['wake_date']=pd.to_datetime(clock.wake_date)
assert not clock.duplicated(['person_id','wake_date','hour']).any()
valid=clock[(clock.minutes==60)&(clock.bad_minutes==0)&clock.steps.notna()&(clock.steps>=0)]
wide=valid.pivot(index=['person_id','wake_date'],columns='hour',values='steps').reindex(columns=[12,13,14]).dropna()
wide.columns=['clock12_steps','clock13_steps','clock14_steps']
wide['clock_noon_steps']=wide.sum(axis=1)
original_keys=x[['person_id','window_id']].copy()
original_adults=x.person_id.nunique();original_pairs=len(x)
x=x.merge(wide.reset_index(),on=['person_id','wake_date'],how='inner',validate='many_to_one')
covered_pairs=len(x);covered_adults=x.person_id.nunique()
x=eligibility(x).reset_index(drop=True)
assert not x.duplicated(['person_id','window_id']).any()
assert (x.sleep_offset.dt.hour>=3).all() and (x.sleep_offset.dt.hour<12).all()
fixed_start=x.wake_date+pd.Timedelta(hours=12)
assert (fixed_start>=x.sleep_offset).all()
assert (fixed_start+pd.Timedelta(hours=3)<=x.sleep_offset+pd.Timedelta(hours=12)).all()
same_sample=len(x)==len(original_keys) and set(map(tuple,x[['person_id','window_id']].to_numpy()))==set(map(tuple,original_keys.to_numpy()))
selection={'original_adults':int(original_adults),'original_pairs':original_pairs,'complete_noon_adults':int(covered_adults),'complete_noon_pairs':covered_pairs,'eligible_adults':int(x.person_id.nunique()),'eligible_pairs':len(x),'identical_to_primary_sample':same_sample,'all_fixed_windows_inside_original_postawakening_window':True}
(root/'revision_20261228/fixed_clock_sample.json').write_text(json.dumps(selection,indent=2))
print('SAMPLE',json.dumps(selection),flush=True)
'''
needle="x['participant_weight']=1/x.groupby('person_id').person_id.transform('size')"
assert source.count(needle)==1
source=source.replace(needle,join+'\n'+needle)
# Independently solve the total-noon fit with pivoted QR and compare contrast/SE.
validation='''
    qr_check=None
    if outcome=='clock_noon_steps':
        from scipy import linalg
        weighted=X*np.sqrt(w[:,None])/norm
        qcoef,_,rank,_=linalg.lstsq(weighted,yd*np.sqrt(w),lapack_driver='gelsy',check_finite=False)
        assert rank==X.shape[1]
        qb=qcoef/norm
        qr_resid=yd-X@qb
        qs=np.column_stack([np.bincount(g,weights=w*X[:,j]*qr_resid,minlength=G) for j in range(X.shape[1])])
        qbread=linalg.inv(weighted.T@weighted)/norm[:,None]/norm[None,:]
        qV=qbread@(qs.T@qs)@qbread*(G/(G-1))*((N-1)/(N-G-rank))
        qe=float(std@qb);qse=float(np.sqrt(std@qV@std))
        qr_check={'solver':'scipy.linalg.lstsq gelsy pivoted QR','estimate':qe,'se':qse,'estimate_difference':abs(qe-std_point),'se_difference':abs(qse-std_se),'rank':int(rank)}
        assert qr_check['estimate_difference']<1e-6 and qr_check['se_difference']<1e-6
        del weighted,qb,qs,qV
'''
needle="    revision={'recorded_wake_knots'"
assert source.count(needle)==1
source=source.replace(needle,validation+"\n    revision={'qr_validation':qr_check,'recorded_wake_knots'")
for variant in ['fixed_clock_onset','fixed_clock_wake','fixed_clock_no_timing']:
    s=source
    onset="add(m.rcs(onset,knots['onset_deviation_hours']),[f'onset{i}' for i in range(3)])"
    if variant=='fixed_clock_wake':s=s.replace(onset,"add(m.rcs(x.wake_hour,knots['wake_hour']),[f'wake{i}' for i in range(3)])")
    if variant=='fixed_clock_no_timing':s=s.replace(onset,'# No onset/awakening timing spline in this exploratory variant.')
    outcomes=['clock_noon_steps'] if variant=='fixed_clock_no_timing' else ['clock_noon_steps','clock12_steps','clock13_steps','clock14_steps']
    tail='''
selected=OUTCOMES
if not same_sample and VARIANT!='fixed_clock_no_timing':selected=selected+['timing_contrast_steps','steps_12h']
for outcome in selected:
    y=x[outcome].to_numpy(dtype=float)
    ybar=np.bincount(g,weights=w*y,minlength=G)/sw
    yd=y-ybar[g]
    result=fit(VARIANT,x.tst_deviation_hours,x.onset_deviation_hours,x.mean_tst)
    result['outcome']=outcome;result['duration_primary']['outcome']=outcome
    v=result['revision'];M=np.array(v['standardization_matrix']);beta=np.array(v['coefficients']);V=np.array(v['covariance'])
    v['standardized_coefficients']=(M@beta).tolist();v['standardized_covariance']=(M@V@M.T).tolist()
    for key in ['coefficients','covariance','standardization_matrix','subgroups','exposure_histogram']:v.pop(key,None)
    target=root/'revision_20261228/fixed_clock_results';target.mkdir(exist_ok=True)
    (target/(VARIANT+'__'+outcome+'.json')).write_text(json.dumps(result,indent=2))
    print(VARIANT,outcome,G,N,result['duration_primary']['adult_standardized_one_hour_shorter_steps'],result['duration_primary']['adult_standardized_ci95'],flush=True)
'''.replace('OUTCOMES',repr(outcomes)).replace('VARIANT',repr(variant))
    path=code/('fit_'+variant+'.py');path.write_text(s+tail)
    subprocess.run([sys.executable,str(path)],check=True)
print('ALL FIXED-CLOCK MODELS COMPLETE',flush=True)
