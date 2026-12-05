import json,io,contextlib,base64
from pathlib import Path
p=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/\u7535\u5f71\u62bd\u5e27_\u516b\u6076\u4eba_04\u520630\u79d2\u81f322\u5206\u949f.ipynb')
n=json.loads(p.read_text())
ns={}
count=0
for c in n['cells']:
 if c['cell_type']!='code': continue
 count+=1
 c['execution_count']=count
 if count<=2:
  log=io.StringIO()
  with contextlib.redirect_stdout(log):
   exec(compile(''.join(c['source']),str(p),'exec'),ns)
  output=log.getvalue()
  print(output,flush=True)
  c['outputs']=[{'output_type':'stream','name':'stdout','text':output.splitlines(True)}]
 else:
  c['outputs']=[{'output_type':'display_data','metadata':{},'data':{'image/jpeg':base64.b64encode(ns['CONTACT_SHEET'].read_bytes()).decode(),'text/plain':['Extracted-frame contact sheet']}}]
 p.write_text(json.dumps(n,ensure_ascii=False,indent=1))
Path('work/frame_run_0430_2200.json').write_text(json.dumps({'run_dir':str(ns['RUN_DIR']),'frames_dir':str(ns['FRAMES_DIR']),'contact_sheet':str(ns['CONTACT_SHEET']),'csv':str(ns['CSV_PATH']),'count':len(ns['rows'])},ensure_ascii=False))
print('Saved notebook with run output:',p)
