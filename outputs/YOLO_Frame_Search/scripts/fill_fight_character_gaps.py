"""Fill short, bracketed Fight Club gaps with same-shot and YOLO box evidence."""
import argparse
from collections import Counter, defaultdict
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
from math import hypot
from pathlib import Path

from fight_club_characters import CACHE, ROLE_KEYS, Store, now
from full_movie_faces import iou

METHOD = 'fight_club_continuity_v1'
CORRUPT = ((4842,4858),(5988,6004))


def snapshot(c):
    frames = {int(row['time_seconds']):dict(row) for row in c.execute('''SELECT f.*
        FROM visible_frames f JOIN datasets ds ON ds.id=f.dataset_id
        WHERE ds.import_key='film:fight-club' ORDER BY f.time_seconds''')}
    anchors = defaultdict(dict)
    for row in c.execute('''SELECT d.*,f.time_seconds FROM visible_frames f JOIN datasets ds ON ds.id=f.dataset_id
        JOIN detections d ON d.run_id=f.active_run_id
        WHERE ds.import_key='film:fight-club' AND d.rejected=0 AND d.class_name='person'
         AND d.confidence IS NOT NULL AND d.status IN ('automatic_role_match','user_reviewed','manual_reviewed')
         AND d.method!=? ORDER BY f.time_seconds''',(METHOD,)):
        if row['role'] in ROLE_KEYS.values():
            anchors[row['role']][int(row['time_seconds'])] = dict(row)
    return frames, anchors


def coords(box):
    return [box[key] for key in ('x1','y1','x2','y2')]


def generate():
    import cv2
    import imageio_ffmpeg
    import numpy as np
    import torch
    from ultralytics import YOLO

    cv2.setNumThreads(2)
    torch.set_num_threads(5)
    with Store().connect() as c:
        frames, anchors = snapshot(c)
    similarities = {(r['frame_id'],r['role']):r['similarity']
                    for r in json.loads((CACHE/'matches.json').read_text())}
    movie = next((Path.home()/'Downloads').glob('Fight.Club.1999.*.mkv'))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    @lru_cache(maxsize=36)
    def image(t):
        result = cv2.imread(frames[t]['image_path'])
        if result is None:
            raise ValueError(f'Unreadable frame at {t}')
        return result

    def no_cut(start,end):
        duration = end-start+.25
        cmd=[ffmpeg,'-v','error','-threads','2','-ss',str(start-.125),'-i',str(movie),
             '-t',str(duration),'-map','0:v:0','-an','-sn','-filter_threads','1',
             '-vf','fps=8,crop=1920:800:0:140,scale=192:80,format=gray',
             '-threads','1','-f','rawvideo','-']
        result=subprocess.run(cmd,check=False,capture_output=True)
        if result.returncode or result.stderr:
            return False
        gray=np.frombuffer(result.stdout,dtype=np.uint8)
        if len(gray)%(192*80) or len(gray)//(192*80)<8*(end-start):
            return False
        samples=gray.reshape(-1,192*80).astype(np.float32)
        if np.min(samples.std(axis=1))<5:
            return False
        delta=np.abs(samples[1:]-samples[:-1]).mean(axis=1)
        centered=samples-samples.mean(axis=1,keepdims=True)
        units=centered/np.linalg.norm(centered,axis=1,keepdims=True)
        correlation=(units[1:]*units[:-1]).sum(axis=1)
        for i,change in enumerate(delta):
            nearby=np.delete(delta[max(0,i-4):i+5],min(i,4))
            typical=max(5,float(np.median(nearby)))
            if (change>22 and correlation[i]<.73) or (
                    change>12 and change>2.25*typical and correlation[i]<.86):
                return False
        return True

    def body_hist(t,box):
        x1,y1,x2,y2 = box
        w,h = x2-x1,y2-y1
        frame=image(t)
        crop = frame[max(0,int(y1+.29*h)):min(frame.shape[0],int(y1+.70*h)),
                     max(0,int(x1+.22*w)):min(frame.shape[1],int(x2-.22*w))]
        if crop.size==0:
            return None
        hsv = cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv],[0,1,2],None,[12,5,8],[0,180,0,256,0,256])
        return hist/hist.sum()

    def trusted(t,row,role):
        return row['status']!='automatic_role_match' or similarities.get((frames[t]['id'],role),0)>=.58

    candidates=[]
    for role,positions in anchors.items():
        for start,end in zip(positions,list(positions)[1:]):
            if end-start not in (4,6,8):
                continue
            if any(start<=hi and end>=lo for lo,hi in CORRUPT):
                continue
            sequence=list(range(start,end+1,2))
            if any(t not in frames or frames[t]['active_run_id'] is not None for t in sequence[1:-1]):
                continue
            left,right=positions[start],positions[end]
            if not (trusted(start,left,role) and trusted(end,right,role)):
                continue
            left_box,right_box=coords(left),coords(right)
            if iou(left_box,right_box)<.17:
                continue
            ha,hb=body_hist(start,left_box),body_hist(end,right_box)
            if ha is None or hb is None or cv2.compareHist(ha,hb,cv2.HISTCMP_BHATTACHARYYA)>.71:
                continue
            candidates.append((role,start,end,sequence[1:-1],left,right,ha,hb))

    times=sorted({t for item in candidates for t in item[3]})
    detections={}
    if times:
        model=YOLO('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
        for begin in range(0,len(times),12):
            batch=times[begin:begin+12]
            found=model.predict([frames[t]['image_path'] for t in batch],imgsz=640,conf=.28,classes=[0],
                                device='cpu',verbose=False)
            for t,result in zip(batch,found,strict=True):
                detections[t]=list(zip(result.boxes.xyxy.tolist(),result.boxes.conf.tolist(),strict=True))
    valid=[]
    for role,start,end,gap,left,right,ha,hb in candidates:
        sequence=[]
        for t in gap:
            alpha=(t-start)/(end-start)
            expected=[(1-alpha)*a+alpha*b for a,b in zip(coords(left),coords(right),strict=True)]
            options=[]
            for box,conf in detections[t]:
                overlap=iou(box,expected)
                if overlap<.35 or min(iou(box,coords(left)),iou(box,coords(right)))<.18:
                    continue
                center_delta=hypot((box[0]+box[2]-expected[0]-expected[2])/2,
                                   (box[1]+box[3]-expected[1]-expected[3])/2)
                if center_delta>.41*max(expected[2]-expected[0],expected[3]-expected[1]):
                    continue
                hc=body_hist(t,box)
                if hc is None:
                    continue
                distance=max(cv2.compareHist(hist,hc,cv2.HISTCMP_BHATTACHARYYA) for hist in (ha,hb))
                if distance<=.70:
                    options.append((overlap-.40*distance,box,conf))
            options.sort(key=lambda item:item[0],reverse=True)
            if not options or (len(options)>1 and options[0][0]-options[1][0]<.15):
                break
            _,box,confidence=options[0]
            sequence.append({'frame_id':frames[t]['id'],'time':t,'role':role,'box':box,
                             'confidence':confidence,'anchor_ids':[left['id'],right['id']],
                             'anchor_times':[start,end]})
        if len(sequence)==len(gap):
            valid.append((start,end,sequence))
    with ThreadPoolExecutor(max_workers=4) as pool:
        checks=pool.map(lambda item:no_cut(item[0],item[1]),valid)
        verified=[p for item,same in zip(valid,checks,strict=True) if same for p in item[2]]
    counts=Counter(p['frame_id'] for p in verified)
    approved=[p for p in verified if counts[p['frame_id']]==1]
    path=CACHE/'continuity-proposals.json'
    temp=path.with_suffix('.new')
    temp.write_text(json.dumps(approved,indent=2)+'\n')
    temp.replace(path)
    print('Candidate gaps:',len(candidates),'YOLO frames checked:',len(times),'source clips checked:',len(valid),
          'proposals:',dict(Counter(p['role'] for p in approved)),flush=True)


def apply(excluded):
    store=Store()
    rows=json.loads((CACHE/'continuity-proposals.json').read_text())
    applied=Counter()
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        frames,anchors=snapshot(c)
        settings=json.dumps({'method':'short same-shot gap between matching identity anchors','max_missing_samples':3})
        for row in rows:
            t,role=row['time'],row['role']
            if t in excluded:
                continue
            frame=frames[t]
            current=[anchors[role].get(s) for s in row['anchor_times']]
            if (frame['active_run_id'] is not None or frame['id']!=row['frame_id']
                    or [r['id'] if r else None for r in current]!=row['anchor_ids']):
                continue
            run=c.execute('INSERT INTO detection_runs(frame_id,model,kind,settings,created_at) VALUES (?,?,?,?,?)',
                         (frame['id'],'YOLO26n + same-shot continuity',METHOD,settings,now())).lastrowid
            note=f"Same-shot continuity · anchors at {row['anchor_times'][0]} s and {row['anchor_times'][1]} s"
            c.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method,note)
                VALUES (?,'person',?,?,?,?,?,?,'automatic_role_match',?,?)''',
                (run,role,row['confidence'],*row['box'],METHOD,note))
            c.execute('UPDATE frames SET active_run_id=? WHERE id=?',(run,frame['id']))
            store.rebuild_search(c,frame['id'])
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                      (frame['id'],'fight_same_shot_proposal',json.dumps(row),now()))
            applied[role]+=1
    print('Applied:',dict(applied),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--exclude',type=int,nargs='*',default=[])
    args=parser.parse_args()
    if args.apply:
        apply(set(args.exclude))
    else:
        generate()
