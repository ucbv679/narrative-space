"""Recover additional Fight Club matches from the existing local face scan."""
from collections import Counter, defaultdict
import json
import os

from fight_club_characters import CACHE, ROLE_KEYS, Store, read_frames
from full_movie_faces import valid_association

os.environ['OPENBLAS_NUM_THREADS'] = '3'


def main():
    import numpy as np

    frames = {r['id']:r for r in read_frames()}
    ids, boxes, features = [], [], []
    for path in sorted(CACHE.glob('faces-*.npz')):
        with np.load(path) as part:
            ids.extend(part['ids'])
            boxes.extend(part['boxes'])
            features.extend(part['features'])
    ids, boxes, features = np.asarray(ids), np.asarray(boxes), np.asarray(features)
    timestamps = np.array([frames[i]['time_seconds'] for i in ids])
    face_indices = defaultdict(list)
    for index,fid in enumerate(ids):
        face_indices[fid].append(index)
    definitions = json.loads((CACHE/'references.json').read_text())
    timestamp_ids = {r['time_seconds']:fid for fid,r in frames.items()}
    original = json.loads((CACHE/'matches.json').read_text())
    available = np.array([frames[i]['active_run_id'] is None for i in ids])
    face_sizes = (boxes[:,2:]-boxes[:,:2]).min(axis=1)

    def box_index(fid, target):
        options = face_indices[fid]
        if not options:
            return None
        center = (np.asarray(target[:2])+target[2:])/2
        candidates = (boxes[options,:2]+boxes[options,2:])/2
        return options[np.linalg.norm(candidates-center,axis=1).argmin()]

    with Store().connect() as c:
        reviewed = defaultdict(list)
        original_runs = {}
        for row in c.execute('''SELECT f.id frame_id,f.time_seconds,d.*
            FROM visible_frames f JOIN datasets ds ON ds.id=f.dataset_id
            JOIN detections d ON d.run_id=f.active_run_id
            WHERE ds.import_key='film:fight-club' AND d.rejected=0 AND d.class_name='person'
              AND d.status IN ('automatic_role_match','user_reviewed','manual_reviewed')'''):
            role = row['role']
            if role not in ROLE_KEYS.values():
                continue
            fid = row['frame_id']
            original_runs[(fid,role)] = row
            if row['status'] in ('user_reviewed','manual_reviewed'):
                body = [row[k] for k in ('x1','y1','x2','y2')]
                plausible = [i for i in face_indices[fid] if valid_association(body,boxes[i])]
                if len(plausible)==1:
                    reviewed[role].append(plausible[0])

    stats = []
    for name,role in ROLE_KEYS.items():
        seeds = []
        for r in definitions[name]:
            fid = timestamp_ids[r['time']]
            cx,cy = r['center']
            seeds.append(box_index(fid,[cx,cy,cx,cy]))
        seed_scores = (features @ features[seeds].T).max(axis=1)
        strong = []
        for r in original:
            if r['role']!=role or r['similarity']<.65 or r['margin']<.18:
                continue
            if (r['frame_id'],role) not in original_runs:
                continue
            index = box_index(r['frame_id'],r['face'])
            if index is not None and face_sizes[index]>=30:
                strong.append(index)
        # Repeated clear frames in a single shot should not dominate the references.
        bins = {}
        for i in sorted(strong,key=lambda i:seed_scores[i],reverse=True):
            bins.setdefault(int(timestamps[i]//24),i)
        refs = list(dict.fromkeys(seeds+reviewed[role]+list(bins.values())))
        scores = features @ features[refs].T
        top_index = scores.argmax(axis=1)
        top = scores.max(axis=1)
        separation = np.abs(timestamps[refs][None,:]-timestamps[refs][top_index,None])
        support = np.where(separation>=14,scores,-1).max(axis=1)
        stats.append((role,top,support,seed_scores,np.array(refs)[top_index]))
        print(name,'base',len(seeds),'reviewed',len(reviewed[role]),'additional',len(bins),flush=True)

    found={}
    for index in np.flatnonzero(available):
        order=sorted(stats,key=lambda row:row[1][index],reverse=True)
        (role,top,support,seed,reference),other=order
        score=float(top[index])
        gap=score-float(other[1][index])
        if (score<.46 or float(support[index])<.37 or gap<.11
                or float(seed[index])<.33 or face_sizes[index]<26):
            continue
        fid=int(ids[index])
        row=dict(frame_id=fid,time=frames[fid]['time_seconds'],role=role,
                 face=boxes[index].tolist(), similarity=round(score,4),margin=round(gap,4),
                 support=round(float(support[index]),4),reference_time=float(timestamps[reference[index]]))
        key=(fid,role)
        if key not in found or row['similarity']>found[key]['similarity']:
            found[key]=row

    rows=sorted(found.values(),key=lambda r:(r['role'],r['similarity'],r['time']))
    path=CACHE/'second-pass-candidates.json'
    temporary=path.with_suffix('.new')
    temporary.write_text(json.dumps(rows,indent=2)+'\n')
    temporary.replace(path)
    print(Counter((r['role'],int(r['similarity']*20)/20) for r in rows),flush=True)
    print('Candidates:',len(rows),flush=True)


if __name__=='__main__':
    main()
