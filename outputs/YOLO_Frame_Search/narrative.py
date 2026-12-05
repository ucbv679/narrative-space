"""User-defined story chronology, separate from original film timestamps."""

def initialise(store):
    with store.connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS narrative_flashbacks(
            dataset_id INTEGER PRIMARY KEY REFERENCES datasets(id),
            start_seconds REAL NOT NULL CHECK(start_seconds>=0),
            end_seconds REAL NOT NULL CHECK(end_seconds>start_seconds),
            note TEXT NOT NULL DEFAULT '')''')


def order_frames(c, data, frames, order='story'):
    if order not in ('story','film'):
        raise ValueError('Choose story chronology or film playback order.')
    rules={r['dataset_id']:dict(r) for r in c.execute('SELECT * FROM narrative_flashbacks')}
    segments=[]
    for dataset in sorted({f['dataset_id'] for f in frames}):
        end=c.execute('SELECT MAX(time_seconds) FROM frames WHERE dataset_id=?',(dataset,)).fetchone()[0]
        if end is None:continue
        rule=rules.get(dataset) if order=='story' else None
        spans=[(0,end+2,'Film playback order')]
        if rule:
            a,b=rule['start_seconds'],rule['end_seconds']
            spans=[(a,b,'Earlier events (flashback)'),(0,a,'Main story'),(b,max(end+2,b),'Main story resumes')]
        cursor=0
        for index,(start,stop,label) in enumerate(spans):
            if stop<=start:continue
            segments.append({'dataset_id':dataset,'id':f'{dataset}:{index}',
                'source_start':start,'source_end':stop,'timeline_start':cursor,
                'timeline_end':cursor+stop-start,'label':label})
            cursor+=stop-start
    ordered=[]
    for frame in frames:
        f=dict(frame);time=f['time_seconds']
        segment=next((s for s in segments if s['dataset_id']==f['dataset_id'] and time is not None and s['source_start']<=time<s['source_end']),None)
        f['timeline_seconds']=time-segment['source_start']+segment['timeline_start'] if segment else time
        f['timeline_segment']=segment['id'] if segment else str(f['dataset_id'])
        f['timeline_label']=segment['label'] if segment else ''
        ordered.append(f)
    times=[f['timeline_seconds'] for f in ordered if f['timeline_seconds'] is not None]
    data.update(timeline_order=order,timeline_segments=segments,
        timeline_start_seconds=min(times) if times else None,timeline_end_seconds=max(times) if times else None,
        narrative_flashbacks=[r for dataset,r in rules.items() if any(f['dataset_id']==dataset for f in frames)])
    return ordered
