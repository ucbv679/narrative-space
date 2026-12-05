"""Run the original 24-frame YOLO person detection pilot for The Hateful Eight.

Set MODEL_PATH and FRAME_INDEX below to reuse the script with another frame
index. Each run writes annotated images, CSV tables and a contact sheet.
The model detects the person class. Box numbers are local to each frame.
"""
from pathlib import Path
from datetime import datetime
import csv
import json
import math
import os
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('YOLO_CONFIG_DIR', str(ROOT / 'work/yolo-config'))
os.environ.setdefault('MPLCONFIGDIR', str(ROOT / 'work/matplotlib'))
from ultralytics import YOLO

MODEL_PATH = Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
FRAME_INDEX = ROOT / 'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames_index.csv'
SAMPLE_COUNT = 24
CONFIDENCE = 0.25
IMAGE_SIZE = 1280

if not MODEL_PATH.is_file():
    raise FileNotFoundError(MODEL_PATH)
all_frames = list(csv.DictReader(FRAME_INDEX.open(encoding='utf-8-sig')))
indices = np.linspace(0, len(all_frames)-1, min(SAMPLE_COUNT, len(all_frames)), dtype=int)
samples = [all_frames[int(i)] for i in indices]
images = [cv2.imread(r['image_path']) for r in samples]
if any(im is None for im in images):
    raise RuntimeError('One or more input images could not be read.')

RUN_DIR = ROOT / 'outputs' / ('The_Hateful_Eight_YOLO_Person_Detection_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
ANNOTATED_DIR = RUN_DIR / 'annotated'
ANNOTATED_DIR.mkdir(parents=True, exist_ok=False)

# Estimate the common letterbox boundaries from row brightness across the samples.
# These boundaries are a composition reference. YOLO receives the full original image.
row_brightness = np.stack([(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) > 16).mean(axis=1) for im in images])
active = np.quantile(row_brightness, 0.75, axis=0) > 0.4
runs=[]
start=None
for y,value in enumerate(np.r_[active,False]):
    if value and start is None: start=y
    if not value and start is not None:
        runs.append((start,y)); start=None
active_top, active_bottom = max(runs,key=lambda r:r[1]-r[0]) if runs else (0,images[0].shape[0])
print(f'Estimated active picture: y={active_top}-{active_bottom} (review visually)',flush=True)

model = YOLO(str(MODEL_PATH))
person_ids = [k for k,v in model.names.items() if v == 'person']
if not person_ids: raise RuntimeError('The model has no person class.')
frame_rows=[]
box_rows=[]
thumbs=[]
for i,(source,image) in enumerate(zip(samples,images)):
    result=model.predict(source=image,classes=person_ids,conf=CONFIDENCE,imgsz=IMAGE_SIZE,device='cpu',verbose=False)[0]
    boxes=result.boxes.xyxy.cpu().numpy()
    confidences=result.boxes.conf.cpu().numpy()
    height,width=image.shape[:2]
    annotated=image.copy()
    cv2.rectangle(annotated,(0,active_top),(width-1,active_bottom-1),(255,230,0),2)
    timestamp=float(source['requested_seconds'])
    time_label=f'{int(timestamp)//60:02d}:{int(timestamp)%60:02d}'
    for j,(box,confidence) in enumerate(zip(boxes,confidences)):
        x1,y1,x2,y2=map(float,box)
        label=f'person {j+1} {confidence:.2f}'
        cv2.rectangle(annotated,(round(x1),round(y1)),(round(x2),round(y2)),(40,240,50),3)
        label_y=max(24,round(y1)-8)
        cv2.putText(annotated,label,(round(x1),label_y),cv2.FONT_HERSHEY_SIMPLEX,.8,(0,0,0),5,cv2.LINE_AA)
        cv2.putText(annotated,label,(round(x1),label_y),cv2.FONT_HERSHEY_SIMPLEX,.8,(40,240,50),2,cv2.LINE_AA)
        clipped_h=max(0,min(y2,active_bottom)-max(y1,active_top))
        box_rows.append({'filename':source['filename'],'time_seconds':timestamp,'detection_number':j+1,'confidence':round(float(confidence),5),'x1':round(x1,2),'y1':round(y1,2),'x2':round(x2,2),'y2':round(y2,2),'center_x_normalised':round((x1+x2)/2/width,5),'center_y_in_active_frame':round(((y1+y2)/2-active_top)/(active_bottom-active_top),5),'box_area_fraction_in_active_frame':round((x2-x1)*clipped_h/(width*(active_bottom-active_top)),5)})
    cv2.putText(annotated,f'{time_label} | people: {len(boxes)}',(25,48),cv2.FONT_HERSHEY_SIMPLEX,1.1,(255,255,255),2,cv2.LINE_AA)
    path=ANNOTATED_DIR/source['filename']
    if not cv2.imwrite(str(path),annotated,[cv2.IMWRITE_JPEG_QUALITY,93]): raise RuntimeError(str(path))
    frame_rows.append({'filename':source['filename'],'time_seconds':timestamp,'time_label':time_label,'person_count':len(boxes),'annotated_image':str(path),'active_top':active_top,'active_bottom':active_bottom})
    thumb=cv2.resize(annotated,(480,270))
    tile=np.full((298,480,3),245,dtype=np.uint8)
    tile[:270]=thumb
    cv2.putText(tile,f'{time_label} | people: {len(boxes)}',(8,291),cv2.FONT_HERSHEY_SIMPLEX,.6,(10,10,10),1,cv2.LINE_AA)
    thumbs.append(tile)
    print(f'Processed {i+1}/{len(samples)} | {time_label} | {len(boxes)} person detections',flush=True)

for name,rows,fields in [('frame_summary.csv',frame_rows,list(frame_rows[0])),('person_boxes.csv',box_rows,['filename','time_seconds','detection_number','confidence','x1','y1','x2','y2','center_x_normalised','center_y_in_active_frame','box_area_fraction_in_active_frame'])]:
    with (RUN_DIR/name).open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader();writer.writerows(rows)
cols=4
sheet=np.full((math.ceil(len(thumbs)/cols)*298,cols*480,3),245,dtype=np.uint8)
for i,tile in enumerate(thumbs):
    y=(i//cols)*298;x=(i%cols)*480
    sheet[y:y+298,x:x+480]=tile
PREVIEW_PATH=RUN_DIR/'detection_preview.jpg'
assert cv2.imwrite(str(PREVIEW_PATH),sheet,[cv2.IMWRITE_JPEG_QUALITY,92])
summary={'run_dir':str(RUN_DIR),'preview':str(PREVIEW_PATH),'model':str(MODEL_PATH),'sample_count':len(samples),'total_detections':len(box_rows),'frames_with_no_detections':sum(r['person_count']==0 for r in frame_rows),'confidence':CONFIDENCE,'imgsz':IMAGE_SIZE,'active_frame_reference':[active_top,active_bottom]}
(RUN_DIR/'run_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
