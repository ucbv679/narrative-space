from pathlib import Path
import json,cv2,numpy as np
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((root/'work/full_movie_run.json').read_text());run=Path(cfg['run_dir']);frames=Path(cfg['frames_dir'])
records=[json.loads(x) for x in (run/'role_proposals.jsonl').read_text().splitlines()]
times=[514,536,582,648,670,692,782,848,916,938,982,1028,1072,1138,1184,1206,1294]
selected=[r for r in records if r['time_seconds'] in times]
sheet=np.full((6*270,3*640,3),240,np.uint8)
for i,row in enumerate(selected):
 im=cv2.imread(str(frames/row['filename']))
 print(row['time_seconds'],row['filename'])
 for j,item in enumerate(row['items']):
  box=list(map(round,item['box']));x1,y1,x2,y2=box
  cv2.rectangle(im,(x1,y1),(x2,y2),(0,220,255),3)
  cv2.putText(im,str(j),(x1+5,max(220,y1+40)),cv2.FONT_HERSHEY_SIMPLEX,1.3,(0,0,0),7,cv2.LINE_AA)
  cv2.putText(im,str(j),(x1+5,max(220,y1+40)),cv2.FONT_HERSHEY_SIMPLEX,1.3,(0,240,255),3,cv2.LINE_AA)
  print(j,box,round(item.get('score') or 0,2))
 x=(i%3)*640;y=(i//3)*270
 sheet[y:y+233,x:x+640]=cv2.resize(im[190:889],(640,233))
 cv2.putText(sheet,f"{int(row['time_seconds'])//60:02d}:{int(row['time_seconds'])%60:02d}",(x+10,y+260),cv2.FONT_HERSHEY_SIMPLEX,.75,(0,0,0),2)
cv2.imwrite(str(root/'work/expanded_reference_inspection.jpg'),sheet)
