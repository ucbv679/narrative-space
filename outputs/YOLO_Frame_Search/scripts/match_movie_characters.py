"""Local CLIP reference matching, cached crops, conservative proposals and audited apply."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
os.environ.setdefault('MPLCONFIGDIR',str(APP/'data/matplotlib'))
from database import Store, DEFAULT_DB, now

OUT = APP/'data/character_matching'
OUT.mkdir(exist_ok=True)
MODEL = Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')


def save_json(name, data):
    temp=OUT/(name+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    temp.replace(OUT/name)


def propose():
    import cv2
    import numpy as np
    import torch
    from PIL import Image
    from transformers import CLIPModel,CLIPProcessor
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    store=Store()
    with store.connect() as c:
        rows=[dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.time_seconds,f.image_path,
            f.width,f.height,f.active_top,f.active_bottom,r.reviewed FROM detections d
            JOIN frames f ON f.active_run_id=d.run_id JOIN detection_runs r ON r.id=d.run_id
            WHERE d.class_name='person' AND d.rejected=0 ORDER BY d.id''')]
    fingerprint=hashlib.sha256(json.dumps([[r[k] for k in ['id','image_path','x1','y1','x2','y2']] for r in rows]).encode()).hexdigest()
    cache=OUT/'features.npy'
    progress_path=OUT/'feature_progress.json'
    done=0
    if cache.exists() and progress_path.exists():
        state=json.loads(progress_path.read_text())
        if state['fingerprint']!=fingerprint:
            raise RuntimeError('Active crop geometry changed; move the cache folder before starting a new run.')
        done=state['completed']
        features=np.lib.format.open_memmap(cache,mode='r+')
    else:
        features=np.lib.format.open_memmap(cache,mode='w+',dtype='float32',shape=(len(rows),512))
    save_json('snapshot.json',rows)
    start=time.monotonic()

    @lru_cache(maxsize=6)
    def read_image(path):
        im=cv2.imread(path)
        if im is None:raise RuntimeError('Cannot read image: '+path)
        return im

    def crop(row):
        im=read_image(row['image_path'])
        x1=max(0,min(row['width']-1,round(row['x1'])))
        x2=max(x1+1,min(row['width'],round(row['x2'])))
        y1=max(row['active_top'],min(row['active_bottom']-1,round(row['y1'])))
        y2=max(y1+1,min(row['active_bottom'],round(row['y2'])))
        roi=Image.fromarray(cv2.cvtColor(im[y1:y2,x1:x2],cv2.COLOR_BGR2RGB))
        side=max(roi.size)
        square=Image.new('RGB',(side,side),(127,127,127))
        square.paste(roi,((side-roi.width)//2,(side-roi.height)//2))
        return square.resize((224,224),Image.Resampling.BICUBIC)

    if done<len(rows):
        model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval()
        processor=CLIPProcessor.from_pretrained(MODEL,local_files_only=True)
        for offset in range(done,len(rows),32):
            batch=rows[offset:offset+32]
            inputs=processor(images=[crop(r) for r in batch],return_tensors='pt',do_resize=False,do_center_crop=False)
            with torch.inference_mode():
                result=model.get_image_features(**inputs)
                vec=result.pooler_output if hasattr(result,'pooler_output') else result
                vec=vec/vec.norm(dim=-1,keepdim=True)
            features[offset:offset+len(batch)]=vec.cpu().float().numpy()
            features.flush()
            state={'fingerprint':fingerprint,'completed':offset+len(batch),'total':len(rows),
                   'elapsed_seconds':round(time.monotonic()-start,1),'updated_at':now()}
            save_json('feature_progress.json',state)
            if offset%256==0 or offset+len(batch)==len(rows):print(json.dumps(state),flush=True)
        del model

    refs=[i for i,r in enumerate(rows) if r['role']!='U' and r['status'] in ('manual_reviewed','user_reviewed')
          and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=70]
    labels={i:rows[i]['role'] for i in refs}
    extra_path=OUT/'visually_compared_references.json'
    extras=json.loads(extra_path.read_text()) if extra_path.exists() else []
    id_index={r['id']:i for i,r in enumerate(rows)}
    for extra in extras:
        labels[id_index[extra['id']]]=extra['role']
    refs=sorted(labels)
    roles=sorted(set(labels.values()))
    role_indices={role:[i for i in refs if labels[i]==role] for role in roles}
    similarities=np.asarray(features) @ np.asarray(features)[refs].T
    ref_column={r:i for i,r in enumerate(refs)}
    calibration=[]
    for i in refs:
        available=[j for j in refs if abs(rows[i]['time_seconds']-rows[j]['time_seconds'])>12]
        if not any(labels[j]==labels[i] for j in available):continue
        scores=sorted([(max(float(similarities[i,ref_column[j]]) for j in available if labels[j]==role),role)
                        for role in roles if any(labels[j]==role for j in available)],reverse=True)
        calibration.append({'id':rows[i]['id'],'role':labels[i],'predicted':scores[0][1],
                            'similarity':scores[0][0],'margin':scores[0][0]-scores[1][0],
                            'correct':scores[0][1]==labels[i]})
    min_sim=.90
    min_margin=max(.05,max([x['margin']+.01 for x in calibration if not x['correct'] and x['similarity']>=min_sim],default=0))
    passing=[x for x in calibration if x['similarity']>=min_sim and x['margin']>=min_margin]
    save_json('calibration.json',{'minimum_similarity':min_sim,'minimum_margin':min_margin,
              'excluded_nearby_seconds':12,'passing':len(passing),'correct_passing':sum(x['correct'] for x in passing),
              'note':'Reference holdout checks only; not independent film-wide accuracy. Similarities are not probabilities.',
              'cases':calibration})
    proposals=[]
    review_path=OUT/'quality_review.json'
    excluded=set(json.loads(review_path.read_text()).get('excluded_detection_ids',[])) if review_path.exists() else set()
    for i,row in enumerate(rows):
        if (row['id'] in excluded or row['role']!='U' or row['reviewed'] or row['status'] not in
            ('automatic_unreviewed','uncertain_detection_or_identity') or (row['confidence'] or 0)<.25
            or row['x2']-row['x1']<50 or row['y2']-row['y1']<70):continue
        ranked=[]
        for role, indices in role_indices.items():
            alternatives=[j for j in indices if j!=i]
            if not alternatives:continue
            value,reference=max((float(similarities[i,ref_column[j]]),j) for j in alternatives)
            ranked.append((value,role,reference))
        ranked.sort(reverse=True)
        value,role,reference=ranked[0]
        margin=value-ranked[1][0]
        if value<min_sim or margin<min_margin:continue
        # Within 12 seconds of an existing reviewed box this is still a proposal, never an automatic confirmation.
        proposals.append({'detection_id':row['id'],'frame_id':row['frame_id'],'run_id':row['run_id'],
                          'time_seconds':row['time_seconds'],'role':role,'similarity':value,'margin':margin,
                          'reference_id':rows[reference]['id'],'reference_seconds':rows[reference]['time_seconds'],
                          'previous_status':row['status']})
    # Avoid multiplying one individual into several boxes in a frame. Supporting cast is a multi-person category.
    known={(r['frame_id'],r['role']) for r in rows if r['role'] not in ('U','I')}
    kept=[]
    for proposal in sorted(proposals,key=lambda p:p['similarity'],reverse=True):
        key=(proposal['frame_id'],proposal['role'])
        if proposal['role']!='I' and key in known:continue
        kept.append(proposal)
        if proposal['role']!='I':known.add(key)
    kept.sort(key=lambda p:p['detection_id'])
    save_json('proposals.json',kept)
    save_json('summary.json',{'status':'proposals_ready','active_person_boxes':len(rows),'reference_boxes':len(refs),
              'proposal_boxes':len(kept),'proposal_frames':len({p['frame_id'] for p in kept}),
              'by_role':dict(Counter(p['role'] for p in kept)),'minimum_similarity':min_sim,
              'minimum_margin':min_margin,'all_new_assignments_pending_review':True})
    print((OUT/'summary.json').read_text(),flush=True)


def apply():
    store=Store()
    current_summary=json.loads((OUT/'summary.json').read_text())
    if current_summary.get('status')=='applied':
        print('This proposal batch is already applied; no changes made.',flush=True)
        return
    proposals=json.loads((OUT/'proposals.json').read_text())
    backup=OUT/'before_matching.sqlite3'
    if not backup.exists():
        with sqlite3.connect(DEFAULT_DB) as source,sqlite3.connect(backup) as target:source.backup(target)
    applied=[]
    with store.connect() as c:
        definitions=store.role_definitions(c)
        for p in proposals:
            row=c.execute('''SELECT d.*,f.active_run_id,r.reviewed FROM detections d
                JOIN detection_runs r ON r.id=d.run_id JOIN frames f ON f.id=r.frame_id WHERE d.id=?''',
                (p['detection_id'],)).fetchone()
            if (not row or row['role']!='U' or row['rejected'] or row['reviewed'] or
                row['status']!=p['previous_status'] or row['active_run_id']!=p['run_id']):continue
            note=(f"Proposed {definitions[p['role']]['name']}; CLIP visual similarity {p['similarity']:.3f} "
                  f"(not a probability), margin {p['margin']:.3f}; reference box {p['reference_id']}. Needs review.")
            previous = {key:row[key] for key in ('role','status','method','note')}
            note = (row['note']+'\n' if row['note'] else '')+note
            c.execute("UPDATE detections SET role=?,status='automatic_role_match',method='clip_reference_match_v1',note=? WHERE id=?",
                      (p['role'],note,p['detection_id']))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                      (p['frame_id'],'automatic_character_match',json.dumps({**p,'previous':previous}),now()))
            applied.append(p)
        for fid in {p['frame_id'] for p in applied}:store.rebuild_search(c,fid)
    summary=json.loads((OUT/'summary.json').read_text())
    summary.update(status='applied',applied_boxes=len(applied),applied_frames=len({p['frame_id'] for p in applied}),
                   applied_by_role=dict(Counter(p['role'] for p in applied)),updated_at=now())
    save_json('summary.json',summary)
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    apply() if args.apply else propose()
