from pathlib import Path
import json,csv,cv2
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
RUN=Path(json.loads((ROOT/'work/full_movie_run.json').read_text())['run_dir'])
records=[json.loads(x) for x in (RUN/'role_proposals.jsonl').read_text().splitlines()]
presence=list(csv.DictReader((RUN/'frame_presence_visual_review.csv').open(encoding='utf-8-sig')))
boxes=list(csv.DictReader((RUN/'boxes.csv').open(encoding='utf-8-sig')))
queue=list(csv.DictReader((RUN/'review_queue.csv').open(encoding='utf-8-sig')))
assert len(records)==len(presence)==525
assert [int(r['time_seconds']) for r in presence]==list(range(270,1320,2))
assert len({r['filename'] for r in records})==525
byfile={r['filename']:r for r in presence}
for index,r in enumerate(records):
 im=cv2.imread(str(RUN/'annotated'/r['filename']))
 assert im is not None and im.shape[:2]==(1080,1920),r['filename']
 p=byfile[r['filename']]
 assert int(p['box_roles_fully_reviewed'])==int(r['manual_reference'])
 assert (RUN/p['evidence_contact_sheet']).is_file()
 assert int(p['cell_in_sheet'])==index%36+1
 for item in r['items']:
  assert item['role'] in ['A','B','C','D','U']
  x1,y1,x2,y2=item['box'];assert 0<=x1<x2<=1920 and 190<=y1<y2<=889
assert len(queue)==525-sum(r['manual_reference'] for r in records)==471
assert len(list((RUN/'contact_sheets').glob('page_*.jpg')))==15
assert len(boxes)==sum(len(r['items']) for r in records)
coframes=list(csv.DictReader((RUN/'visually_observed_coframes.csv').open(encoding='utf-8-sig')))
evidence=list(csv.DictReader((RUN/'visually_observed_coframe_evidence.csv').open(encoding='utf-8-sig')))
for e in evidence:
 p=byfile[e['filename']]
 assert p[e['role_1']+'_observed']=='1' and p[e['role_2']+'_observed']=='1'
 assert p['time_label']==e['time_label']
for e in coframes:
 assert sum(r['role_1']==e['role_1'] and r['role_2']==e['role_2'] for r in evidence)==int(e['observed_coframes_lower_bound'])
print('Verified 525 full-resolution frames, 15 overview pages, 525 presence records, 54 box-reviewed frames and 471 queued frames.')
print('Verified box coordinates, sample times, contact sheets and co-presence evidence.')
# Verify that the notebook data-loading cell runs in the workshop kernel.
n=json.loads((RUN/'\u516b\u6076\u4eba_525\u5e27\u89c6\u89c9\u5206\u6790\u4e0e\u590d\u6838.ipynb').read_text())
exec(''.join(n['cells'][1]['source']),{})
