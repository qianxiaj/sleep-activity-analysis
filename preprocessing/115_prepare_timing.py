from pathlib import Path
import json
import numpy as np
import pandas as pd
root=Path('/home/jupyter/Sleep Study')
out=root/'activity_timing_20260918'
x=pd.read_parquet(root/'model_preparation_20260916/primary_prepared_INTERNAL_ONLY.parquet')
b=pd.read_parquet(out/'blocks_3h_INTERNAL_ONLY.parquet')
assert x.window_id.is_unique and b.window_id.is_unique
steps=[f'block{i}_steps' for i in range(4)]
cover=[f'block{i}_covered_minutes' for i in range(4)]
m=x.merge(b,on='window_id',how='left',validate='one_to_one',indicator=True)
for c in steps+cover+['weighted_step_sum','steps_12h']:
    m[c]=pd.to_numeric(m[c],errors='coerce')
m['sum_3h_steps']=m[steps].sum(axis=1,min_count=4)
m['max_block_coverage_error']=np.max(np.abs(m[cover].to_numpy(dtype=float)-180),axis=1)
m['reconciliation_error']=m.sum_3h_steps-m.weighted_step_sum
ok=(m._merge=='both') & (m.max_block_coverage_error<0.0001) & m[steps].notna().all(axis=1) & (m[steps]>=0).all(axis=1) & (m.reconciliation_error.abs()<0.0001) & m.steps_valid.fillna(False)
counts={'prepared_windows':int(len(x)),'extracted_windows':int(len(b)),'matched_windows':int((m._merge=='both').sum()),'complete_3h_windows':int((m.max_block_coverage_error<0.0001).sum()),'reconciled_windows':int((m.reconciliation_error.abs()<0.0001).sum()),'valid_timing_windows':int(ok.sum()),'valid_timing_adults':int(m.loc[ok,'person_id'].nunique()),'max_absolute_reconciliation_error':float(m.reconciliation_error.abs().max()),'max_absolute_coverage_error_minutes':float(m.max_block_coverage_error.max())}
(out/'BLOCK_QC_INTERNAL_ONLY.json').write_text(json.dumps(counts,indent=2))
print(json.dumps(counts,indent=2),flush=True)
assert ok.sum()>100000
z=m.loc[ok].drop(columns=['_merge']).copy()
z['timing_contrast_steps']=z.block0_steps-z.block3_steps
z.to_parquet(out/'timing_prepared_INTERNAL_ONLY.parquet',index=False)
