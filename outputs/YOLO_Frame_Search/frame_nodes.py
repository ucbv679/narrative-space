"""Visual-only consecutive-frame grouping. Originals and human annotations are never edited."""
from pathlib import Path


def initialise(store):
    with store.connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS frame_visual_signatures(
            frame_id INTEGER PRIMARY KEY REFERENCES frames(id),fingerprint TEXT NOT NULL,
            dhash TEXT NOT NULL,pixels BLOB NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS frame_scene_evidence(
            frame_id INTEGER PRIMARY KEY REFERENCES frames(id),fingerprint TEXT NOT NULL,
            face_count INTEGER,scene_only INTEGER,method TEXT NOT NULL)''')


def fingerprint(frame):
    try:
        p=Path(frame['image_path']);st=p.stat()
        return f"v1:{p}:{st.st_size}:{st.st_mtime_ns}:{frame['active_top']}:{frame['active_bottom']}"
    except OSError:return None


def make_signature(frame):
    from PIL import Image
    with Image.open(frame['image_path']) as im:
        im=im.convert('RGB');top=frame['active_top'] or 0;bottom=frame['active_bottom']
        im=im.crop((0,top,im.width,min(im.height,bottom+1 if bottom is not None else im.height)))
        grey=im.convert('L').resize((17,16));values=list(grey.tobytes());bits=0
        for y in range(16):
            for x in range(16):bits=(bits<<1)|int(values[y*17+x]>values[y*17+x+1])
        return f'{bits:064x}',im.resize((16,9)).tobytes()


def similar(a,b):
    if a is None or b is None:return False
    if (int(a[0],16)^int(b[0],16)).bit_count()>14:return False
    diffs=[abs(x-y) for x,y in zip(a[1],b[1])]
    return bool(diffs) and sum(diffs)/len(diffs)<=8 and sum(d*d for d in diffs)/len(diffs)<=144


def group_frames(rows):
    """Only adjacent original film frames merge; compare both anchor and previous view."""
    groups=[]
    for r in sorted(rows,key=lambda r:(r['dataset_id'],r['time_seconds'],r['id'])):
        last=groups[-1] if groups else None
        same=last and r['dataset_id']==last[0]['dataset_id'] and r['semantic']==last[0]['semantic'] and r['timeline_segment']==last[0]['timeline_segment'] and 0<r['time_seconds']-last[-1]['time_seconds']<=3.1
        if same and similar(r['signature'],last[0]['signature']) and similar(r['signature'],last[-1]['signature']):last.append(r)
        else:groups.append([r])
    return groups


def attach(c,data,frames,present,selected,role_filter_active=False):
    from locations import frame_places
    cache={r['frame_id']:(r['fingerprint'],r['dhash'],bytes(r['pixels'])) for r in c.execute('SELECT * FROM frame_visual_signatures')}
    overrides={(r['frame_id'],r['role']):r['location'] for r in c.execute('SELECT * FROM frame_character_locations')}
    person_frames={r[0] for r in c.execute("SELECT f.id FROM frames f JOIN detections d ON d.run_id=f.active_run_id WHERE d.rejected=0 AND d.class_name='person' UNION SELECT frame_id FROM frame_roles WHERE role!='U' AND source!='automatic_box_proposal'")}
    scene_evidence={r['frame_id']:dict(r) for r in c.execute('SELECT * FROM frame_scene_evidence')}
    eligible=[];ready=0;hidden=0
    for f in frames:
        if f['time_seconds'] is None:continue
        places=sorted({p['location'] for p in frame_places(c,f['id'])}-{'unknown'})
        if not places:hidden+=1;continue
        roles=sorted(set(selected)&present.get(f['id'],set()))
        key=fingerprint(f);evidence=scene_evidence.get(f['id'],{})
        if evidence.get('fingerprint')!=key:evidence={}
        has_person=f['id'] in person_frames or (evidence.get('face_count') or 0)>0
        scene_only=not has_person and evidence.get('scene_only')==1
        if role_filter_active and not roles and not scene_only:continue
        placements={role:overrides.get((f['id'],role),places[0] if len(places)==1 else 'unknown') for role in roles}
        all_roles=sorted(present.get(f['id'],set()))
        all_placements=tuple((role,overrides.get((f['id'],role),places[0] if len(places)==1 else 'unknown')) for role in all_roles)
        record=cache.get(f['id']);sig=(record[1],record[2]) if record and record[0]==key else None
        ready+=sig is not None
        eligible.append({**dict(f),'roles':roles,'places':places,'placements':placements,'signature':sig,
            'has_person':has_person,'scene_only':scene_only,'semantic':(tuple(all_roles),tuple(places),all_placements,has_person,scene_only)})
    nodes=[]
    for group in group_frames(eligible):
        rep=group[len(group)//2];first=group[0];last=group[-1]
        nodes.append({'id':rep['id'],'dataset_id':rep['dataset_id'],'time_seconds':rep['time_seconds'],
            'timeline_seconds':rep['timeline_seconds'],'timeline_start':first['timeline_seconds'],'timeline_end':last['timeline_seconds'],
            'film_start':first['time_seconds'],'film_end':last['time_seconds'],'count':len(group),
            'scene_background':rep['scene_only'],'has_person':rep['has_person'],
            'frame_ids':[f['id'] for f in group],'frame_times':[f['time_seconds'] for f in group],'roles':rep['roles'],'places':rep['places'],'placements':rep['placements']})
    nodes.sort(key=lambda n:(n['timeline_seconds'],n['id']))
    data.update(frame_nodes=nodes,frame_nodes_summary={'source_frames':len(eligible),'representatives':len(nodes),
        'scene_background_groups':sum(n['scene_background'] for n in nodes),'scene_background_frames':sum(f['scene_only'] for f in eligible),
        'merged_frames':len(eligible)-len(nodes),'cached_frames':ready,'unclassified_hidden':hidden,
        'method':'Consecutive visually similar frames only; matching characters and locations; original frames retained.'})


def warm(store):
    with store.connect() as c:
        rows=[dict(r) for r in c.execute('SELECT id,image_path,active_top,active_bottom FROM frames ORDER BY id')]
        existing={r['frame_id']:r['fingerprint'] for r in c.execute('SELECT frame_id,fingerprint FROM frame_visual_signatures')}
    batch=[];updated=0;failed=0
    for i,frame in enumerate(rows,1):
        key=fingerprint(frame)
        if key and existing.get(frame['id'])!=key:
            try:
                sig=make_signature(frame);batch.append((frame['id'],key,*sig));updated+=1
            except (OSError,ValueError):failed+=1
        if len(batch)>=100 or i==len(rows):
            with store.connect() as c:c.executemany('INSERT OR REPLACE INTO frame_visual_signatures VALUES (?,?,?,?)',batch)
            batch=[]
        if i%500==0 or i==len(rows):print(f'Visual signatures {i}/{len(rows)}; updated {updated}; failed {failed}',flush=True)
    return {'frames':len(rows),'updated':updated,'failed':failed}


if __name__=='__main__':
    from database import Store,DEFAULT_DB
    store=Store(DEFAULT_DB);initialise(store);print(warm(store),flush=True)
