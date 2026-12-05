"""Resume-safe whole-film sampling and YOLO import without changing existing frames."""
import json
import math
import os
import sqlite3
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
os.environ.setdefault('YOLO_CONFIG_DIR', str(APP / 'data/yolo_config'))
os.environ.setdefault('MPLCONFIGDIR', str(APP / 'data/matplotlib'))
from database import Store, DEFAULT_DB, now

VIDEO = Path('/Users/luoyongsheng/Downloads/\u516b\u6076\u4eba.mp4')
OUT = APP / 'data/full_movie'
OUT.mkdir(parents=True, exist_ok=True)
PROGRESS = OUT / 'progress.json'


def main():
    import cv2
    import torch
    from ultralytics import YOLO
    torch.set_num_threads(4)
    cv2.setNumThreads(2)
    store = Store()
    backup = OUT / 'before_import.sqlite3'
    if not backup.exists():
        with sqlite3.connect(DEFAULT_DB) as source, sqlite3.connect(backup) as target:
            source.backup(target)
    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        raise RuntimeError('Cannot open source movie.')
    fps = cap.get(cv2.CAP_PROP_FPS)
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    total = math.ceil(duration / 2)
    with store.connect() as c:
        dataset = c.execute("SELECT id FROM datasets WHERE import_key='hateful-eight-study-0430-2200-v1'").fetchone()[0]
        existing = {round(r['time_seconds'], 6): dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=?', (dataset,))}
    model = YOLO('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
    settings = {'confidence': .25, 'image_size': 960, 'only_person': True, 'crop_active': True,
                'source_video': str(VIDEO), 'sample_interval_seconds': 2}
    started = time.monotonic()
    added = detected = 0

    def progress(index, status='running'):
        payload = dict(status=status, completed=index, total=total, added_this_run=added,
                       detected_this_run=detected, duration_seconds=duration,
                       elapsed_seconds=round(time.monotonic()-started, 1), updated_at=now())
        tmp = PROGRESS.with_suffix('.tmp')
        tmp.write_text(json.dumps(payload, indent=2))
        tmp.replace(PROGRESS)
        print(json.dumps(payload), flush=True)

    try:
        for i in range(total):
            seconds = i * 2
            previous = existing.get(seconds)
            if previous and previous['active_run_id'] is not None:
                if (i+1) % 50 == 0: progress(i+1)
                continue
            path = OUT / f'frame_{seconds:06d}s.jpg'
            image = cv2.imread(str(path)) if path.exists() else None
            if image is None:
                target = round(seconds * fps)
                position = round(cap.get(cv2.CAP_PROP_POS_FRAMES))
                if target < position or target-position > round(fps*4):
                    cap.set(cv2.CAP_PROP_POS_FRAMES, target)
                    position = target
                ok = True
                for _ in range(target-position+1):
                    if not cap.grab():
                        ok = False
                        break
                if ok:
                    ok, image = cap.retrieve()
                if not ok:
                    raise RuntimeError(f'Cannot decode frame at {seconds} seconds.')
                tmp = path.with_name(path.stem+'.tmp.jpg')
                if not cv2.imwrite(str(tmp), image, [cv2.IMWRITE_JPEG_QUALITY, 90]):
                    raise RuntimeError('Cannot write extracted image.')
                tmp.replace(path)
            h, w = image.shape[:2]
            # This source has the same letterboxed 1920x1080 format throughout.
            top, bottom = round(h*190/1080), round(h*889/1080)
            with store.connect() as c:
                # Recheck in case this resumable import has already inserted the sample.
                row = c.execute('SELECT id,active_run_id FROM frames WHERE dataset_id=? AND time_seconds=?', (dataset,seconds)).fetchone()
                if row:
                    fid = row['id']
                    if row['active_run_id'] is not None: continue
                else:
                    fid = c.execute('''INSERT INTO frames(dataset_id,filename,title,time_seconds,image_path,
                        width,height,active_top,active_bottom,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)''',
                        (dataset,path.name,'The Hateful Eight',seconds,str(path),w,h,top,bottom,now())).lastrowid
                    store.rebuild_search(c, fid)
                    added += 1
            result = model.predict(image[top:bottom], imgsz=960, conf=.25, classes=[0],
                                   device='cpu', verbose=False)[0]
            with store.connect() as c:
                # Never replace a version activated by the user while inference was running.
                current = c.execute('SELECT active_run_id FROM frames WHERE id=?',(fid,)).fetchone()[0]
                run = c.execute('INSERT INTO detection_runs(frame_id,model,kind,settings,created_at) VALUES (?,?,?,?,?)',
                                (fid,'YOLO26n','local_yolo',json.dumps(settings),now())).lastrowid
                for box, confidence in zip(result.boxes.xyxy.cpu().tolist(),result.boxes.conf.cpu().tolist()):
                    x1,y1,x2,y2=box
                    c.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,status,method)
                        VALUES (?,'person','U',?,?,?,?,?,'automatic_unreviewed','local_yolo')''',
                        (run,confidence,max(0,x1),max(top,y1+top),min(w,x2),min(bottom,y2+top)))
                if current is None:
                    c.execute('UPDATE frames SET active_run_id=? WHERE id=?',(run,fid))
                    store.rebuild_search(c,fid)
                c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                          (fid,'full_movie_import',json.dumps({'run_id':run,'source_seconds':seconds}),now()))
            detected += 1
            if (i+1) % 50 == 0: progress(i+1)
        with store.connect() as c:
            c.execute('UPDATE datasets SET description=? WHERE id=?',
                      ('Full film · sampled every 2 seconds · automatic detections need review; original study annotations preserved',dataset))
        progress(total,'complete')
    finally:
        cap.release()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        current = json.loads(PROGRESS.read_text()) if PROGRESS.exists() else {}
        current.update(status='failed',error=str(exc),updated_at=now())
        PROGRESS.write_text(json.dumps(current,indent=2))
        raise
