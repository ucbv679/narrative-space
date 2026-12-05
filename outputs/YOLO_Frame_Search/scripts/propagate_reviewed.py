"""Propagate only explicit reviewed references; new identities stay proposals."""
import os,sys,json,argparse,sqlite3,time
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
os.environ['OPENBLAS_NUM_THREADS']='4'
os.environ['NO_ALBUMENTATIONS_UPDATE']='1'
os.environ['MPLCONFIGDIR']=str(APP/'data/face_trial/matplotlib')
from database import Store,now,time_label


def read_rows(store):
    with store.connect() as c:
        return [dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.dataset_id,f.time_seconds,f.image_path,r.reviewed
            FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id
            WHERE d.class_name='person' AND d.rejected=0 ORDER BY d.id''')]


def is_reference(r):
    return r['role']!='U' and not r['rejected'] and (r['status'] in ('manual_reviewed','user_reviewed') or bool(r['reviewed']))


def is_target(r):
    return r['role']=='U' and not r['rejected'] and not r['reviewed'] and r['status'] in ('automatic_unreviewed','uncertain_detection_or_identity')


def stable(a,b):
    return bool(a and all(a[k]==b[k] for k in ('id','frame_id','run_id','dataset_id','role','status','rejected','reviewed','image_path','x1','y1','x2','y2','note')))


def save(out,name,data):
    (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def generate(out):
    import numpy as np,cv2,onnxruntime as ort
    from insightface.app import FaceAnalysis
    from insightface.utils import face_align
    from PIL import Image,ImageOps,ImageDraw,ImageFont
    start=time.monotonic();store=Store();rows=read_rows(store);byid={r['id']:r for r in rows}
    original=json.loads((APP/'data/character_matching/snapshot.json').read_text());originals={r['id']:r for r in original}
    ix={r['id']:i for i,r in enumerate(original) if r['id'] in byid and all(r[k]==byid[r['id']][k] for k in ('image_path','x1','y1','x2','y2'))}
    v=np.load(APP/'data/character_matching/features.npy',mmap_mode='r')
    refs=[r for r in rows if r['id'] in ix and is_reference(r) and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=80]
    targets=[r for r in rows if r['id'] in ix and is_target(r) and (r['confidence'] or 0)>=.35 and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=80]
    similarities=np.asarray(v)[[ix[r['id']] for r in targets]]@np.asarray(v)[[ix[r['id']] for r in refs]].T
    shortlist=[]
    for n,r in enumerate(targets):
        ranked=[]
        for role in sorted(set(t['role'] for t in refs)):
            options=[(float(similarities[n,j]),j) for j,t in enumerate(refs) if t['role']==role and t['dataset_id']==r['dataset_id']]
            if options:ranked.append((*max(options),role))
        ranked.sort(reverse=True)
        if len(ranked)<2:continue
        score,j,role=ranked[0];margin=score-ranked[1][0];ref=refs[j];gap=abs(r['time_seconds']-ref['time_seconds'])
        if (score>=.90 and gap<=180 and margin>=.02) or (score>=.965 and margin>=.04):
            shortlist.append({'id':r['id'],'role':role,'reference_id':ref['id'],'clip_similarity':score,'clip_margin':margin,'time_gap':gap})
    save(out,'reference_snapshot.json',refs);save(out,'target_snapshot.json',[byid[r['id']] for r in shortlist])
    save(out,'shortlist.json',shortlist)
    vectors={};paths={}
    for folder,snapshot in [(APP/'data/face_trial',APP/'data/face_trial/sample_manifest.json'),(APP/'data/joe_face_test',None)]:
        path=folder/('face_embeddings.npz' if snapshot else 'embeddings.npz')
        if not path.exists():continue
        metadata={r['id']:r for r in json.loads(snapshot.read_text())['rows']} if snapshot else originals
        for k,value in np.load(path).items():
            i=int(k)
            if i in byid and i in metadata and all(byid[i][f]==metadata[i][f] for f in ('image_path','x1','y1','x2','y2')):
                vectors[i]=value
                for face in [folder/'faces'/f'{i}.jpg',APP/'data/face_trial/faces'/f'{i}.jpg']:
                    if face.exists():paths[i]=face;break
    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
    model=FaceAnalysis(name='buffalo_l',root=str(APP/'data/insightface'),allowed_modules=['detection','recognition'],providers=['CPUExecutionProvider'],sess_options=options)
    model.prepare(ctx_id=-1,det_size=(640,640),det_thresh=.6);cv2.setNumThreads(1)
    faces=out/'faces';faces.mkdir()
    def crop(r):
        im=cv2.imread(r['image_path']);h,w=im.shape[:2];bw=r['x2']-r['x1'];bh=r['y2']-r['y1']
        x=max(0,int(r['x1']-.1*bw));y=max(0,int(r['y1']-.1*bh))
        return im[y:min(h,int(r['y2']+.05*bh)),x:min(w,int(r['x2']+.1*bw))],x,y
    needed={r['id'] for r in refs}|{r['id'] for r in shortlist}
    for n,i in enumerate(sorted(needed)):
        if i not in vectors:
            r=byid[i];im,x,y=crop(r);bw=r['x2']-r['x1'];bh=r['y2']-r['y1'];valid=[]
            for f in model.get(im):
                a,b,cc,d=f.bbox;cx=(a+cc)/2+x;cy=(b+d)/2+y
                if r['x1']+.15*bw<=cx<=r['x2']-.15*bw and r['y1']<=cy<=r['y1']+.7*bh and min(cc-a,d-b)>=24:valid.append(f)
            valid.sort(key=lambda f:float(np.prod(f.bbox[2:]-f.bbox[:2])),reverse=True)
            if valid and not (len(valid)>1 and np.prod(valid[0].bbox[2:]-valid[0].bbox[:2])<1.5*np.prod(valid[1].bbox[2:]-valid[1].bbox[:2])):
                face=valid[0];vectors[i]=face.normed_embedding.astype('float32');paths[i]=faces/f'{i}.jpg';cv2.imwrite(str(paths[i]),face_align.norm_crop(im,landmark=face.kps,image_size=112))
        if (n+1)%40==0:print(json.dumps({'processed':n+1,'total':len(needed)}),flush=True)
    proposals=[];decisions=[]
    for p in shortlist:
        i=p['id'];r=byid[i];ref=byid[p['reference_id']];decision={**p,'decision':'abstain'}
        if i in vectors:
            ranked=[]
            for role in sorted(set(t['role'] for t in refs)):
                options=[(float(vectors[i]@vectors[t['id']]),t['id']) for t in refs if t['id'] in vectors and t['role']==role and t['dataset_id']==r['dataset_id']]
                if options:ranked.append((*max(options),role))
            ranked.sort(reverse=True)
            if len(ranked)>=2:
                score,j,role=ranked[0];margin=score-ranked[1][0];decision.update(face_similarity=score,face_margin=margin,face_role=role)
                if role==p['role'] and score>=.55 and margin>=.10:
                    p.update(reference_id=j,face_similarity=score,face_margin=margin,method='reviewed_reference_face_v1');decision['decision']='face_proposal'
        elif p['time_gap']<=8 and p['clip_similarity']>=.98 and p['clip_margin']>=.06:
            # Near-identical backs/occlusions only; no fallback on a conflicting visible face.
            a=r;b=ref;inter=max(0,min(a['x2'],b['x2'])-max(a['x1'],b['x1']))*max(0,min(a['y2'],b['y2'])-max(a['y1'],b['y1']))
            area=lambda q:(q['x2']-q['x1'])*(q['y2']-q['y1'])
            iou=inter/(area(a)+area(b)-inter+1e-8)
            im,_,_=crop(r);other,_,_=crop(ref)
            error=float(np.abs(cv2.resize(im,(160,160)).astype('float32')-cv2.resize(other,(160,160)).astype('float32')).mean()/255)
            decision.update(iou=iou,pixel_error=error)
            if iou>=.65 and error<=.045:
                p.update(method='reviewed_near_identical_v1',iou=iou,pixel_error=error);decision['decision']='near_identical_proposal'
        if decision['decision']!='abstain':
            if p['role']=='I' or not any(t['frame_id']==r['frame_id'] and t['role']==p['role'] for t in rows):
                proposals.append({**p,'before':r,'reference':byid[p['reference_id']]})
        decisions.append(decision)
    best={}
    for p in sorted(proposals,key=lambda r:(r.get('face_similarity',0),r['before']['confidence'] or 0),reverse=True):
        key=(p['before']['frame_id'],p['role'])
        if p['role']=='I':key=(*key,p['id'])
        best.setdefault(key,p)
    proposals=sorted(best.values(),key=lambda p:(p['role'],p['before']['time_seconds']))
    save(out,'decisions.json',decisions);save(out,'proposals.json',proposals)
    from collections import Counter
    summary={'created_at':now(),'reviewed_references':len(refs),'unassigned_candidates':len(targets),'shortlist':len(shortlist),'proposals':len(proposals),'by_role':dict(Counter(p['role'] for p in proposals)),
             'by_method':dict(Counter(p['method'] for p in proposals)),'elapsed_seconds':round(time.monotonic()-start,1),'references':'Named human-reviewed boxes or named boxes in user-reviewed active versions. Automatic proposals in unreviewed versions are never references.','new_status':'automatic_role_match, awaiting review'}
    save(out,'summary.json',summary)
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',14)
    with store.connect() as c:names=store.role_definitions(c)
    for page in range((len(proposals)+17)//18):
        batch=proposals[page*18:(page+1)*18];sheet=Image.new('RGB',(1200,65+200*((len(batch)+3)//4)),'#f6f7f4');d=ImageDraw.Draw(sheet)
        d.text((15,15),'REVIEWED REFERENCES → PROPOSALS | query on left, approved reference on right',font=font,fill='black')
        for n,p in enumerate(batch):
            x=15+(n%4)*300;y=65+(n//4)*200
            for offset,i in [(0,p['id']),(140,p['reference_id'])]:
                if i in paths:im=Image.open(paths[i])
                else:im=Image.fromarray(cv2.cvtColor(crop(byid[i])[0],cv2.COLOR_BGR2RGB))
                sheet.paste(ImageOps.contain(im,(125,125)),(x+offset,y))
            d.text((x,y+132),f"{names[p['role']]['name']} {time_label(p['before']['time_seconds'])} / box {p['id']}",font=font,fill='black')
            d.text((x,y+153),f"ref {p['reference_id']} / {time_label(p['reference']['time_seconds'])}",font=font,fill='#526058')
            d.text((x,y+174),f"face {p.get('face_similarity',0):.3f} / clip {p['clip_similarity']:.3f}",font=font,fill='#526058')
        sheet.save(out/f'review_{page+1}.jpg',quality=92)
    print(json.dumps(summary),flush=True)


def apply(out):
    store=Store();proposals=json.loads((out/'proposals.json').read_text());quality=json.loads((out/'quality_review.json').read_text());approved=set(quality['approved_ids'])
    proposals=[p for p in proposals if p['id'] in approved];current={r['id']:r for r in read_rows(store)}
    if (out/'applied.json').exists():raise ValueError('This propagation batch was already applied.')
    applied=[];skipped=[]
    with store.connect() as c:
        c.backup(sqlite3.connect(out/'before_apply.sqlite3'));c.execute('BEGIN IMMEDIATE')
        # Refresh after locking to protect concurrent user edits.
        current={r['id']:r for r in c.execute('''SELECT d.*,f.id frame_id,f.dataset_id,f.time_seconds,f.image_path,r.reviewed FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id WHERE d.class_name='person' AND d.rejected=0''')}
        for p in proposals:
            row=current.get(p['id']);ref=current.get(p['reference_id'])
            if not stable(row,p['before']) or not is_target(row) or not stable(ref,p['reference']) or not is_reference(ref):skipped.append(p['id']);continue
            if p['role']!='I' and c.execute('SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0',(row['run_id'],p['role'])).fetchone():skipped.append(p['id']);continue
            evidence=f"Reviewed-reference identity proposal: {p['role']} from box {ref['id']} at {time_label(ref['time_seconds'])}; {p['method']}"
            if p.get('clip_similarity') is not None:evidence+=f"; CLIP={p['clip_similarity']:.3f}"
            if 'face_similarity' in p:evidence+=f"; InsightFace={p['face_similarity']:.3f}, margin={p['face_margin']:.3f}"
            evidence+='; needs user review. Scores are not probabilities.'
            if p.get('batch_label'):evidence+=' '+p['batch_label']+'.'
            note=(row['note']+'\n'+evidence).strip()
            c.execute("UPDATE detections SET role=?,status='automatic_role_match',method=?,note=? WHERE id=?",(p['role'],p['method'],note,p['id']))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(row['frame_id'],'reviewed_reference_proposal',json.dumps(p),now()))
            store.rebuild_search(c,row['frame_id']);applied.append(p['id'])
    save(out,'applied.json',{'applied_ids':applied,'skipped_changed_or_conflicting_ids':skipped,'created_at':now()});print('Applied',len(applied),'Skipped',len(skipped))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    if args.apply:apply(args.out)
    else:
        args.out.mkdir(parents=True,exist_ok=False);generate(args.out)
