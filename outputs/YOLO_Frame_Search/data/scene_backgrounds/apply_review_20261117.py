"""Reapply the archived visual review to unchanged source frames; never alter identity annotations."""
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from database import Store
from frame_nodes import fingerprint
store=Store(ROOT/'data/frame_index.sqlite3');store.initialise()
report=json.loads((Path(__file__).parent/'review_20261117.json').read_text())
approved=set(report['approved_frame_ids']);audited=set(report['audited_frame_ids'])
snapshot=json.loads((ROOT/'data/full_movie_faces/run_20261113/snapshot.json').read_text());snap={f['id']:f for f in snapshot['frames']}
records=[]
with store.connect() as c:
    for f in c.execute('SELECT * FROM frames').fetchall():
        key=fingerprint(f)
        if not key:continue
        old=snap.get(f['id']);path=ROOT/f'data/full_movie_faces/run_20261113/frames/{f["id"]}.npz';faces=None
        if old and old['image_path']==f['image_path'] and old['active_top']==f['active_top'] and old['active_bottom']==f['active_bottom'] and path.exists() and path.stat().st_mtime_ns>=Path(f['image_path']).stat().st_mtime_ns:
            with np.load(path) as a:faces=len(a['vectors'])
        # Do not apply archived visual approvals after a source image has changed.
        prior=c.execute('SELECT fingerprint FROM frame_scene_evidence WHERE frame_id=?',(f['id'],)).fetchone()
        scene=int(f['id'] in approved) if f['id'] in audited and prior and prior['fingerprint']==key else None
        if faces is not None or scene is not None:records.append((f['id'],key,faces,scene,'existing_face_cache_and_visual_background_audit_20261117'))
    c.executemany('INSERT OR REPLACE INTO frame_scene_evidence VALUES (?,?,?,?,?)',records)
print('Evidence rows',len(records))
