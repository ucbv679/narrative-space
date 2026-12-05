"""Read-only shot/track pilot for 95:00–103:00; never changes library labels."""
import os,sys,json,time,subprocess,argparse,hashlib
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP/'data/tracking_deps'));sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
sys.path.append(str(APP/'data/face_trial_env/lib/python3.12/site-packages'))
os.environ['YOLO_CONFIG_DIR']=str(APP/'data/yolo_config')
os.environ['MPLCONFIGDIR']=str(APP/'data/matplotlib')
os.environ['YOLO_AUTOINSTALL']='false'
from database import Store,now
from full_movie_faces import iou,save
OUT=APP/'data/shot_review_pilot'
START=5700.;END=6180.


def main():
    global OUT,START,END
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start',type=float,default=START);parser.add_argument('--end',type=float,default=END)
    parser.add_argument('--out',type=Path,default=OUT);parser.add_argument('--threads',type=int,default=4)
    parser.add_argument('--model',type=Path,default=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt'))
    args=parser.parse_args();OUT=args.out.resolve();START=args.start;END=args.end
    if START<0 or END<=START:raise ValueError('Invalid movie time range.')
    OUT.mkdir(parents=True,exist_ok=True)
    import cv2,numpy as np,torch,imageio_ffmpeg
    from scenedetect import detect,AdaptiveDetector
    from ultralytics import YOLO
    from scipy.optimize import linear_sum_assignment
    cv2.setNumThreads(1);torch.set_num_threads(args.threads)
    fingerprint={'start':START,'end':END,'model_sha256':hashlib.sha256(args.model.read_bytes()).hexdigest(),'fps':4,'size':[352,960],'version':2}
    manifest=OUT/'generation.json'
    if manifest.exists() and json.loads(manifest.read_text())!=fingerprint:raise ValueError('Generation settings changed; choose a new output folder.')
    save(OUT,'generation.json',fingerprint)
    start=time.monotonic();preview=OUT/'preview.mp4'
    save(OUT,'progress.json',{'status':'preparing_video','updated_at':now()})
    if not preview.exists():
        command=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-ss',str(START),'-i','/Users/luoyongsheng/Downloads/\u516b\u6076\u4eba.mp4','-t',str(END-START),'-an','-vf','crop=1920:698:0:190,scale=960:350,fps=12','-c:v','libx264','-preset','veryfast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart','-threads','2','-y',str(OUT/'preview.tmp.mp4')]
        subprocess.run(command,check=True);(OUT/'preview.tmp.mp4').replace(preview)
    scene_file=OUT/'shots.json'
    if scene_file.exists():shots=json.loads(scene_file.read_text())
    else:
        save(OUT,'progress.json',{'status':'detecting_shots','updated_at':now()})
        cuts=detect(str(preview),AdaptiveDetector(min_scene_len=6,min_content_val=12),show_progress=False,start_in_scene=True)
        shots=[{'id':i+1,'start':START+a.get_seconds(),'end':min(END,START+b.get_seconds())} for i,(a,b) in enumerate(cuts)]
        if not shots:shots=[{'id':1,'start':START,'end':END}]
        save(OUT,'shots.json',shots)
    config=OUT/'tracker.yaml'
    config.write_text('''tracker_type: botsort
track_high_thresh: 0.35
track_low_thresh: 0.10
new_track_thresh: 0.40
track_buffer: 8
match_thresh: 0.75
fuse_score: true
gmc_method: sparseOptFlow
proximity_thresh: 0.5
appearance_thresh: 0.8
with_reid: false
model: auto
''')
    model=YOLO(args.model,task='detect')
    store=Store()
    with store.connect() as c:
        frames=[dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=1 AND time_seconds>=? AND time_seconds<? ORDER BY time_seconds',(START,END))]
        library=[dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.time_seconds,r.reviewed FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id WHERE f.dataset_id=1 AND f.time_seconds>=? AND f.time_seconds<? AND d.class_name='person' AND d.rejected=0''',(START,END))]
    bytime={int(f['time_seconds']):f for f in frames};byframe={}
    for r in library:byframe.setdefault(r['frame_id'],[]).append(r)
    crops=OUT/'crops';crops.mkdir(exist_ok=True)
    checkpoints=OUT/'checkpoints';checkpoints.mkdir(exist_ok=True)
    completed={int(p.stem.split('_')[1]) for p in checkpoints.glob('shot_*.json')}
    cap=cv2.VideoCapture(str(preview));fps=cap.get(cv2.CAP_PROP_FPS);count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT));shot_index=0;last_shot=None;tracks={};processed=0
    if not cap.isOpened() or count<=0 or abs(fps-12)>.01:raise RuntimeError('The preview video is incomplete or has an unexpected frame rate.')
    for shot_id in completed:
        for track in json.loads((checkpoints/f'shot_{shot_id}.json').read_text()):tracks[track['key']]=track
    def checkpoint(shot_id):
        if shot_id is not None and shot_id not in completed:
            save(checkpoints,f'shot_{shot_id}.json',[t for t in tracks.values() if t['shot_id']==shot_id])
            completed.add(shot_id)
    for index in range(count):
        if not cap.grab():break
        if index%3:continue
        ok,image=cap.retrieve()
        if not ok:raise RuntimeError('Preview frame decode failed.')
        t=START+index/fps
        if t>=END:break
        while shot_index+1<len(shots) and t>=shots[shot_index]['end']:shot_index+=1
        shot=shots[shot_index]
        if last_shot!=shot['id']:
            checkpoint(last_shot)
            if model.predictor is not None:
                for tracker in getattr(model.predictor,'trackers',[]):tracker.reset()
            last_shot=shot['id']
        if shot['id'] in completed:
            processed+=1;continue
        result=model.track(image,persist=True,tracker=str(config),classes=[0],conf=.15,iou=.5,imgsz=[352,960],device='cpu',verbose=False,max_det=20)[0]
        nodes=[]
        if result.boxes.id is not None:
            for box,trackid,confidence in zip(result.boxes.xyxy.cpu().tolist(),result.boxes.id.cpu().tolist(),result.boxes.conf.cpu().tolist()):
                x1,y1,x2,y2=box
                if confidence<.20 or x2-x1<10 or y2-y1<16:continue
                x1=max(0,x1);x2=min(960,x2);y1=max(0,y1);y2=min(350,y2)
                roi=image[int(y1):max(int(y1)+1,int(y2)),int(x1):max(int(x1)+1,int(x2))]
                if roi.size==0:continue
                key=f"s{shot['id']}_t{int(trackid)}";name=f'{key}_{index}.jpg'
                thumb=roi
                if max(thumb.shape[:2])>320:thumb=cv2.resize(thumb,(max(1,round(thumb.shape[1]*320/max(thumb.shape[:2]))),max(1,round(thumb.shape[0]*320/max(thumb.shape[:2])))))
                cv2.imwrite(str(crops/name),thumb,[cv2.IMWRITE_JPEG_QUALITY,88])
                sharp=float(cv2.Laplacian(cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY),cv2.CV_64F).var())
                node={'index':index,'time':round(t,4),'video_box':[x1,y1,x2,y2],'box':[x1*2,190+y1*698/350,x2*2,190+y2*698/350],
                      'confidence':confidence,'quality':float(np.log1p(sharp)+.3*np.log1p(roi.shape[0]*roi.shape[1])+confidence),'crop':'crops/'+name,'mapping':None}
                track=tracks.setdefault(key,{'key':key,'shot_id':shot['id'],'local_id':int(trackid),'samples':[]});track['samples'].append(node);nodes.append(node)
        # Only exact legacy sample times may update a library detection.
        nearest=round(t/2)*2;frame=bytime.get(nearest) if abs(t-nearest)<.06 else None
        if frame and nodes:
            candidates=byframe.get(frame['id'],[])
            if candidates:
                overlap=np.asarray([[iou(n['box'],[r[k] for k in ('x1','y1','x2','y2')]) for r in candidates] for n in nodes])
                human=np.asarray([r['status'] in ('manual_reviewed','user_reviewed') or r['reviewed'] for r in candidates])
                rr,cc=linear_sum_assignment(1-overlap-.03*human)
                for a,b in zip(rr,cc):
                    if overlap[a,b]<.45:continue
                    row=candidates[b]
                    nodes[a]['mapping']={'detection_id':row['id'],'frame_id':row['frame_id'],'run_id':row['run_id'],'box':[row[k] for k in ('x1','y1','x2','y2')],'iou':float(overlap[a,b])}
        processed+=1
        if processed%100==0:
            progress={'status':'tracking','processed_samples':processed,'total_samples':(count+2)//3,'shots':len(shots),'tracks':len(tracks),'updated_at':now(),'elapsed_seconds':round(time.monotonic()-start,1)}
            save(OUT,'progress.json',progress);print(json.dumps(progress),flush=True)
    cap.release()
    if processed!=(count+2)//3:raise RuntimeError(f'Preview decode stopped early: processed {processed} of {(count+2)//3} samples.')
    checkpoint(last_shot)
    valid=[]
    for track in tracks.values():
        samples=track['samples'];end=min(END,shots[track['shot_id']-1]['end'],samples[-1]['time']+.25);track.update(start=samples[0]['time'],end=end,duration=round(end-samples[0]['time'],3),mean_confidence=float(np.mean([n['confidence'] for n in samples])))
        track['short']=len(samples)<4 or track['duration']<1
        valid.append(track)
    save(OUT,'tracks.json',valid)
    mapped={n['mapping']['detection_id'] for t in valid for n in t['samples'] if n['mapping']}
    stats={'created_at':now(),'start':START,'end':END,'sample_fps':4,'preview_fps':fps,'dense_samples':processed,'shots':len(shots),'tracks':len(valid),'long_tracks':sum(not t['short'] for t in valid),'short_tracks':sum(t['short'] for t in valid),'mapped_library_boxes':len(mapped),'library_boxes_in_scope':len(library),'existing_library_frames':len(frames),'elapsed_seconds':round(time.monotonic()-start,1),'identity_changes':0,'tracking':'BoT-SORT, motion compensation, no cross-cut continuation; no extra ReID model','cuts':'PySceneDetect AdaptiveDetector; boundaries and tracks remain estimates requiring inspection'}
    save(OUT,'summary.json',stats);save(OUT,'progress.json',{'status':'complete',**stats});print(json.dumps(stats),flush=True)


if __name__=='__main__':main()
