"""Register an extracted film collection and optionally run a bounded YOLO pass."""
import argparse
import json
from math import ceil, isfinite
import os
from pathlib import Path
import re
import sys
import wave

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from database import Store, now

def register(store, slug, title, folder, duration=None):
    def sample_index(path):
        return int(path.stem.split('_')[1])
    extraction_done=(folder/'frames.complete').is_file()
    scope_file=folder/'frame-scope.json'
    scope=json.loads(scope_file.read_text()) if scope_file.is_file() else {}
    start=scope.get('start_at',0)
    stop=scope.get('stop_before')
    width,height=scope.get('frame_size',[1152,480])
    files=sorted((folder/'frames').glob('frame_*.jpg'),key=sample_index)
    if not extraction_done:
        files=files[:-2]  # Leave concurrently written images for the next pass.
    files=[path for path in files if start<=2*sample_index(path) and
           (stop is None or 2*sample_index(path)<stop)]
    complete=extraction_done if stop is None else len(files)==ceil(stop/2)-ceil(start/2)
    description='Movie project · 2-second frames' if complete else 'Movie project · frame extraction in progress'
    if start:
        description+=' · opening excluded'
    if stop is not None:
        description+=' · closing credits excluded'
    audio_path=folder/'original-audio.wav'
    audio_ready=audio_path.is_file()
    if audio_ready:
        with wave.open(str(audio_path),'rb') as audio:
            duration=audio.getnframes()/audio.getframerate()
    if duration is None:
        raise ValueError('A film duration is required until the audio has been extracted.')
    with store.connect() as conn:
        conn.execute('INSERT OR IGNORE INTO datasets(import_key,title,description,created_at) VALUES (?,?,?,?)',
                     ('film:'+slug,title,description,now()))
        dataset=conn.execute('SELECT id FROM datasets WHERE import_key=?',('film:'+slug,)).fetchone()[0]
        conn.execute('''INSERT INTO film_frame_scope(dataset_id,start_at,stop_before) VALUES (?,?,?)
                        ON CONFLICT(dataset_id) DO UPDATE SET start_at=excluded.start_at,
                        stop_before=excluded.stop_before''',(dataset,start,stop))
        names={row[0] for row in conn.execute('SELECT filename FROM frames WHERE dataset_id=?',(dataset,))}
        for path in files:
            if path.name in names:
                continue
            frame_id=conn.execute('''INSERT INTO frames(dataset_id,filename,title,time_seconds,image_path,
               width,height,active_top,active_bottom,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)''',
               (dataset,path.name,title,2*sample_index(path),str(path),width,height,0,height,now())).lastrowid
            store.rebuild_search(conn,frame_id)
        conn.execute('UPDATE datasets SET description=? WHERE id=?',(description,dataset))
    last_sample=2*sample_index(files[-1]) if files else None
    if complete:
        last_sample=scope.get('last_story_sample',last_sample)
    info={'dataset_id':dataset,'title':title,'duration':duration,'sample_interval':2,
          'audio_language':scope.get('audio_language','en'),'audio_available':audio_ready,'frame_count':len(files),'complete':complete,
          'first_story_sample':2*ceil(start/2),'last_story_sample':last_sample}
    tmp=folder/'project.new'
    tmp.write_text(json.dumps(info,indent=2)+'\n')
    tmp.replace(folder/'project.json')
    from index_screenplay_places import sync_project_locations
    if (locations := sync_project_locations(store, folder)) is not None:
        print('Published screenplay locations:', locations)
    return dataset,info

def detect(store,dataset,limit,anchors=()):
    import cv2
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(3)
    cv2.setNumThreads(1)
    with store.connect() as conn:
        frames=list(conn.execute('SELECT id,image_path,width,height,time_seconds FROM visible_frames WHERE dataset_id=? AND active_run_id IS NULL ORDER BY time_seconds',(dataset,)))
    if anchors:
        ticks={2*round(time/2) for time in anchors}
        frames=[row for row in frames if row['time_seconds'] in ticks]
    if not frames:
        return
    if len(frames)>limit:
        frames=[frames[i*(len(frames)-1)//max(1,limit-1)] for i in range(limit)]
    model=YOLO('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
    settings=json.dumps({'confidence':.25,'image_size':640,'only_person':True,'sample_interval_seconds':2})
    for start in range(0,len(frames),8):
        batch=frames[start:start+8]
        results=model.predict([row['image_path'] for row in batch],imgsz=640,conf=.25,classes=[0],
                              device='cpu',verbose=False)
        with store.connect() as conn:
            for row,result in zip(batch,results,strict=True):
                frame_id=row['id']
                if conn.execute('SELECT active_run_id FROM frames WHERE id=?',(frame_id,)).fetchone()[0] is not None:
                    continue
                run=conn.execute('INSERT INTO detection_runs(frame_id,model,kind,settings,created_at) VALUES (?,?,?,?,?)',
                                 (frame_id,'YOLO26n','local_yolo',settings,now())).lastrowid
                for box,score in zip(result.boxes.xyxy.tolist(),result.boxes.conf.tolist()):
                    x1,y1,x2,y2=box
                    conn.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method)
                       VALUES (?,'person','U',?,?,?,?,?,'automatic_unreviewed','local_yolo')''',
                       (run,score,max(0,x1),max(0,y1),min(row['width'],x2),min(row['height'],y2)))
                conn.execute('UPDATE frames SET active_run_id=? WHERE id=?',(run,frame_id))
                store.rebuild_search(conn,frame_id)
        print(f'YOLO: {min(start+8,len(frames))}/{len(frames)}',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('slug')
    parser.add_argument('title')
    parser.add_argument('--detect',type=int,default=0)
    parser.add_argument('--duration',type=float,help='Source duration in seconds while audio is being extracted.')
    parser.add_argument('--anchors-only',action='store_true')
    args=parser.parse_args()
    if not re.fullmatch(r'[a-z0-9-]+',args.slug) or args.detect<0:
        parser.error('Invalid film slug or detection limit.')
    if args.duration is not None and (not isfinite(args.duration) or args.duration <= 0):
        parser.error('Duration must be finite and positive.')
    os.environ.setdefault('YOLO_CONFIG_DIR',str(APP/'data'/'yolo_config'))
    store=Store()
    dataset,info=register(store,args.slug,args.title,APP/'data'/'film_projects'/args.slug,args.duration)
    print(info,flush=True)
    if args.detect:
        anchors = ()
        if args.anchors_only:
            path=APP/'data'/'film_projects'/args.slug/'screenplay-index.json'
            anchors=[row['time'] for row in json.loads(path.read_text())['anchors']]
        if anchors or not args.anchors_only:
            detect(store,dataset,args.detect,anchors)
