from pathlib import Path
import json,shutil,base64,contextlib,io
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/english_notebook_package.json').read_text());stage=Path(cfg['stage']);dest=Path(cfg['destination'])
# Run only translated plotting cells against the existing data; no extraction or inference.
p=stage/'04_Visual_Analysis_and_Review_525_Frames_EN.ipynb';n=json.loads(p.read_text())
s=''.join(n['cells'][6]['source']).replace(str(dest),str(stage))
with contextlib.redirect_stdout(io.StringIO()):exec(compile(s,str(p),'exec'),{})
english_timeline=stage/'generated_outputs/visual_analysis/full_visual_timeline_and_coframes_EN.png'
shutil.copyfile(english_timeline,stage/'assets/full_visual_timeline_and_coframes_EN.png')
n['cells'][2]['outputs']=[{'output_type':'display_data','metadata':{},'data':{'image/png':base64.b64encode(english_timeline.read_bytes()).decode(),'text/plain':['Character presence timeline and sampled co-presence: English edition']}}]
p.write_text(json.dumps(n,ensure_ascii=False,indent=1))
p=stage/'05_Character_Line_Field_Study_01_EN.ipynb';n=json.loads(p.read_text())
s=''.join(n['cells'][1]['source']).replace(str(dest),str(stage))
ns={}
with contextlib.redirect_stdout(io.StringIO()):exec(compile(s,str(p),'exec'),ns)
for filename in ['character_line_field_study_01_EN.png','character_line_field_study_01_EN.svg']:
 shutil.copyfile(ns['RUN']/filename,stage/'assets'/filename)
n['cells'][2]['outputs']=[{'output_type':'display_data','metadata':{},'data':{'image/png':base64.b64encode((stage/'assets/character_line_field_study_01_EN.png').read_bytes()).decode(),'text/plain':['Character Line Field: Study 01, English edition']}}]
p.write_text(json.dumps(n,ensure_ascii=False,indent=1))
print('Regenerated both English figures and embedded them in the notebooks.')
