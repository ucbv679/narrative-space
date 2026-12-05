import cv2,csv,numpy as np
from pathlib import Path
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
frames=root/'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames'
idx=list(csv.DictReader((frames.parent/'frames_index.csv').open(encoding='utf-8-sig')))
times=[360,406,634,680,770,1180]
sheet=np.full((3*400,2*960,3),245,np.uint8)
for i,t in enumerate(times):
 row=next(r for r in idx if float(r['requested_seconds'])==t)
 im=cv2.imread(row['image_path'])[190:889]
 for x in range(0,1920,240):
  cv2.line(im,(x,0),(x,698),(120,120,120),1)
  cv2.putText(im,str(x),(x+4,28),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,240,240),2)
 thumb=cv2.resize(im,(960,350))
 x=(i%2)*960;y=(i//2)*400
 sheet[y:y+350,x:x+960]=thumb
 cv2.putText(sheet,f'{t//60:02d}:{t%60:02d} | original crop y=190..889',(x+10,y+385),cv2.FONT_HERSHEY_SIMPLEX,.8,(0,0,0),2)
cv2.imwrite(str(root/'work/role_inspection.jpg'),sheet)
