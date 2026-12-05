from pathlib import Path
import json,csv,math
from itertools import combinations
import cv2,numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir']);FRAMES=Path(cfg['frames_dir'])
meta=json.loads(Path(cfg['role_source']).read_text());roles=meta['roles'];colors={k:tuple(reversed(v['color_rgb'])) for k,v in roles.items()}
records=[json.loads(s) for s in (RUN/'role_proposals.jsonl').read_text().splitlines()]
assert len(records)==525
for sub in ['annotated','contact_sheets','review_sheets']:(RUN/sub).mkdir(exist_ok=True)

def label(image,text,point,color,size=.85):
 cv2.putText(image,text,point,cv2.FONT_HERSHEY_SIMPLEX,size,(0,0,0),5,cv2.LINE_AA)
 cv2.putText(image,text,point,cv2.FONT_HERSHEY_SIMPLEX,size,color,2,cv2.LINE_AA)

def dashed(image,box,color):
 x1,y1,x2,y2=map(round,box)
 for x in range(x1,x2,32):
  cv2.line(image,(x,y1),(min(x+16,x2),y1),color,3);cv2.line(image,(x,y2),(min(x+16,x2),y2),color,3)
 for y in range(y1,y2,32):
  cv2.line(image,(x1,y),(x1,min(y+16,y2)),color,3);cv2.line(image,(x2,y),(x2,min(y+16,y2)),color,3)

def sheet(tiles,path,columns=4):
 nrows=math.ceil(len(tiles)/columns);width=tiles[0].shape[1];height=tiles[0].shape[0]
 canvas=np.full((70+nrows*height,columns*width,3),28,np.uint8)
 label(canvas,'A blue | B orange | C magenta | D green | ? grey',(12,27),(240,240,240),.7)
 label(canvas,'SOLID = manually reviewed; DASHED = automatic proposal / uncertain',(12,56),(230,230,230),.65)
 for i,tile in enumerate(tiles):
  y=70+(i//columns)*height;x=(i%columns)*width;canvas[y:y+height,x:x+width]=tile
 assert cv2.imwrite(str(path),canvas,[cv2.IMWRITE_JPEG_QUALITY,91])

box_rows=[];frame_rows=[];tiles=[];review_frames=[]
for index,record in enumerate(records):
 image=cv2.imread(str(FRAMES/record['filename']))
 assert image is not None
 t=record['time_seconds'];time_label=f'{int(t)//60:02d}:{int(t)%60:02d}'
 confirmed=set();proposed=set();uncertain=0
 for j,item in enumerate(record['items']):
  role=item['role'];status=item['role_status'];color=colors[role]
  if status=='manual_reviewed' and role!='U':confirmed.add(role)
  elif status=='automatic_role_proposal':proposed.add(role)
  else:uncertain+=1
  x1,y1,x2,y2=map(round,item['box'])
  if status=='manual_reviewed' and role!='U':cv2.rectangle(image,(x1,y1),(x2,y2),color,4)
  else:dashed(image,item['box'],color)
  text=role if role!='U' else '?'
  if status=='automatic_role_proposal':text+='?'
  label(image,text,(max(4,x1+4),max(220,min(880,y1+34))),color,1)
  box_rows.append({'filename':record['filename'],'time_seconds':t,'item_index':j,'role_id':role,'status':status,'suggested_role':item.get('suggested_role',''),'yolo_confidence':item.get('score'),'visual_similarity':item.get('visual_similarity'),'similarity_margin':item.get('similarity_margin'),'x1':item['box'][0],'y1':item['box'][1],'x2':item['box'][2],'y2':item['box'][3],'role_assignment_method':item.get('role_assignment_method',''),'note':item.get('note','')})
 flag='BOXES MANUALLY REVIEWED' if record['manual_reference'] else 'FRAME ROLES REVIEWED / BOXES PROPOSED'
 label(image,f'{time_label} | {flag}',(24,48),(245,245,245),1)
 label(image,'Observed roles (at least): '+','.join(record.get('scene_review',{}).get('observed_roles_lower_bound',[]))+' | ? / dashed boxes need location review',(24,95),(210,210,210),.65)
 for k,role in enumerate(['A','B','C','D','U']):
  x=24+k*360;cv2.rectangle(image,(x,130),(x+25,155),colors[role],-1);label(image,role if role!='U' else '?',(x+35,155),colors[role],.9)
 assert cv2.imwrite(str(RUN/'annotated'/record['filename']),image,[cv2.IMWRITE_JPEG_QUALITY,92])
 tile=np.full((203,480,3),30,np.uint8);tile[:175]=cv2.resize(image[190:889],(480,175))
 summary_text=''.join(sorted(confirmed)) if confirmed else ''.join(sorted(proposed))+'?' if proposed else 'unassigned'
 cv2.putText(tile,f'{time_label} {summary_text} | unknown:{uncertain}',(6,196),cv2.FONT_HERSHEY_SIMPLEX,.48,(240,240,240),1,cv2.LINE_AA)
 tiles.append(tile)
 row={'filename':record['filename'],'time_seconds':t,'time_label':time_label,'frame_review_status':'manual_sample_reviewed' if record['manual_reference'] else 'automatic_pending_review','confirmed_roles':';'.join(sorted(confirmed)),'proposed_roles':';'.join(sorted(proposed)),'unconfirmed_regions':uncertain,'candidate_boxes':len(record['items']),'annotated_path':str(RUN/'annotated'/record['filename'])}
 for role in ['A','B','C','D']:
  row[role+'_confirmed']=int(role in confirmed);row[role+'_proposed']=int(role in proposed)
 row['observed_roles_lower_bound']=';'.join(record.get('scene_review',{}).get('observed_roles_lower_bound',[]))
 row['additional_identity_uncertain']=int(record.get('scene_review',{}).get('additional_identity_uncertain',False))
 row['observed_roles_without_assigned_box']=';'.join(sorted(set(record.get('scene_review',{}).get('observed_roles_lower_bound',[]))-confirmed-proposed))
 frame_rows.append(row)
 if not record['manual_reference']:
  duplicate_roles=sum(max(0,sum(i['role']==role for i in record['items'])-1) for role in ['A','B','C','D'])
  priority=(5 if not record['items'] else 0)+uncertain*2+duplicate_roles*2+7*len(row['observed_roles_without_assigned_box'].split(';')) if row['observed_roles_without_assigned_box'] else (5 if not record['items'] else 0)+uncertain*2+duplicate_roles*2
  review_frames.append({'filename':record['filename'],'time_label':time_label,'priority':priority,'unknown_regions':uncertain,'candidate_boxes':len(record['items']),'proposed_roles':row['proposed_roles'],'image':row['annotated_path'],'review_decision':'pending','review_note':''})
 if (index+1)%100==0:print('rendered',index+1,'/525',flush=True)

for start in range(0,len(tiles),36):sheet(tiles[start:start+36],RUN/'contact_sheets'/f'page_{start//36+1:02d}.jpg')
indices=np.linspace(0,len(tiles)-1,48,dtype=int)
sheet([tiles[int(i)] for i in indices],RUN/'overview_48.jpg')
review_frames.sort(key=lambda r:(-r['priority'],r['time_label']))
# Remove near-duplicate timestamps from the priority review page to cover more frames.
review_indices=[];seen_times=[];lookup={r['filename']:i for i,r in enumerate(records)}
for row in review_frames:
 idx=lookup[row['filename']];t=records[idx]['time_seconds']
 if all(abs(t-x)>=12 for x in seen_times):review_indices.append(idx);seen_times.append(t)
 if len(review_indices)>=72:break
for start in range(0,len(review_indices),36):sheet([tiles[i] for i in review_indices[start:start+36]],RUN/'review_sheets'/f'priority_{start//36+1:02d}.jpg')
for filename,rows in [('boxes.csv',box_rows),('frame_role_matrix.csv',frame_rows),('review_queue.csv',review_frames)]:
 with (RUN/filename).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
coframes=[]
for a,b in combinations(['A','B','C','D'],2):
 confirmed=sum(r[a+'_confirmed']*r[b+'_confirmed'] for r in frame_rows)
 proposed=sum(r[a+'_proposed']*r[b+'_proposed'] for r in frame_rows)
 coframes.append({'role_1':a,'role_2':b,'coframes_in_manual_reference_frames':confirmed,'coframe_proposals_in_pending_frames':proposed})
with (RUN/'coframe_counts_separated.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(coframes[0]));w.writeheader();w.writerows(coframes)
summary={'run_dir':str(RUN),'total_frames':len(records),'manual_reviewed_frames':sum(r['manual_reference'] for r in records),'automatic_frames_pending_review':len(review_frames),'frames_with_role_proposals':sum(bool(r['proposed_roles']) for r in frame_rows),'automatic_proposed_boxes':sum(x['status']=='automatic_role_proposal' for x in box_rows),'unconfirmed_regions':sum(r['unconfirmed_regions'] for r in frame_rows),'frames_with_no_candidate_boxes':sum(not r['items'] for r in records),'contact_sheet_pages':math.ceil(len(tiles)/36),'dialogue_analysis':'deferred_by_user','all_new_role_assignments_pending_review':True,'frame_presence_visually_read':525,'box_level_reviewed_frames':sum(r['manual_reference'] for r in records)}
(RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2));(ROOT/'work/full_movie_result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)
