from pathlib import Path
import json,csv,base64
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((root/'work/role_color_result.json').read_text());out=Path(r['run_dir'])
m=json.loads((out/'role_map.json').read_text())
intro='''# The Hateful Eight: Consistent Character Colours on 24 Frames

The 24 pilot frames have been assigned character labels by visual review, using costume, position and neighbouring-shot context. This does not use automatic face recognition or implement automatic tracking across shots. Temporary character IDs are A–D; descriptions and colours can be edited in `role_map.json`.

| ID | Box colour | Visual cues |
|---|---|---|
| A | Blue | Dark brimmed hat and dark military coat or cape |
| B | Orange | Grey fur hat, beard and heavy fur coat |
| C | Magenta | Dark fur hat and dark coat in the carriage scenes |
| D | Green | Driver with a brimmed hat, scarf and green coat |
| ? | Grey | The figure or identity is uncertain; the region may also be a false detection |

Each character keeps the same colour across these 24 frames. Colour represents character identity rather than detection confidence. Grey regions are excluded from counts of assigned characters.

## Visual Annotation Versus Automatic Detection

- All character assignments were made from costume and scene context; the original detector only detects the `person` class.
- Solid boxes mostly reuse YOLO positions. Dashed boxes marked `*` are approximate visible extents added or split during visual review.
- Grey dashed boxes retain uncertain regions; they do not confirm that a person is present.
- At 18:10, a low-score person candidate was visually confirmed, labelled A and marked `reviewed`.
- At 06:00, a horse false positive was removed and a foreground driver seen from behind was added. At 06:46, duplicate driver boxes and a horse detail were removed, and the nearby caped figure was added.
- Occluded people were added at 10:34 and 11:20. At 12:50, a merged box on the left was split into B and C.
- A wall false positive was removed at 13:36. At 19:40, the main characters were separated from an uncertain body on the ground; uncertain ground-level and distant regions remain grey.
- At 20:26, the identity of an occluded background figure was left unassigned and grey.

These corrections apply only to this set of 24 frames. They do not mean that the model has learned these characters and are not a new accuracy estimate. Original detections remain in the earlier result directory. Changes can be reviewed in `correction_audit.csv` and `role_map.json`.

## Files

- `role_color_preview.jpg`: an overview of all 24 colour-coded frames.
- `annotated/`: 24 images at 1920×1080, retaining the original subtitles.
- `role_annotations.csv`: each box, assigned character, colour, coordinates, source and review note.
- `frame_roles.csv`: assigned characters and uncertain-region counts for each frame.
- `role_presence_matrix.csv`: sampled character presence for subsequent co-presence diagrams.
- `role_map.json`: editable assignments, colours and boxes.
- `03_Character_Colours_24_Frames_EN.ipynb`: redraw the annotations using the existing Python 3.12 (Workshop 2) kernel.

Assigned characters appear in 15 sample frames for A, 13 for B, 11 for C and four for D. These are counts within the 24 samples and cannot be converted directly into precise screen time. Four grey regions remain unconfirmed.

> English edition: explanations, code comments, messages and chart labels have been translated. Existing source-data and model paths are retained. Original film images and burned-in subtitles are unchanged. New exports go to `generated_outputs` in this package. Saved results are preserved; the extraction and detection workflows were not rerun for translation.
'''
(out/'\u914d\u8272\u8bf4\u660e.md').write_text(intro)
# Render the export from editable saved annotations.
source=(root/'work/render_role_colors.py').read_text()
source=source.replace("ROLE_MAP=ROOT/'work/role_map.json'",'ROLE_MAP=Path('+repr(str(out/'role_map.json'))+')')
(out/'render_role_colors.py').write_text(source)
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
{'id':'draw','cell_type':'code','metadata':{},'execution_count':1,'source':source.splitlines(True),'outputs':[{'output_type':'stream','name':'stdout','text':(root/'work/role_color.log').read_text().splitlines(True)}]},
{'id':'preview','cell_type':'code','metadata':{},'execution_count':2,'source':['from IPython.display import display, Image\n','display(Image(filename=str(PREVIEW)))\n'],'outputs':[{'output_type':'display_data','metadata':{},'data':{'image/jpeg':base64.b64encode((out/'role_color_preview.jpg').read_bytes()).decode(),'text/plain':['Character colour overview for 24 frames']}}]}
]}
(out/'\u89d2\u8272\u914d\u8272_24\u5f20.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1))
with (out/'role_presence_matrix.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['filename','time_seconds','time_label','A','B','C','D','unconfirmed_regions'])
 for frame in m['frames']:
  present={a['role'] for a in frame['annotations']}
  w.writerow([frame['filename'],frame['time_seconds'],frame['time_label'],*[int(k in present) for k in ['A','B','C','D']],sum(a['role']=='U' for a in frame['annotations'])])
print(out)
