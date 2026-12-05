"""Independent audio transcription and conservative script-phrase correspondences."""
import collections
import difflib
import hashlib
import io
import json
import math
import re
import sqlite3
import wave
from pathlib import Path

import screenplay
import scene_alignment

ROOT=screenplay.ROOT/'audio'
TRANSCRIPT=ROOT/'transcription_v1/transcript.json'
EVIDENCE=ROOT/'audio_alignment.json'


def tokens(text):
    return [w.replace("'",'') for w in re.findall(r"[a-z0-9]+(?:'[a-z]+)?",text.lower().replace('’',"'"))]


def dialogue_turns():
    scenes=scene_alignment.scene_rows()
    headings={(s['page_start'],s['heading']):s['id'] for s in scenes if not s['heading'].startswith('CHAPTER OPENING')}
    openings={s['page_start']:s['id'] for s in scenes if s['heading'].startswith('CHAPTER OPENING')}
    turns=[];current=None;parts=[];turn_page=None
    def flush():
        nonlocal parts,turn_page
        text=' '.join(parts)
        if current and len(tokens(text))>=4:
            turns.append({'id':len(turns)+1,'scene_id':current,'page':turn_page,'text':text})
        parts=[];turn_page=None
    for file in sorted((screenplay.ROOT/'ocr').glob('page_*.json')):
        page=json.loads(file.read_text());number=page['page'];rows=screenplay.page_lines(page)
        if any('FOR YOUR CONSIDERATION' in r['text'] for r in rows) or (len(rows)<=14 and any(re.search(r'cha.{0,3}ter',r['text'],re.I) for r in rows)):
            flush();current=None;continue
        if number in openings:flush();current=openings[number]
        for row in rows:
            h=screenplay.heading(row['text'])
            if h and (number,h) in headings:
                flush();current=headings[(number,h)];continue
            text=row['text'];x=row.get('x',0)
            if row.get('confidence',0)<.4:continue
            if .285<=x<.43 and not text.startswith('(') and text.upper()!=text:
                if turn_page is None:turn_page=number
                parts.append(text)
            elif parts:flush()
    flush()
    return turns


def phase(scene_id):
    # Broad chapter bounds from the existing visual pass, not page-to-time interpolation.
    if scene_id<=14:return (0,35*60+30)
    if scene_id==15:return (0,38*60)
    if scene_id<=32:return (35*60,95*60+30)
    if scene_id<=36:return (95*60,120*60)
    if scene_id<=49:return (119*60,140*60+10)
    return (140*60,163*60+28)


def transcript_words(transcript):
    result=[]
    for s in transcript['segments']:
        if s.get('avg_logprob',-2)<-.8 or s.get('no_speech_prob',1)>.6:continue
        for w in s.get('words',[]):
            for t in tokens(w['word']):result.append({'token':t,'start':w['start'],'end':w['end'],'probability':w['probability']})
    return result


def find_matches(turns,words,whole_sentences=False):
    stream=[w['token'] for w in words];grams=collections.defaultdict(list)
    for i in range(len(stream)-2):grams[tuple(stream[i:i+3])].append(i)
    matches=[];ambiguous=0
    for turn in turns:
        ts=tokens(turn['text']);a,b=phase(turn['scene_id'])
        if whole_sentences and not 6<=len(ts)<=70:continue
        windows=[0] if whole_sentences else list(range(0,max(1,len(ts)-7),12))
        for offset in windows:
            query=ts if whole_sentences else ts[offset:offset+22]
            minimum=6 if whole_sentences else 8
            if len(query)<minimum:continue
            votes=collections.Counter();hits=collections.Counter()
            for j in range(len(query)-2):
                positions=grams.get(tuple(query[j:j+3]),[])
                if len(positions)>20:continue
                for p in positions:
                    if not a<=words[p]['start']<=b:continue
                    start=max(0,p-j)
                    votes[start]+=1/(1+math.log1p(len(positions)))
                    hits[start]+=1
            candidates=[]
            for start,_ in votes.most_common(10):
                best=None
                for delta in (-2,0,2):
                    begin=max(0,start+delta)
                    for length in (max(8,len(query)-3),len(query),len(query)+3):
                        end=min(len(stream),begin+length)
                        sm=difflib.SequenceMatcher(None,query,stream[begin:end],autojunk=False)
                        score=sm.ratio()
                        if score<(.84 if whole_sentences else .80):continue
                        blocks=[m for m in sm.get_matching_blocks() if m.size]
                        if not blocks:continue
                        first=begin+blocks[0].b;last=begin+blocks[-1].b+blocks[-1].size-1
                        if words[last]['end']-words[first]['start']>30:continue
                        coverage=sum(m.size for m in blocks)/len(query)
                        if coverage<(.85 if whole_sentences else .80) or last-first+1<minimum:continue
                        probability=sum(w['probability'] for w in words[first:last+1])/(last-first+1)
                        if probability<.55:continue
                        row={'score':round(score,4),'coverage':round(coverage,4),'start':words[first]['start'],
                             'end':words[last]['end'],'first':first,'last':last,'query':query,'word_probability':round(probability,4)}
                        if best is None or score>best['score']:best=row
                if best and not any(abs(best['start']-c['start'])<3 for c in candidates):candidates.append(best)
            candidates.sort(key=lambda c:-c['score'])
            if not candidates:continue
            best=candidates[0]
            if len(candidates)>1 and best['score']-candidates[1]['score']<.04 and abs(best['start']-candidates[1]['start'])>20:
                ambiguous+=1;continue
            if any(m['scene_id']==turn['scene_id'] and abs(m['start']-best['start'])<4 and
                   (not whole_sentences or m['turn_id']==turn['id']) for m in matches):continue
            first,last=best.pop('first'),best.pop('last')
            best.pop('query')
            matches.append({**best,'scene_id':turn['scene_id'],'turn_id':turn['id'],'page':turn['page'],
                            'script_text':' '.join(query),'audio_text':' '.join(w['token'] for w in words[first:last+1])})
    return sorted(matches,key=lambda m:(m['scene_id'],m['start'])),ambiguous


def build(store):
    transcript=json.loads(TRANSCRIPT.read_text())
    if transcript.get('status')!='complete':raise ValueError('Wait for the complete audio transcription before building final correspondences.')
    turns=dialogue_turns();words=transcript_words(transcript)
    matches,ambiguous=find_matches(turns,words)
    scenes=scene_alignment.scene_rows();result={'workspace':scene_alignment.workspace(store),
        'transcript_signature':transcript['signature'],'scene_fingerprints':{str(s['id']):scene_alignment.fingerprint(s) for s in scenes},
        'method':'independent_asr_and_script_trigram_fuzzy_match_v1','transcription_model':transcript['model'],
        'dialogue_turns':len(turns),'audio_words_used':len(words),'ambiguous_windows_skipped':ambiguous,
        'matches':matches,'supported_scenes':len({m['scene_id'] for m in matches}),
        'note':'Phrase matches support dialogue timing. They do not establish whole-scene boundaries or human verification.'}
    temp=EVIDENCE.with_suffix('.tmp');temp.write_text(json.dumps(result,ensure_ascii=False,indent=2));temp.replace(EVIDENCE)
    (ROOT/'script_dialogue_index.json').write_text(json.dumps(turns,ensure_ascii=False,indent=2))
    return result


def add_unlinked_candidates(store):
    """Only add absent candidates; never replace confirmed, edited or rejected links."""
    data=json.loads(EVIDENCE.read_text())
    if data['workspace']!=scene_alignment.workspace(store):raise ValueError('Audio evidence belongs to a different movie workspace.')
    path=scene_alignment.initialise();added=[]
    from database import now
    with sqlite3.connect(path) as c:
        c.execute('BEGIN IMMEDIATE')
        for scene in scene_alignment.scene_rows():
            if scene['location']=='other':continue
            fp=scene_alignment.fingerprint(scene)
            if data['scene_fingerprints'].get(str(scene['id']))!=fp:continue
            if c.execute('SELECT 1 FROM scene_links WHERE workspace=? AND scene_id=? AND fingerprint=?',
                         (scene_alignment.workspace(store),scene['id'],fp)).fetchone():continue
            matches=[m for m in data['matches'] if m['scene_id']==scene['id'] and m['score']>=.86 and m['coverage']>=.86]
            if len({m['turn_id'] for m in matches})<2:continue
            a=min(m['start'] for m in matches)-3;b=max(m['end'] for m in matches)+3
            # A new candidate must be one compact dialogue context, not scattered phrase hits.
            if b-a>180:continue
            evidence=f"Independent English audio matched {len({m['turn_id'] for m in matches})} script dialogue turns. This candidate covers the matched speech with three seconds of context; whole-scene boundaries and camera setting remain unverified."
            c.execute('''INSERT INTO scene_links(workspace,scene_id,fingerprint,dataset_id,start_seconds,
                end_seconds,status,method,evidence,anchors,updated_at) VALUES(?,?,?,?,?,?,'proposed','audio_phrase_matches',?,?,?)''',
                (scene_alignment.workspace(store),scene['id'],fp,scene_alignment.dataset_id(),a,b,evidence,
                 json.dumps([(m['start']+m['end'])/2 for m in matches[:3]]),now()))
            added.append(scene['id'])
    return added


def attach(store,result):
    if not EVIDENCE.is_file():return result
    data=json.loads(EVIDENCE.read_text())
    if data['workspace']!=scene_alignment.workspace(store):return result
    scenes={s['id']:s for s in scene_alignment.scene_rows()}
    rows=result.get('items') if 'items' in result else [result]
    for row in rows:
        s=scenes.get(row['id'])
        if not s or data['scene_fingerprints'].get(str(s['id']))!=scene_alignment.fingerprint(s):continue
        matches=[m for m in data['matches'] if m['scene_id']==s['id']]
        row['audio_match_count']=len(matches)
        if 'items' not in result:row['audio_matches']=matches[:20]
    result['audio_alignment_summary']={'supported_scenes':data['supported_scenes'],'phrase_matches':len(data['matches'])}
    return result


def status():
    file=ROOT/'transcription_v1/progress.json'
    data=json.loads(file.read_text()) if file.is_file() else {'status':'not_started'}
    data['transcript_ready']=data.get('status')=='complete' and TRANSCRIPT.is_file()
    if EVIDENCE.is_file():
        e=json.loads(EVIDENCE.read_text());data.update(supported_scenes=e['supported_scenes'],phrase_matches=len(e['matches']))
    return data


def clip(start,end):
    try:a,b=float(start),float(end)
    except (TypeError,ValueError):raise ValueError('Choose a valid audio start and end time.') from None
    if not all(math.isfinite(t) for t in (a,b)) or a<0 or b<=a or b-a>30:raise ValueError('Choose an audio excerpt up to 30 seconds long.')
    with wave.open(str(ROOT/'film_16khz_mono.wav'),'rb') as source:
        rate=source.getframerate();duration=source.getnframes()/rate
        if b>duration:raise ValueError('Audio excerpt is outside the movie.')
        source.setpos(round(a*rate));pcm=source.readframes(round((b-a)*rate));params=source.getparams()
    out=io.BytesIO()
    with wave.open(out,'wb') as target:target.setparams(params);target.writeframes(pcm)
    return out.getvalue()


if __name__=='__main__':
    from database import Store
    store=Store();result=build(store)
    print(json.dumps({**{k:v for k,v in result.items() if k not in ('matches','scene_fingerprints','workspace')},
                      'new_candidate_scene_ids':add_unlinked_candidates(store)}))
