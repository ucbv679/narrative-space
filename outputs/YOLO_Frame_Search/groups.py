"""Conservative appearance groups and transactional human confirmation."""
import json
from database import ROLES, now, time_label


def initialise(store):
    with store.connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS identity_groups(id INTEGER PRIMARY KEY, members TEXT NOT NULL, similarity REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS identity_batches(id INTEGER PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0);
        ''')


def current(c, detection_id):
    r = c.execute('''SELECT d.*,r.frame_id,r.reviewed,f.active_run_id,f.time_seconds,f.image_path
        FROM detections d JOIN detection_runs r ON r.id=d.run_id JOIN frames f ON f.id=r.frame_id
        WHERE d.id=?''', (detection_id,)).fetchone()
    return dict(r) if r else None


def eligible(r):
    return bool(r and r['role']=='U' and not r['rejected'] and not r['reviewed'] and r['run_id']==r['active_run_id']
                and r['class_name']=='person' and r['status'] in ('automatic_unreviewed','uncertain_detection_or_identity'))


def unchanged(r, old):
    return eligible(r) and all(r[k]==old[k] for k in ('run_id','x1','y1','x2','y2','status','role','rejected','image_path'))


def listing(store, page=1):
    page = max(1, int(page))
    with store.connect() as c:
        available = []
        for group in c.execute('SELECT * FROM identity_groups ORDER BY id'):
            members = [r for old in json.loads(group['members']) if unchanged(r:=current(c,old['id']), old)]
            if len(members)<2:
                continue
            available.append((group, members))
        pages = max(1,len(available))
        page = min(page,pages)
        group, members = available[page-1] if available else (None,[])
        last = c.execute('SELECT id,created_at FROM identity_batches WHERE undone=0 ORDER BY id DESC LIMIT 1').fetchone()
        return {'page':page,'pages':pages,'total':len(available),'remaining_boxes':sum(len(m) for _,m in available),
                'group': {'id':group['id'],'similarity':group['similarity'], 'members':[
                    {'id':r['id'],'frame_id':r['frame_id'],'time_label':time_label(r['time_seconds'])} for r in members]} if group else None,
                'last_batch':dict(last) if last else None}


def sync(store,c,frame_id):
    c.execute("DELETE FROM frame_roles WHERE frame_id=? AND source='user_box_assignment'",(frame_id,))
    c.execute('''INSERT INTO frame_roles(frame_id,role,source)
        SELECT f.id,d.role,'user_box_assignment' FROM frames f JOIN detections d ON d.run_id=f.active_run_id
        WHERE f.id=? AND d.role!='U' AND d.rejected=0 AND d.status='user_reviewed'
        ON CONFLICT(frame_id,role) DO UPDATE SET source=excluded.source
        WHERE frame_roles.source='automatic_box_proposal' ''',(frame_id,))
    store.rebuild_search(c,frame_id)


def assign(store, data):
    return review_batch(store,data,reject=False)


def reject(store, data):
    return review_batch(store,data,reject=True)


def review_batch(store, data, reject=False):
    role = data.get('role') if not reject else None
    ids = data.get('detection_ids')
    if not isinstance(ids,list) or not ids or len(ids)>32 or any(type(i)!=int for i in ids) or len(set(ids))!=len(ids):
        raise ValueError('Choose 1–32 distinct group members.')
    if not reject and (not isinstance(role,str) or role not in ROLES or role=='U'):
        raise ValueError('Choose a character.')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        group = c.execute('SELECT members FROM identity_groups WHERE id=?',(int(data.get('group_id',0)),)).fetchone()
        if not group:
            raise ValueError('This group is no longer available. Refresh the groups.')
        saved = {r['id']:r for r in json.loads(group[0])}
        rows = [current(c,i) for i in ids]
        if any(i not in saved or not unchanged(r,saved[i]) for i,r in zip(ids,rows)):
            raise ValueError('A selected box has changed. Refresh the groups before assigning.')
        frames = sorted(set(r['frame_id'] for r in rows))
        if not reject and len(frames)!=len(rows):
            raise ValueError('Only one person per frame can be confirmed in a group.')
        if not reject and role!='I' and any(c.execute("SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0 LIMIT 1",(r['run_id'],role)).fetchone() for r in rows):
            raise ValueError('That character already has a box in one of these frames. Deselect it or inspect that frame.')
        previous = [{'id':f,'roles':[dict(r) for r in c.execute('SELECT * FROM frame_roles WHERE frame_id=?',(f,))],
                     'run_id':next(r['run_id'] for r in rows if r['frame_id']==f),
                     'reviewed':c.execute('SELECT reviewed FROM detection_runs WHERE id=?',(next(r['run_id'] for r in rows if r['frame_id']==f),)).fetchone()[0]} for f in frames]
        batch = c.execute('INSERT INTO identity_batches(payload,created_at) VALUES (?,?)',('{}',now())).lastrowid
        for r in rows:
            if reject:c.execute("UPDATE detections SET rejected=1,status='user_rejected' WHERE id=?",(r['id'],))
            else:c.execute("UPDATE detections SET role=?,status='user_reviewed' WHERE id=?",(role,r['id']))
            c.execute('UPDATE detection_runs SET reviewed=0 WHERE id=?',(r['run_id'],))
        for f in frames:
            sync(store,c,f)
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f,'reject_identity_group' if reject else 'confirm_identity_group',json.dumps({'batch_id':batch,'role':role,'group_id':data['group_id'],'reason':'not_person' if reject else 'identity_confirmed'}),now()))
        cursor = c.execute('SELECT MAX(id) FROM audit_log').fetchone()[0]
        c.execute('UPDATE identity_batches SET payload=? WHERE id=?',(json.dumps({'boxes':rows,'frames':previous,'role':role,'kind':'not_person' if reject else 'identity','audit_cursor':cursor}),batch))
        return {'batch_id':batch,'count':len(rows),'action':'rejected_not_person' if reject else 'assigned'}


def undo(store, batch_id):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        batch = c.execute('SELECT * FROM identity_batches WHERE id=? AND undone=0',(int(batch_id),)).fetchone()
        if not batch:
            raise ValueError('This batch has already been undone or does not exist.')
        data = json.loads(batch['payload'])
        for old in data['boxes']:
            r=current(c,old['id'])
            expected={**old,'rejected':1,'status':'user_rejected'} if data.get('kind')=='not_person' else {**old,'role':data['role'],'status':'user_reviewed'}
            if r!=expected or c.execute('SELECT 1 FROM audit_log WHERE frame_id=? AND id>?',(old['frame_id'],data['audit_cursor'])).fetchone():
                raise ValueError('These frames were edited after confirmation. Inspect them individually to preserve later edits.')
        for old in data['boxes']:
            c.execute('UPDATE detections SET role=?,status=?,rejected=? WHERE id=?',(old['role'],old['status'],old['rejected'],old['id']))
        for f in data['frames']:
            c.execute('DELETE FROM frame_roles WHERE frame_id=?',(f['id'],))
            for r in f['roles']:
                c.execute('INSERT INTO frame_roles(frame_id,role,source) VALUES (?,?,?)',(r['frame_id'],r['role'],r['source']))
            c.execute('UPDATE detection_runs SET reviewed=? WHERE id=?',(f['reviewed'],f['run_id']))
            store.rebuild_search(c,f['id'])
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',(f['id'],'undo_identity_group',json.dumps({'batch_id':batch_id}),now()))
        c.execute('UPDATE identity_batches SET undone=1 WHERE id=?',(batch_id,))
        return {'count':len(data['boxes'])}
