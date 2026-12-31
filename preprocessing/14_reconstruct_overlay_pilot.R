suppressPackageStartupMessages({library(data.table);library(lubridate);library(hms)})
for (f in list.files('vendor/typical.sleep/R',full.names=TRUE,pattern='[.]R$')) source(f)
dirs<-sort(list.dirs('.',recursive=FALSE,full.names=TRUE))
inp<-tail(dirs[grepl('sleep_reconstruction_input_',dirs)],1)
out<-paste0('sleep_reconstruction_overlay_',format(Sys.time(),'%Y%m%dT%H%M%SZ',tz='UTC'))
dir.create(out)
ov<-tail(dirs[grepl('short_wake_overlay_',dirs)],1)
dat<-fread(file.path(ov,'sleep_level_overlay_INTERNAL_ONLY.csv'))
dat[,start_datetime:=as.POSIXct(start_datetime,tz='UTC')]
dat[,sleep_date:=as.Date(sleep_date)]
dat[,is_main_sleep:=tolower(as.character(is_main_sleep))=='true']
n_raw<-nrow(dat)
cols<-c('person_id','sleep_date','start_datetime','level','duration_in_min','is_main_sleep')
dat<-unique(dat,by=cols)
dat[,end_check:=start_datetime+duration_in_min*60]
setorder(dat,person_id,start_datetime,end_check)
dat[,prior_max_end:=shift(cummax(as.numeric(end_check))),by=person_id]
dat[,invalid:=is.na(start_datetime)|is.na(duration_in_min)|duration_in_min<=0|!level %in% c('asleep','awake','restless','deep','light','rem','wake')]
dat[,overlap:=!is.na(prior_max_end)&as.numeric(start_datetime)<prior_max_end]
# Exclude both sides of any unresolved overlap at the original sleep-date level.
bad<-unique(dat[invalid==TRUE|overlap==TRUE,.(person_id,sleep_date)])
prev<-dat[,.(person_id,sleep_date=shift(sleep_date),next_overlap=overlap)]
bad<-unique(rbind(bad,prev[next_overlap==TRUE&!is.na(sleep_date),.(person_id,sleep_date)]))
clean<-dat[!bad,on=.(person_id,sleep_date)]
clean<-clean[,..cols]
stopifnot(all(clean$level %in% c('asleep','awake','restless','deep','light','rem','wake')))
base<-get_sleep_metrics(as_sleep_logs(copy(clean)))
tsp_obj<-as_typical_sleep(as_sleep_logs(copy(clean)))
tsp<-get_sleep_metrics(tsp_obj)
# Recompute durations with explicit units, independently of package output.
for (d in list(base,tsp)) {
 d[,span_minutes_check:=as.numeric(difftime(sleep_offset,sleep_onset,units='mins'))]
 d[,time_in_bed_check:=as.numeric(difftime(waketime,bedtime,units='mins'))]
 d[,internal_valid:=total_sleep_time>=0&total_sleep_time<=span_minutes_check+1e-6&span_minutes_check>=0]
}
fwrite(base,file.path(out,'fitbit_main_metrics_INTERNAL_ONLY.csv'))
fwrite(tsp,file.path(out,'typical_sleep_metrics_INTERNAL_ONLY.csv'))
fwrite(bad,file.path(out,'excluded_sleep_dates_INTERNAL_ONLY.csv'))
saveRDS(tsp_obj,file.path(out,'typical_sleep_segments_INTERNAL_ONLY.rds'))
# Pair definitions using awakening date; compare only unambiguous one-to-one days.
a<-base[,.(person_id,wake_date=as.Date(sleep_offset),default_tst=total_sleep_time,default_offset=sleep_offset)]
b<-tsp[,.(person_id,wake_date=as.Date(sleep_offset),typical_tst=total_sleep_time,typical_offset=sleep_offset)]
a<-a[,if(.N==1).SD,by=.(person_id,wake_date)]
b<-b[,if(.N==1).SD,by=.(person_id,wake_date)]
paired<-merge(a,b,by=c('person_id','wake_date'))
paired[,tst_difference:=typical_tst-default_tst]
paired[,wake_difference_minutes:=as.numeric(difftime(typical_offset,default_offset,units='mins'))]
fwrite(paired,file.path(out,'paired_definition_comparison_INTERNAL_ONLY.csv'))
suppress_n<-function(n) if(n<20)'<20' else as.character(n)
report<-c('Technical pilot only; no association models.',paste('Pinned author commit:','42d5b0790d727c1fde9a6bb2db8f3767fea510b1'),paste('Raw segments:',suppress_n(n_raw)),paste('Exact duplicate rows:',suppress_n(n_raw-nrow(dat))),paste('Excluded original sleep dates:',suppress_n(nrow(bad))),paste('Default main episodes:',suppress_n(nrow(base))),paste('Typical sleep episodes:',suppress_n(nrow(tsp))),paste('Typical episodes failing internal duration checks:',suppress_n(sum(!tsp$internal_valid))),paste('Paired awakening dates:',suppress_n(nrow(paired))),paste('Pairs differing in total sleep time:',suppress_n(sum(abs(paired$tst_difference)>1e-6))),paste('Pairs differing in final awakening:',suppress_n(sum(abs(paired$wake_difference_minutes)>1e-6))))
writeLines(report,file.path(out,'RECONSTRUCTION_SUMMARY.txt'))
cat(paste(report,collapse='
'),'
Saved:',out,'
')
