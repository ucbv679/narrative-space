"""Build frame/sentence candidates using actual speech timing and cached local CLIP."""
import os
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['OMP_NUM_THREADS']='4'
import collections
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP))
import audio_alignment
import frame_sentences as fs
import scene_alignment
from database import Store,now

MODEL=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')
NEGATIVES=['A dark movie frame with an indistinct face and no clear action.',
 'A close up of a person talking, with no visible action or environment.',
 'A movie title card or end credits, with text on a black background.',
 'A landscape with snow and trees, without people or visible action.',
 'People sitting and talking inside a rustic wooden cabin.',
 'An unrelated scene that does not show this action.']


def main():
    import numpy as np
    store=Store();fs.ROOT.mkdir(parents=True,exist_ok=True)
    sentences=fs.extract_sentences();scenes={s['id']:s for s in scene_alignment.scene_rows()}
    print('Extracted',len(sentences),'script sentences / excerpts',flush=True)
    speech=[s for s in sentences if s['kind']=='dialogue' and s['complete']]
    turns=[{'id':i+1,'scene_id':s['scene_id'],'page':s['page_start'],'text':s['text']} for i,s in enumerate(speech)]
    transcript=json.loads(audio_alignment.TRANSCRIPT.read_text())
    raw,ambiguous=audio_alignment.find_matches(turns,audio_alignment.transcript_words(transcript),whole_sentences=True)
    intervals=[{**m,'sentence_id':speech[m['turn_id']-1]['id']} for m in raw]
    print('Timed sentence matches',len(intervals),'ambiguous skipped',ambiguous,flush=True)
    with store.connect() as c:
        frames=[dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=1 ORDER BY time_seconds')]
        places=collections.defaultdict(set)
        for r in c.execute('SELECT frame_id,location FROM frame_location_tags'):places[r['frame_id']].add(r['location'])
        for r in c.execute('SELECT frame_id,location FROM frame_locations'):
            if not places[r['frame_id']]:places[r['frame_id']].add(r['location'])
        roles=collections.defaultdict(set)
        for r in c.execute("SELECT frame_id,role FROM frame_roles WHERE role!='U' AND source!='automatic_box_proposal'"):roles[r['frame_id']].add(r['role'])
        for r in c.execute("SELECT f.id,d.role FROM frames f JOIN detections d ON d.run_id=f.active_run_id WHERE d.role!='U' AND d.rejected=0"):roles[r[0]].add(r[1])
    links=[]
    with sqlite3.connect(scene_alignment.ALIGNMENT_DB) as c:
        c.row_factory=sqlite3.Row
        for r in c.execute("SELECT * FROM scene_links WHERE workspace=? AND status!='rejected'",(scene_alignment.workspace(store),)):
            if r['scene_id'] in scenes and scene_alignment.fingerprint(scenes[r['scene_id']])==r['fingerprint']:links.append(dict(r))
    visual=[s for s in sentences if fs.visual_eligible(s) and any(l['scene_id']==s['scene_id'] for l in links)]
    print('Visual sentence candidates',len(visual),flush=True)
    import torch
    from transformers import CLIPModel,CLIPProcessor
    torch.set_num_threads(4)
    model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval()
    processor=CLIPProcessor.from_pretrained(MODEL,local_files_only=True)
    prompts=['A movie frame showing: '+s['text'] for s in visual]+NEGATIVES
    cache=fs.ROOT/'text_features.npz';signature=hashlib.sha256(json.dumps(prompts).encode()).hexdigest()
    text_features=None
    if cache.is_file():
        saved=np.load(cache)
        if str(saved['signature'])==signature:text_features=saved['features']
    if text_features is None:
        embeddings=[]
        for start in range(0,len(prompts),24):
            with torch.inference_mode():
                output=model.get_text_features(**processor(text=prompts[start:start+24],return_tensors='pt',padding=True,truncation=True))
                v=output.pooler_output if hasattr(output,'pooler_output') else output
                v=v/v.norm(dim=-1,keepdim=True);embeddings.append(v.cpu().numpy())
            if start%120==0:print('Text features',start,'/',len(prompts),flush=True)
        text_features=np.concatenate(embeddings)
        np.savez_compressed(cache,signature=signature,features=text_features)
    cache_root=APP/'data/location_analysis';cache_frames=json.loads((cache_root/'frames.json').read_text())
    image_features=np.load(cache_root/'features.npy',mmap_mode='r');cache_lookup={r['id']:(i,r) for i,r in enumerate(cache_frames)}
    if image_features.shape!=(len(cache_frames),512):raise ValueError('Image feature cache is inconsistent.')
    score_by_frame={};matches=[];visual_by_scene=collections.defaultdict(list)
    for i,s in enumerate(visual):visual_by_scene[s['scene_id']].append(i)
    for f in frames:
        spoken=fs.select_dialogue(f['time_seconds'],intervals)
        if spoken:
            matches.append((f['id'],spoken['sentence_id'],'audio_sentence',0,spoken['score'],None,spoken['start'],spoken['end'],
                'The frame timestamp falls inside a matched spoken sentence. The speaker may be off-screen; this is automatic timing evidence.'))
        if f['id'] not in cache_lookup or not (places[f['id']]-{'unknown'}):continue
        index,cached=cache_lookup[f['id']]
        if any(f[k]!=cached[k] for k in ('image_path','width','height','active_top','active_bottom','time_seconds')):continue
        if Path(f['image_path']).stat().st_mtime_ns>(cache_root/'features.npy').stat().st_mtime_ns:continue
        allowed_scenes={l['scene_id'] for l in links if l['start_seconds']<=f['time_seconds']<=l['end_seconds'] and
            (scenes[l['scene_id']]['location']=='other' or scenes[l['scene_id']]['location'] in places[f['id']])}
        eligible=[]
        for sid in allowed_scenes:
            for i in visual_by_scene[sid]:
                required=fs.required_roles(visual[i]['text'])
                if required is not None and required.issubset(roles[f['id']]):eligible.append(i)
        if not eligible:continue
        scores=image_features[index]@text_features.T
        ranked=sorted(eligible,key=lambda i:-float(scores[i]));best=ranked[0];value=float(scores[best])
        # An image/text similarity is exploratory, not an accuracy probability.
        alternative=max((float(scores[i]) for i in ranked[1:]),default=0)
        # Generic environment negatives would suppress all landscapes; use only nonmatching alternatives.
        negative=max(float(scores[len(visual)+i]) for i in (0,1,2,5))
        margin=value-max(alternative,negative)
        if value<.33 or margin<.025:continue
        matches.append((f['id'],visual[best]['id'],'visual_sentence',1,value,margin,None,None,
            'Exploratory image/text match within a candidate scene range, checked against current place tags and named-character presence. Not a verified action.'))
        score_by_frame[f['id']]={'score':value,'margin':margin,'sentence':visual[best]['text']}
    temp=fs.INDEX.with_suffix('.building.sqlite3')
    if temp.exists():temp.unlink()
    with sqlite3.connect(temp) as c:
        c.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE sentences(id TEXT PRIMARY KEY,scene_id INTEGER,kind TEXT,page_start INTEGER,page_end INTEGER,text TEXT);
            CREATE TABLE frames(id INTEGER PRIMARY KEY,time_seconds REAL,fingerprint TEXT);
            CREATE TABLE matches(frame_id INTEGER,sentence_id TEXT,method TEXT,priority INTEGER,score REAL,margin REAL,
                start REAL,end REAL,evidence TEXT,PRIMARY KEY(frame_id,sentence_id,method));
            CREATE INDEX frame_sentence_lookup ON matches(frame_id,priority);''')
        c.executemany('INSERT INTO sentences VALUES(?,?,?,?,?,?)',[(s['id'],s['scene_id'],s['kind'],s['page_start'],s['page_end'],s['text']) for s in sentences])
        c.executemany('INSERT INTO frames VALUES(?,?,?)',[(f['id'],f['time_seconds'],fs.frame_fingerprint(f)) for f in frames])
        c.executemany('INSERT INTO matches VALUES(?,?,?,?,?,?,?,?,?)',matches)
        counts=dict(c.execute('SELECT s.kind,COUNT(DISTINCT m.frame_id) FROM matches m JOIN sentences s ON s.id=m.sentence_id GROUP BY s.kind'))
        unique=c.execute('SELECT COUNT(DISTINCT frame_id) FROM matches').fetchone()[0]
        stats={'total_frames':len(frames),'matched_frames':unique,'unmatched_frames':len(frames)-unique,
               'dialogue_frames':counts.get('dialogue',0),'action_candidate_frames':counts.get('action',0),
               'environment_candidate_frames':counts.get('environment',0),'timed_sentences':len(intervals),
               'sentences':len(sentences),'generated_at':now(),'status':'trial','ambiguous_audio_windows_skipped':ambiguous}
        meta={'workspace':scene_alignment.workspace(store),'scene_fingerprints':{str(i):scene_alignment.fingerprint(s) for i,s in scenes.items()},
              'summary':stats,'audio_signature':transcript['signature'],'link_signature':fs.link_signature(store)}
        c.executemany('INSERT INTO metadata VALUES(?,?)',[(k,json.dumps(v)) for k,v in meta.items()])
    temp.replace(fs.INDEX)
    (fs.ROOT/'summary.json').write_text(json.dumps(stats,indent=2))
    (fs.ROOT/'visual_inspection.json').write_text(json.dumps(score_by_frame,indent=2))
    (fs.ROOT/'sentences.json').write_text(json.dumps(sentences,ensure_ascii=False,indent=2))
    print(json.dumps(stats),flush=True)


if __name__=='__main__':main()
