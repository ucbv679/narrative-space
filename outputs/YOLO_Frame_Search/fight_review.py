"""Cross-group review of the locally matched Fight Club characters."""
import json
import math

from database import now, time_label
from groups import current, sync

ROLES = ('FCJ', 'FCT')
IMPORT_KEY = 'film:fight-club'
RUN = 'fight_club_face_v1'
PAGE_SIZE = 12


def initialise(store):
    with store.connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS fight_review_batches(
            id INTEGER PRIMARY KEY, payload TEXT NOT NULL, undone INTEGER NOT NULL DEFAULT 0)''')


def proposals(c, role=None):
    condition = ' AND d.role=?' if role else ''
    args = (IMPORT_KEY, RUN, *([role] if role else []))
    return {r['id']:dict(r) for r in c.execute('''SELECT d.id,d.role,d.run_id,d.x1,d.y1,d.x2,d.y2,
                  f.id frame_id,f.time_seconds,f.width,f.active_top,f.active_bottom,r.reviewed
        FROM visible_frames f JOIN datasets ds ON ds.id=f.dataset_id
        JOIN detection_runs r ON r.id=f.active_run_id JOIN detections d ON d.run_id=r.id
        WHERE ds.import_key=? AND r.kind=? AND d.status='automatic_role_match'
          AND d.rejected=0 AND r.reviewed=0 AND d.class_name='person' ''' + condition, args)}


def listing(store, data_dir, filters):
    role = filters.get('role','FCJ')
    order = filters.get('order','time')
    if role not in ROLES or order not in ('time','similarity'):
        raise ValueError('Choose a character and a review order.')
    path = data_dir/'film_projects'/'fight-club'/'character_detection'/'review-groups.json'
    if not path.is_file():
        raise KeyError('The character review groups are not ready.')
    manifest = json.loads(path.read_text())
    with store.connect() as c:
        c.execute('BEGIN')
        rows = proposals(c,role)
        definitions = store.role_definitions(c)
        last = c.execute('SELECT id FROM fight_review_batches WHERE undone=0 ORDER BY id DESC LIMIT 1').fetchone()

    cards = []
    for group in manifest.get(role, []):
        members = []
        for ref in group:
            row = rows.get(ref['id'])
            if row is None:
                continue
            members.append({'id':row['id'],'frame_id':row['frame_id'],'time':time_label(row['time_seconds']),
                            'score':ref['score'],'box':[row['x1'],row['y1']-row['active_top'],
                                                       row['x2']-row['x1'],row['y2']-row['y1']],
                            'width':row['width'],'height':row['active_bottom']-row['active_top']})
        if members:
            cards.append({'members':members,'score':min(m['score'] for m in members)})
    if order == 'similarity':
        cards.sort(key=lambda card:card['score'])
    pages = max(1,math.ceil(len(cards)/PAGE_SIZE))
    page = min(max(1,int(filters.get('page',1))),pages)
    return {'items':cards[(page-1)*PAGE_SIZE:page*PAGE_SIZE],'page':page,'pages':pages,
            'total':len(cards),'boxes':sum(len(card['members']) for card in cards),
            'last_batch':last[0] if last else None,
            'roles':{key:definitions[key] for key in ROLES}}


def update(store, data):
    ids = data.get('boxes')
    suggested = data.get('suggested')
    role = data.get('role')
    action = data.get('action')
    if (not isinstance(ids,list) or not 1<=len(ids)<=96
            or any(type(i)!=int for i in ids) or len(set(ids))!=len(ids)):
        raise ValueError('Choose 1–96 distinct boxes.')
    if suggested not in ROLES or action not in ('assign','exclude') or (action=='assign' and role not in ROLES):
        raise ValueError('Choose a valid character or exclude the selection.')
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        pending = proposals(c,suggested)
        if any(i not in pending for i in ids):
            raise ValueError('A selected box was already edited or is no longer current. Refresh this page.')
        before = [current(c,i) for i in ids]
        frames = {r['frame_id'] for r in before}
        if action == 'assign':
            if len(frames)!=len(before):
                raise ValueError('Select only one box per frame to assign this character.')
            for r in before:
                existing = c.execute('SELECT 1 FROM detections WHERE run_id=? AND role=? AND rejected=0 AND id!=?',
                                     (r['run_id'],role,r['id'])).fetchone()
                if existing:
                    raise ValueError(f'Another box already has this character at {time_label(r["time_seconds"])}. Open that frame or deselect it.')
        batch = c.execute('INSERT INTO fight_review_batches(payload) VALUES (?)', ('{}',)).lastrowid
        if action == 'exclude':
            c.executemany("UPDATE detections SET status='user_rejected',rejected=1 WHERE id=?", [(i,) for i in ids])
        else:
            c.executemany("UPDATE detections SET status='user_reviewed',role=? WHERE id=?", [(role,i) for i in ids])
        for fid in frames:
            sync(store,c,fid)
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                      (fid,'fight_group_'+action,json.dumps({'batch':batch,'role':role}),now()))
        after = [current(c,i) for i in ids]
        audit = c.execute('SELECT MAX(id) FROM audit_log').fetchone()[0]
        c.execute('UPDATE fight_review_batches SET payload=? WHERE id=?',
                  (json.dumps({'before':before,'after':after,'audit':audit}),batch))
    return {'count':len(ids)}


def undo(store, data):
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT id,payload FROM fight_review_batches WHERE undone=0 ORDER BY id DESC LIMIT 1').fetchone()
        if not row or row['id']!=data.get('batch_id'):
            raise ValueError('The last batch changed. Refresh the page before undoing.')
        saved = json.loads(row['payload'])
        frames = {item['frame_id'] for item in saved['before']}
        if any(item!=current(c,item['id']) for item in saved['after']) or any(
                c.execute('SELECT 1 FROM audit_log WHERE frame_id=? AND id>? LIMIT 1',(fid,saved['audit'])).fetchone()
                for fid in frames):
            raise ValueError('Some frames were edited after this batch. Later edits were preserved.')
        for item in saved['before']:
            c.execute('UPDATE detections SET role=?,status=?,rejected=? WHERE id=?',
                      (item['role'],item['status'],item['rejected'],item['id']))
        for fid in frames:
            sync(store,c,fid)
            c.execute('INSERT INTO audit_log(frame_id,action,payload,created_at) VALUES (?,?,?,?)',
                      (fid,'fight_group_undo',json.dumps({'batch':row['id']}),now()))
        c.execute('UPDATE fight_review_batches SET undone=1 WHERE id=?',(row['id'],))
    return {'count':len(saved['before'])}
