from pathlib import Path
import csv,json,os
import cv2,numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'work/yolo-config'))
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
from ultralytics import YOLO
old=json.loads((ROOT/'work/yolo_pilot_result.json').read_text())
base=Path(old['run_dir'])
frames=list(csv.DictReader((base/'frame_summary.csv').open(encoding='utf-8-sig')))
source_dir=ROOT/'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames'
model=YOLO(old['model'])
print('Model end2end:',getattr(model.model,'end2end',None),flush=True)
TOP,BOTTOM=old['active_frame_reference']
records=[]
clean=np.full((8*267,3*640,3),245,np.uint8)
for i,row in enumerate(frames):
 image=cv2.imread(str(source_dir/row['filename']))
 crop=image[TOP:BOTTOM]
 pred=model.predict(source=crop,classes=[0],conf=.15,imgsz=1280,device='cpu',verbose=False)[0]
 boxes=pred.boxes.xyxy.cpu().numpy()
 scores=pred.boxes.conf.cpu().numpy()
 candidates=[]
 for b,s in zip(boxes,scores):
  candidates.append({'box':[float(b[0]),float(b[1])+TOP,float(b[2]),float(b[3])+TOP],'score':float(s)})
 records.append({'filename':row['filename'],'time_label':row['time_label'],'time_seconds':float(row['time_seconds']),'baseline_count':int(row['person_count']),'candidates':candidates})
 thumb=cv2.resize(crop,(640,233))
 x=(i%3)*640;y=(i//3)*267
 clean[y:y+233,x:x+640]=thumb
 cv2.putText(clean,f"{i+1:02d} | {row['time_label']}",(x+8,y+258),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,0,0),1,cv2.LINE_AA)
 print(row['time_label'],'baseline',row['person_count'],'crop25',sum(c['score']>=.25 for c in candidates),'crop15',len(candidates),flush=True)
(ROOT/'work/yolo_crop_trial.json').write_text(json.dumps({'top':TOP,'bottom':BOTTOM,'records':records},ensure_ascii=False,indent=2))
cv2.imwrite(str(ROOT/'work/clean24.jpg'),clean)
print('Finished',flush=True)
