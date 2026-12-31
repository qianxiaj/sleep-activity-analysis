from pathlib import Path
import numpy as np,pandas as pd,json
out=sorted(Path('.').glob('full_activity_*'))[-1]
inp=sorted(Path('.').glob('full_sleep_input_*'))[-1]
w=pd.read_parquet(out/'analysis_windows_INTERNAL_ONLY.parquet',columns=['window_id','person_id','sleep_offset'])
s=pd.read_parquet(inp/'sleep_daily_summary_ext_INTERNAL_ONLY.parquet',columns=['person_id','sleep_start_time','sleep_end_time'])
s['start']=pd.to_datetime(s.sleep_start_time,errors='coerce');s['end']=pd.to_datetime(s.sleep_end_time,errors='coerce')
s=s[s.start.notna()&s.end.gt(s.start)].drop_duplicates(['person_id','start'])
def next_start_flags(starts,wakes):
 starts=np.sort(np.asarray(starts,dtype='int64')); wakes=np.asarray(wakes,dtype='int64')
 i=np.searchsorted(starts,wakes,side='left'); ok=i<len(starts)
 result=np.zeros(len(wakes),dtype=bool)
 result[ok]=starts[i[ok]]<wakes[ok]+12*3600*10**9
 return result
# Exactly the endpoint is outside a half-open 12-hour interval.
assert next_start_flags([0,12*3600*10**9],[0,1,12*3600*10**9+1]).tolist()==[True,True,False]
assert next_start_flags([12*3600*10**9],[0]).tolist()==[False]
lookup={pid:g.start.to_numpy(dtype='datetime64[ns]').astype('int64') for pid,g in s.groupby('person_id',sort=False)}
w['subsequent_recorded_sleep_starts_within_12h']=False
for pid,g in w.groupby('person_id',sort=False):
 wakes=pd.to_datetime(g.sleep_offset).to_numpy(dtype='datetime64[ns]').astype('int64')
 w.loc[g.index,'subsequent_recorded_sleep_starts_within_12h']=next_start_flags(lookup.get(pid,[]),wakes)
w[['window_id','subsequent_recorded_sleep_starts_within_12h']].to_parquet(out/'subsequent_sleep_flags_INTERNAL_ONLY.parquet',index=False)
(out/'SUBSEQUENT_SLEEP_METHOD.md').write_text('Flags a valid recorded sleep log starting at or after final awakening and before the 12-hour outcome endpoint. Uses all extracted daily sleep logs, including non-main logs. This is a sensitivity flag, not a primary exclusion. Absence of a log does not establish absence of naps. Partial recording and clock alignment remain limitations. Boundary tests passed. No participant records printed.\n')
print('Subsequent recorded-sleep flags saved internally; boundary tests passed.')
