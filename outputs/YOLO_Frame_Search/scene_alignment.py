"""Script-to-film correspondences; never change frame labels or human reviews."""
import hashlib
import json
import math
import sqlite3
from pathlib import Path

import screenplay
from database import now

ALIGNMENT_DB = screenplay.ROOT / 'alignment.sqlite3'


def workspace(store):
    return hashlib.sha256(str(store.path.resolve()).encode()).hexdigest()


def fingerprint(scene):
    return hashlib.sha256(json.dumps([scene[k] for k in
        ('heading','page_start','page_end','description')], ensure_ascii=False).encode()).hexdigest()


def initialise(path=None):
    path=Path(path or ALIGNMENT_DB);path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS scene_links(
          id INTEGER PRIMARY KEY,workspace TEXT NOT NULL,scene_id INTEGER NOT NULL,
          fingerprint TEXT NOT NULL,dataset_id INTEGER NOT NULL,start_seconds REAL NOT NULL,
          end_seconds REAL NOT NULL,status TEXT NOT NULL,method TEXT NOT NULL,evidence TEXT NOT NULL,
          anchors TEXT NOT NULL DEFAULT '[]',version INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL);
          CREATE INDEX IF NOT EXISTS scene_link_scope ON scene_links(workspace,scene_id,fingerprint);
          CREATE TABLE IF NOT EXISTS scene_link_edits(id INTEGER PRIMARY KEY,link_id INTEGER,
            before_json TEXT,after_json TEXT NOT NULL,created_at TEXT NOT NULL);''')
    return path


def parse_time(value):
    try:
        if isinstance(value,str) and ':' in value:
            parts=value.strip().split(':')
            if len(parts) not in (2,3) or any(not p.isdigit() for p in parts[:-1]):raise ValueError()
            numbers=[float(p) for p in parts]
            if any(not 0<=n<60 for n in numbers[1:]):raise ValueError()
            seconds=sum(n*60**i for i,n in enumerate(reversed(numbers)))
        else:seconds=float(value)
        if not math.isfinite(seconds) or seconds<0:raise ValueError()
        return seconds
    except (ValueError,TypeError,OverflowError):
        raise ValueError('Enter a film time such as 44:34 or 02:00:00.') from None


def time_label(seconds):
    seconds=int(seconds)
    return f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}'


def scene_rows():
    if not screenplay.INDEX.is_file():return []
    with screenplay.connect(screenplay.INDEX) as c:
        return [dict(r) for r in c.execute('SELECT * FROM scenes ORDER BY ordinal')]


def dataset_id():
    with screenplay.connect(screenplay.INDEX) as c:
        return int(json.loads(c.execute("SELECT value FROM metadata WHERE key='dataset_id'").fetchone()[0]))


def representative_frames(store,link):
    anchors=json.loads(link['anchors'])
    a,b=link['start_seconds'],link['end_seconds']
    if not anchors:anchors=[a+(b-a)*f for f in (.15,.5,.85)]
    result=[]
    with store.connect() as c:
        for t in anchors:
            r=c.execute('''SELECT id,time_seconds FROM frames WHERE dataset_id=? AND
                time_seconds BETWEEN ? AND ? ORDER BY ABS(time_seconds-?),time_seconds LIMIT 1''',
                (link['dataset_id'],a,b,t)).fetchone()
            if r and r['id'] not in [x['id'] for x in result]:
                result.append({'id':r['id'],'time_seconds':r['time_seconds'],'time_label':time_label(r['time_seconds'])})
    return result


def attach(store,result):
    """Attach only current script fingerprints and this exact movie workspace."""
    scenes=scene_rows();known={s['id']:fingerprint(s) for s in scenes}
    links=[]
    if ALIGNMENT_DB.is_file():
        with sqlite3.connect(ALIGNMENT_DB) as c:
            c.row_factory=sqlite3.Row
            links=[dict(r) for r in c.execute('SELECT * FROM scene_links WHERE workspace=? ORDER BY start_seconds,id',(workspace(store),))
                   if known.get(r['scene_id'])==r['fingerprint']]
    records=result.get('items') if 'items' in result else [result]
    for scene in records:
        scene['film_links']=[]
        for link in links:
            if link['scene_id']!=scene['id']:continue
            item={k:v for k,v in link.items() if k not in ('workspace','fingerprint','anchors')}
            item.update(start_label=time_label(link['start_seconds']),end_label=time_label(link['end_seconds']),
                        frames=representative_frames(store,link) if link['status']!='rejected' else [])
            scene['film_links'].append(item)
    confirmed={r['scene_id'] for r in links if r['status']=='confirmed'}
    proposed={r['scene_id'] for r in links if r['status']=='proposed'}-confirmed
    result['alignment_summary']={'confirmed_scenes':len(confirmed),'proposed_scenes':len(proposed),
                                 'unlinked_scenes':len(scenes)-len(confirmed|proposed)}
    result['alignment']='candidate_ranges_with_visual_anchors'
    import audio_alignment
    return audio_alignment.attach(store,result)


def edit(store,scene_id,data):
    scene=screenplay.detail(scene_id)
    ds=dataset_id();action=data.get('action')
    if action not in ('add','save','confirm','reject','restore'):raise ValueError('Choose a valid correspondence action.')
    path=initialise()
    with sqlite3.connect(path) as c:
        c.row_factory=sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        before=None
        if action!='add':
            row=c.execute('SELECT * FROM scene_links WHERE id=? AND workspace=? AND scene_id=? AND fingerprint=?',
                          (int(data.get('link_id',0)),workspace(store),scene_id,fingerprint(scene))).fetchone()
            if not row:raise KeyError('Correspondence not found. Reload this scene.')
            before=dict(row)
            if int(data.get('version',0))!=row['version']:raise ValueError('This correspondence changed. Reopen the scene before editing.')
        if action in ('add','save'):
            a,b=parse_time(data.get('start')),parse_time(data.get('end'))
            with store.connect() as frames:
                last=frames.execute('SELECT MAX(time_seconds) FROM frames WHERE dataset_id=?',(ds,)).fetchone()[0]
                count=frames.execute('SELECT COUNT(*) FROM frames WHERE dataset_id=? AND time_seconds BETWEEN ? AND ?',(ds,a,b)).fetchone()[0]
            if last is None or a>b or b>last or not count:raise ValueError('Choose an ordered film range containing indexed frames, within the movie duration.')
            if action=='add':
                id=c.execute('''INSERT INTO scene_links(workspace,scene_id,fingerprint,dataset_id,start_seconds,
                    end_seconds,status,method,evidence,updated_at) VALUES(?,?,?,?,?,?,'proposed','manual_range',?,?)''',
                    (workspace(store),scene_id,fingerprint(scene),ds,a,b,'Time range added by the user; confirmation pending.',now())).lastrowid
            else:
                id=before['id']
                c.execute("UPDATE scene_links SET start_seconds=?,end_seconds=?,status='proposed',method='manual_range',anchors='[]',evidence=?,version=version+1,updated_at=? WHERE id=?",
                          (a,b,'Time range adjusted by the user; confirmation pending.',now(),id))
        else:
            id=before['id'];status={'confirm':'confirmed','reject':'rejected','restore':'proposed'}[action]
            c.execute('UPDATE scene_links SET status=?,version=version+1,updated_at=? WHERE id=?',(status,now(),id))
        after=dict(c.execute('SELECT * FROM scene_links WHERE id=?',(id,)).fetchone())
        c.execute('INSERT INTO scene_link_edits(link_id,before_json,after_json,created_at) VALUES(?,?,?,?)',
                  (id,json.dumps(before),json.dumps(after),now()))
    return attach(store,screenplay.detail(scene_id))


def for_frame(store,frame_id):
    with store.connect() as c:
        frame=c.execute('SELECT dataset_id,time_seconds FROM frames WHERE id=?',(frame_id,)).fetchone()
    if not frame:raise KeyError('Frame not found.')
    scenes={s['id']:s for s in scene_rows()};items=[]
    if ALIGNMENT_DB.is_file() and frame['time_seconds'] is not None:
        with sqlite3.connect(ALIGNMENT_DB) as c:
            c.row_factory=sqlite3.Row
            for row in c.execute('''SELECT * FROM scene_links WHERE workspace=? AND dataset_id=?
                AND start_seconds<=? AND end_seconds>=? AND status!='rejected' ORDER BY scene_id,id''',
                (workspace(store),frame['dataset_id'],frame['time_seconds'],frame['time_seconds'])):
                s=scenes.get(row['scene_id'])
                if s and fingerprint(s)==row['fingerprint']:
                    items.append({'scene_id':s['id'],'heading':s['heading'],'page_start':s['page_start'],
                                  'status':row['status'],'start_label':time_label(row['start_seconds']),
                                  'end_label':time_label(row['end_seconds'])})
    return {'frame_id':frame_id,'items':items}


def seed(store,proposals):
    """Import a first, inspectable pass; do not overwrite any prior user decisions."""
    path=initialise();inserted=0;scenes={r['id']:r for r in scene_rows()};ds=dataset_id()
    with sqlite3.connect(path) as c:
        c.execute('BEGIN IMMEDIATE')
        for p in proposals:
            scene=scenes[p['scene_id']];fp=fingerprint(scene)
            if c.execute('SELECT 1 FROM scene_links WHERE workspace=? AND scene_id=? AND fingerprint=?',
                         (workspace(store),scene['id'],fp)).fetchone():continue
            a,b=parse_time(p['start']),parse_time(p['end'])
            anchors=[parse_time(t) for t in p['anchors']]
            if any(not a<=t<=b for t in anchors):raise ValueError('A visual anchor is outside its candidate range.')
            with store.connect() as frames:
                for t in anchors:
                    if not frames.execute('SELECT 1 FROM frames WHERE dataset_id=? AND ABS(time_seconds-?)<=1',(ds,t)).fetchone():
                        raise ValueError('A visual anchor has no sampled frame.')
            c.execute('''INSERT INTO scene_links(workspace,scene_id,fingerprint,dataset_id,start_seconds,
                end_seconds,status,method,evidence,anchors,updated_at) VALUES(?,?,?,?,?,?,'proposed',?,?,?,?)''',
                (workspace(store),scene['id'],fp,ds,a,b,'visual_context_first_pass',p['evidence'],json.dumps(anchors),now()))
            inserted+=1
    return inserted
