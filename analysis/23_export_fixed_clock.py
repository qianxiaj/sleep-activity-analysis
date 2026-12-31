"""Validate and export only aggregate fixed-clock results and analysis source."""
from pathlib import Path
import json,hashlib,csv,zipfile
import numpy as np
from scipy.stats import t,f
r=Path('/home/jupyter/Sleep Study');o=r/'revision_20261228'
models={p.stem:json.loads(p.read_text()) for p in sorted((o/'fixed_clock_results').glob('*.json'))}
required={v+'__'+y for v in ['fixed_clock_onset','fixed_clock_wake'] for y in ['clock_noon_steps','clock12_steps','clock13_steps','clock14_steps']}
required.add('fixed_clock_no_timing__clock_noon_steps')
assert required.issubset(models)
sample=json.loads((o/'fixed_clock_sample.json').read_text());knots=json.loads((o/'code/config/FROZEN_PREPARED_SPLINE_KNOTS.json').read_text());k=np.array(knots['tst_deviation_hours'])
def rcs(x):
    x=np.array(x);P=lambda a:np.maximum(a,0)**3
    z=[x]
    for j in [0,1]:z.append((P(x-k[j])-(k[3]-k[j])/(k[3]-k[2])*P(x-k[2])+(k[2]-k[j])/(k[3]-k[2])*P(x-k[3]))/(k[3]-k[0])**2)
    return np.column_stack(z)
checks=[]
def check(ok,name):
    assert ok,name
    checks.append(name)
close=lambda a,b:np.allclose(a,b,atol=1e-6,rtol=1e-9)
delta=(rcs([-1])-rcs([0]))[0]
rows=[]
for name,a in models.items():
    v=a['revision'];p=a['duration_primary'];b=np.array(v['standardized_coefficients']);V=np.array(v['standardized_covariance']);df=a['adults']-1
    e=float(delta@b);se=float(np.sqrt(delta@V@delta));crit=t.ppf(.975,df)
    check(close(e,p['adult_standardized_one_hour_shorter_steps']) and close(se,p['adult_standardized_se']),name+' contrast/SE')
    check(close([e-crit*se,e+crit*se],p['adult_standardized_ci95']),name+' CI')
    check(close(2*t.sf(abs(e/se),df),p['adult_standardized_p']),name+' p value')
    check(close(float(b@np.linalg.solve(V,b)/3),p['adult_standardized_duration_spline_f_3df']),name+' F statistic')
    c=v['curve'];basis=rcs(c['deviation'])-rcs([0]);ce=basis@b;cs=np.sqrt(np.maximum(np.einsum('ij,jk,ik->i',basis,V,basis),0))
    check(close(ce,c['estimate']) and close(ce-crit*cs,c['lower']) and close(ce+crit*cs,c['upper']),name+' curve and bands')
    check(a['adults']==sample['eligible_adults'] and a['pairs']==sample['eligible_pairs'],name+' common sample')
    names=v['coefficient_names']
    check(('wake0' in names)==name.startswith('fixed_clock_wake') and ('onset0' in names)==name.startswith('fixed_clock_onset'),name+' correct timing adjustment')
    if a['outcome']=='clock_noon_steps':
        q=v['qr_validation'];check(q['estimate_difference']<1e-6 and q['se_difference']<1e-6,name+' pivoted QR agreement')
    mean=v['reference_mean_steps'];lo,hi=p['adult_standardized_ci95']
    rows.append({'model':name,'adults':a['adults'],'pairs':a['pairs'],'estimate_steps':e,'ci_lower':lo,'ci_upper':hi,'p':p['adult_standardized_p'],'mean_steps':mean,'relative_percent':100*e/mean,'relative_ci_lower':100*lo/mean,'relative_ci_upper':100*hi/mean})
for variant in ['fixed_clock_onset','fixed_clock_wake']:
    a=models[variant+'__clock_noon_steps']
    check(close(a['duration_primary']['adult_standardized_one_hour_shorter_steps'],sum(models[variant+'__clock'+str(h)+'_steps']['duration_primary']['adult_standardized_one_hour_shorter_steps'] for h in [12,13,14])),variant+' hourly contrasts sum to total')
    check(close(a['revision']['reference_mean_steps'],sum(models[variant+'__clock'+str(h)+'_steps']['revision']['reference_mean_steps'] for h in [12,13,14])),variant+' hourly means sum to total')
source_paths=['code/21_extract_fixed_clock.py','code/22_fit_fixed_clock.py','code/23_export_fixed_clock.py','code/clock_noon.sql','code/fit_primary.py']+[f'code/fit_{v}.py' for v in ['fixed_clock_onset','fixed_clock_wake','fixed_clock_no_timing']]
manifest={p:hashlib.sha256((o/p).read_bytes()).hexdigest() for p in source_paths}
limits=['Uses recorded timestamp coordinates; participant-specific local timezone provenance remains unverified.','Tests 12:00–15:00 only, not the complete daily activity pattern.','Onset- and awakening-adjusted models estimate different conditional associations.','Observational sensitivity analyses do not establish causation; hourly results are exploratory with pointwise confidence intervals.','Original post-awakening heart-rate coverage criteria retained; no separate noon-specific heart-rate threshold imposed.']
payload={'models':models,'sample':sample,'knots':knots,'extraction':json.loads((o/'fixed_clock_extraction_status.json').read_text()),'validation':{'passed':len(checks),'failed':0,'checks':checks},'source_sha256':manifest,'limitations':limits}
(o/'fixed_clock_aggregate_results.json').write_text(json.dumps(payload,indent=2))
with (o/'fixed_clock_results.csv').open('w') as fcsv:
    w=csv.DictWriter(fcsv,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
lines=['# Fixed recorded-clock sensitivity analysis','',f"Sample: {sample['eligible_adults']:,} adults and {sample['eligible_pairs']:,} sleep–activity observations. Same sample as primary: {sample['identical_to_primary_sample']}.",'','Outcome: total steps from 12:00 inclusive to 15:00 exclusive on the awakening date. All 180 minutes must have unique, valid, nonnegative records. Missing minutes are not set to zero. Original repeated-observation eligibility is reapplied. Frozen original spline knots, equal-participant weights, fixed effects, interactions and clustered standard errors are retained.','', 'Contrast: one hour shorter-than-usual sleep versus usual duration.','']
for row in rows:
    if row['model'].endswith('__clock_noon_steps'):
        lines.append(f"- {row['model']}: {row['estimate_steps']:.2f} steps (95% CI {row['ci_lower']:.2f} to {row['ci_upper']:.2f}); {row['relative_percent']:.2f}% of observed mean {row['mean_steps']:.2f} steps.")
lines+=['',f'{len(checks)} validation checks passed, including independent pivoted-QR checks for the three noon-total models.','',*['- '+v for v in limits]]
(o/'Fixed_clock_analysis_results.md').write_text('\n'.join(lines)+'\n')
export=['fixed_clock_aggregate_results.json','fixed_clock_results.csv','Fixed_clock_analysis_results.md']+source_paths
with zipfile.ZipFile(o/'fixed_clock_delivery.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in export:z.write(o/name,name)
print(json.dumps({'sample':sample,'checks_passed':len(checks),'total_models':[r for r in rows if r['model'].endswith('__clock_noon_steps')],'delivery':'fixed_clock_delivery.zip'},indent=2),flush=True)
