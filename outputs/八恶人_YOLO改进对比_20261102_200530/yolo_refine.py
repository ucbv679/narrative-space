"""Detection refinement on 24 frames. Keep automatic outputs and review candidates separate; box counts are not true person counts."""
from pathlib import Path
from datetime import datetime
import os,json,csv,math
import cv2,numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ.setdefault('YOLO_CONFIG_DIR',str(ROOT/'work/yolo-config'))
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'work/matplotlib'))
from ultralytics import YOLO
BASE=ROOT/'outputs/\u516b\u6076\u4eba_YOLO\u8bd5\u8dd124\u5f20_20261102_195838'
FRAMES=ROOT/'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames'
MODEL=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
TOP,BOTTOM=190,889  # Checked for this interval. Re-estimate the active picture area for other footage.
LOW_CONF=.15
ACCEPT_CONF=.25
NMS_IOU=.40
RUN=ROOT/'outputs'/('\u516b\u6076\u4eba_YOLO\u6539\u8fdb\u5bf9\u6bd4_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
(RUN/'annotated').mkdir(parents=True)
(RUN/'comparison').mkdir()


def overlap(a,b):
    ax1,ay1,ax2,ay2=a;bx1,by1,bx2,by2=b
    inter=max(0,min(ax2,bx2)-max(ax1,bx1))*max(0,min(ay2,by2)-max(ay1,by1))
    aa=max(0,ax2-ax1)*max(0,ay2-ay1);bb=max(0,bx2-bx1)*max(0,by2-by1)
    return inter/max(aa+bb-inter,1e-9),inter/max(min(aa,bb),1e-9)


def suppress(candidates):
    kept=[];removed=[]
    for item in sorted(candidates,key=lambda c:c['score'],reverse=True):
        found=None
        for k in kept:
            iou,contain=overlap(item['box'],k['box'])
            # Automatically suppress by IoU only. Review containment separately to protect distinct overlapping people.
            if iou>NMS_IOU:
                found={'reason':'iou_duplicate','with_box':k['box'],'iou':round(iou,4)};break
        if found: removed.append({**item,**found})
        else: kept.append(item)
    return kept,removed


def write_csv(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def draw(image,accepted,review,label):
    canvas=image.copy()
    cv2.rectangle(canvas,(0,TOP),(canvas.shape[1]-1,BOTTOM-1),(240,200,0),2)
    for status,items,color in [('P',accepted,(50,240,50)),('REVIEW',review,(0,175,255))]:
        for i,item in enumerate(items):
            x1,y1,x2,y2=map(round,item['box'])
            cv2.rectangle(canvas,(x1,y1),(x2,y2),color,3)
            text=f'{status}{i+1} {item["score"]:.2f}'
            p=(max(0,x1),max(TOP+26,y1-8))
            cv2.putText(canvas,text,p,cv2.FONT_HERSHEY_SIMPLEX,.8,(0,0,0),5,cv2.LINE_AA)
            cv2.putText(canvas,text,p,cv2.FONT_HERSHEY_SIMPLEX,.8,color,2,cv2.LINE_AA)
    cv2.putText(canvas,label,(24,50),cv2.FONT_HERSHEY_SIMPLEX,1,(255,255,255),2,cv2.LINE_AA)
    return canvas

model=YOLO(str(MODEL))
frames=list(csv.DictReader((BASE/'frame_summary.csv').open(encoding='utf-8-sig')))
base_boxes=list(csv.DictReader((BASE/'person_boxes.csv').open(encoding='utf-8-sig')))
comparison=[];box_rows=[];details=[];thumbs=[];pairs=[]
for index,frame in enumerate(frames):
    image=cv2.imread(str(FRAMES/frame['filename']))
    if image is None:raise RuntimeError(frame['filename'])
    # Detect on both the full image and crop, retaining full-image evidence when cropping causes misses.
    raw=[]
    for view,source,offset in [('full',image,0),('cropped',image[TOP:BOTTOM],TOP)]:
        result=model.predict(source,classes=[0],conf=LOW_CONF,imgsz=1280,device='cpu',verbose=False)[0]
        for b,score in zip(result.boxes.xyxy.cpu().numpy(),result.boxes.conf.cpu().numpy()):
            raw.append({'box':[float(b[0]),max(TOP,float(b[1])+offset),float(b[2]),min(BOTTOM,float(b[3])+offset)],'score':float(score),'view':view})
    raw=[b for b in raw if b['box'][3]>b['box'][1]]
    accepted,removed=suppress([c for c in raw if c['score']>=ACCEPT_CONF])
    weak=[c for c in raw if c['score']<ACCEPT_CONF]
    weak,weak_removed=suppress(weak)
    review=[]
    for item in weak:
        # Do not display low-score local boxes already covered by a retained subject; keep them in the raw-candidate JSON.
        if not any(overlap(item['box'],a['box'])[0]>.20 or overlap(item['box'],a['box'])[1]>.80 for a in accepted): review.append(item)
    nested_pairs=[]
    for i,a in enumerate(accepted):
        for j,b in enumerate(accepted[:i]):
            iou,contain=overlap(a['box'],b['box'])
            if contain>.85:nested_pairs.append([j+1,i+1])
    baseline=[{'box':[float(r[k]) for k in ['x1','y1','x2','y2']],'score':float(r['confidence'])} for r in base_boxes if r['filename']==frame['filename']]
    label=f"{frame['time_label']} | accepted: {len(accepted)} | review: {len(review)}"
    revised=draw(image,accepted,review,label)
    assert cv2.imwrite(str(RUN/'annotated'/frame['filename']),revised)
    before=draw(image,baseline,[],f"{frame['time_label']} | BEFORE: {len(baseline)}")
    pair=np.hstack([cv2.resize(before,(960,540)),cv2.resize(revised,(960,540))])
    assert cv2.imwrite(str(RUN/'comparison'/frame['filename']),pair)
    tile=np.full((298,480,3),245,np.uint8);tile[:270]=cv2.resize(revised,(480,270))
    cv2.putText(tile,f"{frame['time_label']} | {len(baseline)} -> {len(accepted)} + {len(review)} review",(7,291),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,0,0),1,cv2.LINE_AA)
    thumbs.append(tile)
    row={'filename':frame['filename'],'time_label':frame['time_label'],'baseline_count':len(baseline),'accepted_count':len(accepted),'review_count':len(review),'raw_candidates':len(raw),'removed_high_conf_duplicates':len(removed),'nested_pair_review':json.dumps(nested_pairs),'review_required':bool(review or nested_pairs)}
    comparison.append(row)
    for status,items in [('accepted',accepted),('review_low_confidence',review)]:
        for j,item in enumerate(items):
            b=item['box']
            box_rows.append({'filename':frame['filename'],'time_label':frame['time_label'],'status':status,'box_number':j+1,'confidence':round(item['score'],5),'view':item['view'],'x1':round(b[0],2),'y1':round(b[1],2),'x2':round(b[2],2),'y2':round(b[3],2),'center_x_normalised':round((b[0]+b[2])/2/image.shape[1],5),'center_y_normalised_active':round(((b[1]+b[3])/2-TOP)/(BOTTOM-TOP),5)})
    details.append({'filename':frame['filename'],'raw':raw,'accepted':accepted,'review':review,'suppressed':removed,'weak_suppressed':weak_removed})
    print(label,flush=True)

sheet=np.full((6*298,4*480,3),245,np.uint8)
for i,tile in enumerate(thumbs):
    y=(i//4)*298;x=(i%4)*480;sheet[y:y+298,x:x+480]=tile
assert cv2.imwrite(str(RUN/'improved_preview.jpg'),sheet)
write_csv(RUN/'comparison.csv',comparison,list(comparison[0]))
write_csv(RUN/'boxes.csv',box_rows,list(box_rows[0]))
(RUN/'candidate_audit.json').write_text(json.dumps(details,ensure_ascii=False,indent=2))
summary={'run_dir':str(RUN),'sample_count':len(frames),'baseline_total':sum(r['baseline_count'] for r in comparison),'accepted_total':sum(r['accepted_count'] for r in comparison),'review_total':sum(r['review_count'] for r in comparison),'model':str(MODEL),'crop':[TOP,BOTTOM],'thresholds':{'candidate':LOW_CONF,'accepted':ACCEPT_CONF,'post_nms_iou':NMS_IOU},'note':'Accepted means the score threshold was met, not visually confirmed. Box numbers within a frame are not character IDs. Low-score candidates are not added to person counts.'}
(RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
(ROOT/'work/yolo_refine_result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
