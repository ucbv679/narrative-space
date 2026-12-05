"""Reuse immutable full-film face features with a fresh human-review snapshot."""
import os,sys,json,argparse,time
from pathlib import Path
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP));sys.path.insert(0,str(APP/'scripts'))
os.environ['OPENBLAS_NUM_THREADS']='4'
from database import Store,now,time_label
from full_movie_faces import snapshot,save,match,choose_face,face_area
from propagate_reviewed import is_reference,is_target


def prepare(source,out):
    import numpy as np
    out.mkdir(parents=True,exist_ok=False);data=snapshot(out)
    old=json.loads((source/'snapshot.json').read_text());oldframes={f['id']:f for f in old['frames']}
    if old['model_sha256']!=data['model_sha256']:raise ValueError('Model weights changed. Do not reuse these embeddings.')
    groups={}
    for r in data['rows']:groups.setdefault(r['frame_id'],[]).append(r)
    framesdir=out/'frames';framesdir.mkdir()
    os.symlink((source/'faces').resolve(),out/'faces',target_is_directory=True)
    for f in data['frames']:
        fid=f['id'];oldframe=oldframes.get(fid)
        if not oldframe or any(f[k]!=oldframe[k] for k in ('image_path','width','height','active_top','active_bottom','time_seconds')):
            raise ValueError(f'Frame {fid} changed; rescan that image before reusing features.')
        record=json.loads((source/'frames'/f'{fid}.json').read_text())
        # Labels/rejections can change the winner among overlapping boxes.
        # Reassociate current active boxes; never revive an old rejected box.
        associations={};states={};used=set()
        rows=sorted(groups.get(fid,[]),key=lambda r:(not is_reference(r),face_area([r[k] for k in ('x1','y1','x2','y2')]),-(r['confidence'] or 0)))
        for r in rows:
            key=str(r['id']);n=choose_face([r[k] for k in ('x1','y1','x2','y2')],record['faces'])
            if n is None:states[key]='no_face_in_cache'
            elif n in used:states[key]='duplicate_face_association'
            else:associations[key]=n;used.add(n);states[key]='reassociated_cached_face'
        fresh={**record,'associations':associations,'body_states':states}
        save(framesdir,f'{fid}.json',fresh)
        os.link(source/'frames'/f'{fid}.npz',framesdir/f'{fid}.npz')
    quality=source/'reference_quality.json'
    if quality.exists():save(out,'reference_quality.json',json.loads(quality.read_text()))
    oldrefs={r['id']:r for r in old['rows'] if is_reference(r)}
    refs=[r for r in data['rows'] if is_reference(r)]
    save(out,'reuse.json',{'created_at':now(),'source':str(source.resolve()),'reused_frames':len(data['frames']),'current_reviewed_references':len(refs),
        'new_or_relabelled_reviewed_reference_ids':[r['id'] for r in refs if r['id'] not in oldrefs or oldrefs[r['id']]['role']!=r['role']],
        'face_embeddings_recomputed':0,'association_rule':'Re-evaluated against current active, non-rejected person boxes, prioritising reviewed references.'})
    return data


def near_identical(out,data,batch_label='Reviewed round 2'):
    """Only tight temporal/pixel matches may add proposals without a usable face."""
    import numpy as np,cv2
    from collections import Counter
    proposals=json.loads((out/'proposals.json').read_text());byid={r['id']:r for r in data['rows']}
    original=json.loads((APP/'data/character_matching/snapshot.json').read_text())
    ix={r['id']:i for i,r in enumerate(original) if r['id'] in byid and all(r[k]==byid[r['id']][k] for k in ('image_path','x1','y1','x2','y2'))}
    v=np.load(APP/'data/character_matching/features.npy',mmap_mode='r')
    refs=[r for r in data['rows'] if is_reference(r) and r['id'] in ix]
    existing={(r['frame_id'],r['role']) for r in data['rows'] if r['role']!='U'}|{(p['before']['frame_id'],p['role']) for p in proposals}
    face_states={int(i):s for f in data['frames'] for i,s in json.loads((out/'frames'/f"{f['id']}.json").read_text())['body_states'].items()}
    added=[]
    def crop(r):
        im=cv2.imread(r['image_path']);h,w=im.shape[:2]
        return cv2.resize(im[max(0,int(r['y1'])):min(h,int(r['y2'])),max(0,int(r['x1'])):min(w,int(r['x2']))],(160,160)).astype('float32')
    cache={}
    for r in data['rows']:
        if not is_target(r) or r['id'] not in ix or face_states.get(r['id'])!='no_face_in_cache' or (r['confidence'] or 0)<.35:continue
        nearby=[t for t in refs if t['dataset_id']==r['dataset_id'] and abs(t['time_seconds']-r['time_seconds'])<=8]
        if not nearby:continue
        score,j=max((float(v[ix[r['id']]]@v[ix[t['id']]]),t['id']) for t in nearby)
        ref=byid[j];key=(r['frame_id'],ref['role'])
        if score<.98 or (ref['role']!='I' and key in existing):continue
        competitor=max((float(v[ix[r['id']]]@v[ix[t['id']]]) for t in refs if t['role']!=ref['role'] and t['dataset_id']==r['dataset_id']),default=0)
        if score-competitor<.06:continue
        a=[r[k] for k in ('x1','y1','x2','y2')];b=[ref[k] for k in ('x1','y1','x2','y2')]
        from full_movie_faces import iou
        overlap=iou(a,b)
        if overlap<.65:continue
        if j not in cache:cache[j]=crop(ref)
        error=float(np.abs(crop(r)-cache[j]).mean()/255)
        if error>.045:continue
        added.append({'id':r['id'],'role':ref['role'],'reference_id':j,'clip_similarity':score,'clip_margin':score-competitor,'time_gap':abs(r['time_seconds']-ref['time_seconds']),
                      'iou':overlap,'pixel_error':error,'method':'reviewed_near_identical_v2','before':r,'reference':ref})
        existing.add(key)
    for p in proposals:p['method']='reviewed_reference_face_v2'
    proposals+=added
    for p in proposals:p['batch_label']=batch_label
    save(out,'proposals.json',proposals);save(out,'near_identical_proposals.json',added)
    summary=json.loads((out/'summary.json').read_text());summary.update(proposals=len(proposals),proposals_by_role=dict(Counter(p['role'] for p in proposals)),near_identical_proposals=len(added),
        reused_full_movie_cache=True,batch_label=batch_label,scope='All cached full-film faces re-compared against current human-reviewed labels; conservative near-identical temporal propagation added.')
    save(out,'summary.json',summary)
    if added:
        from PIL import Image,ImageOps,ImageDraw,ImageFont
        font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',14)
        for page in range((len(added)+11)//12):
            batch=added[page*12:(page+1)*12];sheet=Image.new('RGB',(1200,60+190*((len(batch)+3)//4)),'white');d=ImageDraw.Draw(sheet)
            d.text((15,15),'NEAR-IDENTICAL PROPOSALS — query left, reviewed reference right',font=font,fill='black')
            for n,p in enumerate(batch):
                x=15+(n%4)*300;y=60+(n//4)*190
                for off,row in [(0,p['before']),(140,p['reference'])]:
                    im=cv2.imread(row['image_path']);roi=im[max(0,int(row['y1'])):int(row['y2']),max(0,int(row['x1'])):int(row['x2'])]
                    sheet.paste(ImageOps.contain(Image.fromarray(cv2.cvtColor(roi,cv2.COLOR_BGR2RGB)),(125,125)),(x+off,y))
                d.text((x,y+130),f"{p['role']} {time_label(p['before']['time_seconds'])} / {p['id']}",font=font,fill='black')
                d.text((x,y+152),f"ref {p['reference_id']} / gap {p['time_gap']:.0f}s",font=font,fill='#526058')
            sheet.save(out/f'near_review_{page+1}.jpg',quality=92)
    print(json.dumps(summary),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--batch-label',default='Reviewed round 2');args=p.parse_args()
    data=prepare(args.source,args.out);match(args.out);near_identical(args.out,data,args.batch_label)
