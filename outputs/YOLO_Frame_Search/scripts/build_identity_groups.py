"""Build small, tightly similar review groups without changing any identities."""
import os
os.environ['OPENBLAS_NUM_THREADS']='4'
os.environ['OMP_NUM_THREADS']='4'
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import Store, APP_DIR
from groups import initialise, current, unchanged


def main():
    store=Store(); initialise(store)
    root=APP_DIR/'data'/'character_matching'
    snapshots=json.loads((root/'snapshot.json').read_text())
    features=np.load(root/'features.npy')
    if len(snapshots)!=len(features) or not np.isfinite(features).all():
        raise ValueError('Feature cache does not match its snapshot.')
    rows=[]; indices=[]
    with store.connect() as c:
        if c.execute('SELECT COUNT(*) FROM identity_groups').fetchone()[0]:
            raise ValueError('Groups already exist; refusing to overwrite review history.')
        for i,old in enumerate(snapshots):
            r=current(c,old['id'])
            if unchanged(r,old) and r['confidence'] is not None and r['confidence']>=.45 and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=80:
                rows.append(r); indices.append(i)
    v=features[indices].astype('float32')
    v/=np.linalg.norm(v,axis=1,keepdims=True).clip(1e-12)
    available=np.ones(len(rows),dtype=bool)
    order=sorted(range(len(rows)),key=lambda i:(-rows[i]['confidence'],rows[i]['id']))
    groups=[]
    for seed in order:
        if not available[seed]:continue
        scores=v@v[seed]
        neighbours=np.flatnonzero(available & (scores>=.94))
        neighbours=sorted(neighbours,key=lambda i:(-float(scores[i]),rows[i]['id']))
        members=[seed]; frames={rows[seed]['frame_id']}
        for i in neighbours:
            if i==seed or rows[i]['frame_id'] in frames:continue
            if float((v[members]@v[i]).min()) < .92:continue
            members.append(int(i)); frames.add(rows[i]['frame_id'])
            if len(members)==24:break
        if len(members)<2:continue
        available[members]=False
        groups.append((members,float((v[members]@v[members].T).min())))
    groups.sort(key=lambda g:(-len(g[0]),-g[1]))
    crops=APP_DIR/'data'/'group_crops';crops.mkdir(exist_ok=True)
    for members,_ in groups:
        for i in members:
            r=rows[i]
            with Image.open(r['image_path']) as image:
                box=(max(0,int(r['x1'])),max(0,int(r['y1'])),min(image.width,int(r['x2'])),min(image.height,int(r['y2'])))
                crop=ImageOps.contain(image.crop(box).convert('RGB'),(220,260))
                crop.save(crops/f"{r['id']}.jpg",quality=85)
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT COUNT(*) FROM identity_groups').fetchone()[0]:raise ValueError('Groups changed during build.')
        for members,similarity in groups:
            c.execute('INSERT INTO identity_groups(members,similarity) VALUES (?,?)',(json.dumps([rows[i] for i in members]),similarity))
    report={'eligible_boxes':len(rows),'groups':len(groups),'grouped_boxes':sum(len(m) for m,_ in groups),'ungrouped_eligible':int(available.sum()),
            'seed_similarity':.94,'minimum_pair_similarity':.92,'max_group_size':24,'identity_changes':0}
    (root/'group_summary.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report))


if __name__=='__main__':main()
