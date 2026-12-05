"""Frame-level place labels, independent of character identities and review flags."""
import json
from database import now
from place_categories import NAMES

PLACES={
 'snow':{'name':'Snow (outdoors)','color':'#629bbc'},
 'lodge':{'name':'Wooden cabin (indoors)','color':'#7f9858'},
 'stable':{'name':'Stable','color':'#b5735f'},
 'coach':{'name':'Stagecoach interior','color':'#ba8548'},
 'unknown':{'name':'Unclassified','color':'#b0b6ac'},
}


def initialise(store):
    with store.connect() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS frame_locations(
          frame_id INTEGER PRIMARY KEY REFERENCES frames(id),location TEXT NOT NULL,source TEXT NOT NULL,
          score REAL,margin REAL,method TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS frame_location_tags(
            frame_id INTEGER NOT NULL REFERENCES frames(id),location TEXT NOT NULL,source TEXT NOT NULL,
            method TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,PRIMARY KEY(frame_id,location));
          CREATE INDEX IF NOT EXISTS location_tags_place ON frame_location_tags(location,frame_id);
          CREATE TABLE IF NOT EXISTS screenplay_places(
            location TEXT PRIMARY KEY,dataset_id INTEGER NOT NULL REFERENCES datasets(id),name TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS screenplay_place_aliases(
            alias TEXT PRIMARY KEY,location TEXT NOT NULL REFERENCES screenplay_places(location));
          CREATE TABLE IF NOT EXISTS screenplay_place_categories(
            frame_id INTEGER NOT NULL REFERENCES frames(id), location TEXT NOT NULL REFERENCES screenplay_places(location),
            category TEXT NOT NULL, PRIMARY KEY(frame_id,location));
          CREATE VIEW IF NOT EXISTS categorized_screenplay_places AS
            SELECT t.frame_id,t.location,p.name source_name,
                   COALESCE(o.category,place_category(p.name)) category
            FROM frame_location_tags t JOIN screenplay_places p ON p.location=t.location
            LEFT JOIN screenplay_place_categories o ON o.frame_id=t.frame_id AND o.location=t.location;
          CREATE TABLE IF NOT EXISTS frame_character_locations(
            frame_id INTEGER NOT NULL REFERENCES frames(id),role TEXT NOT NULL,location TEXT NOT NULL,
            updated_at TEXT NOT NULL,PRIMARY KEY(frame_id,role));
          CREATE INDEX IF NOT EXISTS location_frames ON frame_locations(location,frame_id);
          CREATE TABLE IF NOT EXISTS location_edits(id INTEGER PRIMARY KEY,frame_id INTEGER NOT NULL,before_json TEXT,after_json TEXT NOT NULL,created_at TEXT NOT NULL);
        ''')


def place_options(c):
    return {**PLACES, **{
        row['location']: {'name': row['name'], 'dataset_id': row['dataset_id'], 'color': '#808080'}
        for row in c.execute('''SELECT * FROM screenplay_places p
            WHERE EXISTS (SELECT 1 FROM frame_location_tags t WHERE t.location=p.location)
            ORDER BY name COLLATE NOCASE,location''')
    }}



def category_options(c):
    datasets = {}
    for row in c.execute("""
        SELECT DISTINCT p.category,f.dataset_id FROM categorized_screenplay_places p
        JOIN visible_frames f ON f.id=p.frame_id
        UNION
        SELECT t.location,f.dataset_id FROM frame_location_tags t JOIN visible_frames f ON f.id=t.frame_id
        UNION
        SELECT l.location,f.dataset_id FROM frame_locations l JOIN visible_frames f ON f.id=l.frame_id
        WHERE NOT EXISTS(SELECT 1 FROM frame_location_tags t WHERE t.frame_id=l.frame_id)
    """):
        if row['category'] in NAMES or row['category'] in PLACES:
            datasets.setdefault(row['category'], []).append(row['dataset_id'])
    return {
        **{key: {**entry, 'datasets': datasets.get(key, [])} for key, entry in PLACES.items()},
        **{'place-' + key: {'name': NAMES[key], 'datasets': ids}
           for key, ids in datasets.items() if key in NAMES},
    }

def frame_places(c,frame_id):
    tags = [dict(row) for row in c.execute('''
        SELECT t.*,p.category,p.source_name FROM frame_location_tags t
        LEFT JOIN categorized_screenplay_places p ON p.frame_id=t.frame_id AND p.location=t.location
        WHERE t.frame_id=? ORDER BY t.location
    ''', (frame_id,))]
    if tags:return tags
    place=c.execute('SELECT * FROM frame_locations WHERE frame_id=?',(frame_id,)).fetchone()
    return [dict(place)] if place else [{'location':'unknown','source':'unclassified'}]


def assign_manual(c,frame_id,location):
    if isinstance(location,str):places=[location]
    elif isinstance(location,list) and all(isinstance(p,str) for p in location):places=list(dict.fromkeys(location)) or ['unknown']
    else:raise ValueError('Choose one or more valid locations.')
    if any(p not in PLACES for p in places) or ('unknown' in places and len(places)>1):
        raise ValueError('Choose valid locations; Unclassified cannot be combined with a named place.')
    old=frame_places(c,frame_id)
    c.execute('INSERT OR REPLACE INTO frame_locations VALUES (?,?,?,NULL,NULL,?,?)',(frame_id,places[0],'manual','user_location_edit',now()))
    c.execute('DELETE FROM screenplay_place_categories WHERE frame_id=?',(frame_id,))
    c.execute('DELETE FROM frame_location_tags WHERE frame_id=?',(frame_id,))
    c.executemany('INSERT INTO frame_location_tags VALUES (?,?,?,?,?)',[(frame_id,p,'manual','user_location_edit',now()) for p in places])
    c.execute('DELETE FROM frame_character_locations WHERE frame_id=? AND location NOT IN ('+','.join('?' for _ in places)+") AND location!='unknown'",[frame_id,*places])
    c.execute('INSERT INTO location_edits(frame_id,before_json,after_json,created_at) VALUES (?,?,?,?)',
        (frame_id,json.dumps(old),json.dumps({'locations':places,'source':'manual'}),now()))


def assign_character_places(c,frame_id,assignments):
    from database import ROLES
    if not isinstance(assignments,dict):raise ValueError('Character locations must be an object.')
    available={p['location'] for p in frame_places(c,frame_id)}|{'unknown'}
    present={r[0] for r in c.execute("SELECT role FROM frame_roles WHERE frame_id=? UNION SELECT d.role FROM detections d JOIN frames f ON f.active_run_id=d.run_id WHERE f.id=? AND d.rejected=0",(frame_id,frame_id))}
    for role,place in assignments.items():
        if role not in ROLES or role=='U' or role not in present:raise ValueError('Choose a character recorded in this frame.')
        if place is not None and not isinstance(place,str):raise ValueError('Choose a valid character location.')
        if place not in (None,'') and place not in available:raise ValueError('A character location must be one of the selected frame locations.')
    before=[dict(r) for r in c.execute('SELECT * FROM frame_character_locations WHERE frame_id=?',(frame_id,))]
    for role,place in assignments.items():
        if place in (None,''):c.execute('DELETE FROM frame_character_locations WHERE frame_id=? AND role=?',(frame_id,role))
        else:c.execute('INSERT OR REPLACE INTO frame_character_locations VALUES (?,?,?,?)',(frame_id,role,place,now()))
    c.execute('INSERT INTO location_edits(frame_id,before_json,after_json,created_at) VALUES (?,?,?,?)',
        (frame_id,json.dumps(before),json.dumps({'character_locations':assignments}),now()))


def attach_line_data(c,data,frames,present,selected):
    ids={f['id'] for f in frames}
    primary={r['frame_id']:dict(r) for r in c.execute('SELECT * FROM frame_locations') if r['frame_id'] in ids}
    labels={fid:[r] for fid,r in primary.items()};tagged=set()
    for r in c.execute('SELECT * FROM frame_location_tags'):
        fid=r['frame_id']
        if fid not in ids:continue
        if fid not in tagged:labels[fid]=[];tagged.add(fid)
        labels[fid].append(dict(r))
    places={fid:{r['location'] for r in labels.get(fid,[])} or {'unknown'} for fid in ids}
    overrides={(r['frame_id'],r['role']):r['location'] for r in c.execute('SELECT * FROM frame_character_locations') if r['frame_id'] in ids}
    def role_place(fid,role):
        p=overrides.get((fid,role))
        if p in places[fid] or p=='unknown':return p
        return next(iter(places[fid])) if len(places[fid])==1 else 'unknown'
    counts={key:sum(key in ps for ps in places.values()) for key in PLACES}
    # A multi-location frame does not put every person in every location.
    # Unplaced characters remain explicitly unclassified until their position is confirmed.
    unresolved={fid for fid in ids if any(role in present.get(fid,set()) and role_place(fid,role)=='unknown' for role in selected)}
    counts['unknown']=len({fid for fid in ids if 'unknown' in places[fid]}|unresolved)
    records=[]
    for key,definition in PLACES.items():
        manual=sum(any(r['location']==key and r['source']=='manual' for r in labels.get(fid,[])) or any(role in present.get(fid,set()) and overrides.get((fid,role))==key for role in selected) for fid in ids)
        records.append({'id':'place_'+key,'location':key,**definition,'count':counts[key],'observed':manual,'proposed_only':counts[key]-manual,'kind':'location'})
    links=[]
    for role in selected:
        for key in PLACES:
            n=sum(role in present.get(fid,set()) and role_place(fid,role)==key for fid in ids)
            if n:links.append({'a':role,'b':'place_'+key,'count':n})
    timelines={role:[] for role in selected}
    ordered=sorted((f for f in frames if f['time_seconds'] is not None),key=lambda f:(f.get('timeline_seconds',f['time_seconds']),f['id']))
    for frame in ordered:
        fid=frame['id'];time=frame['time_seconds'];progress=frame.get('timeline_seconds',time);segment=frame.get('timeline_segment','film')
        for role in selected:
            if role not in present.get(fid,set()):continue
            place=role_place(fid,role);episodes=timelines[role]
            if episodes and episodes[-1]['location']==place and episodes[-1]['timeline_segment']==segment:
                episodes[-1]['end_seconds']=time;episodes[-1]['timeline_end_seconds']=progress;episodes[-1]['count']+=1
            else:episodes.append({'location':place,'start_seconds':time,'end_seconds':time,'count':1,'timeline_start_seconds':progress,'timeline_end_seconds':progress,'timeline_segment':segment,'timeline_label':frame.get('timeline_label','')})
    data['location_timelines']=timelines
    data['location_timeline_note']='Ordered sampled character observations. Multi-location frames require individual character placements; otherwise those characters remain unclassified. Gaps do not establish continuous presence or physical travel.'
    data.update(locations=records,location_links=links,location_labelled_frames=len(labels),location_scope_frames=len(ids),
        multi_location_frames=sum(len(ps)>1 for ps in places.values()),unplaced_character_frames=len(unresolved),
        location_normalisation_max=max(counts.values(),default=1),location_note='A frame can have several places; counts may overlap. Character curves use individual placements. Counts are sampled frames, not duration.')


def save_predictions(store,predictions,method):
    """Refresh automatic place labels while keeping manual place corrections."""
    with store.connect() as c:
        for p in predictions:
            if p['location'] not in PLACES:raise ValueError('Unknown predicted location.')
            if c.execute("SELECT 1 FROM frame_location_tags WHERE frame_id=? AND source='manual'",(p['frame_id'],)).fetchone():continue
            changed=c.execute('''INSERT INTO frame_locations VALUES (?,?,?, ?,?,?,?)
                ON CONFLICT(frame_id) DO UPDATE SET location=excluded.location,
                score=excluded.score,margin=excluded.margin,method=excluded.method,updated_at=excluded.updated_at
                WHERE frame_locations.source!='manual' ''',
                (p['frame_id'],p['location'],'automatic',p.get('score'),p.get('margin'),method,now()))
            if changed.rowcount:c.execute("DELETE FROM frame_location_tags WHERE frame_id=? AND source!='manual'",(p['frame_id'],))
