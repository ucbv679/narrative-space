from pathlib import Path
import json
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])
records=[json.loads(x) for x in (RUN/'role_proposals.jsonl').read_text().splitlines()]
# Visually checked frames with clearly identifiable leads and no model detections.
# Manual boxes mark approximate visible extents and record their source.
fixes={386:('A',[0,190,1100,889]),388:('A',[0,190,1100,889]),390:('A',[0,190,1100,889]),394:('A',[0,190,1100,889]),408:('A',[0,190,1100,889]),890:('C',[580,190,1700,889]),892:('B',[680,190,1919,889]),922:('C',[250,190,1400,889]),924:('C',[250,190,1400,889]),936:('C',[250,190,1400,889]),1086:('C',[620,190,1760,889]),1088:('C',[620,190,1760,889]),1092:('C',[620,190,1760,889])}
audit=[]
for r in records:
 t=int(r['time_seconds'])
 if t not in fixes:continue
 role,box=fixes[t];assert not r['items']
 r['manual_reference']=True
 r['items']=[{'role':role,'box':box,'score':None,'view':'manual_approximate_visible_box','role_status':'manual_reviewed','role_assignment_method':'visual_review_of_known_visible_character','needs_human_review':False,'note':'YOLO returned no boxes. A manual box marks the approximate visible extent of the character identified in the contact sheet.'}]
 audit.append({'filename':r['filename'],'time_seconds':t,'role':role,'box':box,'reason':r['items'][0]['note']})
with (RUN/'role_proposals.jsonl').open('w') as f:
 for r in records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
(RUN/'manual_missing_box_additions.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2))
print('Added',len(audit),'manual boxes to empty detection frames. Frames reviewed at box level:',sum(r['manual_reference'] for r in records))
