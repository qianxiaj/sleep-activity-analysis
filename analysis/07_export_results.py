"""Verify aggregate outputs and build a participant-data-free revision package."""
from pathlib import Path
import json,time,zipfile,subprocess,sys,importlib.metadata
import numpy as np
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228'
expected=['primary__'+y for y in ['timing_contrast_steps','block0_steps','block1_steps','block2_steps','block3_steps','steps_12h']]+['wake_adjusted__'+y for y in ['timing_contrast_steps','block0_steps','block1_steps','block2_steps','block3_steps','steps_12h']]+[v+'__timing_contrast_steps' for v in ['hr95','no_subsequent_sleep','context_matched','context_adjusted','weekday','weekend','no_onset']]
for retry in range(180):
 if all((o/'results'/(s+'.json')).exists() for s in expected) and (o/'qr_validation.json').exists():break
 time.sleep(10)
else:raise RuntimeError('Incomplete model outputs; inspect logs')
d={s:json.loads((o/'results'/(s+'.json')).read_text()) for s in expected}
est=lambda a:a['duration_primary']['adult_standardized_one_hour_shorter_steps']
se=lambda a:a['duration_primary']['adult_standardized_se']
qa={}
a=d['primary__timing_contrast_steps'];qr=json.loads((o/'qr_validation.json').read_text())
qa['primary_estimate_difference_from_submission']=abs(est(a)+106.5809848967)
qa['qr_estimate_difference']=abs(est(a)-qr['estimate']);qa['qr_se_difference']=abs(se(a)-qr['se'])
assert qa['primary_estimate_difference_from_submission']<1e-6
assert qa['qr_estimate_difference']<1e-6 and qa['qr_se_difference']<1e-6
for v in ['primary','wake_adjusted']:
 qa[v+'_interval_total_difference']=abs(sum(est(d[v+'__block'+str(i)+'_steps']) for i in range(4))-est(d[v+'__steps_12h']))
 qa[v+'_early_late_difference']=abs(est(d[v+'__block0_steps'])-est(d[v+'__block3_steps'])-est(d[v+'__timing_contrast_steps']))
 assert qa[v+'_interval_total_difference']<1e-6 and qa[v+'_early_late_difference']<1e-6
assert 'wake0' in d['wake_adjusted__timing_contrast_steps']['revision']['coefficient_names']
assert 'onset0' not in d['wake_adjusted__timing_contrast_steps']['revision']['coefficient_names']
assert 'waso_hours' in d['context_adjusted__timing_contrast_steps']['revision']['coefficient_names']
assert 'previous_steps_1000' in d['context_adjusted__timing_contrast_steps']['revision']['coefficient_names']
for s,a in d.items():
 a['duration_primary']['outcome']=a['outcome']
 for label,entry in a['revision'].get('subgroups',{}).items():
  if label.startswith('Sex concept ') and label!='Sex concept 45878463':
   entry['adults']=None;entry['count_suppressed']='prevent a small complementary sex-category count'
 v=a['revision'];M=np.array(v['standardization_matrix']);b=np.array(v['coefficients']);V=np.array(v['covariance'])
 v['standardized_coefficients']=(M@b).tolist();v['standardized_covariance']=(M@V@M.T).tolist()
 for key in ['coefficients','covariance','standardization_matrix','exposure_histogram']:v.pop(key,None)
 if not s.startswith('primary__'):v.pop('subgroups',None)
qa['all_checks_passed']=True;qa['fixed_clock_extraction']=('COMPLETED: see fixed_clock_aggregate_results.json' if (o/'fixed_clock_aggregate_results.json').exists() else 'Not performed in this run; see fixed-clock extraction instructions')
versions={p:importlib.metadata.version(p) for p in ['numpy','pandas','scipy','pyarrow','db-dtypes','google-cloud-bigquery']}
payload={'models':d,'selection':json.loads((o/'selection_results.json').read_text()),'validation':qa,'qr':qr,'versions':versions,'knots':json.loads((o/'code/config/FROZEN_PREPARED_SPLINE_KNOTS.json').read_text())}
(o/'aggregate_results.json').write_text(json.dumps(payload,indent=2))
(o/'aggregate_summary.txt').write_text(json.dumps({'models':{s:{'adults':a['adults'],'pairs':a['pairs'],'estimate':est(a),'ci95':a['duration_primary']['adult_standardized_ci95'],'mean_steps':a['revision']['reference_mean_steps']} for s,a in d.items()},'validation':qa,'subgroups':d['primary__timing_contrast_steps']['revision']['subgroups']},indent=2))
# Submission edition: historical archive packaging omitted; analytical export above is unchanged.
(o/'READY.txt').write_text('All 19 model outputs and independent QR validation completed. Code and aggregate results are ready.\n')
print('ALL ANALYSES AND VALIDATION COMPLETED',flush=True)
