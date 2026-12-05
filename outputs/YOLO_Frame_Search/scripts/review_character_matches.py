"""Contact sheets pairing independent reference crops with proposed identities."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP))
from database import Store, time_label
OUT=APP/'data/character_matching'
rows={r['id']:r for r in json.loads((OUT/'snapshot.json').read_text())}
proposals=json.loads((OUT/'proposals.json').read_text())
store=Store()
with store.connect() as c:definitions=store.role_definitions(c)
tile_w,tile_h=190,235


def tile(detection_id,label):
    row=rows[detection_id]
    im=cv2.imread(row['image_path'])
    x1=max(0,round(row['x1']));x2=min(row['width'],round(row['x2']))
    y1=max(row['active_top'],round(row['y1']));y2=min(row['active_bottom'],round(row['y2']))
    roi=im[y1:y2,x1:x2]
    panel=np.full((tile_h,tile_w,3),235,np.uint8)
    ratio=min((tile_w-8)/roi.shape[1],(tile_h-48)/roi.shape[0])
    crop=cv2.resize(roi,(max(1,round(roi.shape[1]*ratio)),max(1,round(roi.shape[0]*ratio))))
    y=40;x=(tile_w-crop.shape[1])//2
    panel[y:y+crop.shape[0],x:x+crop.shape[1]]=crop
    for i,text in enumerate(label.split('\n')):
        cv2.putText(panel,text,(5,15+i*17),cv2.FONT_HERSHEY_SIMPLEX,.38,(25,25,25),1,cv2.LINE_AA)
    return panel


reviewed=[]
for role in sorted({p['role'] for p in proposals}):
    items=sorted([p for p in proposals if p['role']==role],key=lambda p:p['similarity'])
    indices=sorted(set([0,len(items)//4,len(items)//2,3*len(items)//4,len(items)-1]))
    selected=[items[i] for i in indices]
    reference=selected[len(selected)//2]['reference_id']
    panels=[tile(reference,f"{role}: {definitions[role]['name']}\nREFERENCE {time_label(rows[reference]['time_seconds'])}")]
    for p in selected:
        panels.append(tile(p['detection_id'],f"#{p['detection_id']} {time_label(p['time_seconds'])}\nsim {p['similarity']:.3f} gap {p['margin']:.3f}"))
    while len(panels)<6:panels.append(np.full((tile_h,tile_w,3),235,np.uint8))
    reviewed.append(np.hstack(panels))
for page in range(0,len(reviewed),4):
    cv2.imwrite(str(OUT/f'review_{page//4+1}.jpg'),np.vstack(reviewed[page:page+4]))
print('Review pages:',(len(reviewed)+3)//4)
