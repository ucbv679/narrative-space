"""Test the user's Joe reference against local candidate faces; audited proposals only."""
import os
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
os.environ['MPLCONFIGDIR']=str(APP/'data/face_trial/matplotlib')
os.environ['NO_ALBUMENTATIONS_UPDATE']='1'
os.environ['OPENBLAS_NUM_THREADS']='4'
import sys,json,time,sqlite3,argparse
sys.path.insert(0,str(APP))
from database import Store,now,time_label
OUT=APP/'data/joe_face_test';OUT.mkdir(exist_ok=True)


def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def test():
    import numpy as np
    import cv2
    import onnxruntime as ort
    from insightface.app import FaceAnalysis
    from insightface.utils import face_align
    from PIL import Image,ImageOps,ImageDraw,ImageFont
    start=time.monotonic();store=Store()
    with store.connect() as c:
        rows=[dict(r) for r in c.execute('''SELECT d.*,f.id frame_id,f.time_seconds,f.image_path,r.reviewed
            FROM frames f JOIN detections d ON d.run_id=f.active_run_id JOIN detection_runs r ON r.id=d.run_id
            WHERE d.class_name='person' AND d.rejected=0 ORDER BY d.id''')]
    byid={r['id']:r for r in rows};reference=byid[2667]
    pilot=APP/'data/face_trial'
    old=json.loads((pilot/'sample_manifest.json').read_text())
    oldrows={r['id']:r for r in old['rows']}
    features=np.load(pilot/'face_embeddings.npz')
    vectors={int(k):features[k] for k in features.files if int(k) in byid and all(oldrows[int(k)][f]==byid[int(k)][f] for f in ['image_path','x1','y1','x2','y2'])}
    refs={int(i):role for i,role in old['labels'].items() if int(i) in vectors}
    cliprows=json.loads((APP/'data/character_matching/snapshot.json').read_text())
    clip=np.load(APP/'data/character_matching/features.npy',mmap_mode='r')
    seed=next(i for i,r in enumerate(cliprows) if r['id']==2667)
    similarities=np.asarray(clip)@clip[seed]
    eligible={r['id'] for r in rows if r['role']=='U' and not r['reviewed'] and r['status'] in ('automatic_unreviewed','uncertain_detection_or_identity')
              and (r['confidence'] or 0)>=.45 and r['x2']-r['x1']>=50 and r['y2']-r['y1']>=80}
    ranked=[cliprows[int(i)]['id'] for i in np.argsort(-similarities) if cliprows[int(i)]['id'] in eligible
            and all(cliprows[int(i)][k]==byid[cliprows[int(i)]['id']][k] for k in ['image_path','x1','y1','x2','y2'])]
    # Retrieve candidates with CLIP, then decide identities with face embeddings.
    # Add uniform samples and the earlier face pilot to cover other appearances.
    chosen=set(ranked[:120]);ordered=sorted(eligible,key=lambda i:(byid[i]['time_seconds'],i))
    chosen.update(ordered[int(i)] for i in np.linspace(0,len(ordered)-1,min(60,len(ordered)),dtype=int))
    chosen.update(vectors);chosen.add(2667)
    options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
    model=FaceAnalysis(name='buffalo_l',root=str(APP/'data/insightface'),allowed_modules=['detection','recognition'],providers=['CPUExecutionProvider'],sess_options=options)
    model.prepare(ctx_id=-1,det_size=(640,640),det_thresh=.6);cv2.setNumThreads(1)
    faces=OUT/'faces';faces.mkdir(exist_ok=True)
    def extract(r):
        image=cv2.imread(r['image_path']);h,w=image.shape[:2];bw=r['x2']-r['x1'];bh=r['y2']-r['y1']
        x=max(0,int(r['x1']-.1*bw));y=max(0,int(r['y1']-.1*bh))
        crop=image[y:min(h,int(r['y2']+.05*bh)),x:min(w,int(r['x2']+.1*bw))]
        valid=[]
        for f in model.get(crop):
            a,b,cc,d=f.bbox;cx=(a+cc)/2+x;cy=(b+d)/2+y
            if r['x1']+.15*bw<=cx<=r['x2']-.15*bw and r['y1']<=cy<=r['y1']+.7*bh and min(cc-a,d-b)>=24:valid.append(f)
        valid.sort(key=lambda f:float(np.prod(f.bbox[2:]-f.bbox[:2])),reverse=True)
        if not valid or (len(valid)>1 and np.prod(valid[0].bbox[2:]-valid[0].bbox[:2])<1.5*np.prod(valid[1].bbox[2:]-valid[1].bbox[:2])):return None
        f=valid[0];cv2.imwrite(str(faces/f"{r['id']}.jpg"),face_align.norm_crop(crop,landmark=f.kps,image_size=112))
        return f.normed_embedding.astype('float32')
    for n,i in enumerate(sorted(chosen)):
        if i not in vectors:
            v=extract(byid[i])
            if v is not None:vectors[i]=v
        if (n+1)%40==0:print(json.dumps({'processed':n+1,'total':len(chosen),'usable_faces':len(vectors)}),flush=True)
    if 2667 not in vectors:raise RuntimeError('No usable face in Joe reference.')
    results=[];proposals=[]
    for i in sorted(chosen):
        r=byid[i];record={'id':i,'time_label':time_label(r['time_seconds']),'frame_id':r['frame_id'],'existing_role':r['role'],'status':'no_usable_face'}
        if i in vectors:
            score=float(vectors[i]@vectors[2667]);other=max((float(vectors[i]@vectors[j]) for j in refs if j!=i),default=0)
            record.update(status='face_compared',similarity=score,other_reference_similarity=other,margin=score-other)
            if i in eligible and abs(r['time_seconds']-2984)>12 and score>=.60 and score-other>=.12:
                proposals.append({**record,'before':r})
        results.append(record)
    # A single identity gets at most one proposed box per frame.
    best={}
    for r in sorted(proposals,key=lambda x:(x['before']['confidence'],x['similarity']),reverse=True):best.setdefault(r['frame_id'],r)
    proposals=sorted(best.values(),key=lambda r:r['before']['time_seconds'])
    save('results.json',results);save('proposals.json',proposals)
    np.savez_compressed(OUT/'embeddings.npz',**{str(k):v for k,v in vectors.items()})
    summary={'reference_id':2667,'reference_time':'49:44','role':'O','name':'Joe','model':'InsightFace buffalo_l','sampled_boxes':len(chosen),'usable_faces':sum(i in vectors for i in chosen),
             'proposals':len(proposals),'threshold':.60,'margin':.12,'nearby_excluded_seconds':12,'selection':'CLIP top 120 + 60 uniformly sampled unassigned boxes + cached face pilot, deduplicated',
             'elapsed_seconds':round(time.monotonic()-start,1),'identity_changes_during_test':0,'scope':'Candidate pilot, not an exhaustive face scan of the film; thresholds are provisional.'}
    save('summary.json',summary)
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',16)
    for page in range((len(proposals)+23)//24):
        batch=proposals[page*24:(page+1)*24]
        sheet=Image.new('RGB',(1080,80+190*((len(batch)+5)//6)), '#f6f7f4');d=ImageDraw.Draw(sheet)
        d.text((20,15),'JOE — INSIGHTFACE MATCH PROPOSALS (review before applying)',font=font,fill='black')
        d.text((20,42),'Reference: 49:44. Similarity scores are not probabilities.',font=font,fill='#526058')
        for n,r in enumerate(batch):
            i=r['id'];path=faces/f'{i}.jpg'
            if not path.exists():path=pilot/'faces'/f'{i}.jpg'
            image=ImageOps.contain(Image.open(path),(135,125));x=20+(n%6)*180;y=80+(n//6)*190;sheet.paste(image,(x,y))
            d.text((x,y+130),f"{r['time_label']} / {r['similarity']:.3f}",font=font,fill='black')
            d.text((x,y+151),f'box {i}',font=font,fill='#526058')
        sheet.save(OUT/f'review_{page+1}.jpg',quality=92)
    print(json.dumps(summary),flush=True)


def apply():
    data=json.loads((OUT/'proposals.json').read_text());quality=json.loads((OUT/'quality_review.json').read_text())
    ids=set(quality['approved_ids']);data=[r for r in data if r['id'] in ids]
    store=Store()
    with store.connect() as c:
        if c.execute("SELECT 1 FROM audit_log WHERE action='joe_face_test_proposal' LIMIT 1").fetchone():raise ValueError('Joe proposals already applied.')
        c.backup(sqlite3.connect(OUT/'before_proposals.sqlite3'))
        c.execute('BEGIN IMMEDIATE')
        for p in data:
            d=c.execute('SELECT d.*,r.reviewed,f.active_run_id FROM detections d JOIN detection_runs r ON r.id=d.run_id JOIN frames f ON f.id=r.frame_id WHERE d.id=?',(p['id'],)).fetchone()
            if not d or d['reviewed'] or d['active_run_id']!=d['run_id'] or any(d[k]!=p['before'][k] for k in ['run_id','role','status','rejected','x1','y1','x2','y2']):raise ValueError('Candidate changed; regenerate review.')
            if c.execute("SELECT 1 FROM detections WHERE run_id=? AND role='O' AND rejected=0",(d['run_id'],)).fetchone():raise ValueError('Duplicate Joe in frame.')
        for p in data:
            note=p['before']['note']+'\n'+f"Joe identity proposal from user reference at 49:44; InsightFace buffalo_l cosine={p['similarity']:.3f}, margin={p['margin']:.3f}. Needs user review; score is not probability."
            c.execute("UPDATE detections SET role='O',status='automatic_role_match',method='insightface_reference_match_v1',note=? WHERE id=?",(note.strip(),p['id']))
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(p['frame_id'],'joe_face_test_proposal',json.dumps(p),now()))
            store.rebuild_search(c,p['frame_id'])
    save('applied.json',{'applied':len(data),'at':now(),'status':'automatic_role_match, awaiting user review'})
    print('Joe face proposals applied:',len(data))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    apply() if args.apply else test()
