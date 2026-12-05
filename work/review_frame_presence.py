from pathlib import Path
import json,csv,copy
import numpy as np
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
cfg=json.loads((ROOT/'work/full_movie_run.json').read_text());RUN=Path(cfg['run_dir'])
# Record identifiable roles while reviewing contact-sheets pages 1–15.
# '?' marks a figure too small or unclear to identify. Leave people outside roles A–D unassigned.
blocks=[
(270,292,''),(294,302,'?'),(304,308,'AD'),(310,312,'A'),(314,318,'D'),(320,324,'A'),(326,336,'AD'),(338,338,''),(340,344,'D'),
(346,364,'AD'),(366,370,'D'),(372,380,'AD'),(382,400,'A'),(402,406,'AD'),(408,408,'A'),(410,414,'AD'),(416,438,'A'),(440,452,'BC'),(454,454,'A'),(456,460,'AD'),(462,470,'ABC'),(472,478,'BC'),(480,482,'ABC'),(484,484,'BC'),
(486,490,'A'),(492,496,'ABC'),(498,500,'BC'),(502,502,'A'),(504,506,'BC'),(508,508,'A'),(510,512,'BC'),(514,516,'A'),(518,534,'BC'),(536,538,'A'),(540,540,'BC'),(542,560,'ABC'),(562,566,'BC'),(568,576,'ABC'),(578,578,'AB'),(580,582,'A'),(584,594,'BC'),(596,598,'A'),(600,604,'BC'),(606,608,'A'),(610,610,'BC'),(612,616,'D'),(618,618,'ABC'),(620,620,'BC'),(622,622,'D'),(624,632,'BC'),
(634,634,'ABC'),(636,638,'BC'),(640,642,'A'),(644,646,'AB'),(648,660,'C'),(662,694,'AB'),(696,734,''),(736,744,'D'),(746,776,'ABC'),(778,780,'BC'),(782,782,'C'),(784,786,'BC'),(788,790,'A'),(792,798,'BC'),(800,800,'A'),(802,804,'B'),(806,808,'C'),(810,810,'A'),(812,812,'B'),(814,816,'A'),(818,818,'B'),(820,822,'A'),(824,828,'B'),(830,830,'A'),(832,832,'B'),(834,838,'A'),(840,848,'AC'),
(850,854,'ABC'),(856,858,'A'),(860,860,'B'),(862,872,'BC'),(874,874,'A'),(876,886,'BC'),(888,890,'C'),(892,892,'B'),(894,894,'A'),(896,896,'C'),(898,898,'A'),(900,902,'C'),(904,906,'A'),(908,938,'C'),(940,948,''),(950,954,'D'),(956,968,'?'),(970,974,'C'),(976,980,'B'),(982,984,'A'),(986,994,'B'),(996,996,'A'),(998,1044,'ABC'),(1046,1046,'B'),(1048,1050,'A'),(1052,1052,'B'),(1054,1054,'A'),(1056,1056,'B'),(1058,1058,'C'),(1060,1062,'B'),
(1064,1072,'AB'),(1074,1078,'B'),(1080,1080,'A'),(1082,1084,'B'),(1086,1088,'C'),(1090,1090,'A'),(1092,1092,'C'),(1094,1104,'B'),(1106,1106,'A'),(1108,1112,'B'),(1114,1116,'A'),(1118,1120,'B'),(1122,1122,'BC'),(1124,1126,'C'),(1128,1128,'A'),(1130,1134,'BC'),(1136,1136,'A'),(1138,1138,'BC'),(1140,1140,'?'),(1142,1142,'A'),(1144,1146,'?'),(1148,1154,'B'),(1156,1162,'?'),(1164,1176,'B'),(1178,1198,'AB'),(1200,1206,'C'),(1208,1216,'BC'),(1218,1222,'ABC'),(1224,1226,'C'),(1228,1230,'ABC'),(1232,1242,'BC'),(1244,1244,''),(1246,1246,'BC'),(1248,1252,'BC'),(1254,1254,'C'),(1256,1256,'BC'),(1258,1262,'C'),(1264,1298,'AB'),(1300,1302,'B'),(1304,1308,'AB'),(1310,1318,'A')]
uncertain_ranges=[(294,308),(326,336),(346,364),(382,400),(410,414),(456,460),(636,638),(644,646),(736,744),(778,780),(888,892),(950,968),(1064,1072),(1086,1088),(1092,1092),(1124,1126),(1140,1140),(1144,1146),(1148,1206),(1224,1226),(1232,1236),(1248,1256),(1284,1292),(1298,1298)]
lookup={}
for a,b,s in blocks:
 for t in range(a,b+1,2):
  assert t not in lookup,('overlap',t)
  lookup[t]=s
assert set(lookup)==set(range(270,1320,2)),sorted(set(range(270,1320,2))-set(lookup))
records=[json.loads(s) for s in (RUN/'role_proposals.jsonl').read_text().splitlines()]
manual=json.loads(Path(cfg['role_source']).read_text())
precise={r['filename']:r for r in manual['frames']}
presence=[]
for i,r in enumerate(records):
 t=int(r['time_seconds']);s=lookup[t];known=set(s.replace('?',''))
 # Keep clearer role evidence from earlier frame annotations.
 if r['filename'] in precise:known|={a['role'] for a in precise[r['filename']]['annotations'] if a['role']!='U'}
 unclear='?' in s or any(a<=t<=b for a,b in uncertain_ranges)
 row={'filename':r['filename'],'time_seconds':t,'time_label':f'{t//60:02d}:{t%60:02d}','observed_roles_lower_bound':';'.join(sorted(known)),'additional_identity_uncertain':int(unclear),'review_method':'visual_read_of_contact_sheet_and_scene_context','evidence_contact_sheet':f'contact_sheets/page_{i//36+1:02d}.jpg','cell_in_sheet':i%36+1,'box_roles_fully_reviewed':int(r['manual_reference'])}
 for role in ['A','B','C','D']:row[role+'_observed']=int(role in known)
 presence.append(row)
 r['scene_review']={'observed_roles_lower_bound':sorted(known),'additional_identity_uncertain':unclear,'method':row['review_method'],'contact_sheet':row['evidence_contact_sheet'],'cell':row['cell_in_sheet']}
with (RUN/'frame_presence_visual_review.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(presence[0]));w.writeheader();w.writerows(presence)
# Frame review confirms the character combination. Box identities require separate review.
# Restrict candidate assignments to known roles. Keep their positions and assignments pending review.
features=np.load(RUN/'candidate_visual_features.npy');index=json.loads((RUN/'feature_index.json').read_text())
feature_lookup={(r['filename'],r['item_index']):features[i] for i,r in enumerate(index)}
gallery=json.loads((RUN/'expanded_reference_gallery.json').read_text());gf=np.load(RUN/'expanded_reference_features.npy')
for r in records:
 if r['manual_reference']:continue
 allowed=r['scene_review']['observed_roles_lower_bound']
 pairs=[]
 for j,item in enumerate(r['items']):
  item['prior_role_proposal']=item['role'];item['prior_role_status']=item['role_status']
  item['role']='U';item['role_status']='uncertain_detection_or_identity'
  feat=feature_lookup[(r['filename'],j)];sims=gf@feat
  neg=max(float(sims[k]) for k,ref in enumerate(gallery) if ref['role']=='N')
  for role in allowed:
   score=max(float(sims[k]) for k,ref in enumerate(gallery) if ref['role']==role)
   # Use one candidate box per role to reduce duplicates. Review positions separately.
   if (item.get('score') or 0)>=.15 and score>=.82 and neg<score+.01:
    quality=score+.02*float(item.get('score') or 0)
    pairs.append((quality,j,role,score))
 taken_boxes=set();taken_roles=set()
 for quality,j,role,score in sorted(pairs,reverse=True):
  if j in taken_boxes or role in taken_roles:continue
  item=r['items'][j];item['role']=role;item['role_status']='automatic_role_proposal';item['role_assignment_method']='manual_frame_presence_constrained_clip_box_proposal';item['visual_similarity']=round(score,5);item['needs_human_review']=True
  item['note']='The character combination was visually reviewed. CLIP box assignments still require individual review.'
  taken_boxes.add(j);taken_roles.add(role)
(RUN/'role_proposals_before_scene_review.jsonl').write_bytes((RUN/'role_proposals.jsonl').read_bytes())
with (RUN/'role_proposals.jsonl').open('w') as f:
 for r in records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
summary={'visually_read_frames':len(presence),'box_level_manually_reviewed_frames':sum(r['manual_reference'] for r in records),'frames_with_additional_uncertain_identity':sum(int(r['additional_identity_uncertain']) for r in presence),'observed_role_sample_counts_lower_bound':{role:sum(r[role+'_observed'] for r in presence) for role in ['A','B','C','D']},'automatic_box_proposals':sum(i['role_status']=='automatic_role_proposal' for r in records for i in r['items']),'note':'Frame-level visual reading records at least the identifiable A-D roles. It is not an exhaustive person count, precise box annotation or measured model accuracy.'}
(RUN/'scene_review_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
