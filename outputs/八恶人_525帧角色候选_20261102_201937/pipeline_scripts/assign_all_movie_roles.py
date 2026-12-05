from pathlib import Path
import os,json,csv,time
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
os.environ.setdefault('HF_HOME',str(ROOT/'work/hf-cache'))
import torch,numpy as np,cv2
from PIL import Image
from transformers import CLIPModel,CLIPProcessor
torch.set_num_threads(2)
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir']);FRAMES=Path(cfg['frames_dir'])
gallery=json.loads((ROOT/'work/role_reference_gallery.json').read_text())
ref_features=np.load(ROOT/'work/role_reference_features.npy')
calibration=json.loads((ROOT/'work/role_calibration.json').read_text())
wrong_margins=[x['margin'] for x in calibration['cases'] if not x['correct']]
MIN_SIM=max(.86,calibration['min_similarity'])
MIN_MARGIN=max(.065,max(wrong_margins,default=0)+.005)
manual_meta=json.loads(Path(cfg['role_source']).read_text())
manual_frames={r['filename']:r for r in manual_meta['frames']}
reference_thumbs={}
for name in manual_frames:
 im=cv2.imread(str(FRAMES/name))[190:889]
 reference_thumbs[name]=cv2.resize(im,(96,35)).astype(float)

model_path=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')
model=CLIPModel.from_pretrained(model_path,local_files_only=True).eval()
processor=CLIPProcessor.from_pretrained(model_path,local_files_only=True)
roles=['A','B','C','D']
processed=0
all_records=[];feature_batches=[];feature_index=[]
start_time=time.monotonic()

def load_crop(image,box):
 x1,y1,x2,y2=map(round,box)
 roi=Image.fromarray(cv2.cvtColor(image[y1:y2,x1:x2],cv2.COLOR_BGR2RGB))
 side=max(roi.size)
 square=Image.new('RGB',(side,side),(127,127,127));square.paste(roi,((side-roi.width)//2,(side-roi.height)//2))
 return square.resize((224,224),Image.Resampling.BICUBIC)

def iou(a,b):
 ax1,ay1,ax2,ay2=a;bx1,by1,bx2,by2=b
 inter=max(0,min(ax2,bx2)-max(ax1,bx1))*max(0,min(ay2,by2)-max(ay1,by1))
 return inter/max((ax2-ax1)*(ay2-ay1)+(bx2-bx1)*(by2-by1)-inter,1)

while processed<525:
 with (RUN/'detections.jsonl').open() as f:
  lines=f.readlines()
 available=[]
 for line in lines[processed:]:
  try:available.append(json.loads(line))
  except json.JSONDecodeError:break
 if not available:
  time.sleep(1);continue
 records=available[:16]
 images=[];jobs=[]
 for ri,record in enumerate(records):
  if record['manual_reference']:
   for item in record['items']:item['role_assignment_method']='manual_costume_and_scene_context'
   continue
  image=cv2.imread(str(FRAMES/record['filename']))
  if image is None:raise RuntimeError(record['filename'])
  thumb=cv2.resize(image[190:889],(96,35)).astype(float)
  nearest_ref=min(reference_thumbs,key=lambda k:float(np.abs(thumb-reference_thumbs[k]).mean()))
  view_mae=float(np.abs(thumb-reference_thumbs[nearest_ref]).mean())
  record['closest_reference_frame']=nearest_ref;record['view_mae']=round(view_mae,3)
  for ii,item in enumerate(record['items']):
   images.append(load_crop(image,item['box']));jobs.append((ri,ii))
 features=[]
 for b in range(0,len(images),16):
  inp=processor(images=images[b:b+16],return_tensors='pt',do_resize=False,do_center_crop=False)
  with torch.inference_mode():
   result=model.get_image_features(**inp)
   feat=result.pooler_output if hasattr(result,'pooler_output') else result
   feat=feat/feat.norm(dim=-1,keepdim=True)
  features.extend(feat.cpu().float().numpy())
 for feat,(ri,ii) in zip(features,jobs):
  record=records[ri];item=record['items'][ii]
  sims=ref_features@feat
  ranked=[]
  for role in roles:
   candidates=[(float(sims[j]),j) for j,ref in enumerate(gallery) if ref['role']==role]
   ranked.append((role,*max(candidates)))
  ranked.sort(key=lambda x:x[1],reverse=True)
  top_role,sim,ref_index=ranked[0]
  margin=sim-ranked[1][1]
  negative=max(float(sims[j]) for j,ref in enumerate(gallery) if ref['role']=='N')
  item.update({'suggested_role':top_role,'visual_similarity':round(sim,5),'similarity_margin':round(margin,5),'negative_similarity':round(negative,5),'nearest_role_reference':gallery[ref_index]['filename'],'role_assignment_method':'clip_crop_visual_similarity','needs_human_review':True})
  reference=manual_frames[record['closest_reference_frame']]
  geom=[(iou(item['box'],a['box']),a) for a in reference['annotations'] if a['role']!='U']
  best_geom=max(geom,key=lambda x:x[0]) if geom else (0,None)
  same_view=record['view_mae']<10 and best_geom[0]>.50
  same_role=bool(same_view and best_geom[1]['role']==top_role)
  high_detection=item['role_status']!='low_confidence_detection'
  negative_ok=negative<sim+.01
  # High CLIP scores remain review suggestions. Adjacent frames with the same view and subject location can supplement weak scores.
  propose=high_detection and negative_ok and ((sim>=MIN_SIM and margin>=MIN_MARGIN) or (same_role and sim>=.84 and margin>=.02))
  if propose:
   item['role']=top_role;item['role_status']='automatic_role_proposal'
  else:
   item['role']='U'
   item['role_status']='uncertain_detection_or_identity'
  if same_role:item['role_assignment_method']+=' + similar_full_frame_and_box_position'
  feature_batches.append(feat);feature_index.append({'filename':record['filename'],'item_index':ii})
 all_records.extend(records);processed+=len(records)
 (RUN/'role_progress.json').write_text(json.dumps({'completed_frames':processed,'total_frames':525,'elapsed_seconds':round(time.monotonic()-start_time,1)}))
 if processed%80==0 or processed>=525:print('role_frames',processed,'/525',flush=True)
 # Save each batch for inspection and resumed review.
 with (RUN/'role_proposals.jsonl').open('w') as f:
  for r in all_records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
np.save(RUN/'candidate_visual_features.npy',np.stack(feature_batches) if feature_batches else np.zeros((0,512)))
(RUN/'feature_index.json').write_text(json.dumps(feature_index,ensure_ascii=False))
(RUN/'role_reference_gallery.json').write_text(json.dumps(gallery,ensure_ascii=False,indent=2))
(RUN/'reference_calibration.json').write_text(json.dumps({**calibration,'used_min_similarity':MIN_SIM,'used_min_margin':MIN_MARGIN},ensure_ascii=False,indent=2))
print('ROLE_ASSIGNMENT_COMPLETE',processed,'frames',flush=True)
