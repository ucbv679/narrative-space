import cv2,json
from pathlib import Path
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
n=json.loads((root/'work/yolo_crop_trial.json').read_text())
d=Path(cv2.data.haarcascades)
models=[cv2.CascadeClassifier(str(d/f)) for f in ['haarcascade_frontalface_default.xml','haarcascade_frontalface_alt2.xml']]
frames=root/'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames'
all_faces=[]
for row in n['records']:
 image=cv2.imread(str(frames/row['filename']))[n['top']:n['bottom']]
 gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
 gray=cv2.equalizeHist(gray)
 faces=[]
 for mi,m in enumerate(models):
  detected=m.detectMultiScale(gray,scaleFactor=1.07,minNeighbors=5,minSize=(50,50))
  for x,y,w,h in detected: faces.append({'box':[int(x),int(y)+n['top'],int(x+w),int(y+h)+n['top']],'model':mi})
 all_faces.append({'time_label':row['time_label'],'faces':faces})
 print(row['time_label'],faces,flush=True)
(root/'work/face_trial.json').write_text(json.dumps(all_faces))
