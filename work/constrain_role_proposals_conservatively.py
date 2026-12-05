from pathlib import Path
import json,numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])
current=[json.loads(x) for x in (RUN/'role_proposals.jsonl').read_text().splitlines()]
lookup={r['filename']:r['scene_review'] for r in current}
records=[json.loads(x) for x in (RUN/'role_proposals_before_scene_review.jsonl').read_text().splitlines()]
features=np.load(RUN/'candidate_visual_features.npy');indices=json.loads((RUN/'feature_index.json').read_text());feature_lookup={(r['filename'],r['item_index']):features[i] for i,r in enumerate(indices)}
gallery=json.loads((RUN/'expanded_reference_gallery.json').read_text());gf=np.load(RUN/'expanded_reference_features.npy')
for r in records:
 r['scene_review']=lookup[r['filename']]
 if r['manual_reference']:continue
 known=set(r['scene_review']['observed_roles_lower_bound']);unclear=r['scene_review']['additional_identity_uncertain']
 for item in r['items']:
  if item['role']!='U' and item['role'] not in known and not unclear:
   item['prior_role_proposal']=item['role'];item['role']='U';item['role_status']='uncertain_detection_or_identity';item['note']='The proposed role conflicts with the visually reviewed cast in this frame. Mark it as unresolved.'
 # Add one subject box only for a clear single role with no identity ambiguity.
 if len(known)==1 and not unclear:
  role=next(iter(known));already=any(i['role']==role for i in r['items'])
  if not already:
   eligible=[]
   for j,item in enumerate(r['items']):
    feat=feature_lookup[(r['filename'],j)];sims=gf@feat
    pos=max(float(sims[k]) for k,x in enumerate(gallery) if x['role']==role)
    neg=max(float(sims[k]) for k,x in enumerate(gallery) if x['role']=='N')
    if pos>=.86 and neg<pos+.005 and (item.get('score') or 0)>=.15 and item.get('suggested_role')==role:
     eligible.append((float(item.get('score') or 0)+.1*pos,j,pos))
   if eligible:
    _,j,pos=max(eligible);item=r['items'][j]
    item.update({'role':role,'role_status':'automatic_role_proposal','role_assignment_method':'clear_single_role_frame + matching_clip_candidate','visual_similarity':round(pos,5),'needs_human_review':True,'note':'The sole recognisable role was visually noted. The box assignment is still an automatic suggestion.'})
with (RUN/'role_proposals.jsonl').open('w') as f:
 for r in records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
print('Suggested boxes after conservative assignment:',sum(i['role_status']=='automatic_role_proposal' for r in records for i in r['items']))
