from pathlib import Path
from datetime import datetime,timedelta
from collections import defaultdict
import csv,json
def dt(s): return datetime.fromisoformat(s).replace(tzinfo=None)
def split_segment(a,b,label,wakes):
 cuts=sorted({a,b}|{max(a,x) for x,y in wakes if x<b and y>a}|{min(b,y) for x,y in wakes if x<b and y>a})
 return [(x,y,'wake' if any(p<y and q>x for p,q in wakes) else label) for x,y in zip(cuts,cuts[1:])]
a=datetime(2023,1,1);b=a+timedelta(minutes=10)
test=split_segment(a,b,'light',[(a+timedelta(minutes=2),a+timedelta(minutes=4)),(a+timedelta(minutes=3),a+timedelta(minutes=5))])
assert sum((y-x).total_seconds() for x,y,l in test if l=='wake')==180
assert sum((y-x).total_seconds() for x,y,l in test)==600
assert split_segment(a,b,'wake',[(a,b)])==[(a,b,'wake')]
inp=sorted(Path('.').glob('sleep_reconstruction_input_*'))[-1]
out=Path('short_wake_overlay_'+datetime.now().strftime('%Y%m%dT%H%M%SZ'));out.mkdir()
def read(n): return list(csv.DictReader((inp/(n+'_INTERNAL_ONLY.csv')).open()))
logs=defaultdict(set)
for r in read('sleep_daily_summary_ext'): logs[r['person_id']].add((dt(r['sleep_start_time']),dt(r['sleep_end_time']),r['sleep_log_id']))
wakes=defaultdict(list)
for r in read('sleep_level_short'):
 if r['level']!='wake': raise ValueError('Unexpected short stage label; review before overlay')
 x=dt(r['start_datetime']);y=x+timedelta(minutes=float(r['duration_in_min']))
 if y<=x: raise ValueError('Invalid short interval')
 wakes[(r['person_id'],r['sleep_log_id'])].append((x,y))
raw=read('sleep_level');result=[];bad=set();unmatched=0;changed=0
for r in raw:
 x=dt(r['start_datetime']);y=x+timedelta(minutes=float(r['duration_in_min']))
 if r['level'] not in ('asleep','awake','restless','deep','light','rem','wake') or y<=x:
  bad.add((r['person_id'],r['sleep_date']));continue
 matches=[lid for p,q,lid in logs[r['person_id']] if p<=x and q>=y]
 if len(matches)>1:
  bad.add((r['person_id'],r['sleep_date']));continue
 if not matches:
  unmatched+=1;bad.add((r['person_id'],r['sleep_date']));continue
 w=wakes[(r['person_id'],matches[0])] if matches else []
 parts=split_segment(x,y,r['level'],w)
 assert abs(sum((q-p).total_seconds() for p,q,l in parts)-(y-x).total_seconds())<1e-6
 changed+=int(any(l!=r['level'] for p,q,l in parts))
 for p,q,l in parts:
  z=dict(r);z.update(start_datetime=p.isoformat(sep=' '),duration_in_min=(q-p).total_seconds()/60,level=l);result.append(z)
with (out/'excluded_dates_INTERNAL_ONLY.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['person_id','sleep_date']);w.writerows(sorted(bad))
result=[r for r in result if (r['person_id'],r['sleep_date']) not in bad]
with (out/'sleep_level_overlay_INTERNAL_ONLY.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=raw[0].keys());w.writeheader();w.writerows(result)
sup=lambda n:'<20' if n<20 else str(n)
report={'synthetic_overlap_tests':'passed','raw_segments':sup(len(raw)),'segments_changed_to_include_short_wake':sup(changed),'unresolved_input_dates_excluded':sup(len(bad)),'segments_without_extended_log_match':sup(unmatched),'output_segments':sup(len(result))}
(out/'OVERLAY_SUMMARY.json').write_text(json.dumps(report,indent=2))
print(report);print('Saved:',out)
