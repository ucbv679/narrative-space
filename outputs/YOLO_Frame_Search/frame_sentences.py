"""Per-indexed-frame script sentence trial, independent of all human annotations."""
import collections
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import audio_alignment
import scene_alignment
import screenplay

ROOT=screenplay.ROOT/'frame_sentences'
INDEX=ROOT/'index.sqlite3'


def split_sentences(text):
    protected=re.sub(r'\b(?:[A-Z]\.){2,}|\b(?:Mr|Mrs|Ms|Dr|Gen|Maj|Col|Capt|Sr|Jr)\.',
                     lambda m:m[0].replace('.', '\u2024'),text)
    result=[]
    for match in re.finditer(r'.+?(?:[.!?][\"\u201d\u2019\']?(?=\s+[A-Z0-9\"\u201c\u2018\'(]|$)|$)',protected,re.S):
        value=match[0].strip().replace('\u2024','.')
        if value:result.append((value,match.start(),match.end()))
    return result


def extract_sentences():
    scenes=scene_alignment.scene_rows()
    headings={(s['page_start'],s['heading']):s['id'] for s in scenes if not s['heading'].startswith('CHAPTER OPENING')}
    openings={s['page_start']:s['id'] for s in scenes if s['heading'].startswith('CHAPTER OPENING')}
    sentences=[];current=None;parts=[];part_kind=None;last_y=None
    def flush():
        nonlocal parts,part_kind,last_y
        if current and parts:
            text=' '.join(p[0] for p in parts);spans=[];offset=0
            for value,page in parts:spans.append((offset,offset+len(value),page));offset+=len(value)+1
            for value,a,b in split_sentences(text):
                pages=[p for start,end,p in spans if start<b and end>a]
                kind=part_kind
                if kind=='visual':
                    environment=re.search(r'\b(?:landscape|vista|mountain|room is|stable is|building|snow|snowbank|statue|crucifix|handcarved|chairs?|fireplace|window)\b',value,re.I)
                    kind='environment' if environment and not re.search(r'\b(?:man|men|woman|women|people|he|she|his|her|they|their|knees|john|ruth|warren|marquis|chris|daisy|domergue|oswaldo|bob|joe|jody|general|walk|run|ride|tear|kick)\b',value,re.I) else 'action'
                key=hashlib.sha256(json.dumps([current,kind,pages,value]).encode()).hexdigest()[:24]
                sentences.append({'id':key,'scene_id':current,'kind':kind,'page_start':min(pages),
                                  'page_end':max(pages),'text':value,
                                  'complete':bool(re.search(r'[.!?][\"\u201d\u2019\']?$',value))})
        parts=[];part_kind=None;last_y=None
    for file in sorted((screenplay.ROOT/'ocr').glob('page_*.json')):
        page=json.loads(file.read_text());number=page['page'];rows=screenplay.page_lines(page)
        if any('FOR YOUR CONSIDERATION' in r['text'] for r in rows) or (len(rows)<=14 and any(re.search(r'cha.{0,3}ter',r['text'],re.I) for r in rows)):
            flush();current=None;continue
        if number in openings:flush();current=openings[number]
        for row in rows:
            text=row['text'];h=screenplay.heading(text)
            if h and (number,h) in headings:flush();current=headings[(number,h)];continue
            x=row.get('x',1);y=row.get('y',0)
            if not current or row.get('confidence',0)<.4:flush();continue
            kind='dialogue' if .285<=x<.43 and text.upper()!=text and not text.startswith('(') else 'visual' if x<.27 else None
            if re.match(r'^(?:CUT|FROM BLACK|TO BLACK|FADE|FLASH ON|FLASH TO|BACK TO|DISSOLVE|CONTINUED)',text,re.I):kind=None
            gap=kind=='visual' and parts and parts[-1][1]==number and last_y is not None and last_y-y>.035
            if kind!=part_kind or gap:flush()
            if kind:part_kind=kind;parts.append((text,number));last_y=y
    flush()
    return list({s['id']:s for s in sentences}.values())


ROLE_PATTERNS={
 'A':r'\b(?:marquis|warren)\b','B':r'\bjohn ruth\b','C':r'\b(?:daisy|domergue|domerque)\b',
 'D':r'\b(?:o\.?\s*b\.?|driver)\b','E':r'\b(?:chris|mannix)\b','F':r'\b(?:oswaldo|mobray|hickox|hicox|english pete)\b',
 'G':r'\b(?:bob|mexican)\b','H':r'\b(?:smithers|old general|old man)\b','K':r'\bjody\b','O':r'\b(?:joe|gage|grouch|cowboy fella)\b'}


def required_roles(text):
    if re.search(r'\b(?:minnie|sweet dave|judy|gemma|charly|charlie)\b',text,re.I):return None
    roles={role for role,pattern in ROLE_PATTERNS.items() if re.search(pattern,text,re.I)}
    if 'K' in roles and not re.search(r'\bdaisy\b',text,re.I):roles.discard('C')
    return roles


def visual_eligible(sentence):
    text=sentence['text'];n=len(audio_alignment.tokens(text))
    required=required_roles(text)
    if re.match(r'^(?:He|His|She|Her|They|Their|It|This|That|Then he|Then she)\b',text,re.I) and not required:return False
    if sentence['kind']=='action':
        hoof_insert=bool(re.search(r'horse hooves',text,re.I))
        static_pose=required and re.search(r'\b(?:sits|sitting|stands|standing|lies|lying|holding|holds|wears|wearing|writing|hat|coat)\b',text,re.I)
        dynamic_event=re.search(r'\b(?:spits?|throws?|falls?|collapse|collapses|pours?|smashes?|fires?|shoots?|kicks?|runs?|walks?|approaches|moves|turns|spins|eats?|gobbles?|continues|points?|pointed|leads?)\b',text,re.I)
        if not hoof_insert and (not static_pose or dynamic_event):return False
    observable=re.search(r'\b(?:snow|snowy|mountain|vista|landscape|statue|cross|stable|horses?|coach|stagecoach|carriage|room|wooden|door|window|fireplace|stove|table|chair|bed|floor|bottle|cup|coffee|coffy|gun|pistol|rifle|blood|hat|coat|hands?|face|walks?|sits?|sitting|stands?|standing|looks?|turns?|pulls?|pushes?|kicks?|enters?|exits?|holds?|takes?|grabs?|points?|rides?|runs?|shoots?|pours?|drinks?|eats?|opens?|closes?|smiles?|laughs?|reaches?|carries|carry|leads?|feeds?|shovels?|lifts?|drops?|nods?|leans?)\b',text,re.I)
    return sentence['kind']!='dialogue' and sentence['complete'] and 6<=n<=60 and observable and required_roles(text) is not None and not re.search(
        r'\b(?:says|asks|replies|hear|hears|voice|thinks|knows|realize|realizes|dialogue|story|understand|imagines|off screen|offscreen|could|would|should|might|maybe|if|dick|sucking)\b',text,re.I)


def frame_fingerprint(frame):
    p=Path(frame['image_path'])
    stat=p.stat() if p.is_file() else None
    return hashlib.sha256(json.dumps([frame['image_path'],frame['width'],frame['height'],frame['active_top'],frame['active_bottom'],
        stat.st_size if stat else None,stat.st_mtime_ns if stat else None]).encode()).hexdigest()


def select_dialogue(frame_time,intervals):
    active=[m for m in intervals if m['start']<=frame_time<m['end']]
    active.sort(key=lambda m:(-m['score'],m['end']-m['start']))
    if len(active)>1 and active[0]['sentence_id']!=active[1]['sentence_id'] and active[0]['score']-active[1]['score']<.05:return None
    return active[0] if active else None


def summary(store):
    if not INDEX.is_file():return {'ready':False}
    with sqlite3.connect(INDEX) as c:
        meta={k:json.loads(v) for k,v in c.execute('SELECT key,value FROM metadata')}
    if meta.get('workspace')!=scene_alignment.workspace(store):return {'ready':False}
    current={str(s['id']):scene_alignment.fingerprint(s) for s in scene_alignment.scene_rows()}
    if current!=meta.get('scene_fingerprints'):return {'ready':False,'reason':'Script changed; rebuild the frame trial.'}
    if meta.get('link_signature') and meta['link_signature']!=link_signature(store):
        return {'ready':False,'reason':'Scene ranges changed; rebuild the frame trial.'}
    return {**meta['summary'],'ready':True}


def link_signature(store):
    if not scene_alignment.ALIGNMENT_DB.is_file():return ''
    with sqlite3.connect(scene_alignment.ALIGNMENT_DB) as c:
        rows=c.execute("SELECT id,scene_id,fingerprint,dataset_id,start_seconds,end_seconds FROM scene_links WHERE workspace=? AND status!='rejected' ORDER BY id",(scene_alignment.workspace(store),)).fetchall()
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def connect():
    c=sqlite3.connect(INDEX.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;return c


def detail(store,frame_id):
    with store.connect() as c:
        frame=c.execute('SELECT * FROM frames WHERE id=?',(frame_id,)).fetchone()
    if not frame:raise KeyError('Frame not found.')
    result={'frame_id':frame_id,'time_label':scene_alignment.time_label(frame['time_seconds'] or 0),'matches':[],'ready':False}
    if not summary(store)['ready']:return result
    with connect() as c:
        record=c.execute('SELECT fingerprint FROM frames WHERE id=?',(frame_id,)).fetchone()
        if not record or record['fingerprint']!=frame_fingerprint(frame):return result
        rows=c.execute('''SELECT m.*,s.scene_id,s.kind,s.page_start,s.page_end,s.text FROM matches m
            JOIN sentences s ON s.id=m.sentence_id WHERE m.frame_id=? ORDER BY m.priority,m.score DESC''',(frame_id,)).fetchall()
        meta={k:json.loads(v) for k,v in c.execute("SELECT key,value FROM metadata WHERE key='scene_fingerprints'")}
    scenes={s['id']:s for s in scene_alignment.scene_rows()}
    for r in rows:
        scene=scenes.get(r['scene_id'])
        if scene and meta['scene_fingerprints'].get(str(scene['id']))==scene_alignment.fingerprint(scene):result['matches'].append(dict(r))
    result['ready']=True
    return result


def listing(store,filters):
    stats=summary(store)
    if not stats['ready']:return {'ready':False,'items':[],'total':0,'page':1,'pages':0}
    kind=filters.get('kind','all')
    if kind not in ('all','dialogue','action','environment','unmatched'):raise ValueError('Choose a valid sentence match type.')
    page=max(1,int(filters.get('page',1)))
    with connect() as c:
        where='WHERE EXISTS(SELECT 1 FROM matches m WHERE m.frame_id=f.id)';args=[]
        if kind=='unmatched':where='WHERE NOT EXISTS(SELECT 1 FROM matches m WHERE m.frame_id=f.id)'
        elif kind!='all':where='WHERE EXISTS(SELECT 1 FROM matches m JOIN sentences s ON s.id=m.sentence_id WHERE m.frame_id=f.id AND s.kind=?)';args=[kind]
        total=c.execute('SELECT COUNT(*) FROM frames f '+where,args).fetchone()[0];pages=(total+5)//6;page=min(page,max(1,pages))
        frames=[dict(r) for r in c.execute('SELECT id,time_seconds FROM frames f '+where+' ORDER BY time_seconds LIMIT 6 OFFSET ?',args+[(page-1)*6])]
    for frame in frames:
        frame.update(detail(store,frame['id']))
        if kind not in ('all','unmatched'):frame['matches']=[m for m in frame['matches'] if m['kind']==kind]
    return {'ready':True,'items':frames,'total':total,'pages':pages,'page':page,'summary':stats}
