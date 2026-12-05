"""Resumable full-film face scan, conservative association, reviewed-reference matching."""
import os,sys,json,argparse,hashlib,sqlite3,time
from pathlib import Path
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
os.environ['OPENBLAS_NUM_THREADS']='2'
os.environ['OMP_NUM_THREADS']='2'
os.environ['NO_ALBUMENTATIONS_UPDATE']='1'
os.environ['MPLCONFIGDIR']=str(APP/'data/face_trial/matplotlib')
from database import Store,now,time_label
from propagate_reviewed import is_reference,is_target,read_rows


def save(out,name,data):
    file=out/name;temp=file.with_suffix(file.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');temp.replace(file)


def iou(a,b):
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return inter/(max(0,a[2]-a[0])*max(0,a[3]-a[1])+max(0,b[2]-b[0])*max(0,b[3]-b[1])-inter+1e-8)


def valid_association(box,face):
    x1,y1,x2,y2=box;cx=(face[0]+face[2])/2;cy=(face[1]+face[3])/2
    return x1+.15*(x2-x1)<=cx<=x2-.15*(x2-x1) and y1<=cy<=y1+.7*(y2-y1)


def choose_face(box,faces):
    candidates=[i for i,f in enumerate(faces) if valid_association(box,f['bbox'])]
    candidates.sort(key=lambda i:face_area(faces[i]['bbox']),reverse=True)
    if not candidates:return None
    if len(candidates)>1 and face_area(faces[candidates[0]]['bbox'])<1.5*face_area(faces[candidates[1]]['bbox']):return None
    return candidates[0]


def face_area(box):return max(0,box[2]-box[0])*max(0,box[3]-box[1])


def snapshot(out):
    store=Store();rows=read_rows(store)
    with store.connect() as c:
        frames=[dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=1 ORDER BY time_seconds,id')]
    frameset={f['id'] for f in frames};rows=[r for r in rows if r['frame_id'] in frameset]
    model=APP/'data/insightface/models/buffalo_l'
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in model.glob('*.onnx')}
    data={'created_at':now(),'frames':frames,'rows':rows,'model_sha256':hashes,'detector_size':[960,384],'fallback_size_portrait':[384,640],'fallback_size_landscape':[640,384],'threshold':.6,'minimum_face_pixels':24,'association':'central 70% width, upper 70% height; unique face per body; ambiguity abstains'}
    save(out,'snapshot.json',data)
    return data


def scan(out,workers=2):
    import numpy as np,cv2,onnxruntime as ort
    from insightface.app import FaceAnalysis
    from insightface.utils import face_align
    from concurrent.futures import ThreadPoolExecutor,as_completed
    out.mkdir(parents=True,exist_ok=True)
    data=json.loads((out/'snapshot.json').read_text()) if (out/'snapshot.json').exists() else snapshot(out)
    model=APP/'data/insightface/models/buffalo_l'
    if {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in model.glob('*.onnx')}!=data['model_sha256']:raise ValueError('Model changed; start a new scan directory.')
    frame_dir=out/'frames';frame_dir.mkdir(exist_ok=True)
    faces_dir=out/'faces';faces_dir.mkdir(exist_ok=True)
    refs_dir=out/'references';refs_dir.mkdir(exist_ok=True)
    options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
    app=FaceAnalysis(name='buffalo_l',root=str(APP/'data/insightface'),allowed_modules=['detection','recognition'],providers=['CPUExecutionProvider'],sess_options=options)
    app.prepare(ctx_id=-1,det_size=(960,384),det_thresh=.6);cv2.setNumThreads(1)
    groups={}
    for r in data['rows']:groups.setdefault(r['frame_id'],[]).append(r)
    def detect(image,size,offset=(0,0)):
        boxes,kps=app.det_model.detect(image,input_size=size,max_num=0)
        result=[];aligned=[]
        for n,b in enumerate(boxes):
            if min(b[2]-b[0],b[3]-b[1])<24:continue
            crop=face_align.norm_crop(image,landmark=kps[n],image_size=112)
            bbox=b[:4].copy();bbox[[0,2]]+=offset[0];bbox[[1,3]]+=offset[1]
            result.append({'bbox':[float(v) for v in bbox],'detection_score':float(b[4])});aligned.append(crop)
        # A single forward call per face keeps the fixed-batch ONNX contract.
        vectors=[]
        for crop in aligned:
            v=app.models['recognition'].get_feat(crop).flatten().astype('float32');v/=max(float(np.linalg.norm(v)),1e-12);vectors.append(v)
        return result,vectors,aligned
    def process(frame):
        fid=frame['id'];jp=frame_dir/f'{fid}.json';vp=frame_dir/f'{fid}.npz'
        if jp.exists() and vp.exists():
            record=json.loads(jp.read_text())
            with np.load(vp) as cache:
                if len(cache['vectors'])!=len(record['faces']):raise ValueError('Incomplete frame cache.')
            return record
        image=cv2.imread(frame['image_path'])
        if image is None:raise ValueError('Cannot read frame '+str(fid))
        top=frame['active_top'];bottom=frame['active_bottom']
        faces,vectors,aligned=detect(image[top:bottom],(960,384),(0,top))
        boxes=groups.get(fid,[]);associations={};states={};used=set()
        # Human-reviewed boxes first; then smaller, more specific boxes avoid
        # binding a background face to a very large foreground person region.
        order=sorted(boxes,key=lambda r:(not is_reference(r),face_area([r[k] for k in ('x1','y1','x2','y2')]),-(r['confidence'] or 0)))
        for r in order:
            body=[r[k] for k in ('x1','y1','x2','y2')];index=choose_face(body,faces)
            if index is not None:
                if index in used:states[str(r['id'])]='duplicate_face_association'
                else:associations[str(r['id'])]=index;used.add(index);states[str(r['id'])]='full_frame_face'
        # Detect within every unresolved adequate-sized body, not a CLIP shortlist.
        # Boxes already explained as duplicates remain unchanged in the live DB.
        for r in order:
            key=str(r['id'])
            if key in states:continue
            bw=r['x2']-r['x1'];bh=r['y2']-r['y1']
            if bw<24 or bh<24:states[key]='region_too_small';continue
            x=max(0,int(r['x1']-.1*bw));y=max(0,int(r['y1']-.1*bh))
            roi=image[y:min(image.shape[0],int(r['y2']+.05*bh)),x:min(image.shape[1],int(r['x2']+.1*bw))]
            if roi.size==0:states[key]='empty_region';continue
            local,lv,la=detect(roi,(384,640) if bh>bw else (640,384),(x,y))
            index=choose_face([r[k] for k in ('x1','y1','x2','y2')],local)
            if index is None:states[key]='no_unambiguous_face';continue
            f=local[index];overlap=[j for j,other in enumerate(faces) if iou(f['bbox'],other['bbox'])>=.4]
            if overlap:
                j=max(overlap,key=lambda j:iou(f['bbox'],faces[j]['bbox']))
                if j in used:states[key]='duplicate_face_association';continue
            else:
                j=len(faces);faces.append(f);vectors.append(lv[index]);aligned.append(la[index])
            associations[key]=j;states[key]='body_crop_face';used.add(j)
        for n,crop in enumerate(aligned):cv2.imwrite(str(faces_dir/f'{fid}_{n}.jpg'),crop)
        record={'frame_id':fid,'time_seconds':frame['time_seconds'],'faces':faces,'associations':associations,'body_states':states}
        temp=vp.with_suffix('.tmp.npz');np.savez_compressed(temp,vectors=np.asarray(vectors,dtype='float32').reshape(-1,512));temp.replace(vp)
        save(frame_dir,f'{fid}.json',record)
        return record
    frames=data['frames'];start=time.monotonic();done=0;face_count=0;associated=0;states={};errors=[]
    def progress(status):
        save(out,'progress.json',{'status':status,'completed_frames':done,'total_frames':len(frames),'detected_faces':face_count,'associated_person_boxes':associated,'elapsed_seconds':round(time.monotonic()-start,1),'updated_at':now(),'errors':errors})
    progress('scanning')
    # Pre-warm the shared detector grid cache at both input shapes before threads.
    app.det_model.detect(np.zeros((384,960,3),dtype=np.uint8),input_size=(960,384))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(process,f):f['id'] for f in frames}
        for future in as_completed(futures):
            try:
                record=future.result();done+=1;face_count+=len(record['faces']);associated+=len(record['associations'])
            except Exception as e:
                errors.append({'frame_id':futures[future],'error':str(e)});progress('failed');raise
            if done%25==0:progress('scanning')
            if done%250==0:print(json.dumps({'completed':done,'total':len(frames),'faces':face_count,'seconds':round(time.monotonic()-start,1)}),flush=True)
    progress('scan_complete');print('Scan complete:',done,'frames',face_count,'faces',flush=True)


def match(out):
    import numpy as np
    from collections import Counter
    data=json.loads((out/'snapshot.json').read_text());byid={r['id']:r for r in data['rows']}
    frames={f['id']:json.loads((out/'frames'/f"{f['id']}.json").read_text()) for f in data['frames']}
    vectors={};face_vectors={};paths={}
    for fid,record in frames.items():
        with np.load(out/'frames'/f'{fid}.npz') as cache:
            values=cache['vectors']
            for n,v in enumerate(values):face_vectors[(fid,n)]=v
            for i,n in record['associations'].items():vectors[int(i)]=values[n];paths[int(i)]=out/'faces'/f'{fid}_{n}.jpg'
    quality=json.loads((out/'reference_quality.json').read_text()) if (out/'reference_quality.json').exists() else {}
    excluded=set(quality.get('excluded_reference_ids',[]))
    refs=[r for r in data['rows'] if is_reference(r) and r['id'] in vectors and r['id'] not in excluded]
    save(out,'reference_snapshot.json',refs)
    roles=sorted(set(r['role'] for r in refs));proposals=[];decisions=[];conflicts=[];duplicates=[]
    for r in data['rows']:
        i=r['id'];state=frames[r['frame_id']]['body_states'].get(str(i),'not_associated')
        d={'id':i,'frame_id':r['frame_id'],'time_seconds':r['time_seconds'],'existing_role':r['role'],'face_state':state,'decision':'no_usable_face'}
        if i in vectors:
            ranked=[]
            for role in roles:
                # Do not let a reference match itself or an adjacent duplicate.
                choices=[(float(vectors[i]@vectors[t['id']]),t['id']) for t in refs if t['role']==role and t['dataset_id']==r['dataset_id'] and t['id']!=i and (not is_reference(r) or abs(t['time_seconds']-r['time_seconds'])>12)]
                if choices:ranked.append((*max(choices),role))
            ranked.sort(reverse=True)
            if len(ranked)>1:
                score,j,role=ranked[0];margin=score-ranked[1][0]
                d.update(face_similarity=score,face_margin=margin,predicted_role=role,reference_id=j,decision='uncertain')
                if score>=.60 and margin>=.15:
                    d['decision']='protected_reference' if is_reference(r) else ('proposed' if is_target(r) else 'existing_identity_agrees' if r['role']==role else 'existing_identity_conflict')
                    if is_target(r):proposals.append({'id':i,'role':role,'reference_id':j,'face_similarity':score,'face_margin':margin,'method':'full_movie_insightface_v1','before':r,'reference':byid[j],'face_path':str(paths[i]),'reference_face_path':str(paths[j])})
                    elif not is_reference(r) and r['role']!=role:conflicts.append(d.copy())
        decisions.append(d)
    best={};existing={(r['frame_id'],r['role']) for r in data['rows'] if r['role']!='U'}
    for p in sorted(proposals,key=lambda p:(p['face_similarity'],p['face_margin'],p['before']['confidence'] or 0),reverse=True):
        key=(p['before']['frame_id'],p['role'])
        if p['role']=='I':key=(*key,p['id'])
        if p['role']!='I' and key in existing:duplicates.append(p['id']);continue
        if key in best:duplicates.append(p['id']);continue
        best[key]=p
    proposals=sorted(best.values(),key=lambda p:(p['role'],p['before']['time_seconds']))
    save(out,'decisions.json',decisions);save(out,'proposals.json',proposals);save(out,'existing_identity_conflicts.json',conflicts)
    # Faces with no suitable YOLO body are retained for later review, not silently lost.
    unassociated=[]
    for fid,record in frames.items():
        used=set(record['associations'].values())
        for n,face in enumerate(record['faces']):
            if n not in used:unassociated.append({'frame_id':fid,'time_seconds':record['time_seconds'],'face_index':n,'face':face,'path':str(out/'faces'/f'{fid}_{n}.jpg')})
    save(out,'unassociated_faces.json',unassociated)
    summary={'created_at':now(),'scanned_frames':len(frames),'total_person_boxes':len(data['rows']),'associated_person_boxes':len(vectors),'detected_faces':len(face_vectors),
             'reviewed_references_with_faces':len(refs),'excluded_low_quality_reference_ids':sorted(excluded),'references_by_role':dict(Counter(r['role'] for r in refs)),'proposals':len(proposals),'proposals_by_role':dict(Counter(p['role'] for p in proposals)),
             'existing_automatic_identity_conflicts':len(conflicts),'duplicates_not_assigned':len(duplicates),'unassociated_faces':len(unassociated),'score_threshold':.60,'margin_threshold':.15,
             'new_status':'automatic_role_match; requires user review','existing_named_boxes':'Preserved; disagreements recorded separately.','scope':'All 5,033 extracted frames of the full movie, sampled every 2 seconds; not every native video frame.'}
    save(out,'summary.json',summary)
    from PIL import Image,ImageOps,ImageDraw,ImageFont
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',14)
    with Store().connect() as c:names=Store().role_definitions(c)
    # Review score quantiles for each role; all results remain proposals.
    selected=[]
    for role in sorted(set(p['role'] for p in proposals)):
        group=sorted([p for p in proposals if p['role']==role],key=lambda p:p['face_similarity'])
        selected.extend(group[int(i)] for i in np.linspace(0,len(group)-1,min(12,len(group)),dtype=int))
    save(out,'review_sample_ids.json',[p['id'] for p in selected])
    for page in range((len(selected)+15)//16):
        batch=selected[page*16:(page+1)*16];sheet=Image.new('RGB',(1200,60+190*((len(batch)+3)//4)),'#f6f7f4');d=ImageDraw.Draw(sheet)
        d.text((15,15),'FULL MOVIE — FACE MATCH PROPOSALS | query left / reviewed reference right',font=font,fill='black')
        for n,p in enumerate(batch):
            x=15+(n%4)*300;y=60+(n//4)*190
            for off,path in [(0,p['face_path']),(140,p['reference_face_path'])]:sheet.paste(ImageOps.contain(Image.open(path),(125,115)),(x+off,y))
            d.text((x,y+120),f"{names[p['role']]['name']} {time_label(p['before']['time_seconds'])} / {p['id']}",font=font,fill='black')
            d.text((x,y+142),f"sim {p['face_similarity']:.3f} / margin {p['face_margin']:.3f}",font=font,fill='#526058')
            d.text((x,y+162),f"ref {p['reference_id']} at {time_label(p['reference']['time_seconds'])}",font=font,fill='#526058')
        sheet.save(out/f'review_{page+1}.jpg',quality=92)
    print(json.dumps(summary),flush=True)


def reconcile_automatic(out):
    """Only visually approved, unreviewed old automatic identities may be changed."""
    from propagate_reviewed import stable
    data=json.loads((out/'snapshot.json').read_text());old={r['id']:r for r in data['rows']}
    approved=set(json.loads((out/'quality_review.json').read_text()).get('approved_conflict_ids',[]))
    conflicts=[r for r in json.loads((out/'existing_identity_conflicts.json').read_text()) if r['id'] in approved]
    if (out/'reconciled.json').exists():raise ValueError('Conflicts already reconciled for this run.')
    store=Store();applied=[];skipped=[]
    with store.connect() as c:
        c.backup(sqlite3.connect(out/'before_conflicts.sqlite3'));c.execute('BEGIN IMMEDIATE')
        current={r['id']:dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.dataset_id,f.time_seconds,f.image_path,r.reviewed FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id WHERE d.class_name='person' AND d.rejected=0''')}
        for p in conflicts:
            row=current.get(p['id']);ref=current.get(p['reference_id'])
            if (not stable(row,old[p['id']]) or not stable(ref,old[p['reference_id']]) or is_reference(row)
                or row['status'] not in ('automatic_role_match','automatic_role_proposal') or row['reviewed'] or not is_reference(ref)
                or ref['role']!=p['predicted_role'] or p['face_similarity']<.60 or p['face_margin']<.15):
                skipped.append(p['id']);continue
            if p['predicted_role']!='I' and c.execute('SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0',(row['run_id'],p['predicted_role'])).fetchone():skipped.append(p['id']);continue
            note=(row['note']+'\n'+f"Full-film InsightFace identity proposal: previous automatic role {row['role']}; proposed {p['predicted_role']} from reviewed box {ref['id']} at {time_label(ref['time_seconds'])}; full_movie_insightface_v1; cosine={p['face_similarity']:.3f}, margin={p['face_margin']:.3f}. Needs user review; score is not probability.").strip()
            label=json.loads((out/'quality_review.json').read_text()).get('batch_label')
            if label:note+=' '+label+'.'
            c.execute("UPDATE detections SET role=?,status='automatic_role_match',method='full_movie_insightface_v1',note=? WHERE id=?",(p['predicted_role'],note,p['id']))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(row['frame_id'],'full_face_reconcile_automatic',json.dumps({'before':row,'proposal':p,'reference':ref}),now()))
            store.rebuild_search(c,row['frame_id']);applied.append(p['id'])
    save(out,'reconciled.json',{'applied_ids':applied,'skipped_ids':skipped,'created_at':now(),'new_status':'automatic_role_match; not human-reviewed'});print('Reconciled automatic identities:',len(applied),'Skipped:',len(skipped))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);parser.add_argument('--phase',choices=['scan','match','all','reconcile'],default='all');parser.add_argument('--workers',type=int,default=2);args=parser.parse_args()
    if args.phase in ('scan','all'):scan(args.out,args.workers)
    if args.phase in ('match','all'):match(args.out)
    if args.phase=='reconcile':reconcile_automatic(args.out)
