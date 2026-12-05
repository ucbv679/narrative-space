from pathlib import Path
import json
root=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill')
ref=json.loads((root/'work/yolo_refine_result.json').read_text())
records=json.loads((Path(ref['run_dir'])/'candidate_audit.json').read_text())
roles={
 'A':{'description':'Black hat and dark military coat or cape','color_rgb':[0,190,255],'legend':'A | dark hat / military coat'},
 'B':{'description':'Grey fur hat, full beard and heavy fur coat','color_rgb':[255,145,0],'legend':'B | grey fur hat / heavy coat'},
 'C':{'description':'Carriage passenger in a dark fur hat and coat','color_rgb':[230,65,200],'legend':'C | dark fur hat / dark coat'},
 'D':{'description':'Driver in a wide-brimmed hat, scarf and green coat','color_rgb':[70,210,90],'legend':'D | driver / green coat'},
 'U':{'description':'Unconfirmed figure or identity, possibly a false positive','color_rgb':[170,170,170],'legend':'? | unconfirmed figure / identity'}
}
# Each row assigns roles to accepted boxes on one frame. None indicates a manual exclusion.
assignments=[[],['D'],['A',None],[None,'D',None],['B','C'],['C','A','B'],['A','B','C'],['B','C'],['C','B'],['B'],[],['A',None],['A',None],['C','B'],['A'],['D'],['C','B','A'],['C','A','B'],[],['B','C'],[None,'B','U'],['C'],['B','A'],['A']]
corrections={
 2:[('D',[780,280,1610,889],'Added the driver in the foreground. The original detection marked the horse at left as a person.')],
 3:[('A',[790,270,1700,889],'Added the nearby figure with a black hat and cape. Excluded the duplicate and the horse at right.')],
 8:[('A',[870,285,1080,740],'Added the partial figure outside the carriage window using adjacent shots.')],
 9:[('A',[760,190,1840,889],'Added the foreground figure in a black hat and cape.')],
 11:[('B',[20,230,470,889],'Split the original box at left into two approximate visible extents.'),('C',[420,340,780,889],'Split the original box at left into two approximate visible extents.')],
 20:[('A',[480,355,710,705],'Reduced the box to the standing, bent-over figure to avoid overlap with the figure on the ground.'),('U',[320,565,520,705],'A partially visible figure on the ground remains unidentified and is shown in grey.')],
 21:[('U',[790,240,1220,810],'The heavily obscured figure behind the foreground character remains unassigned.')]
}
frames=[];audit=[]
for i,(record,assignment) in enumerate(zip(records,assignments)):
 assert len(assignment)==len(record['accepted'])
 filename=record['filename'];t=float(filename.rsplit('_',1)[1].removesuffix('s.jpg'))
 row={'filename':filename,'time_seconds':t,'time_label':f'{int(t)//60:02d}:{int(t)%60:02d}','annotations':[]}
 for j,(item,role) in enumerate(zip(record['accepted'],assignment)):
  if role is None:
   audit.append({'filename':filename,'reference':f'accepted_{j+1}','action':'excluded_or_replaced','note':'Visual review found a horse, a wall, a duplicate, or a box that needed manual splitting. See the frame notes.'})
   continue
  row['annotations'].append({'role':role,'box':item['box'],'box_source':'yolo','reference':f'accepted_{j+1}','detection_confidence':item['score'],'role_source':'manual_costume_and_scene_context','note':'Assigned manually using costume and scene context.' if role!='U' else 'The small distant region is unconfirmed. Keep it grey and exclude it from assigned roles.'})
 if i==18:
  assert len(record['review'])==1
  item=record['review'][0]
  row['annotations'].append({'role':'A','box':item['box'],'box_source':'yolo_low_confidence_visually_confirmed','reference':'review_1','detection_confidence':item['score'],'role_source':'manual_costume_and_scene_context','note':'Visual review confirmed the low-score candidate and assigned the role from costume and context.'})
 if i==15:
  for j,item in enumerate(record['review']):
   row['annotations'].append({'role':'U','box':item['box'],'box_source':'yolo_unconfirmed','reference':f'review_{j+1}','detection_confidence':item['score'],'role_source':'unknown','note':'The roof region could be luggage or a partial figure. Keep it grey and unassigned.'})
 for role,box,note in corrections.get(i,[]):
  row['annotations'].append({'role':role,'box':box,'box_source':'manual_approximate_visible_box','reference':'manual_added','detection_confidence':None,'role_source':'manual_costume_and_scene_context' if role!='U' else 'unknown','note':note+'; the box is an approximate hand-drawn extent'})
 for a in row['annotations']:
  audit.append({'filename':filename,'reference':a['reference'],'action':'role_'+a['role'],'note':a['note']})
 frames.append(row)
m={'version':1,'description':'Manual role IDs and colours on 24 frames, based on costume, scene and shot context. Manual boxes mark approximate visible extents.','baseline_directory':ref['run_dir'],'source_frames':str(root/'outputs/\u516b\u6076\u4eba_frames_20261102_195242_995943/frames'),'roles':roles,'frames':frames,'audit':audit}
(root/'work/role_map.json').write_text(json.dumps(m,ensure_ascii=False,indent=2))
print('Created character annotations and corrections for 24 frames.')
