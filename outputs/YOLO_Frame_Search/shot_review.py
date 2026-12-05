"""Shot-local review pilot. Metadata import never changes existing annotations."""
import hashlib
import json
import math
from collections import Counter
from database import APP_DIR, ROLES, now, timestamp
from groups import current, sync

ROOT = APP_DIR / 'data' / 'shot_review_pilot'
FULL_ROOT = APP_DIR / 'data' / 'full_movie_tracks'


def import_segment(store, root, segment_id):
    """Append immutable track metadata; never replace reviewed/split pilot rows."""
    tracks=json.loads((root/'tracks.json').read_text())
    shots={r['id']:r for r in json.loads((root/'shots.json').read_text())}
    summary=json.loads((root/'summary.json').read_text())
    with store.connect() as c:
        for track in tracks:
            track['end']=min(track['end'],shots[track['shot_id']]['end'])
            track['duration']=round(track['end']-track['start'],3)
            track['media_start']=summary['start']
            track['media_url']=f'/shot-media/segments/{segment_id}/preview.mp4'
            track['segment']=segment_id
            for sample in track['samples']:sample['crop']=f'segments/{segment_id}/'+sample['crop']
            key=f'{segment_id}_{track["key"]}'
            c.execute('INSERT OR IGNORE INTO shot_tracks(track_key,metadata) VALUES (?,?)',(key,json.dumps(track)))


def progress():
    file=FULL_ROOT/'manifest.json'
    if not file.exists():return {'status':'pilot','start':5700,'end':6180}
    data=json.loads(file.read_text())
    if data.get('active_segment'):
        path=FULL_ROOT/'segments'/data['active_segment']/'progress.json'
        if path.exists():data['segment_progress']=json.loads(path.read_text())
    return data


def initialise(store, root=ROOT):
    with store.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS shot_tracks(
          id INTEGER PRIMARY KEY, track_key TEXT UNIQUE NOT NULL, metadata TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', role TEXT, revision INTEGER NOT NULL DEFAULT 0,
          parent_id INTEGER REFERENCES shot_tracks(id));
        CREATE TABLE IF NOT EXISTS shot_batches(
          id INTEGER PRIMARY KEY, track_id INTEGER NOT NULL REFERENCES shot_tracks(id),
          payload TEXT NOT NULL, created_at TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0);
        ''')
        if (root/'summary.json').is_file() and (root/'tracks.json').is_file():
            shots = {r['id']:r for r in json.loads((root/'shots.json').read_text())}
            for track in json.loads((root/'tracks.json').read_text()):
                track['end'] = min(track['end'], shots[track['shot_id']]['end'])
                track['duration'] = round(track['end']-track['start'], 3)
                c.execute('INSERT OR IGNORE INTO shot_tracks(track_key,metadata) VALUES (?,?)',
                          (track['key'],json.dumps(track)))


def human(r):
    return bool(r['reviewed'] or r['status'] in ('manual_reviewed','user_reviewed','user_rejected'))


def live(c, track, context=None):
    meta=json.loads(track['metadata']); rows=[]; stale=0; seen=set(); signatures=[]
    for sample in meta['samples']:
        m=sample.get('mapping')
        if not m or m['detection_id'] in seen: continue
        seen.add(m['detection_id']); r=context['detections'].get(m['detection_id']) if context is not None else current(c,m['detection_id'])
        signatures.append(r)
        if not r or r['run_id']!=m['run_id'] or r['run_id']!=r['active_run_id'] or r['class_name']!='person' or [r[k] for k in ('x1','y1','x2','y2')]!=m['box']:
            stale+=1; continue
        rows.append(r)
    anchors=Counter(r['role'] for r in rows if human(r) and not r['rejected'] and r['role']!='U')
    proposals=Counter(r['role'] for r in rows if not r['rejected'] and r['role']!='U')
    mutable=[r for r in rows if not human(r) and not r['rejected']]
    # Full live state, including frame edits, invalidates a previously displayed card.
    frames=sorted({r['frame_id'] for r in rows})
    audits=[context['audits'].get(f) if context is not None else c.execute('SELECT MAX(id) FROM audit_log WHERE frame_id=?',(f,)).fetchone()[0] for f in frames]
    evidence=hashlib.sha256(json.dumps([track['revision'],signatures,audits],sort_keys=True).encode()).hexdigest()
    return meta,rows,mutable,anchors,proposals,stale,evidence


def card(c, t, detail=False, context=None):
    meta,rows,mutable,anchors,proposals,stale,evidence=live(c,t,context)
    samples=meta['samples']; best=max(samples,key=lambda n:n['quality'])
    reps=[dict(n,label=label) for n,label in zip([best,samples[0],samples[len(samples)//2],samples[-1]],['Best view','Start','Middle','End'])]
    covered=bool(rows) and not mutable and len(anchors)==1 and all(human(r) or r['rejected'] for r in rows) and not stale
    result={'id':t['id'],'key':t['track_key'],'shot':meta['shot_id'],'start':meta['start'],'end':meta['end'],
        'duration':meta['duration'],'samples_count':len(samples),'short':len(samples)<4 or meta['duration']<1,
        'media_start':meta.get('media_start',5700),'media_url':meta.get('media_url','/shot-media/preview.mp4'),
        'status':t['status'],'role':t['role'],'revision':t['revision'],'evidence':evidence,
        'mapped':len(rows),'editable':len(mutable),'protected':sum(human(r) for r in rows),
        'excluded':sum(bool(r['rejected']) for r in rows),'stale':stale,'anchors':dict(anchors),
        'conflict':len(anchors)>1,'covered':covered,'suggested_role':next(iter(anchors)) if len(anchors)==1 else (proposals.most_common(1)[0][0] if proposals and not anchors else None),
        'representatives':reps,'frame_id':rows[len(rows)//2]['frame_id'] if rows else None}
    if context is not None:result['batch_id']=context['batches'].get(t['id'])
    else:
        batch=c.execute('SELECT id FROM shot_batches WHERE track_id=? AND undone=0 ORDER BY id DESC LIMIT 1',(t['id'],)).fetchone()
        result['batch_id']=batch[0] if batch else None
    if detail:result['samples']=samples
    return result


def listing(store, filters):
    initialise(store)
    start=timestamp(filters.get('start'));end=timestamp(filters.get('end'))
    if start is not None and end is not None and start>end:raise ValueError('Start time must be before end time.')
    with store.connect() as c:
        c.execute('BEGIN')
        context=read_context(c)
        cards=[card(c,t,context=context) for t in c.execute("SELECT * FROM shot_tracks WHERE status!='split' ORDER BY id")]
    cards.sort(key=lambda t:(t['start'],t['shot'],t['id']))
    mode=filters.get('status','pending'); short=filters.get('short')=='1'
    selected=[r for r in cards if (short or not r['short']) and (start is None or r['end']>start) and (end is None or r['start']<=end)
        and (mode=='all' or (r['status']=='pending' and not r['covered'] if mode=='pending' else r['status']=='auto_labeled' if mode=='automatic' else r['status'] in ('confirmed','not_person')))]
    pages=max(1,math.ceil(len(selected)/6)); page=min(max(1,int(filters.get('page',1))),pages)
    build=progress()
    summary=build.get('summary') or (json.loads((ROOT/'summary.json').read_text()) if (ROOT/'summary.json').exists() else {})
    return {'items':selected[(page-1)*6:page*6],'page':page,'pages':pages,'total':len(selected),
        'covered':sum(r['covered'] for r in cards),'summary':summary,'total_tracks':len(cards),'build':build}


def read_context(c):
    return {'detections':{r['id']:dict(r) for r in c.execute('''SELECT d.*,r.frame_id,r.reviewed,f.active_run_id,f.time_seconds,f.image_path
        FROM detections d JOIN detection_runs r ON r.id=d.run_id JOIN frames f ON f.id=r.frame_id''')},
        'audits':dict(c.execute('SELECT frame_id,MAX(id) FROM audit_log GROUP BY frame_id')),
        'batches':dict(c.execute('SELECT track_id,MAX(id) FROM shot_batches WHERE undone=0 GROUP BY track_id'))}


def detail(store, track_id):
    with store.connect() as c:
        t=c.execute('SELECT * FROM shot_tracks WHERE id=?',(track_id,)).fetchone()
        if not t:raise KeyError('Track not found.')
        return card(c,t,True)


def checked(c,data):
    t=c.execute('SELECT * FROM shot_tracks WHERE id=?',(int(data.get('id',0)),)).fetchone()
    if not t or t['status']!='pending':raise ValueError('Refresh this track; it has already been reviewed or split.')
    state=live(c,t)
    if data.get('evidence')!=state[-1]:raise ValueError('Annotations changed. Refresh the card before confirming.')
    return t,state


def review(store,data,reject=False):
    role=None if reject else data.get('role')
    if not reject and (role not in ROLES or role=='U'):raise ValueError('Choose a character.')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');t,state=checked(c,data)
        meta,rows,mutable,anchors,_,stale,_=state
        if stale:raise ValueError('The source detection version changed. Inspect source frames before continuing.')
        if anchors and (reject or len(anchors)>1 or role not in anchors):
            raise ValueError('This would contradict a reviewed identity. Inspect or split the track first.')
        if not reject and role!='I':
            for r in mutable:
                if c.execute('SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0 AND id!=?',(r['run_id'],role,r['id'])).fetchone():
                    raise ValueError('That character already has another box in a source frame. Inspect the frame first.')
        frames=sorted({r['frame_id'] for r in mutable})
        before_frames=[{'id':f,'roles':[dict(r) for r in c.execute('SELECT * FROM frame_roles WHERE frame_id=?',(f,))],
            'run_id':next(r['run_id'] for r in mutable if r['frame_id']==f),
            'reviewed':next(r['reviewed'] for r in mutable if r['frame_id']==f)} for f in frames]
        for r in mutable:
            if reject:c.execute("UPDATE detections SET rejected=1,status='user_rejected' WHERE id=?",(r['id'],))
            else:c.execute("UPDATE detections SET role=?,status='user_reviewed' WHERE id=?",(role,r['id']))
            c.execute('UPDATE detection_runs SET reviewed=0 WHERE id=?',(r['run_id'],))
        for f in frames:
            sync(store,c,f)
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                (f,'review_shot_track',json.dumps({'track_id':t['id'],'role':role,'not_person':reject}),now()))
        payload={'before_track':dict(t),'before_boxes':mutable,'after_boxes':[current(c,r['id']) for r in mutable],
            'frames':before_frames,'audit_cursor':c.execute('SELECT COALESCE(MAX(id),0) FROM audit_log').fetchone()[0]}
        batch=c.execute('INSERT INTO shot_batches(track_id,payload,created_at) VALUES (?,?,?)',(t['id'],json.dumps(payload),now())).lastrowid
        c.execute('UPDATE shot_tracks SET status=?,role=?,revision=revision+1 WHERE id=?',('not_person' if reject else 'confirmed',role,t['id']))
        return {'ok':True,'count':len(mutable),'batch_id':batch}


def undo(store,data):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        b=c.execute('SELECT * FROM shot_batches WHERE id=? AND undone=0',(int(data.get('batch_id',0)),)).fetchone()
        if not b:raise ValueError('This review has already been undone.')
        p=json.loads(b['payload']);t=c.execute('SELECT * FROM shot_tracks WHERE id=?',(b['track_id'],)).fetchone()
        if t['revision']!=p['before_track']['revision']+1:raise ValueError('This track changed after review.')
        for expected in p['after_boxes']:
            if current(c,expected['id'])!=expected or c.execute('SELECT 1 FROM audit_log WHERE frame_id=? AND id>?',(expected['frame_id'],p['audit_cursor'])).fetchone():
                raise ValueError('A source frame changed after review. Inspect it to preserve later edits.')
        for old in p['before_boxes']:
            c.execute('UPDATE detections SET role=?,status=?,rejected=? WHERE id=?',(old['role'],old['status'],old['rejected'],old['id']))
        for f in p['frames']:
            c.execute('DELETE FROM frame_roles WHERE frame_id=?',(f['id'],))
            for r in f['roles']:c.execute('INSERT INTO frame_roles VALUES (?,?,?)',(r['frame_id'],r['role'],r['source']))
            c.execute('UPDATE detection_runs SET reviewed=? WHERE id=?',(f['reviewed'],f['run_id']))
            store.rebuild_search(c,f['id'])
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f['id'],'undo_shot_track',json.dumps({'batch_id':b['id']}),now()))
        c.execute("UPDATE shot_tracks SET status='pending',role=NULL,revision=revision+1 WHERE id=?",(b['track_id'],))
        c.execute('UPDATE shot_batches SET undone=1 WHERE id=?',(b['id'],))
        return {'ok':True,'count':len(p['before_boxes'])}


def split(store,data):
    at=timestamp(data.get('at'))
    if at is None:raise ValueError('Enter a movie time to split at.')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');t,state=checked(c,data);meta=state[0]
        left=[s for s in meta['samples'] if s['time']<at];right=[s for s in meta['samples'] if s['time']>=at]
        if not left or not right:raise ValueError('Choose a time inside the track, leaving samples on both sides.')
        for suffix,samples,end in [('a',left,right[0]['time']),('b',right,meta['end'])]:
            child={**meta,'samples':samples,'start':samples[0]['time'],'end':end,'duration':round(end-samples[0]['time'],3)}
            c.execute('INSERT INTO shot_tracks(track_key,metadata,parent_id) VALUES (?,?,?)',(t['track_key']+suffix,json.dumps(child),t['id']))
        c.execute("UPDATE shot_tracks SET status='split',revision=revision+1 WHERE id=?",(t['id'],))
        return {'ok':True,'count':2}
