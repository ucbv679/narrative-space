from pathlib import Path
import json,re,base64
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/english_notebook_package.json').read_text());stage=Path(cfg['stage'])
for p in stage.glob('*.ipynb'):
 n=json.loads(p.read_text())
 for c in n['cells']:
  if c['cell_type']=='code':
   s=''.join(c['source']).replace('"\u5e27"','"frames"').replace('Record recognisable roles using frame and shot context. Individual box positions require separate review.','Visual and shot-context records show at least the identifiable characters; box locations require separate review.')
   for a,b in [("(ROOT/'work/yolo_refine_result.json')","(EXPORT_ROOT/'yolo_refine_result_EN.json')"),("(ROOT/'work/role_color_result.json')","(EXPORT_ROOT/'role_color_result_EN.json')"),("(ROOT/'work/character_line_field_result.json')","(EXPORT_ROOT/'character_line_field_result_EN.json')")]:s=s.replace(a,b)
   c['source']=s.splitlines(True)
   for o in c.get('outputs',[]):
    if o.get('output_type')=='stream':
     text=''.join(o.get('text',[]));text=re.sub(r'(\d+) \u5e27',r'\1 frames',text);o['text']=text.splitlines(True)
 p.write_text(json.dumps(n,ensure_ascii=False,indent=1))
print('English source text finalised.')
