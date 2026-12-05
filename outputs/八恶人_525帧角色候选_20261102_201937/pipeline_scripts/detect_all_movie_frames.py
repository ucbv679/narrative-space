from pathlib import Path
from datetime import datetime
import json,csv,os,time
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'work/yolo-config'))
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
import cv2,torch
from ultralytics import YOLO
ROLE_SOURCE=ROOT/'outputs/\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_20261102_201108/role_map.json'
meta=json.loads(ROLE_SOURCE.read_text())
FRAMES=Path(meta['source_frames'])
rows=list(csv.DictReader((FRAMES.parent/'frames_index.csv').open(encoding='utf-8-sig')))
manual={r['filename']:r for r in meta['frames']}
RUN=ROOT/'outputs'/('\u516b\u6076\u4eba_525\u5e27\u89d2\u8272\u5019\u9009_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
RUN.mkdir(parents=True)
(ROOT/'work/full_movie_run.json').write_text(json.dumps({'run_dir':str(RUN),'frames_dir':str(FRAMES),'role_source':str(ROLE_SOURCE)},ensure_ascii=False))
(RUN/'config.json').write_text(json.dumps({'frame_count':len(rows),'imgsz':1280,'conf_candidate':.15,'conf_accept':.25,'nms_iou':.4,'crop_y':[190,889],'source_role_map':str(ROLE_SOURCE),'note':'24 frames manually reviewed; other frames are automatic proposals until reviewed.'},ensure_ascii=False,indent=2))

def overlap(a,b):
    ax1,ay1,ax2,ay2=a;bx1,by1,bx2,by2=b
    inter=max(0,min(ax2,bx2)-max(ax1,bx1))*max(0,min(ay2,by2)-max(ay1,by1))
    aa=max(0,ax2-ax1)*max(0,ay2-ay1);bb=max(0,bx2-bx1)*max(0,by2-by1)
    return inter/max(aa+bb-inter,1e-9),inter/max(min(aa,bb),1e-9)

def nms(items):
    kept=[]
    for item in sorted(items,key=lambda x:x['score'],reverse=True):
        if not any(overlap(item['box'],k['box'])[0]>.4 for k in kept):kept.append(item)
    return kept

model=YOLO('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
start=time.monotonic()
raw_path=RUN/'detections.jsonl'
with raw_path.open('w') as out:
 for i,row in enumerate(rows):
    record={'filename':row['filename'],'time_seconds':float(row['requested_seconds']),'items':[],'manual_reference':row['filename'] in manual}
    if record['manual_reference']:
        for a in manual[row['filename']]['annotations']:
            record['items'].append({'box':a['box'],'score':a.get('detection_confidence'),'view':a['box_source'],'role':a['role'],'role_status':'manual_reviewed' if a['role']!='U' else 'manual_uncertain','note':a['note']})
    else:
        image=cv2.imread(str(FRAMES/row['filename']))
        if image is None:raise RuntimeError(row['filename'])
        raw=[]
        for view,source,offset in [('full',image,0),('cropped',image[190:889],190)]:
            result=model.predict(source,classes=[0],conf=.15,imgsz=1280,device='cpu',verbose=False)[0]
            for box,score in zip(result.boxes.xyxy.cpu().numpy(),result.boxes.conf.cpu().numpy()):
                x1,y1,x2,y2=map(float,box);y1=max(190,y1+offset);y2=min(889,y2+offset)
                if x2>x1 and y2>y1:raw.append({'box':[x1,y1,x2,y2],'score':float(score),'view':view})
        high=nms([x for x in raw if x['score']>=.25])
        low=nms([x for x in raw if x['score']<.25])
        low=[x for x in low if not any(overlap(x['box'],k['box'])[0]>.2 or overlap(x['box'],k['box'])[1]>.8 for k in high)]
        for x in high:x.update({'role':'U','role_status':'unassigned_detection','note':'YOLO candidate; not yet manually reviewed'})
        for x in low:x.update({'role':'U','role_status':'low_confidence_detection','note':'Low-confidence candidate; do not count as confirmed person'})
        record['items']=high+low
        record['raw_candidate_count']=len(raw)
    out.write(json.dumps(record,ensure_ascii=False)+'\n');out.flush()
    if (i+1)%25==0 or i+1==len(rows):
        progress={'completed_frames':i+1,'total_frames':len(rows),'elapsed_seconds':round(time.monotonic()-start,1)}
        (RUN/'progress.json').write_text(json.dumps(progress))
        print(json.dumps(progress),flush=True)
print('DETECTION_COMPLETE',RUN,flush=True)
