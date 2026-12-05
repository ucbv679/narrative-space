import csv,json,math
from pathlib import Path
import cv2
import numpy as np
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
r=json.loads((root/'work/frame_run_0430_2200.json').read_text())
rows=list(csv.DictReader(open(r['csv'],encoding='utf-8-sig')))
assert len(rows)==525,len(rows)
max_error=0
for i,row in enumerate(rows):
 im=cv2.imread(row['image_path'])
 assert im is not None and im.shape[:2]==(1080,1920)
 assert float(row['requested_seconds'])==270+i*2
 error=abs(float(row['actual_seconds'])-(270+i*2))
 assert error < .1,(i,error)
 max_error=max(max_error,error)
indices=np.linspace(0,len(rows)-1,36,dtype=int)
sheet=np.full((6*160,6*256,3),245,dtype=np.uint8)
for k,index in enumerate(indices):
 row=rows[index]
 image=cv2.imread(row['image_path'])
 thumb=cv2.resize(image,(256,144))
 x=(k%6)*256;y=(k//6)*160
 sheet[y:y+144,x:x+256]=thumb
 seconds=int(float(row['requested_seconds']))
 cv2.putText(sheet,f'{seconds//60:02d}:{seconds%60:02d}',(x+5,y+157),cv2.FONT_HERSHEY_SIMPLEX,.4,(0,0,0),1,cv2.LINE_AA)
preview=Path(r['run_dir'])/'preview_36.jpg'
assert cv2.imwrite(str(preview),sheet)
print(json.dumps({'count':len(rows),'max_time_error_seconds':max_error,'run_dir':r['run_dir'],'preview':str(preview),'notebook':str(root/'outputs/\u7535\u5f71\u62bd\u5e27_\u516b\u6076\u4eba_04\u520630\u79d2\u81f322\u5206\u949f.ipynb')},ensure_ascii=False))
