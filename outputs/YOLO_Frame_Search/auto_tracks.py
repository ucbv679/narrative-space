"""Strict, reversible automatic labels. Never marks a box human-reviewed."""
import json,hashlib
from collections import Counter
from database import now
from groups import current
import shot_review as shots
import track_groups as tg


def initialise(store):
    with store.connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS auto_track_runs(id INTEGER PRIMARY KEY,payload TEXT NOT NULL,
            summary TEXT NOT NULL,created_at TEXT NOT NULL,undone INTEGER NOT NULL DEFAULT 0)''')


def enabled(store):
    with store.connect() as c:return bool(tg.state(c,'auto_enabled'))


def set_enabled(store,value):
    with store.connect() as c:tg.put_state(c,'auto_enabled',bool(value))


def set_policy(store,value):
    if value not in ('strict','both_queues'):raise ValueError('Unknown automatic-labeling policy.')
    with store.connect() as c:tg.put_state(c,'auto_policy',value)


def status(store):
    with store.connect() as c:
        row=c.execute('SELECT id,summary,created_at FROM auto_track_runs WHERE undone=0 ORDER BY id DESC LIMIT 1').fetchone()
        counts=dict(c.execute("SELECT role,COUNT(*) FROM shot_tracks WHERE status='auto_labeled' GROUP BY role"))
        return {'enabled':bool(tg.state(c,'auto_enabled')),'policy':tg.state(c,'auto_policy') or 'strict','tracks':sum(counts.values()),'by_role':counts,
            'last_run':{'id':row['id'],'created_at':row['created_at'],**json.loads(row['summary'])} if row else None}


def strict_match(detail):
    votes=detail.get('votes',[]);role=detail.get('role')
    good=[v for v in votes if v['role']==role and v['score']>=.65 and v['margin']>=.20]
    scores=sorted(v['score'] for v in good)
    median=(scores[(len(scores)-1)//2]+scores[len(scores)//2])/2 if scores else 0
    return bool(detail.get('tier')=='high' and role and len({v['frame_id'] for v in good})>=2
        and len(good)>=.8*len(votes) and all(v['role']==role for v in votes) and median>=.70)


def apply(store):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');context=shots.read_context(c)
        policy=tg.state(c,'auto_policy') or 'strict';both=policy=='both_queues'
        matches={r['track_id']:dict(r) for r in c.execute('SELECT * FROM track_matches')}
        tracks=[dict(r) for r in c.execute("SELECT * FROM shot_tracks WHERE status='pending'")]
        role_boxes={}
        for r in context['detections'].values():
            if not r['rejected'] and r['run_id']==r['active_run_id'] and r['role']!='U':role_boxes.setdefault((r['run_id'],r['role']),set()).add(r['id'])
        accepted=[];boxes={};reserved=set();skipped=Counter();details=[]
        for t in tracks:
            item=tg.usable_match(c,t,matches.get(t['id']),context)
            eligible=bool(item and (item['match']['tier'] in ('high','review') and item['match']['role'] if both else strict_match(item['match'])))
            if not eligible:skipped['unmatched_conflicting_or_changed_source' if both else 'insufficient_or_conflicting_evidence']+=1;continue
            _,_,mutable,anchors,_,stale,_=shots.live(c,t,context);role=item['match']['role']
            if stale or len(anchors)>1 or (anchors and set(anchors)!={role}):skipped['reviewed_identity_conflict']+=1;continue
            if not mutable:skipped['no_editable_library_boxes']+=1;continue
            if any(r['id'] in boxes for r in mutable):skipped['overlapping_tracks']+=1;continue
            keys=[(r['run_id'],role) for r in mutable]
            if not both and role!='I' and (len(keys)!=len(set(keys)) or any(key in reserved for key in keys)
                or any(role_boxes.get((r['run_id'],role),set())-{r['id']} for r in mutable)):
                skipped['duplicate_character_boxes']+=1;continue
            accepted.append((t,role));boxes.update({r['id']:{'before':r,'role':role} for r in mutable});reserved.update(keys)
            details.append({'id':t['id'],'role':role,'tier':item['match']['tier'],'generation':item['generation'],'score':item['match']['score'],
                'votes':item['match']['votes'],'references':[r['id'] for r in item['match']['references']]})
        summary={'tracks':len(accepted),'boxes':len(boxes),'by_role':dict(Counter(role for _,role in accepted)),
            'skipped':dict(skipped),'policy_mode':policy,'allow_duplicate_character_boxes':both,
            'policy':'User-authorized direct labeling of Strong face matches and Needs inspection suggestions; duplicate character boxes allowed; human labels and exclusions protected.' if both else 'At least 2 distinct sampled faces; >=80% votes score >=0.65 and margin >=0.20; all usable votes agree; median >=0.70; human labels and exclusions protected.'}
        if not accepted:return {'ok':True,'run_id':None,**summary}
        frames=sorted({b['before']['frame_id'] for b in boxes.values()});before_frames=[]
        for f in frames:
            r=next(b['before'] for b in boxes.values() if b['before']['frame_id']==f)
            before_frames.append({'id':f,'run_id':r['run_id'],'reviewed':r['reviewed'],
                'roles':[dict(row) for row in c.execute('SELECT * FROM frame_roles WHERE frame_id=?',(f,))]})
        run=c.execute('INSERT INTO auto_track_runs(payload,summary,created_at) VALUES (?,?,?)',('{}',json.dumps(summary),now())).lastrowid
        for b in boxes.values():
            r=b['before'];reason='suggested identity accepted under the user-authorized two-queue policy' if both else 'consistent sampled faces matched human-reviewed references'
            note=(r['note']+'\n' if r['note'] else '')+f'Automatic track run {run}; {reason}.'
            c.execute("UPDATE detections SET role=?,status='automatic_role_match',method='reviewed_face_track_auto_v1',note=? WHERE id=?",(b['role'],note,r['id']))
            c.execute('UPDATE detection_runs SET reviewed=0 WHERE id=?',(r['run_id'],))
        for t,role in accepted:c.execute("UPDATE shot_tracks SET status='auto_labeled',role=?,revision=revision+1 WHERE id=?",(role,t['id']))
        for f in frames:
            store.rebuild_search(c,f)
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f,'auto_label_tracks',json.dumps({'auto_run_id':run}),now()))
        payload={'tracks':[{'id':t['id'],'role':t['role'],'status':t['status'],'revision':t['revision'],'metadata_hash':tg.metadata_hash(t['metadata']),'after_role':role} for t,role in accepted],
            'boxes':[b['before'] for b in boxes.values()],'after_boxes':[current(c,i) for i in boxes],'frames':before_frames,'evidence':details,
            'audit_cursor':c.execute('SELECT COALESCE(MAX(id),0) FROM audit_log').fetchone()[0]}
        c.execute('UPDATE auto_track_runs SET payload=? WHERE id=?',(json.dumps(payload),run))
        return {'ok':True,'run_id':run,**summary}


def undo(store,run_id):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE');run=c.execute('SELECT * FROM auto_track_runs WHERE id=? AND undone=0',(int(run_id),)).fetchone()
        if not run:raise ValueError('This automatic labeling run has already been undone.')
        p=json.loads(run['payload'])
        for old in p['tracks']:
            t=c.execute('SELECT * FROM shot_tracks WHERE id=?',(old['id'],)).fetchone()
            if not t or t['revision']!=old['revision']+1 or t['status']!='auto_labeled' or t['role']!=old['after_role'] or tg.metadata_hash(t['metadata'])!=old['metadata_hash']:
                raise ValueError('A track changed after automatic labeling. Inspect it to preserve later edits.')
        for old in p['after_boxes']:
            if current(c,old['id'])!=old or c.execute('SELECT 1 FROM audit_log WHERE frame_id=? AND id>?',(old['frame_id'],p['audit_cursor'])).fetchone():
                raise ValueError('A source frame was edited after automatic labeling. Inspect it to preserve later human edits.')
        for old in p['boxes']:c.execute('UPDATE detections SET role=?,status=?,rejected=?,method=?,note=? WHERE id=?',(old['role'],old['status'],old['rejected'],old['method'],old['note'],old['id']))
        for f in p['frames']:
            c.execute('DELETE FROM frame_roles WHERE frame_id=?',(f['id'],))
            for r in f['roles']:c.execute('INSERT INTO frame_roles VALUES (?,?,?)',(r['frame_id'],r['role'],r['source']))
            c.execute('UPDATE detection_runs SET reviewed=? WHERE id=?',(f['reviewed'],f['run_id']));store.rebuild_search(c,f['id'])
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f['id'],'undo_auto_tracks',json.dumps({'auto_run_id':run['id']}),now()))
        for t in p['tracks']:c.execute('UPDATE shot_tracks SET status=?,role=?,revision=revision+1 WHERE id=?',(t['status'],t['role'],t['id']))
        c.execute('UPDATE auto_track_runs SET undone=1 WHERE id=?',(run['id'],));tg.put_state(c,'auto_enabled',False)
        return {'ok':True,**json.loads(run['summary'])}
