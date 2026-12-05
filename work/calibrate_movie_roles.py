from pathlib import Path
import os,json,time
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
os.environ.setdefault('HF_HOME',str(ROOT/'work/hf-cache'))
import torch,numpy as np
from PIL import Image
from transformers import CLIPModel,CLIPProcessor
torch.set_num_threads(2)
PATH=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')
model=CLIPModel.from_pretrained(PATH,local_files_only=True).eval()
processor=CLIPProcessor.from_pretrained(PATH,local_files_only=True)
meta=json.loads((ROOT/'outputs/\u516b\u6076\u4eba_\u89d2\u8272\u914d\u827224\u5f20_20261102_201108/role_map.json').read_text())
frames=Path(meta['source_frames']);refs=[];images=[]

def crop_square(path,box):
    with Image.open(path) as im:
        roi=im.convert('RGB').crop(tuple(map(round,box)))
    side=max(roi.size);padded=Image.new('RGB',(side,side),(127,127,127))
    padded.paste(roi,((side-roi.width)//2,(side-roi.height)//2))
    return padded.resize((224,224),Image.Resampling.BICUBIC)

for f in meta['frames']:
 for a in f['annotations']:
  if a['role']=='U':continue
  refs.append({'filename':f['filename'],'role':a['role'],'box':a['box'],'kind':'positive'})
  images.append(crop_square(frames/f['filename'],a['box']))
# Use visually confirmed horse and wall false positives as negatives. Leave ambiguous regions out.
audit=json.loads((Path(meta['baseline_directory'])/'candidate_audit.json').read_text())
negative=[(2,'accepted',1),(3,'accepted',2),(10,'review',0),(12,'accepted',1)]
for index,status,j in negative:
 d=audit[index];a=d[status][j]
 refs.append({'filename':d['filename'],'role':'N','box':a['box'],'kind':'negative_horse_or_wall'})
 images.append(crop_square(frames/d['filename'],a['box']))
all_features=[]
for start in range(0,len(images),8):
 pixels=processor(images=images[start:start+8],return_tensors='pt',do_resize=False,do_center_crop=False)
 with torch.inference_mode():
  out=model.get_image_features(**pixels)
  feature=out.pooler_output if hasattr(out,'pooler_output') else out
  feature=feature/feature.norm(dim=-1,keepdim=True)
 all_features.append(feature.cpu().float().numpy())
 print('reference_features',min(start+8,len(images)),'/',len(images),flush=True)
features=np.vstack(all_features)
np.save(ROOT/'work/role_reference_features.npy',features)
(ROOT/'work/role_reference_gallery.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2))
# Hold out the reference frame for a candidate-selection check only.
results=[]
for i,ref in enumerate(refs):
 if ref['role']=='N':continue
 sims=features@features[i]
 ranked=[]
 for role in ['A','B','C','D']:
  idx=[j for j,r in enumerate(refs) if r['role']==role and r['filename']!=ref['filename']]
  best=max((float(sims[j]) for j in idx),default=-1)
  ranked.append((role,best))
 ranked.sort(key=lambda x:x[1],reverse=True)
 results.append({'filename':ref['filename'],'true_role':ref['role'],'predicted':ranked[0][0],'similarity':ranked[0][1],'margin':ranked[0][1]-ranked[1][1],'correct':ranked[0][0]==ref['role']})
correct=[r for r in results if r['correct']]
threshold=max(.78,float(np.quantile([r['similarity'] for r in correct],.15))) if correct else .9
margin=max(.035,float(np.quantile([r['margin'] for r in correct],.15))) if correct else .1
passing=[r for r in results if r['similarity']>=threshold and r['margin']>=margin]
summary={'reference_count':len(refs),'positive_references':len(results),'negative_references':4,'same_frame_excluded':True,'min_similarity':threshold,'min_margin':margin,'passing_reference_cases':len(passing),'correct_passing_cases':sum(r['correct'] for r in passing),'note':'Calibration on existing references only; not independent validation; all new role assignments are proposals pending human review.','cases':results}
(ROOT/'work/role_calibration.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps({k:v for k,v in summary.items() if k!='cases'},ensure_ascii=False,indent=2),flush=True)
