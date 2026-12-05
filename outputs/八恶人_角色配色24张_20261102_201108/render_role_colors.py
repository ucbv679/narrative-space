"""Render explicitly reviewed fictional-role labels; does not infer identity automatically."""
from pathlib import Path
from datetime import datetime
import json,csv,math
import cv2,numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
ROLE_MAP=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_20261102_201108/role_map.json')  # This may be changed to role_map.json in the result directory.
meta=json.loads(ROLE_MAP.read_text())
RUN=ROOT/'outputs'/('\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
IMAGE_DIR=RUN/'annotated'
IMAGE_DIR.mkdir(parents=True)
(RUN/'role_map.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
roles=meta['roles']
colors={k:tuple(reversed(v['color_rgb'])) for k,v in roles.items()}

def dashed(canvas,p1,p2,color,thickness=3,dash=16):
    x1,y1=p1;x2,y2=p2
    for start in range(x1,x2,dash*2):
        end=min(start+dash,x2)
        cv2.line(canvas,(start,y1),(end,y1),color,thickness)
        cv2.line(canvas,(start,y2),(end,y2),color,thickness)
    for start in range(y1,y2,dash*2):
        end=min(start+dash,y2)
        cv2.line(canvas,(x1,start),(x1,end),color,thickness)
        cv2.line(canvas,(x2,start),(x2,end),color,thickness)


def stamp(canvas,text,pos,color,size=1):
    cv2.putText(canvas,text,pos,cv2.FONT_HERSHEY_SIMPLEX,size,(0,0,0),6,cv2.LINE_AA)
    cv2.putText(canvas,text,pos,cv2.FONT_HERSHEY_SIMPLEX,size,color,2,cv2.LINE_AA)

annotations=[];frame_rows=[];thumbnails=[];known_counts={k:0 for k in roles if k!='U'}
for frame in meta['frames']:
    image=cv2.imread(str(Path(meta['source_frames'])/frame['filename']))
    if image is None:raise RuntimeError(frame['filename'])
    for i,a in enumerate(frame['annotations']):
        k=a['role'];color=colors[k]
        x1,y1,x2,y2=map(round,a['box'])
        manual=a['box_source'].startswith('manual')
        if manual or k=='U':dashed(image,(x1,y1),(x2,y2),color)
        else:cv2.rectangle(image,(x1,y1),(x2,y2),color,4)
        text=('?' if k=='U' else k)+(' *' if manual else '')
        if a['box_source']=='yolo_low_confidence_visually_confirmed':text+=' reviewed'
        stamp(image,text,(max(4,x1+4),min(880,max(220,y1+34))),color,1.05)
        annotations.append({'filename':frame['filename'],'time_seconds':frame['time_seconds'],'time_label':frame['time_label'],'role_id':k,'role_description':roles[k]['description'],'color_rgb':json.dumps(roles[k]['color_rgb']),'x1':a['box'][0],'y1':a['box'][1],'x2':a['box'][2],'y2':a['box'][3],'box_source':a['box_source'],'detection_confidence':a['detection_confidence'],'reference':a['reference'],'role_source':a['role_source'],'note':a['note']})
    stamp(image,f"{frame['time_label']} | MANUAL ROLE LABELS",(25,48),(255,255,255),1)
    stamp(image,'Dashed * = manually added box | grey ? = unconfirmed',(25,95),(220,220,220),.75)
    for j,(k,role) in enumerate(roles.items()):
        x=25+j*380
        cv2.rectangle(image,(x,130),(x+25,155),colors[k],-1)
        stamp(image,role['legend'].split('|')[0].strip(),(x+40,155),colors[k],.9)
    out=IMAGE_DIR/frame['filename']
    assert cv2.imwrite(str(out),image,[cv2.IMWRITE_JPEG_QUALITY,94])
    present=sorted({a['role'] for a in frame['annotations'] if a['role']!='U'})
    for k in present:known_counts[k]+=1
    unknown=sum(a['role']=='U' for a in frame['annotations'])
    frame_rows.append({'filename':frame['filename'],'time_seconds':frame['time_seconds'],'time_label':frame['time_label'],'assigned_roles':';'.join(present),'assigned_role_count':len(present),'unconfirmed_regions':unknown,'annotated_path':str(out)})
    crop=cv2.resize(image[190:889],(640,233))
    tile=np.full((280,640,3),32,np.uint8);tile[:233]=crop
    cv2.putText(tile,frame['time_label'],(8,263),cv2.FONT_HERSHEY_SIMPLEX,.65,(245,245,245),1,cv2.LINE_AA)
    for j,k in enumerate(present):
        cv2.putText(tile,k,(125+55*j,265),cv2.FONT_HERSHEY_SIMPLEX,.8,colors[k],2,cv2.LINE_AA)
    if unknown:cv2.putText(tile,f'? x{unknown}',(500,263),cv2.FONT_HERSHEY_SIMPLEX,.6,colors['U'],1,cv2.LINE_AA)
    thumbnails.append(tile)

sheet=np.full((100+8*280,1920,3),22,np.uint8)
stamp(sheet,'SAME ROLE = SAME COLOR | MANUAL ANNOTATION',(25,38),(255,255,255),.9)
for j,(k,role) in enumerate(roles.items()):
    cv2.rectangle(sheet,(25+j*380,59),(47+j*380,81),colors[k],-1)
    cv2.putText(sheet,role['legend'],(57+j*380,78),cv2.FONT_HERSHEY_SIMPLEX,.45,colors[k],1,cv2.LINE_AA)
for i,tile in enumerate(thumbnails):
    y=100+(i//3)*280;x=(i%3)*640;sheet[y:y+280,x:x+640]=tile
PREVIEW=RUN/'role_color_preview.jpg'
assert cv2.imwrite(str(PREVIEW),sheet,[cv2.IMWRITE_JPEG_QUALITY,94])
for name,rows in [('role_annotations.csv',annotations),('frame_roles.csv',frame_rows),('correction_audit.csv',meta['audit'])]:
    with (RUN/name).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
summary={'run_dir':str(RUN),'preview':str(PREVIEW),'sample_count':len(frame_rows),'annotations':len(annotations),'sample_frames_by_role':known_counts,'unconfirmed_regions':sum(r['unconfirmed_regions'] for r in frame_rows),'method':'manual costume and scene-context annotation; no automatic role identification; manually added approximate boxes recorded separately'}
(RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
(ROOT/'work/role_color_result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
