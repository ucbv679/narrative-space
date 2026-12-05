from pathlib import Path
import os,json,copy
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ.setdefault('HF_HOME',str(ROOT/'work/hf-cache'))
import torch,numpy as np,cv2
from PIL import Image
from transformers import CLIPModel,CLIPProcessor
torch.set_num_threads(2)
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir']);FRAMES=Path(cfg['frames_dir'])
meta=json.loads(Path(cfg['role_source']).read_text())
records=[json.loads(x) for x in (RUN/'role_proposals.jsonl').read_text().splitlines()]
bytime={r['time_seconds']:r for r in records}
# These annotations were assigned manually after reviewing expanded_reference_inspection.jpg.
new_refs={514:{0:'A'},536:{0:'A'},582:{0:'A'},648:{0:'C'},670:{0:'A'},692:{0:'A'},782:{0:'C'},848:{0:'C',1:'A'},916:{0:'C'},938:{0:'C'},982:{0:'A'},1028:{0:'C',1:'B',2:'A'},1072:{0:'A',1:'B'},1138:{0:'B',1:'C'},1184:{0:'A',1:'B',2:'U',3:'U'},1206:{0:'C'},1294:{0:'A',1:'B'}}
manual_additions={670:[('B',[0,190,630,889],'Manually boxed the foreground figure with a fur coat, seen from behind')],692:[('B',[70,190,1200,889],'Manually boxed the foreground figure with a grey fur hat and coat, seen from behind')],1206:[('U',[1080,190,1920,889],'The right foreground figure is obscured and remains unidentified')]}
expanded=[]
for t,mapping in new_refs.items():
 record=bytime[t];old=copy.deepcopy(record['items']);chosen=[];frame={'filename':record['filename'],'time_seconds':t,'time_label':f'{t//60:02d}:{t%60:02d}','annotations':[]}
 for index,role in mapping.items():
  item=copy.deepcopy(old[index]);item.update({'role':role,'role_status':'manual_reviewed' if role!='U' else 'manual_uncertain','role_assignment_method':'manual_costume_and_scene_context','note':'Additional representative frames were visually checked and labelled using costume, position and scene context','needs_human_review':False if role!='U' else True})
  chosen.append(item)
  frame['annotations'].append({'role':role,'box':item['box'],'box_source':'yolo_visually_reviewed','reference':f'expanded_item_{index}','detection_confidence':item.get('score'),'role_source':'manual_costume_and_scene_context','note':item['note']})
 for role,box,note in manual_additions.get(t,[]):
  item={'role':role,'box':box,'score':None,'view':'manual_approximate_visible_box','role_status':'manual_reviewed' if role!='U' else 'manual_uncertain','role_assignment_method':'manual_costume_and_scene_context','note':note+'; approximate manual box','needs_human_review':role=='U'}
  chosen.append(item);frame['annotations'].append({'role':role,'box':box,'box_source':'manual_approximate_visible_box','reference':'manual_added','detection_confidence':None,'role_source':'manual_costume_and_scene_context','note':note})
 record['items']=chosen;record['manual_reference']=True;expanded.append(frame)
meta['frames'].extend(expanded)
(RUN/'expanded_role_map.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
# Extract features only from newly confirmed roles. Exclude grey areas from references.
refs=json.loads((ROOT/'work/role_reference_gallery.json').read_text());features=np.load(ROOT/'work/role_reference_features.npy')
images=[];new_gallery=[]
for frame in expanded:
 for a in frame['annotations']:
  if a['role']=='U':continue
  with Image.open(FRAMES/frame['filename']) as im:roi=im.convert('RGB').crop(tuple(map(round,a['box'])))
  side=max(roi.size);square=Image.new('RGB',(side,side),(127,127,127));square.paste(roi,((side-roi.width)//2,(side-roi.height)//2))
  images.append(square.resize((224,224),Image.Resampling.BICUBIC));new_gallery.append({'filename':frame['filename'],'role':a['role'],'box':a['box'],'kind':'additional_manually_reviewed_reference'})
path=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')
model=CLIPModel.from_pretrained(path,local_files_only=True).eval();processor=CLIPProcessor.from_pretrained(path,local_files_only=True)
new_features=[]
for start in range(0,len(images),16):
 inp=processor(images=images[start:start+16],return_tensors='pt',do_resize=False,do_center_crop=False)
 with torch.inference_mode():
  raw=model.get_image_features(**inp);feat=raw.pooler_output if hasattr(raw,'pooler_output') else raw;feat=feat/feat.norm(dim=-1,keepdim=True)
 new_features.extend(feat.cpu().float().numpy())
refs+=new_gallery;features=np.vstack([features,np.stack(new_features)])
(RUN/'expanded_reference_gallery.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2));np.save(RUN/'expanded_reference_features.npy',features)
# Reuse cached candidate features and keep original predictions for audit.
feature_index=json.loads((RUN/'feature_index.json').read_text());candidate_features=np.load(RUN/'candidate_visual_features.npy')
lookup={(x['filename'],x['item_index']):candidate_features[i] for i,x in enumerate(feature_index)}
manual_map={r['filename']:r for r in meta['frames']}
thumbs={}
for name in manual_map:thumbs[name]=cv2.resize(cv2.imread(str(FRAMES/name))[190:889],(96,35)).astype(float)

def iou(a,b):
 ax1,ay1,ax2,ay2=a;bx1,by1,bx2,by2=b;inter=max(0,min(ax2,bx2)-max(ax1,bx1))*max(0,min(ay2,by2)-max(ay1,by1))
 return inter/max((ax2-ax1)*(ay2-ay1)+(bx2-bx1)*(by2-by1)-inter,1)

for record in records:
 if record['manual_reference']:continue
 image=cv2.imread(str(FRAMES/record['filename']));thumb=cv2.resize(image[190:889],(96,35)).astype(float)
 near=min(thumbs,key=lambda k:np.abs(thumb-thumbs[k]).mean());mae=float(np.abs(thumb-thumbs[near]).mean());record['closest_reference_frame']=near;record['view_mae']=mae
 for j,item in enumerate(record['items']):
  feat=lookup[(record['filename'],j)];sims=features@feat
  scores=[]
  for role in ['A','B','C','D']:
   score,index=max((float(sims[k]),k) for k,ref in enumerate(refs) if ref['role']==role);scores.append((role,score,index))
  scores.sort(key=lambda x:x[1],reverse=True);role,score,index=scores[0];margin=score-scores[1][1]
  neg=max(float(sims[k]) for k,ref in enumerate(refs) if ref['role']=='N')
  geometry=[(iou(item['box'],a['box']),a) for a in manual_map[near]['annotations'] if a['role']!='U']
  geom=max(geometry,key=lambda x:x[0]) if geometry else (0,None)
  same_view=mae<10 and geom[0]>.5 and geom[1]['role']==role
  propose=(item.get('score') or 0)>=.25 and neg<score+.01 and ((score>=.86 and margin>=.065) or (same_view and score>=.84 and margin>=.02))
  item.update({'role':role if propose else 'U','role_status':'automatic_role_proposal' if propose else 'uncertain_detection_or_identity','suggested_role':role,'visual_similarity':round(score,5),'similarity_margin':round(margin,5),'negative_similarity':round(neg,5),'nearest_role_reference':refs[index]['filename'],'role_assignment_method':'expanded_manual_reference_clip_similarity'+(' + similar_view' if same_view else ''),'needs_human_review':True})
(RUN/'role_proposals_initial.jsonl').write_bytes((RUN/'role_proposals.jsonl').read_bytes())
with (RUN/'role_proposals.jsonl').open('w') as f:
 for r in records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
cfg['role_source']=str(RUN/'expanded_role_map.json');(ROOT/'work/full_movie_run.json').write_text(json.dumps(cfg,ensure_ascii=False))
(RUN/'additional_manual_review.json').write_text(json.dumps({'additional_frames':17,'total_manual_reference_frames':len(meta['frames']),'method':'manual visual review of expanded_reference_inspection.jpg; not automatic model accuracy','new_reference_crops':len(new_gallery)},ensure_ascii=False,indent=2))
print('Reviewed 17 additional frames. Manual reference frames:',len(meta['frames']))
print('Automatically suggested role boxes',sum(i['role_status']=='automatic_role_proposal' for r in records for i in r['items']))
