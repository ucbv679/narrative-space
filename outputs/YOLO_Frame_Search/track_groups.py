"""Cross-shot identity proposals from reviewed face references; atomic human review."""
import hashlib,json,math,threading,uuid,traceback
from collections import Counter
from pathlib import Path
from database import APP_DIR,ROLES,now,time_label
from groups import current,sync
import shot_review as shots

CACHE=APP_DIR/'data/full_movie_faces/review_round_20261113_03'
RUNS=APP_DIR/'data/track_match_runs'
_lock=threading.Lock();_workers={}


def initialise(store,recover=False):
    with store.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS track_matches(track_id INTEGER PRIMARY KEY REFERENCES shot_tracks(id),generation TEXT NOT NULL,
            role TEXT,tier TEXT NOT NULL,metadata_hash TEXT NOT NULL,detail TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS track_match_state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS track_group_batches(id INTEGER PRIMARY KEY,payload TEXT NOT NULL,created_at TEXT NOT NULL,undone INTEGER NOT NULL DEFAULT 0);
        ''')
        if recover:
            old=state(c,'build')
            if old and old.get('status')=='building':put_state(c,'build',{'status':'failed','error':'Matching was interrupted when the app stopped. Run matching again.','updated_at':now()})


def state(c,key):
    r=c.execute('SELECT value FROM track_match_state WHERE key=?',(key,)).fetchone()
    return json.loads(r[0]) if r else None


def put_state(c,key,value):
    c.execute('INSERT OR REPLACE INTO track_match_state VALUES (?,?)',(key,json.dumps(value)))


def reference(r):
    return bool(r and r['class_name']=='person' and r['run_id']==r['active_run_id'] and not r['rejected'] and r['role']!='U'
        and (r['reviewed'] or r['status'] in ('manual_reviewed','user_reviewed')))


def ref_valid(r,old):
    return reference(r) and all(r[k]==old[k] for k in ('role','run_id','x1','y1','x2','y2','image_path'))


def metadata_hash(text):return hashlib.sha256(text.encode()).hexdigest()


def rank_track(samples,anchors,similarities,refs):
    """Self/within-track gallery exclusion; one vote per cached frame."""
    import numpy as np
    own={s['mapping']['detection_id'] for s in samples if s.get('mapping')};roles=sorted({r['role'] for r in refs})
    available={role:[j for j,r in enumerate(refs) if r['role']==role and r['id'] not in own] for role in roles}
    votes=[];seen=set()
    for s in samples:
        m=s.get('mapping')
        if not m or m['detection_id'] not in similarities or m['frame_id'] in seen:continue
        seen.add(m['frame_id']);values=similarities[m['detection_id']];ranked=[]
        for role,indices in available.items():
            if indices:
                j=max(indices,key=lambda j:values[j]);ranked.append((float(values[j]),role,j))
        ranked.sort(reverse=True)
        if len(ranked)<2:continue
        score,role,j=ranked[0];margin=score-ranked[1][0]
        votes.append({'role':role,'score':score,'margin':margin,'reference_id':refs[j]['id'],'frame_id':m['frame_id'],'detection_id':m['detection_id'],'time':s['time']})
    strong=[v for v in votes if v['score']>=.60 and v['margin']>=.15]
    winners=Counter(v['role'] for v in strong)
    conflict=len(anchors)>1 or len(winners)>1 or bool(anchors and winners and set(anchors)!=set(winners))
    if conflict:return {'role':None,'tier':'conflict','votes':votes,'reason':'Reviewed identities or strong face votes disagree.'}
    role=next(iter(winners)) if winners else next(iter(anchors)) if len(anchors)==1 else None
    if role is None and votes:
        counts=Counter(v['role'] for v in votes if v['score']>=.45 and v['margin']>=.04)
        role=counts.most_common(1)[0][0] if counts else None
    chosen=[v for v in strong if v['role']==role]
    high=bool(len(chosen)>=2 and len(chosen)>=.6*len(votes) and float(np.median([v['score'] for v in chosen]))>=.65)
    return {'role':role,'tier':'high' if high else 'review' if role else 'unmatched','votes':votes,
        'reason':'Multiple sampled faces agree with reviewed references.' if high else 'Check the clip; face evidence is limited.' if role else 'No reliable cached face match.',
        'strong_views':len(chosen),'usable_views':len(votes),'score':float(np.median([v['score'] for v in chosen])) if chosen else None,
        'margin':min((v['margin'] for v in chosen),default=None)}


def build(store,cache=CACHE,runs=RUNS):
    import numpy as np,shutil
    generation=uuid.uuid4().hex;out=runs/generation;out.mkdir(parents=True)
    with store.connect() as c:
        context=shots.read_context(c)
        tracks=[dict(r) for r in c.execute("SELECT * FROM shot_tracks WHERE status='pending'")]
        before=list(context['detections'].values())
        put_state(c,'build',{'status':'building','generation':generation,'started_at':now()})
    old=json.loads((cache/'snapshot.json').read_text());oldframes={f['id']:f for f in old['frames']}
    quality=json.loads((cache/'reference_quality.json').read_text()) if (cache/'reference_quality.json').exists() else {}
    excluded=set(quality.get('excluded_reference_ids',[]));byframe={}
    for r in before:
        if r['class_name']=='person' and not r['rejected'] and r['run_id']==r['active_run_id']:byframe.setdefault(r['frame_id'],[]).append(r)
    def area(b):return max(0,b[2]-b[0])*max(0,b[3]-b[1])
    def choose(box,faces):
        x,y,x2,y2=box
        choices=[i for i,f in enumerate(faces) if x+.15*(x2-x)<(f['bbox'][0]+f['bbox'][2])/2<x2-.15*(x2-x)
            and y<=(f['bbox'][1]+f['bbox'][3])/2<=y+.7*(y2-y)]
        choices.sort(key=lambda i:area(faces[i]['bbox']),reverse=True)
        return choices[0] if choices and (len(choices)==1 or area(faces[choices[0]]['bbox'])>=1.5*area(faces[choices[1]]['bbox'])) else None
    vectors={};face_paths={}
    for fid,rows in byframe.items():
        info=oldframes.get(fid)
        if not info or info['image_path']!=rows[0]['image_path']:continue
        path=cache/'frames'/f'{fid}.json'
        if not path.exists():continue
        record=json.loads(path.read_text());used=set()
        with np.load(cache/'frames'/f'{fid}.npz') as data:
            values=data['vectors']
            for r in sorted(rows,key=lambda r:(not reference(r),area([r[k] for k in ('x1','y1','x2','y2')]),-(r['confidence'] or 0))):
                n=choose([r[k] for k in ('x1','y1','x2','y2')],record['faces'])
                if n is None or n in used:continue
                used.add(n);vectors[r['id']]=values[n].copy();face_paths[r['id']]=cache/'faces'/f'{fid}_{n}.jpg'
    refs=[r for r in before if reference(r) and r['id'] in vectors and r['id'] not in excluded]
    if len({r['role'] for r in refs})<2:raise ValueError('At least two characters need usable reviewed face references.')
    ids=sorted(vectors);matrix=np.asarray([vectors[i] for i in ids],dtype='float32') @ np.asarray([vectors[r['id']] for r in refs],dtype='float32').T
    similarities={i:matrix[j] for j,i in enumerate(ids)}
    (out/'refs').mkdir()
    (out/'faces').mkdir()
    for r in refs:shutil.copy2(face_paths[r['id']],out/'refs'/f"{r['id']}.jpg")
    for i,path in face_paths.items():shutil.copy2(path,out/'faces'/f'{i}.jpg')
    matches=[];tiers=Counter();counts=Counter()
    for t in tracks:
        meta=json.loads(t['metadata'])
        # Snapshot anchors come from live, explicitly reviewed source boxes only.
        anchors=Counter();seen=set()
        for s in meta['samples']:
            m=s.get('mapping');r=context['detections'].get(m['detection_id']) if m else None
            if r and r['id'] not in seen and reference(r) and r['run_id']==m['run_id'] and [r[k] for k in ('x1','y1','x2','y2')]==m['box']:
                anchors[r['role']]+=1;seen.add(r['id'])
        result=rank_track(meta['samples'],anchors,similarities,refs)
        result['queries']=[context['detections'][i] for i in {v['detection_id'] for v in result['votes']}]
        views=[v for v in result['votes'] if not result['role'] or v['role']==result['role']]
        views.sort(key=lambda v:v['score'],reverse=True)
        result['face_views']=[{**v,'url':f'/track-match-media/{generation}/faces/{v["detection_id"]}.jpg'} for v in views[:2]]
        usedrefs={v['reference_id'] for v in result['votes']}
        result['references']=[{**r,'url':f'/track-match-media/{generation}/refs/{r["id"]}.jpg'} for r in refs if r['id'] in usedrefs]
        matches.append((t['id'],generation,result['role'],result['tier'],metadata_hash(t['metadata']),json.dumps(result)))
        tiers[result['tier']]+=1
        if result['role']:counts[result['role']]+=1
    summary={'generation':generation,'created_at':now(),'tracks_scored':len(matches),'tiers':dict(tiers),'roles':dict(counts),
        'reviewed_face_references':len(refs),'references_by_role':dict(Counter(r['role'] for r in refs)),'excluded_reference_ids':sorted(excluded),'identity_changes':0}
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM track_matches')
        c.executemany('INSERT INTO track_matches VALUES (?,?,?,?,?,?)',matches)
        put_state(c,'current',summary);put_state(c,'build',{'status':'ready',**summary})
    return summary


def start(store):
    key=str(store.path.resolve())
    with _lock:
        if key in _workers and _workers[key].is_alive():return {'status':'building'}
        with store.connect() as c:put_state(c,'build',{'status':'building','started_at':now()})
        def work():
            try:
                build(store)
                import auto_tracks
                if auto_tracks.enabled(store):auto_tracks.apply(store)
            except Exception as e:
                traceback.print_exc()
                with store.connect() as c:put_state(c,'build',{'status':'failed','error':str(e),'updated_at':now()})
        t=threading.Thread(target=work,daemon=True);_workers[key]=t;t.start()
    return {'status':'building'}


def running(store):
    t=_workers.get(str(store.path.resolve()))
    return bool(t and t.is_alive())


def usable_match(c,t,m,context=None):
    if not m or t['status']!='pending' or metadata_hash(t['metadata'])!=m['metadata_hash']:return None
    detail=json.loads(m['detail']);ctx=context['detections'] if context is not None else None
    if any(not ref_valid(ctx.get(r['id']) if ctx is not None else current(c,r['id']),r) for r in detail['references']):return None
    for old in detail.get('queries',[]):
        r=ctx.get(old['id']) if ctx is not None else current(c,old['id'])
        if not r or r['rejected'] or r['run_id']!=r['active_run_id'] or any(r[k]!=old[k] for k in ('class_name','run_id','x1','y1','x2','y2','image_path')):return None
    card=shots.card(c,t,context=context)
    if card['covered']:return None
    if card['conflict'] or (card['anchors'] and detail['role'] and set(card['anchors'])!={detail['role']}):detail={**detail,'tier':'conflict','role':None,'reason':'Current reviewed identities disagree with this candidate.'}
    if card['stale']:detail={**detail,'tier':'conflict','role':None,'reason':'A source detection version changed. Inspect the source.'}
    return {**card,'match':detail,'generation':m['generation']}


def listing(store,filters):
    tier=filters.get('tier','high')
    if tier not in ('high','review','conflict','unmatched'):raise ValueError('Invalid match queue.')
    with store.connect() as c:
        c.execute('BEGIN');context=shots.read_context(c);items=[]
        matches={r['track_id']:dict(r) for r in c.execute('SELECT * FROM track_matches')}
        for t in c.execute("SELECT * FROM shot_tracks WHERE status='pending'"):
            item=usable_match(c,t,matches.get(t['id']),context)
            if item:items.append(item)
        current_state=state(c,'current');build_state=state(c,'build')
        batch=c.execute('SELECT id,created_at FROM track_group_batches WHERE undone=0 ORDER BY id DESC LIMIT 1').fetchone()
    totals=Counter(r['match']['tier'] for r in items)
    role_counts=Counter(r['match']['role'] for r in items if r['match']['tier']==tier and r['match']['role'])
    role=filters.get('role') or (role_counts.most_common(1)[0][0] if role_counts else '')
    selected=[r for r in items if r['match']['tier']==tier and (tier in ('conflict','unmatched') or r['match']['role']==role)]
    selected.sort(key=lambda r:r['start']);pages=max(1,math.ceil(len(selected)/12));page=min(max(1,int(filters.get('page',1))),pages)
    return {'items':selected[(page-1)*12:page*12],'total':len(selected),'pages':pages,'page':page,'role':role,'role_counts':dict(role_counts),
        'totals':dict(totals),'current':current_state,'build':build_state,'last_batch':dict(batch) if batch else None}


def confirm(store,data):
    selected=data.get('tracks');role=data.get('role')
    allow_duplicates=data.get('allow_duplicates') is True
    if role not in ROLES or role=='U':raise ValueError('Choose a character.')
    if not isinstance(selected,list) or not 1<=len(selected)<=48 or any(not isinstance(t,dict) or type(t.get('id'))!=int for t in selected) or len({t['id'] for t in selected})!=len(selected):raise ValueError('Select 1–48 distinct tracks.')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');before_tracks=[];boxes={};all_frames=[]
        for choice in selected:
            t,s=shots.checked(c,choice);m=c.execute('SELECT * FROM track_matches WHERE track_id=?',(t['id'],)).fetchone()
            item=usable_match(c,t,m)
            if not item or choice.get('generation')!=m['generation'] or item['match']['tier'] not in ('high','review') or item['match']['role']!=role:raise ValueError('A match changed. Refresh the character groups.')
            meta,rows,mutable,anchors,_,stale,_=s
            if stale or len(anchors)>1 or (anchors and set(anchors)!={role}):raise ValueError('Reviewed identities conflict. Inspect or split this track.')
            before_tracks.append(dict(t))
            for r in mutable:
                if r['id'] in boxes:raise ValueError('Selected tracks overlap the same source box. Review them separately.')
                boxes[r['id']]=r
        rows=list(boxes.values());frames=sorted({r['frame_id'] for r in rows})
        if not allow_duplicates and role!='I' and len(frames)!=len(rows):raise ValueError('Selected tracks contain multiple boxes in one frame. Inspect them or enable Allow duplicate character boxes.')
        duplicate_frames=set()
        if role!='I':
            for r in rows:
                if c.execute('SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0 AND id!=?',(r['run_id'],role,r['id'])).fetchone():
                    duplicate_frames.add(r['frame_id'])
                    if not allow_duplicates:raise ValueError(f'That character already has another box at {time_label(r["time_seconds"])}. Inspect that frame or enable Allow duplicate character boxes.')
            counts=Counter(r['frame_id'] for r in rows)
            duplicate_frames.update(f for f,n in counts.items() if n>1)
        for f in frames:
            run=next(r for r in rows if r['frame_id']==f)
            all_frames.append({'id':f,'roles':[dict(r) for r in c.execute('SELECT * FROM frame_roles WHERE frame_id=?',(f,))],'run_id':run['run_id'],'reviewed':run['reviewed']})
        for r in rows:
            c.execute("UPDATE detections SET role=?,status='user_reviewed' WHERE id=?",(role,r['id']));c.execute('UPDATE detection_runs SET reviewed=0 WHERE id=?',(r['run_id'],))
        for t in before_tracks:c.execute("UPDATE shot_tracks SET status='confirmed',role=?,revision=revision+1 WHERE id=?",(role,t['id']))
        batch=c.execute('INSERT INTO track_group_batches(payload,created_at) VALUES (?,?)',('{}',now())).lastrowid
        for f in frames:
            sync(store,c,f);c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f,'confirm_track_group',json.dumps({'batch_id':batch,'role':role,'track_ids':[t['id'] for t in before_tracks]}),now()))
        payload={'tracks':before_tracks,'role':role,'allow_duplicates':allow_duplicates,'duplicate_frames':sorted(duplicate_frames),'boxes':rows,'after_boxes':[current(c,r['id']) for r in rows],'frames':all_frames,
            'audit_cursor':c.execute('SELECT COALESCE(MAX(id),0) FROM audit_log').fetchone()[0]}
        c.execute('UPDATE track_group_batches SET payload=? WHERE id=?',(json.dumps(payload),batch))
        return {'ok':True,'batch_id':batch,'tracks':len(before_tracks),'boxes':len(rows),'duplicate_frames_allowed':len(duplicate_frames)}


def undo(store,data):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');batch=c.execute('SELECT * FROM track_group_batches WHERE id=? AND undone=0',(int(data.get('batch_id',0)),)).fetchone()
        if not batch:raise ValueError('This group confirmation has already been undone.')
        p=json.loads(batch['payload'])
        for old in p['tracks']:
            t=c.execute('SELECT * FROM shot_tracks WHERE id=?',(old['id'],)).fetchone()
            if not t or t['revision']!=old['revision']+1 or t['status']!='confirmed' or t['role']!=p['role'] or t['metadata']!=old['metadata']:raise ValueError('A track changed after confirmation. Preserve later edits by reviewing it individually.')
        for old in p['after_boxes']:
            if current(c,old['id'])!=old or c.execute('SELECT 1 FROM audit_log WHERE frame_id=? AND id>?',(old['frame_id'],p['audit_cursor'])).fetchone():raise ValueError('A source frame changed after confirmation. Preserve later edits by reviewing it individually.')
        for old in p['boxes']:c.execute('UPDATE detections SET role=?,status=?,rejected=? WHERE id=?',(old['role'],old['status'],old['rejected'],old['id']))
        for f in p['frames']:
            c.execute('DELETE FROM frame_roles WHERE frame_id=?',(f['id'],))
            for r in f['roles']:c.execute('INSERT INTO frame_roles VALUES (?,?,?)',(r['frame_id'],r['role'],r['source']))
            c.execute('UPDATE detection_runs SET reviewed=? WHERE id=?',(f['reviewed'],f['run_id']));store.rebuild_search(c,f['id'])
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f['id'],'undo_track_group',json.dumps({'batch_id':batch['id']}),now()))
        for t in p['tracks']:c.execute('UPDATE shot_tracks SET status=?,role=?,revision=revision+1 WHERE id=?',(t['status'],t['role'],t['id']))
        c.execute('UPDATE track_group_batches SET undone=1 WHERE id=?',(batch['id'],))
        return {'ok':True,'tracks':len(p['tracks']),'boxes':len(p['boxes'])}
