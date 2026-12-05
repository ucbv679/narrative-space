"""Read-only buffalo_l pilot; reports proposals, coverage and temporal holdouts."""
import os
os.environ.setdefault('OMP_NUM_THREADS','4')
os.environ.setdefault('OPENBLAS_NUM_THREADS','4')
os.environ['NO_ALBUMENTATIONS_UPDATE']='1'
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[1]/'data'/'face_trial'/'matplotlib'))
import sys,json,time,sqlite3,hashlib
from collections import Counter
import numpy as np
import cv2
from PIL import Image,ImageDraw,ImageFont,ImageOps
import onnxruntime as ort
from insightface.app import FaceAnalysis
from insightface.utils import face_align

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from database import time_label,now
OUT=APP/'data'/'face_trial';OUT.mkdir(exist_ok=True)


def save(name,data):
    (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')


def evenly(rows,n):
    rows=sorted(rows,key=lambda r:(r['time_seconds'],r['id']))
    return [rows[int(i)] for i in np.linspace(0,len(rows)-1,min(n,len(rows)),dtype=int)] if rows else []


def main():
    start=time.monotonic()
    c=sqlite3.connect('file:'+str(APP/'data/frame_index.sqlite3')+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    rows=[dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.time_seconds,f.image_path,r.reviewed
        FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id
        WHERE d.class_name='person' AND d.rejected=0 ORDER BY d.id''')]
    names=dict(c.execute('SELECT role,name FROM character_names'));c.close()
    fingerprint=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    indexed={r['id']:r for r in rows}
    labels={r['id']:r['role'] for r in rows if r['role']!='U' and r['status'] in ('manual_reviewed','user_reviewed') and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=70}
    human=set(labels)
    extras=json.loads((APP/'data/character_matching/visually_compared_references.json').read_text())
    for r in extras:
        if r['id'] in indexed:labels.setdefault(r['id'],r['role'])
    samples={i:indexed[i] for i in labels}
    unknown=evenly([r for r in rows if r['role']=='U' and (r['confidence'] or 0)>=.45 and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=80],100)
    proposed=evenly([r for r in rows if r['status']=='automatic_role_match'],50)
    for r in unknown+proposed:samples[r['id']]=r
    save('sample_manifest.json',{'created_at':now(),'database_fingerprint':fingerprint,'labels':labels,'human_reference_ids':sorted(human),'rows':list(samples.values())})
    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
    model=FaceAnalysis(name='buffalo_l',root=str(APP/'data/insightface'),allowed_modules=['detection','recognition'],providers=['CPUExecutionProvider'],sess_options=options)
    model.prepare(ctx_id=-1,det_size=(640,640),det_thresh=.6)
    cv2.setNumThreads(1)
    face_dir=OUT/'faces';face_dir.mkdir(exist_ok=True)
    crop_dir=OUT/'crops';crop_dir.mkdir(exist_ok=True)
    records={}; embeddings={}
    for n,r in enumerate(sorted(samples.values(),key=lambda r:r['id'])):
        image=cv2.imread(r['image_path']);h,w=image.shape[:2]
        bw=r['x2']-r['x1'];bh=r['y2']-r['y1']
        x=max(0,int(r['x1']-.1*bw));y=max(0,int(r['y1']-.1*bh));right=min(w,int(r['x2']+.1*bw));bottom=min(h,int(r['y2']+.05*bh))
        crop=image[y:bottom,x:right]
        candidates=model.get(crop)
        valid=[]
        for f in candidates:
            a,b,cc,d=f.bbox;cx=(a+cc)/2+x;cy=(b+d)/2+y
            # Abstain on faces near a wide person's box edge: these can belong
            # to a background person while the target is a foreground back.
            if r['x1']+.15*bw<=cx<=r['x2']-.15*bw and r['y1']<=cy<=r['y1']+.7*bh and min(cc-a,d-b)>=24:
                valid.append(f)
        valid.sort(key=lambda f:float(np.prod(f.bbox[2:]-f.bbox[:2])),reverse=True)
        record={'id':r['id'],'frame_id':r['frame_id'],'time_label':time_label(r['time_seconds']),'existing_role':r['role'],'existing_status':r['status'],
                'reference_role':labels.get(r['id']),'reference_source':'human_record' if r['id'] in human else ('prior_visual_comparison' if r['id'] in labels else None),
                'detected_faces':len(candidates),'status':'no_usable_face'}
        thumb=Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB));ImageOps.contain(thumb,(220,220)).save(crop_dir/f"{r['id']}.jpg")
        if len(valid)>1 and np.prod(valid[0].bbox[2:]-valid[0].bbox[:2])<1.5*np.prod(valid[1].bbox[2:]-valid[1].bbox[:2]):
            record['status']='ambiguous_multiple_faces'
        elif valid:
            face=valid[0];vec=face.normed_embedding.astype('float32');embeddings[r['id']]=vec
            record.update(status='face_extracted',face_detection_score=float(face.det_score),face_box=[float(v) for v in face.bbox],face_size=[float(v) for v in face.bbox[2:]-face.bbox[:2]])
            cv2.imwrite(str(face_dir/f"{r['id']}.jpg"),face_align.norm_crop(crop,landmark=face.kps,image_size=112))
        records[r['id']]=record
        if (n+1)%25==0:
            print(json.dumps({'processed':n+1,'total':len(samples),'faces':len(embeddings),'elapsed_seconds':round(time.monotonic()-start,1)}),flush=True)
    ref_ids=[i for i in labels if i in embeddings]
    old_snapshot=json.loads((APP/'data/character_matching/snapshot.json').read_text())
    clip=np.load(APP/'data/character_matching/features.npy',mmap_mode='r')
    clip_index={r['id']:i for i,r in enumerate(old_snapshot) if r['id'] in indexed and all(r[k]==indexed[r['id']][k] for k in ['image_path','x1','y1','x2','y2'])}
    evaluation=[]
    for i,record in records.items():
        if i not in embeddings:continue
        # All near-time references excluded, not only the query itself.
        available=[j for j in ref_ids if abs(indexed[j]['time_seconds']-indexed[i]['time_seconds'])>12]
        if not available:continue
        scores=[]
        for role in sorted(set(labels[j] for j in available)):
            s,j=max((float(embeddings[i]@embeddings[j]),j) for j in available if labels[j]==role)
            scores.append((s,role,j))
        scores.sort(reverse=True)
        score,role,ref=scores[0];margin=score-scores[1][0] if len(scores)>1 else 0
        record.update(predicted_role=role,similarity=score,margin=margin,reference_id=ref,
                      decision='proposal' if score>=.45 and margin>=.10 else 'uncertain')
        if i in human and labels[i]!='I' and any(labels[j]==labels[i] for j in available):
            result={'id':i,'label':labels[i],'face_predicted':role,'face_correct':role==labels[i],'face_passing':record['decision']=='proposal','face_similarity':score}
            refs=[j for j in available if j in clip_index]
            if i in clip_index and refs:
                ranked=sorted((float(clip[clip_index[i]]@clip[clip_index[j]]),labels[j]) for j in refs)
                result.update(clip_predicted=ranked[-1][1],clip_correct=ranked[-1][1]==labels[i])
            evaluation.append(result)
    save('results.json',list(records.values()));save('holdout.json',evaluation)
    np.savez_compressed(OUT/'face_embeddings.npz',**{str(k):v for k,v in embeddings.items()})
    passing=[r for r in records.values() if r.get('decision')=='proposal' and r['id'] not in labels]
    passed_eval=[r for r in evaluation if r['face_passing']]
    summary={'created_at':now(),'model':'buffalo_l: SCRFD-10GF + ArcFace ResNet50@WebFace600K','runtime':'CPU / ONNX Runtime','total_crops':len(samples),
             'usable_faces':len(embeddings),'no_usable_face':sum(r['status']=='no_usable_face' for r in records.values()),'ambiguous_multiple_faces':sum(r['status']=='ambiguous_multiple_faces' for r in records.values()),
             'usable_references_by_role':dict(Counter(labels[i] for i in ref_ids)),'nonreference_proposals':len(passing),'unknown_crop_count':len(unknown),'automatic_proposal_crop_count':len(proposed),
             'human_holdout_cases':len(evaluation),'face_top1_correct':sum(r['face_correct'] for r in evaluation),'clip_top1_correct_same_cases':sum(r.get('clip_correct',False) for r in evaluation),
             'passing_holdout_cases':len(passed_eval),'passing_holdout_correct':sum(r['face_correct'] for r in passed_eval),
             'thresholds':{'cosine':.45,'margin':.10,'status':'pilot heuristics, not calibrated on independent validation'},
             'elapsed_seconds':round(time.monotonic()-start,1),'identity_changes':0,
             'limitations':['Temporal holdouts exclude reference frames within 12 seconds but are not independent film-wide validation.','Face association was tightened after inspecting a foreground-back / background-face error in the first run; this is development-set evaluation, not unbiased validation.','Reference labels are inherited from existing annotations; human and prior visual comparisons are recorded separately.','No usable face and low confidence are abstentions, not proof that a character is absent.','Supporting cast is a category of multiple identities.']}
    save('summary.json',summary)
    candidates=sorted(passing,key=lambda r:(r['existing_role']!='U',-r['similarity']))
    selected=candidates[:16]
    font_path='/System/Library/Fonts/Supplemental/Arial.ttf'
    font=ImageFont.truetype(font_path,16);small=ImageFont.truetype(font_path,13)
    sheet=Image.new('RGB',(1120,100+300*((len(selected)+3)//4)), '#f6f7f4');draw=ImageDraw.Draw(sheet)
    draw.text((20,15),'INSIGHTFACE PILOT — MATCH PROPOSALS FOR REVIEW',font=font,fill='#17201e')
    draw.text((20,43),'Left: query crop  |  Right: reference face  |  Scores are cosine similarity, not probability.',font=small,fill='#526058')
    draw.text((20,65),'Existing identities have not been changed. Reference labels may need review.',font=small,fill='#526058')
    for n,r in enumerate(selected):
        x=20+(n%4)*280;y=100+(n//4)*300
        crop=Image.open(crop_dir/f"{r['id']}.jpg");crop=ImageOps.contain(crop,(145,205));sheet.paste(crop,(x,y))
        ref=Image.open(face_dir/f"{r['reference_id']}.jpg");ref=ImageOps.contain(ref,(100,112));sheet.paste(ref,(x+150,y))
        draw.text((x,y+212),f"{r['time_label']} → {names.get(r['predicted_role'],r['predicted_role'])}",font=font,fill='#17201e')
        draw.text((x,y+236),f"sim {r['similarity']:.3f} / margin {r['margin']:.3f}",font=small,fill='#526058')
        draw.text((x,y+256),f"box {r['id']} / ref {r['reference_id']} / previous {r['existing_role']}",font=small,fill='#526058')
    sheet.save(OUT/'Match_Proposals.jpg',quality=92)
    print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
