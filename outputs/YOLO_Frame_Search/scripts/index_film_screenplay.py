"""Index PDF text lines and align unique dialogue phrases to the local transcript."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from screenplay import heading, page_lines

SPEAKER=re.compile(r"^[A-Z][A-Z0-9 .’'\-]{0,31}(?:\s*\([A-Z .’'\-]+\))?$")
NG=5

def tokens(text):
    text=unicodedata.normalize('NFKC',text).lower().replace('’',"'")
    return re.findall("[a-z0-9]+(?:'[a-z]+)?",text)

def screenplay(pages, *, compact=False):
    heading_max, speaker_min, speaker_max, dialogue_min, dialogue_max, action_max = (
        (.14, .224, .29, .147, .222, .14) if compact else (.27, .34, .60, .25, .46, .24)
    )
    scenes,turns=[],[]
    active=None
    for page in pages:
        for row in page_lines(page):
            text,x=row['text'],row['x']
            slug=heading(text) if x < heading_max else None
            if slug:
                active=None
                scenes.append({'id':len(scenes)+1,'heading':slug,'page':page['page'],
                               'speakers':[]})
            elif scenes and speaker_min <= x <= speaker_max and SPEAKER.fullmatch(text) and not text.startswith(('CONTINUED','OMITTED')):
                name=re.sub(r'\s*\(.*\)$','',text).strip()
                if name not in scenes[-1]['speakers']:
                    scenes[-1]['speakers'].append(name)
                active={'name':name,'words':[],'scene':scenes[-1]['id']}
                turns.append(active)
            elif active and dialogue_min <= x < dialogue_max and not text.startswith('('):
                active['words'].extend(tokens(text))
            elif x < action_max:
                active=None
    return scenes,turns

def align(scenes,turns,transcript):
    phrases=defaultdict(set)
    for turn in turns:
        w=turn['words']
        for i in range(len(w)-NG+1):
            phrases[tuple(w[i:i+NG])].add((turn['scene'],turn['name']))
    timed=[]
    for segment in transcript:
        for w in segment.get('words',[]):
            for token in tokens(w['word']):
                timed.append((token,w['start'],w['end'],w.get('probability',1.0)))
    timed.sort(key=lambda w:w[1])
    matches=[]
    for i in range(len(timed)-NG+1):
        phrase=timed[i:i+NG]
        if phrase[-1][2]-phrase[0][1]>6 or sum(w[3] for w in phrase)/NG<.65:
            continue
        possible=phrases.get(tuple(w[0] for w in phrase),())
        if len(possible)!=1:
            continue
        scene_id,name=next(iter(possible))
        t=round(phrase[0][1],2)
        if any(m['scene']==scene_id and m['speaker']==name and t-m['time']<10 for m in matches[-10:]):
            continue
        scene=scenes[scene_id-1]
        matches.append(dict(time=t,scene=scene_id,heading=scene['heading'],page=scene.get('page'),speaker=name,
                            candidate_roles=scene['speakers'],words=NG))
    # Repeated dialogue (for example, the baseline interview) can match a
    # distant page. Keep the longest sequence consistent with screenplay order.
    scores=[1]*len(matches)
    parent=[-1]*len(matches)
    for i,hit in enumerate(matches):
        for j in range(i):
            if matches[j]['scene']<=hit['scene'] and scores[j]+1>scores[i]:
                scores[i]=scores[j]+1
                parent[i]=j
    ordered=[]
    i=max(range(len(matches)),key=scores.__getitem__,default=-1)
    while i>=0:
        ordered.append(matches[i])
        i=parent[i]
    return list(reversed(ordered))

CUE = re.compile(r'(\d\d):(\d\d):(\d\d),(\d{3})')


def read_subtitles(path):
    for block in re.split(r'\n\s*\n', path.read_text(encoding='utf-8-sig').strip()):
        lines = block.splitlines()
        if len(lines) < 3 or '-->' not in lines[1]:
            continue
        times = [int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000 for h,m,s,ms in CUE.findall(lines[1])]
        if len(times) != 2:
            continue
        text = re.sub(r'<[^>]+>|\[[^\]]*\]|\([^)]*\)', '', ' '.join(lines[2:]))
        # The matcher's timestamp is the cue start. SRT gives no word timestamps.
        yield {'words': [{'word': word, 'start': times[0], 'end': times[1]} for word in tokens(text)]}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--transcript', default='transcript-pilot')
    source.add_argument('--subtitles', type=Path, help='Use timed English SRT subtitles.')
    parser.add_argument('--compact-layout', action='store_true', help='Use the narrower dialogue columns in this PDF.')
    args=parser.parse_args()
    root=args.folder
    pages=json.loads((root/'screenplay-lines.json').read_text())
    scenes,turns=screenplay(pages, compact=args.compact_layout)
    transcript=root/args.transcript/'transcript.json'
    segments = ()
    if args.subtitles:
        segments = read_subtitles(args.subtitles)
    elif transcript.exists():
        segments = json.loads(transcript.read_text())['segments']
    matches = align(scenes, turns, segments)
    scope_path = root/'frame-scope.json'
    if scope_path.is_file():
        scope = json.loads(scope_path.read_text())
        start, stop = scope.get('start_at', 0), scope.get('stop_before')
        matches = [match for match in matches
                   if match['time'] >= start and (stop is None or match['time'] < stop)]
    data=dict(pages=len(pages),scenes=scenes,anchors=matches,
              speakers=sorted({name for scene in scenes for name in scene['speakers']}))
    if args.subtitles:
        data['alignment_source'] = 'Embedded English subtitles'
    tmp=root/'screenplay-index.new'
    tmp.write_text(json.dumps(data,ensure_ascii=False)+'\n')
    tmp.replace(root/'screenplay-index.json')
    from database import Store
    from index_screenplay_places import sync_project_locations
    if (locations := sync_project_locations(Store(), root)) is not None:
        print('Published screenplay locations:', locations)
    print(len(pages),'pages',len(scenes),'scenes',len(data['speakers']),'speaker labels',len(matches),'candidate anchors')
    for hit in matches[:12]:
        print(hit['time'],hit['speaker'],hit['heading'],hit['candidate_roles'])
