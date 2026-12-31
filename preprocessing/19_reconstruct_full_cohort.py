from pathlib import Path
from datetime import datetime
import csv,json,subprocess,sys,traceback,heapq
import pyarrow.parquet as pq
import pandas as pd
root=Path.cwd()
inputs=sorted(root.glob('full_sleep_input_*'))[-1]
usage=json.loads((inputs/'query_usage.json').read_text())
assert len(usage)==3,'Wait for all three sleep inputs to finish'
cohort=pd.read_csv(sorted(root.glob('linked_cohort_agebounds_*/candidate_cohort_INTERNAL_ONLY.csv'))[-1])
ids=sorted(cohort.person_id.astype(int).unique())
out=root/('full_sleep_reconstruction_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()
(out/'INPUT_PROVENANCE.json').write_text(json.dumps({'input_directory':str(inputs),'algorithm_commit':'42d5b0790d727c1fde9a6bb2db8f3767fea510b1','batch_size':100,'naive_datetime_coordinate':'UTC placeholder only, not timezone conversion','short_wake_overlay':True},indent=2))
overlay=(root/'13_overlay_short_wakes.py').read_text()
rsource=(root/'14_reconstruct_overlay_pilot.R').read_text()
rsource=rsource.replace("ov<-tail(dirs[grepl('short_wake_overlay_',dirs)],1)","ov<-file.path(Sys.getenv('SLEEP_BATCH'),'overlay')")
rsource=rsource.replace("out<-paste0('sleep_reconstruction_overlay_',format(Sys.time(),'%Y%m%dT%H%M%SZ',tz='UTC'))","out<-file.path(Sys.getenv('SLEEP_BATCH'),'metrics')")
rsource=rsource.replace('library(hms)})','library(hms)}); setDTthreads(1)')
(out/'reconstruct_batch.R').write_text(rsource)
allowed={'asleep','awake','restless','deep','light','rem','wake'}
ledger=[]
for k in range(0,len(ids),100):
 batch=out/('batch_%04d'%(k//100));batch.mkdir();inp=batch/'input';inp.mkdir()
 bounds=[('person_id','>=',ids[k]),('person_id','<=',ids[min(k+99,len(ids)-1)])]
 for table in ['sleep_daily_summary_ext','sleep_level_short','sleep_level']:
  frame=pq.read_table(inputs/(table+'_INTERNAL_ONLY.parquet'),filters=bounds).to_pandas()
  if table=='sleep_level':
   cols=['person_id','sleep_date','start_datetime','level','duration_in_min','is_main_sleep']
   frame=frame.drop_duplicates(cols).copy()
   frame['start_datetime']=pd.to_datetime(frame.start_datetime)
   frame['_end']=frame.start_datetime+pd.to_timedelta(frame.duration_in_min,unit='m')
   invalid=frame.start_datetime.isna()|frame._end.isna()|frame.duration_in_min.le(0)|~frame.level.isin(allowed)
   bad=set(zip(frame.loc[invalid,'person_id'],frame.loc[invalid,'sleep_date'].astype(str)))
   clean=frame.loc[~invalid].sort_values(['person_id','start_datetime','_end'])
   for pid,g in clean.groupby('person_id',sort=False):
    active=[]
    for serial,row in enumerate(g.itertuples(index=False)):
     a=row.start_datetime;b=a+pd.Timedelta(minutes=row.duration_in_min);day=str(row.sleep_date)
     while active and active[0][0]<=a: heapq.heappop(active)
     if active:
      bad.add((pid,day));bad.update((pid,d) for _,_,d in active)
     heapq.heappush(active,(b,serial,day))
   pd.DataFrame(sorted(bad),columns=['person_id','sleep_date']).to_csv(batch/'prescreen_excluded_dates_INTERNAL_ONLY.csv',index=False)
   frame=frame.loc[[ (p,str(d)) not in bad for p,d in zip(frame.person_id,frame.sleep_date)]].drop(columns='_end')
  frame.to_csv(inp/(table+'_INTERNAL_ONLY.csv'),index=False)
 if frame.empty:
  (batch/'EMPTY_BATCH.txt').write_text('No valid base sleep segments; all excluded.')
  continue
 patched=overlay.replace("inp=sorted(Path('.').glob('sleep_reconstruction_input_*'))[-1]",'inp=Path('+repr(str(inp))+')')
 patched=patched.replace("out=Path('short_wake_overlay_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()",'out=Path('+repr(str(batch/'overlay'))+');out.mkdir()')
 (batch/'overlay_batch.py').write_text(patched)
 with (batch/'processing_console.txt').open('w') as log:
  subprocess.run([sys.executable,str(batch/'overlay_batch.py')],check=True,stdout=log,stderr=log)
  import os
  env=dict(os.environ,SLEEP_BATCH=str(batch))
  subprocess.run(['Rscript',str(out/'reconstruct_batch.R')],check=True,env=env,stdout=log,stderr=log)
 ledger.append({'batch':batch.name,'status':'complete'})
 (out/'BATCH_STATUS.json').write_text(json.dumps(ledger,indent=2))
 print('Completed batch',len(ledger),'of',(len(ids)+99)//100,flush=True)
# Combine only metrics and exclusions; segment data remain in individual batches.
for name in ['typical_sleep_metrics_INTERNAL_ONLY.csv','fitbit_main_metrics_INTERNAL_ONLY.csv','paired_definition_comparison_INTERNAL_ONLY.csv']:
 files=sorted(out.glob('batch_*/metrics/'+name))
 pd.concat([pd.read_csv(p) for p in files],ignore_index=True).to_csv(out/name,index=False)
files=list(out.glob('batch_*/prescreen_excluded_dates_INTERNAL_ONLY.csv'))+list(out.glob('batch_*/overlay/excluded_dates_INTERNAL_ONLY.csv'))+list(out.glob('batch_*/metrics/excluded_sleep_dates_INTERNAL_ONLY.csv'))
pd.concat([pd.read_csv(p)[['person_id','sleep_date']] for p in files],ignore_index=True).drop_duplicates().to_csv(out/'all_excluded_dates_INTERNAL_ONLY.csv',index=False)
(out/'COMPLETE.txt').write_text('Full-cohort sleep reconstruction completed. No association models fitted.')
print('FULL RECONSTRUCTION COMPLETE:',out,flush=True)
