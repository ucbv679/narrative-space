"""Find the Narrator and Tyler with verified face references and local YOLO."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
PROJECT = APP / 'data/film_projects/fight-club'
CACHE = PROJECT / 'character_detection'
ROLE_KEYS = {'Jack': 'FCJ', 'Tyler': 'FCT'}
os.environ.setdefault('NO_ALBUMENTATIONS_UPDATE', '1')
os.environ.setdefault('MPLCONFIGDIR', str(APP / 'data/face_trial/matplotlib'))
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('YOLO_CONFIG_DIR', str(APP / 'data/yolo_config'))
sys.path.insert(0, str(APP))
from database import Store, now


def read_frames(project=PROJECT):
    dataset = json.loads((project / 'project.json').read_text())['dataset_id']
    with Store().connect() as conn:
        return [dict(row) for row in conn.execute(
            'SELECT id,time_seconds,image_path,width,height,active_run_id FROM visible_frames WHERE dataset_id=? ORDER BY time_seconds',
            (dataset,))]


def scan(project=PROJECT, cache=CACHE):
    import cv2
    import numpy as np
    import onnxruntime as ort
    from insightface.app import FaceAnalysis

    frames = read_frames(project)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    cv2.setNumThreads(1)
    app = FaceAnalysis(name='buffalo_l', root=str(APP / 'data/insightface'),
                       allowed_modules=['recognition', 'detection'],
                       providers=['CPUExecutionProvider'], sess_options=opts)
    app.prepare(ctx_id=-1, det_size=(640, 288), det_thresh=.57)
    if frames:
        app.get(np.zeros((frames[0]['height'], frames[0]['width'], 3),dtype=np.uint8))

    def find_faces(frame):
        image = cv2.imread(frame['image_path'])
        if image is None:
            raise ValueError('Unreadable image: ' + frame['image_path'])
        return [(frame['id'], face.bbox, face.normed_embedding)
                for face in app.get(image) if min(face.bbox[2:]-face.bbox[:2])>=22]

    with ThreadPoolExecutor(max_workers=3) as pool:
        for start in range(0,len(frames),100):
            batch = frames[start:start+100]
            path = cache / f'faces-{start:04d}.npz'
            if not path.is_file():
                rows = [face for result in pool.map(find_faces,batch) for face in result]
                temp = path.with_suffix('.new.npz')
                np.savez_compressed(temp, ids=[item[0] for item in rows],
                                    boxes=np.asarray([item[1] for item in rows],dtype=np.float32).reshape(-1,4),
                                    features=np.asarray([item[2] for item in rows],dtype=np.float32).reshape(-1,512),
                                    scanned=[f['id'] for f in batch])
                temp.replace(path)
            print(f'Face scan {min(start+len(batch),len(frames))}/{len(frames)}',flush=True)


def match():
    import numpy as np

    frames = read_frames()
    by_id = {f['id']: f for f in frames}
    ids, boxes, vectors, scanned = [], [], [], []
    for path in sorted(CACHE.glob('faces-*.npz')):
        with np.load(path) as data:
            ids.extend(data['ids'])
            boxes.extend(data['boxes'])
            vectors.extend(data['features'])
            scanned.extend(data['scanned'])
    if scanned != list(by_id):
        raise ValueError('Face scan is incomplete or frames have changed.')
    ids, boxes, vectors = np.asarray(ids), np.asarray(boxes), np.asarray(vectors)
    times = {f['time_seconds']: f['id'] for f in frames}
    refs = json.loads((CACHE / 'references.json').read_text())
    scores = []
    for name in ROLE_KEYS:
        indices = []
        for ref in refs[name]:
            candidates = np.flatnonzero(ids == times[ref['time']])
            if not len(candidates):
                raise ValueError(f'No detected face for {name} at {ref["time"]}.')
            centered = (boxes[candidates,:2]+boxes[candidates,2:])/2
            distance = np.linalg.norm(centered-ref['center'],axis=1)
            if distance.min()>56:
                raise ValueError(f'Reference face out of range for {name} at {ref["time"]}.')
            indices.append(candidates[distance.argmin()])
        scores.append((vectors @ vectors[indices].T).max(axis=1))
    grouped = defaultdict(dict)
    for face, (jack,tyler) in enumerate(zip(*scores,strict=True)):
        name, best = ('Jack',jack) if jack>tyler else ('Tyler',tyler)
        if best<.52 or abs(jack-tyler)<.12:
            continue
        frame_id = int(ids[face])
        record = dict(frame_id=frame_id,time=by_id[frame_id]['time_seconds'],role=ROLE_KEYS[name],
                      similarity=round(float(best),4),margin=round(float(abs(jack-tyler)),4),face=boxes[face].tolist())
        previous = grouped[frame_id].get(name)
        if not previous or record['similarity']>previous['similarity']:
            grouped[frame_id][name] = record
    result = [row for group in grouped.values() for row in group.values()]
    path = CACHE / 'matches.json'
    temp = path.with_suffix('.new')
    temp.write_text(json.dumps(result,indent=2)+'\n')
    temp.replace(path)
    print({name:sum(row['role']==key for row in result) for name,key in ROLE_KEYS.items()},flush=True)


def assign_boxes(source_file='matches.json', *, project=PROJECT, cache=CACHE, role_keys=ROLE_KEYS,
                 run_kind='fight_club_face_v1', face_box_method='fight_club_face_box_v1'):
    import torch
    from ultralytics import YOLO
    from full_movie_faces import valid_association
    torch.set_num_threads(5)
    frames = {frame['id']:frame for frame in read_frames(project)}
    matches = defaultdict(list)
    for item in json.loads((cache / source_file).read_text()):
        matches[item['frame_id']].append(item)
    weights = Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/yolo26n.pt')
    model = YOLO(str(weights))
    store = Store()
    second_pass = source_file == 'second-pass-approved.json'
    method = 'fight_club_face_second_pass' if second_pass else run_kind
    frame_ids = [frame_id for frame_id in matches if frames[frame_id]['active_run_id'] is None]
    settings = json.dumps({'confidence':.25,'image_size':640,'targets':list(role_keys)})
    for start in range(0,len(frame_ids),12):
        batch = frame_ids[start:start+12]
        results = model.predict([frames[fid]['image_path'] for fid in batch],imgsz=640,conf=.25,
                                classes=[0],device='cpu',verbose=False)
        with store.connect() as conn:
            for frame_id,result in zip(batch,results,strict=True):
                if conn.execute('SELECT active_run_id FROM frames WHERE id=?',(frame_id,)).fetchone()[0] is not None:
                    continue
                run = conn.execute('INSERT INTO detection_runs(frame_id,model,kind,settings,created_at) VALUES (?,?,?,?,?)',
                                   (frame_id,'YOLO26n + InsightFace',run_kind,settings,now())).lastrowid
                detections = list(zip(result.boxes.xyxy.tolist(),result.boxes.conf.tolist(),strict=True))
                matched = matches[frame_id]
                taken = set()
                for item in sorted(matched,key=lambda row:row['similarity'],reverse=True):
                    face = item['face']
                    # Avoid assigning a body if two target faces would fit it.
                    candidates = [(i,box,score) for i,(box,score) in enumerate(detections)
                                  if i not in taken and valid_association(box,face)
                                  and sum(valid_association(box,other['face']) for other in matched)==1]
                    if candidates:
                        i,box,score = max(candidates,key=lambda row:row[2])
                        taken.add(i)
                        source = 'YOLO person box'
                        box_method = method
                    else:
                        box,score = face,None
                        source = 'InsightFace face box'
                        box_method = face_box_method
                    width,height = frames[frame_id]['width'],frames[frame_id]['height']
                    x1,y1,x2,y2 = box
                    note = f"{source} · face similarity {item['similarity']:.2f}"
                    if second_pass:
                        note = 'Second-pass face match · ' + note
                    conn.execute('''INSERT INTO detections(run_id,class_name,role,confidence,x1,y1,x2,y2,
                        status,method,note)
                        VALUES (?,'person',?,?,?,?,?,?,'automatic_role_match',?,?)''',
                        (run,item['role'],score,max(0,x1),max(0,y1),min(width,x2),min(height,y2),
                         box_method,note))
                conn.execute('UPDATE frames SET active_run_id=? WHERE id=?',(run,frame_id))
                store.rebuild_search(conn,frame_id)
        if start % 120 == 0 or start+len(batch)==len(frame_ids):
            print(f'YOLO boxes {start+len(batch)}/{len(frame_ids)}',flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step',choices=['scan','match','boxes'])
    parser.add_argument('--matches',choices=['matches.json','second-pass-approved.json'],default='matches.json')
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    if args.step == 'boxes':
        assign_boxes(args.matches)
    else:
        {'scan':scan,'match':match}[args.step]()
