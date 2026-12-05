from pathlib import Path
import json,base64,xml.etree.ElementTree as ET
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((ROOT/'work/character_line_field_result.json').read_text());out=Path(r['run_dir'])
intro='''# Character Line Field: Study 01

Use the 525-frame visual records for The Hateful Eight, 04:30–22:00, to explore an abstract line drawing inspired by Workshop Exercise A2.

- Each character has one black main curve, labelled A, B, C or D at its end.
- More appearances in sampled frames produce a longer, thicker main line with a larger curvature parameter.
- Thin grey links represent co-presence. A thicker link means more shared sample frames. Pairs without recorded co-presence are not linked.
- Counts are lower bounds for identifiable characters: A ≥254, B ≥274, C ≥220 and D ≥54 frames.
- Position, orientation and bending are determined by the drawing rules and fixed random seed 22. They do not encode chronology, emotion, conflict intensity or real spatial distance. A visual crossing of curves does not itself represent an event.

PNG is provided for preview. SVG is a scalable vector drawing with text converted to paths for editing in software such as Illustrator. Parameter tables and code accompany the original drawing. Changing the random seed changes the composition without changing the underlying counts.

> English edition: explanations, code comments, messages and chart labels have been translated. Existing source-data and model paths are retained. Original film images and burned-in subtitles are unchanged. New exports go to `generated_outputs` in this package. Saved results are preserved; the extraction and detection workflows were not rerun for translation.
'''
(out/'\u7ed8\u56fe\u8bf4\u660e.md').write_text(intro)
source=(ROOT/'work/draw_character_line_field.py').read_text()
(out/'draw_character_line_field.py').write_text(source)
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'display_name':'Python 3.12 (Workshop 2)','language':'python','name':'workshop2-py312'},'language_info':{'name':'python','version':'3.12.10'}},'cells':[
{'id':'intro','cell_type':'markdown','metadata':{},'source':intro.splitlines(True)},
{'id':'draw','cell_type':'code','metadata':{},'execution_count':1,'source':source.splitlines(True),'outputs':[{'output_type':'stream','name':'stdout','text':(ROOT/'work/draw_character_line_field.log').read_text().splitlines(True)}]},
{'id':'preview','cell_type':'code','metadata':{},'execution_count':2,'source':['from IPython.display import display, Image\n','display(Image(filename=str(RUN / "\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.png")))\n'],'outputs':[{'output_type':'display_data','metadata':{},'data':{'image/png':base64.b64encode((out/'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.png').read_bytes()).decode(),'text/plain':['\u4eba\u7269\u7ebf\u6761\u56fe · \u8bd5\u4f5c01']}}]}
]}
(out/'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=1))
ET.parse(out/'\u4eba\u7269\u7ebf\u6761\u56fe_\u8bd5\u4f5c01.svg')
assert len(r['parameters'])==4 and len(r['links'])==4
params=sorted(r['parameters'],key=lambda p:p['observed_frames_lower_bound'])
assert all(a['line_width_points']<b['line_width_points'] and a['target_arc_length_composition_units']<b['target_arc_length_composition_units'] for a,b in zip(params,params[1:]))
print('Verified four character curves, four co-presence links and a valid SVG.')
print(out)
