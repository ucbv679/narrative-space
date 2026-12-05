"""Local, read-only spatial evidence pilot; never edits film annotations."""
import os
os.environ.setdefault('HF_HUB_DISABLE_XET', '1')
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'false')
import json, sqlite3, time
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw

APP = Path(__file__).resolve().parents[1]
OUT = APP/'data/spatial_layout_trial'
TIMES = [2430,2432,2434,2490,2492,2494,3240,3242,3244,3300,3302,3304,3630,3632,3634]
PROMPT = 'a door. a window. a table. a chair. a fireplace. a counter. a wooden pillar. a piano.'

def save(name, data):
    (OUT/name).write_text(json.dumps(data, indent=2))

def main():
    import torch
    from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
    torch.set_num_threads(4)
    OUT.mkdir(parents=True, exist_ok=True)
    model_dir = OUT/'models/grounding-dino-tiny'
    if not (model_dir/'config.json').exists():
        from huggingface_hub import snapshot_download
        print('Downloading official Grounding DINO tiny weights', flush=True)
        snapshot_download('IDEA-Research/grounding-dino-tiny', local_dir=model_dir,
            allow_patterns=['*.json','*.txt','*.safetensors'], max_workers=2)
    processor = AutoProcessor.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForZeroShotObjectDetection.from_pretrained(model_dir, local_files_only=True).eval()
    c = sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro', uri=True)
    c.row_factory = sqlite3.Row
    rows = [dict(c.execute('SELECT * FROM frames WHERE dataset_id=1 AND time_seconds=?', (t,)).fetchone()) for t in TIMES]
    results=[]; images=[]; descriptors=[]; keypoints=[]
    sift=cv2.SIFT_create(nfeatures=2500)
    start=time.monotonic()
    for i,r in enumerate(rows):
        im=Image.open(r['image_path']).convert('RGB').crop((0,r['active_top'],r['width'],r['active_bottom']))
        im.thumbnail((960,960));images.append(im)
        inp=processor(images=im,text=PROMPT,return_tensors='pt',size={'shortest_edge':480,'longest_edge':960})
        with torch.inference_mode(): pred=model(**inp)
        res=processor.post_process_grounded_object_detection(pred,inp.input_ids,box_threshold=.28,text_threshold=.25,target_sizes=[im.size[::-1]])[0]
        boxes=[{'label':label,'score':round(float(score),4),'box':[round(float(v),2) for v in box]} for label,score,box in zip(res['labels'],res['scores'],res['boxes'])]
        record={'frame_id':r['id'],'time_seconds':r['time_seconds'],'image_path':r['image_path'],'image_size':list(im.size),'detections':boxes}
        results.append(record)
        # Restrict feature matching to the static visible background where stored person boxes exist.
        grey=cv2.cvtColor(np.array(im),cv2.COLOR_RGB2GRAY);mask=np.full(grey.shape,255,np.uint8)
        scale=im.width/r['width']
        for b in c.execute("SELECT x1,y1,x2,y2 FROM detections WHERE run_id=? AND rejected=0 AND class_name='person'",(r['active_run_id'],)):
            x1,y1,x2,y2=b
            cv2.rectangle(mask,(max(0,int(x1*scale)-5),max(0,int((y1-r['active_top'])*scale)-5)),(min(im.width,int(x2*scale)+5),min(im.height,int((y2-r['active_top'])*scale)+5)),0,-1)
        kp,desc=sift.detectAndCompute(grey,mask);keypoints.append(kp);descriptors.append(desc)
        marked=im.copy();draw=ImageDraw.Draw(marked)
        for b in boxes:
            draw.rectangle(b['box'],outline='#ffd36b',width=2);draw.text((b['box'][0]+3,b['box'][1]+2),f"{b['label']} {b['score']:.2f}",fill='#ffd36b',stroke_width=1,stroke_fill='black')
        marked.save(OUT/f"detected_{int(r['time_seconds']):06d}.jpg")
        im.save(OUT/f"view_{int(r['time_seconds']):06d}.jpg")
        save('detections.json',results)
        print(json.dumps({'completed':i+1,'total':len(rows),'seconds':round(time.monotonic()-start,1),'boxes':len(boxes)}),flush=True)
    pairs=[];bf=cv2.BFMatcher()
    for i in range(len(rows)):
        for j in range(i+1,len(rows)):
            if descriptors[i] is None or descriptors[j] is None:continue
            good=[m for m,n in bf.knnMatch(descriptors[i],descriptors[j],k=2) if m.distance<.7*n.distance]
            if len(good)<12:continue
            a=np.float32([keypoints[i][m.queryIdx].pt for m in good]);b=np.float32([keypoints[j][m.trainIdx].pt for m in good])
            H,inliers=cv2.findHomography(a,b,cv2.RANSAC,3)
            n=int(inliers.sum()) if inliers is not None else 0
            if n<12:continue
            spread1=float(cv2.contourArea(cv2.convexHull(a[inliers.ravel()==1]))/(images[i].width*images[i].height))
            spread2=float(cv2.contourArea(cv2.convexHull(b[inliers.ravel()==1]))/(images[j].width*images[j].height))
            accepted=n>=20 and min(spread1,spread2)>=.03 and n/len(good)>=.4
            pair={'a':rows[i]['time_seconds'],'b':rows[j]['time_seconds'],'ratio_matches':len(good),'homography_inliers':n,'coverage':[spread1,spread2],'accepted':accepted,'meaning':'Shared image background only; not a camera pose or floor-plane transform.'}
            pairs.append(pair)
            if accepted:
                good_in=[m for m,v in zip(good,inliers.ravel()) if v][:60]
                match=cv2.drawMatches(np.array(images[i]),keypoints[i],np.array(images[j]),keypoints[j],good_in,None,flags=2)
                Image.fromarray(match).save(OUT/f"match_{int(pair['a'])}_{int(pair['b'])}.jpg")
    save('matches.json',pairs)
    summary={'status':'complete','frames':len(rows),'model':'IDEA-Research/grounding-dino-tiny','prompt':PROMPT,'detections':sum(len(r['detections']) for r in results),'accepted_background_pairs':sum(p['accepted'] for p in pairs),'elapsed_seconds':round(time.monotonic()-start,1),'metric_reconstruction':False,'limitations':['Detections are unreviewed model proposals.','Homography is a background-consistency test, not a floor plan or a camera calibration.','No real-world scale or hidden walls can be inferred here.'],'database_changes':0}
    save('summary.json',summary);print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
