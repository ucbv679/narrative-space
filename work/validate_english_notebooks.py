from pathlib import Path
import json,re,hashlib,base64,io
from PIL import Image
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/english_notebook_package.json').read_text());stage=Path(cfg['stage']);dest=Path(cfg['destination'])
print('Destination already exists:',dest.exists())
assert not dest.exists(),'Destination exists; do not overwrite.'
assert len(list(stage.glob('*.ipynb')))==5
files=[]
for item in cfg['manifest']:
 p=stage/item['english_notebook'];n=json.loads(p.read_text());original=json.loads(Path(item['source']).read_text())
 assert len(n['cells'])==len(original['cells'])
 for i,c in enumerate(n['cells']):
  source=''.join(c['source'])
  if c['cell_type']=='code':
   compile(source,str(p),'exec')
   # Chinese source paths are deliberately preserved. No Chinese prose should remain.
   for line in source.splitlines():
    if re.search('[\u4e00-\u9fff]',line):
     assert ('/Users/' in line or 'outputs/' in line), (p.name,i,line)
  else:assert not re.search('[\u4e00-\u9fff]',source),(p.name,i)
  for o in c.get('outputs',[]):
   for mime,data in o.get('data',{}).items():
    if mime in ['image/png','image/jpeg']:
     if isinstance(data,list):data=''.join(data)
     im=Image.open(io.BytesIO(base64.b64decode(data)));im.verify()
 # Translation must not execute or modify the source notebooks.
 files.append({'file':p.name,'bytes':p.stat().st_size,'source_sha256':hashlib.sha256(Path(item['source']).read_bytes()).hexdigest(),'english_sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(stage/'validation_report.json').write_text(json.dumps({'notebook_count':5,'source_cells_preserved':True,'all_python_cells_compile':True,'embedded_images_valid':True,'files':files},indent=2))
print('Validated five notebooks: cell counts, Python syntax, English prose and embedded images.')
print('Package size:',round(sum(f.stat().st_size for f in stage.rglob('*') if f.is_file())/1e6,2),'MB')
