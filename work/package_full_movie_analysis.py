from pathlib import Path
import json,csv,base64,shutil
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])
summary=json.loads((RUN/'summary.json').read_text());scene=json.loads((RUN/'scene_review_summary.json').read_text())
records=[json.loads(x) for x in (RUN/'role_proposals.jsonl').read_text().splitlines()]
reviewed={r['filename'] for r in records if r['manual_reference']}
scene['box_level_manually_reviewed_frames']=len(reviewed)
(RUN/'scene_review_summary.json').write_text(json.dumps(scene,ensure_ascii=False,indent=2))
# Update frame-level review status for the 13 manually supplemented frames.
rows=list(csv.DictReader((RUN/'frame_presence_visual_review.csv').open(encoding='utf-8-sig')))
for row in rows:row['box_roles_fully_reviewed']=int(row['filename'] in reviewed)
with (RUN/'frame_presence_visual_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
rows2=list(csv.DictReader((RUN/'frame_role_matrix.csv').open(encoding='utf-8-sig')))
for row in rows2:row['frame_review_status']='box_roles_reviewed' if row['filename'] in reviewed else 'frame_presence_read_box_roles_pending'
with (RUN/'frame_role_matrix.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows2[0]));w.writeheader();w.writerows(rows2)
intro='''# The Hateful Eight, 04:30–22:00: Visual Analysis and Review of 525 Frames

This stage analyses images only. Dialogue and narrative-semantic analysis remain deferred, as requested. The original video is unchanged. Existing local YOLO and CLIP models were used without downloading new models.

## Current Status

- All 525 frames have been processed for detection, character proposals and contact-sheet reading. Sampling runs from 270 to 1318 seconds at two-second intervals.
- Frame-level character records cover all 525 frames. Costume, position and shot context are used to record at least the identifiable A–D characters.
- Another 123 frames contain distant, occluded or unidentified human regions; their identities have not been forced into a character category.
- **Box-to-character assignments have been reviewed in 54 frames**: the original 24, another 17 representative views, and 13 frames supplemented with approximate boxes after the model returned no candidates.
- **Boxes in the other 471 frames remain proposals.** Recording a character as present does not establish that every box is correctly located or coloured.

## Fixed Colours

| ID | Colour | Visual cues |
|---|---|---|
| A | Blue | Dark brimmed hat and dark military coat or cape |
| B | Orange | Grey fur hat, beard and fur coat |
| C | Magenta | Dark-fur-hat character; the hat is absent in some shots |
| D | Green | Driver with a brimmed hat, scarf and green coat |
| ? | Grey | The figure or identity is uncertain; it may also be a false detection |

Solid boxes indicate reviewed character assignments. Coloured dashed boxes with question marks retain proposed box-to-character matches. Grey boxes are uncertain regions. Some solid boxes are approximate visible extents added during review; their source is recorded in the tables. They are not model predictions or segmentation contours.

## Source of the Analysis Figures

`full_visual_timeline_and_coframes.png` is based on **frame-level visual character records for all 525 samples**, rather than directly summing automatic detection boxes.

Identifiable characters appear in at least 254 sampled frames for A, 274 for B, 220 for C and 54 for D. B–C share at least 165 frames, A–B at least 132, A–C at least 80 and A–D at least 33.

These are lower bounds on identifiable sampled co-presence. Occlusion and uncertain regions may lead to omissions; zero means only that no co-presence was recorded. These values are not independently validated model accuracy, cannot be converted directly into precise screen time, and do not establish cooperation, conflict or emotional relationships.

## Files to View First

- `overview_48.jpg`: 48 colour-coded frames sampled evenly across the interval.
- `contact_sheets/`: all 525 frames in chronological order, over 15 pages of up to 36 frames each.
- `annotated/`: all 525 frames with boxes at original resolution.
- `full_visual_timeline_and_coframes.png`: the full-interval character timeline and co-presence diagram.
- The review-page index in the original result directory links contact sheets and priority-review pages.
- `04_Visual_Analysis_and_Review_525_Frames_EN.ipynb`: open existing results, inspect data and regenerate analysis figures. It does not rerun the models by default.

## Audit Data

- `frame_presence_visual_review.csv`: at least the identifiable characters per frame, additional identity uncertainty, and the contact-sheet page and cell used as evidence.
- `visually_observed_coframes.csv` and `visually_observed_coframe_evidence.csv`: visual co-presence counts and time-stamped evidence.
- `boxes.csv`: box coordinates, assigned character, status, visual similarity and provenance. Similarity is not a probability of correct identity.
- `frame_role_matrix.csv`: reviewed box identities, proposed identities and frame-level observations are stored separately.
- `review_queue.csv`: 471 frames awaiting box-level review, including missing detections, unassigned identities and other issues.
- `manual_missing_box_additions.json`: approximate boxes added to 13 frames after zero model detections.
- `role_proposals_initial.jsonl` and `role_proposals_before_scene_review.jsonl`: earlier snapshots for comparison.
- `pipeline_scripts/`: scripts used in this analysis, dependent on the current workspace and existing local models.

Box-review status and frame-level visual reading are separate records. Coverage now extends beyond the initial 24 samples, but proposed boxes must not be used directly for precise person counts or position statistics.

> English edition: explanations, code comments, messages and chart labels have been translated. Existing source-data and model paths are retained. Original film images and burned-in subtitles are unchanged. New exports go to `generated_outputs` in this package. Saved results are preserved; the extraction and detection workflows were not rerun for translation.
'''
(RUN/'\u4f7f\u7528\u8bf4\u660e.md').write_text(intro)
index=['# 525-frame review index\n\n','[Full character timeline and co-presence diagram](full_visual_timeline_and_coframes.png) · [48-frame preview](overview_48.jpg)\n\n','## Browse by time\n\n']
for n in range(1,16):
 start=270+(n-1)*36*2;end=min(1318,start+70)
 index.append(f'- [Page {n:02d}: {start//60:02d}:{start%60:02d}–{end//60:02d}:{end%60:02d}](contact_sheets/page_{n:02d}.jpg)\n')
index+=['\n## Priority review\n\n','- [Priority review page 1](review_sheets/priority_01.jpg)\n','- [Priority review page 2](review_sheets/priority_02.jpg)\n','\n[Box review queue](review_queue.csv) · [Frame-level character records](frame_presence_visual_review.csv)\n']
(RUN/'\u590d\u6838\u603b\u89c8\u7d22\u5f15.md').write_text(''.join(index))
(RUN/'pipeline_scripts').mkdir(exist_ok=True)
for name in ['detect_all_movie_frames.py','calibrate_movie_roles.py','assign_all_movie_roles.py','enhance_movie_role_references.py','review_frame_presence.py','constrain_role_proposals_conservatively.py','add_visually_reviewed_missing_boxes.py','render_all_movie_roles.py','plot_full_movie_review.py']:
 shutil.copyfile(ROOT/'work'/name,RUN/'pipeline_scripts'/name)
# Bind the exported notebook directly to this result directory.
analysis=(ROOT/'work/plot_full_movie_review.py').read_text()
analysis=analysis.replace("cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])",'RUN=Path('+repr(str(RUN))+');cfg={"role_source":str(RUN/"expanded_role_map.json")}')
load='''from pathlib import Path\nimport json\nimport pandas as pd\nfrom IPython.display import display, Image\nRUN = Path('''+repr(str(RUN))+''')\nsummary = json.loads((RUN / "summary.json").read_text())\nscene_review = pd.read_csv(RUN / "frame_presence_visual_review.csv")\nbox_review_queue = pd.read_csv(RUN / "review_queue.csv")\nprint("Frame-level visual records:", len(scene_review), "frames")\nprint("Frames with reviewed box assignments:", summary["box_level_reviewed_frames"], "frames")\nprint("Frames awaiting box-level review:", len(box_review_queue), "frames")\n'''
def code(id,source,n,outputs):return {'id':id,'cell_type':'code','metadata':{},'source':source.splitlines(True),'execution_count':n,'outputs':outputs}
def img(file,mime):return [{'output_type':'display_data','metadata':{},'data':{mime:base64.b64encode((RUN/file).read_bytes()).decode(),'text/plain':[file]}}]
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
code('load',load,1,[{'output_type':'stream','name':'stdout','text':[f'Frame-level visual records: 525 frames\nFrames with reviewed box assignments: {len(reviewed)} frames\nFrames awaiting box-level review: {525-len(reviewed)} frames\n']}]),
code('timeline','display(Image(filename=str(RUN / "full_visual_timeline_and_coframes.png")))\n',2,img('full_visual_timeline_and_coframes.png','image/png')),
code('overview','display(Image(filename=str(RUN / "overview_48.jpg")))\n',3,img('overview_48.jpg','image/jpeg')),
code('queue','display(box_review_queue.head(20))\n',None,[]),
{'id':'regenerate-note','cell_type':'markdown','metadata':{},'source':['## Optional: regenerate the timeline and co-presence statistics\n\nThe cells redraw the charts from saved visual records.\n']},
code('regenerate',analysis,None,[])]}
(RUN/'\u516b\u6076\u4eba_525\u5e27\u89c6\u89c9\u5206\u6790\u4e0e\u590d\u6838.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1))
print(RUN)
print('Packaged documentation, the contact-sheet index, the notebook and pipeline scripts.')
