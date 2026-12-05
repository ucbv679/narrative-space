"""Resolve only unclassified automatic place labels, using checked refs and shot context."""
import sys,json,time,sqlite3,bisect
from pathlib import Path
from collections import Counter,defaultdict
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP))
from database import Store,now
from locations import PLACES,frame_places
OUT=APP/'data/location_analysis';RUN=OUT/'unclassified_resolution_v3';RUN.mkdir(exist_ok=True)

def propose():
 import numpy as np
 from PIL import Image,ImageStat
 s=Store()
 with s.connect() as c:
  rows=[dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=1 ORDER BY time_seconds')]
  primary={r['frame_id']:dict(r) for r in c.execute('SELECT * FROM frame_locations')}
  tags=defaultdict(list)
  for r in c.execute('SELECT * FROM frame_location_tags'):tags[r['frame_id']].append(dict(r))
  poses={r[0] for r in c.execute('SELECT DISTINCT frame_id FROM frame_character_locations')}
 cached=json.loads((OUT/'frames.json').read_text());indices={r['id']:i for i,r in enumerate(cached)}
 x=np.load(OUT/'features.npy',mmap_mode='r');rowids={r['id']:r for r in rows}
 labels={r['id']:tuple(sorted(p['location'] for p in tags[r['id']])) if tags[r['id']] else (primary.get(r['id'],{}).get('location','unknown'),) for r in rows}
 manual={r['id'] for r in rows if primary.get(r['id'],{}).get('source')=='manual' or any(t['source']=='manual' for t in tags[r['id']])}
 manifest=json.loads((APP/'data/full_movie_tracks/manifest.json').read_text());shots=[]
 for segment in manifest['segments']:
  root=APP/'data/shot_review_pilot' if segment.get('pilot') else APP/'data/full_movie_tracks/segments'/segment['id']
  if (root/'shots.json').exists():shots.extend(json.loads((root/'shots.json').read_text()))
 shots=sorted(shots,key=lambda sh:sh['start']);starts=[sh['start'] for sh in shots]
 def shot(t):
  i=bisect.bisect_right(starts,t)-1
  return i if i>=0 and t<shots[i]['end'] else -1
 byshot=defaultdict(list)
 for r in rows:byshot[shot(r['time_seconds'])].append(r['id'])
 refs=defaultdict(set)
 for fid in manual:
  if len(labels[fid])==1 and labels[fid][0]!='unknown' and fid in indices:refs[labels[fid][0]].add(fid)
 # Previously visually inspected film references supplement the user's new references.
 checked=json.loads((OUT/'references.json').read_text())['frame_ids']
 for key,ids in checked.items():
  if key not in PLACES or key=='unknown':continue
  for fid in ids:
   if fid in indices and (fid not in manual or labels[fid]==(key,)):refs[key].add(fid)
 keys=[k for k in PLACES if k!='unknown' and refs[k]];refids={k:sorted(refs[k]) for k in keys};global_scores=[]
 for key in keys:
  sim=np.asarray(x)@np.asarray(x[[indices[f] for f in refids[key]]]).T
  global_scores.append(np.sort(sim,axis=1)[:,-min(2,sim.shape[1]):].mean(axis=1))
 global_scores=np.stack(global_scores,axis=1)
 target=[r for r in rows if labels[r['id']]==('unknown',) and r['id'] not in manual and r['id'] not in poses]
 proposals=[];remaining=[];excluded=[]
 for r in target:
  fid=r['id'];reason=None;places=None;score=0.;margin=0.;evidence=[]
  if fid not in indices or cached[indices[fid]]['image_path']!=r['image_path']:
   remaining.append({'frame_id':fid,'time':r['time_seconds'],'reason':'feature_cache_mismatch'});continue
  if 'former_titles' in primary.get(fid,{}).get('method',''):
   excluded.append({'frame_id':fid,'time':r['time_seconds'],'reason':'previous_titles_or_transition'});continue
  with Image.open(r['image_path']) as im:
   p=im.convert('L').crop((0,r['active_top'],r['width'],r['active_bottom'])).resize((96,36));st=ImageStat.Stat(p)
   black=st.extrema[0][1]<=8 or (st.mean[0]<2 and st.stddev[0]<3)
  if black:excluded.append({'frame_id':fid,'time':r['time_seconds'],'reason':'black_frame'});continue
  index=indices[fid];vector=x[index]
  neighbours=[j for j in byshot[shot(r['time_seconds'])] if j!=fid and j in indices and labels[j]!=('unknown',)]
  ranked=sorted([(float(vector@x[indices[j]]),j) for j in neighbours],reverse=True)
  if ranked:
   top,j=ranked[0];same=[(v,k) for v,k in ranked if labels[k]==labels[j]][:2]
   opposite=max([v for v,k in ranked if labels[k]!=labels[j]]+[0.])
   if len(same)>=2 and min(v for v,k in same)>=.92 and top-opposite>=.015:
    places=labels[j];score=sum(v for v,k in same)/len(same);margin=top-opposite;evidence=[k for v,k in same];reason='same_shot_consensus'
   elif j in manual and top>=.92 and top-opposite>=.025:
    places=labels[j];score=top;margin=top-opposite;evidence=[j];reason='same_shot_user_reference'
   elif len(ranked)==1 and top>=.975:
    places=labels[j];score=top;margin=top;evidence=[j];reason='same_shot_near_identical'
  rank=np.argsort(global_scores[index])[::-1];best=keys[rank[0]];gs=float(global_scores[index,rank[0]]);gm=float(gs-global_scores[index,rank[1]])
  if places is None and gs>=.93 and gm>=.035:
   # Barn references are local, since the same costumes also occur in the cabin.
   local=best!='stable' or min(abs(rowids[j]['time_seconds']-r['time_seconds']) for j in refids[best])<=180
   if local:
    rr=sorted([(float(vector@x[indices[j]]),j) for j in refids[best]],reverse=True)[:2]
    places=(best,);score=gs;margin=gm;evidence=[j for v,j in rr];reason='checked_reference_match'
  if places is None:
   # Bridge a short unknown shot only with agreeing close temporal context and visual evidence.
   before=[j for j in rowids if 0<r['time_seconds']-rowids[j]['time_seconds']<=8 and labels[j]!=('unknown',) and j in indices]
   after=[j for j in rowids if 0<rowids[j]['time_seconds']-r['time_seconds']<=8 and labels[j]!=('unknown',) and j in indices]
   if before and after:
    a=max(before,key=lambda j:rowids[j]['time_seconds']);b=min(after,key=lambda j:rowids[j]['time_seconds'])
    sa,sb=float(vector@x[indices[a]]),float(vector@x[indices[b]])
    if labels[a]==labels[b] and len(labels[a])==1 and labels[a][0]==best and min(sa,sb)>=.90 and gs>=.87 and gm>=.015:
     places=labels[a];score=min(sa,sb);margin=gm;evidence=[a,b];reason='short_context_bridge'
  record={'frame_id':fid,'time':r['time_seconds'],'shot':shot(r['time_seconds']),'score':score,'margin':margin,'reference_ids':evidence,'best_reference_place':best,'best_reference_score':gs,'best_reference_margin':gm}
  if places:
   record.update(locations=list(places),reason=reason);proposals.append(record)
  else:record.update(reason='needs_visual_check');remaining.append(record)
 result={'created_at':now(),'target_frames':len(target),'checked_reference_frames':sum(len(v) for v in refs.values()),'references_by_place':{k:len(v) for k,v in refs.items()},'proposals':proposals,'remaining':remaining,'excluded':excluded}
 (RUN/'proposals.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k not in ('proposals','remaining','excluded')}|{'proposed':len(proposals),'by_reason':dict(Counter(p['reason'] for p in proposals)),'by_place':dict(Counter('+'.join(p['locations']) for p in proposals)),'remaining':len(remaining),'excluded':len(excluded)}),flush=True)

def apply():
 s=Store();payload=json.loads((RUN/'proposals.json').read_text());approved=[p for p in payload['proposals'] if not p.get('rejected')];stamp=now().replace(':','').replace('+','_');backup=RUN/f'before_apply_{stamp}.sqlite3';applied=[];skipped=[]
 with s.connect() as c:
  with sqlite3.connect(backup) as dest:c.backup(dest)
  for p in approved:
   fid=p['frame_id'];old=c.execute('SELECT * FROM frame_locations WHERE frame_id=?',(fid,)).fetchone()
   if not old or old['source']=='manual' or old['location']!='unknown' or c.execute("SELECT 1 FROM frame_location_tags WHERE frame_id=? AND source='manual'",(fid,)).fetchone() or c.execute('SELECT 1 FROM frame_character_locations WHERE frame_id=?',(fid,)).fetchone():skipped.append(fid);continue
   places=p['locations'];method='reviewed_scene_resolution_v3:'+p['reason']
   c.execute('UPDATE frame_locations SET location=?,source=?,score=?,margin=?,method=?,updated_at=? WHERE frame_id=?',(places[0],'automatic',p['score'],p['margin'],method,now(),fid))
   c.execute("DELETE FROM frame_location_tags WHERE frame_id=? AND source!='manual'",(fid,))
   if len(places)>1:c.executemany('INSERT INTO frame_location_tags VALUES (?,?,?,?,?)',[(fid,k,'automatic',method,now()) for k in places])
   c.execute('INSERT INTO location_edits(frame_id,before_json,after_json,created_at) VALUES (?,?,?,?)',(fid,json.dumps(dict(old)),json.dumps({'automatic_locations':places,'reason':p['reason'],'reference_ids':p['reference_ids']}),now()));applied.append(fid)
 with s.connect() as c:
  c.execute('ATTACH DATABASE ? AS previous',(str(backup),))
  for t in ['detections','detection_runs','frame_roles','frame_character_locations']:
   for a,b in [('main','previous'),('previous','main')]:assert c.execute(f'SELECT COUNT(*) FROM (SELECT * FROM {a}.{t} EXCEPT SELECT * FROM {b}.{t})').fetchone()[0]==0,t
  assert c.execute("SELECT COUNT(*) FROM (SELECT * FROM previous.frame_locations WHERE source='manual' EXCEPT SELECT * FROM main.frame_locations WHERE source='manual')").fetchone()[0]==0
  left=c.execute("SELECT COUNT(*) FROM frame_locations WHERE location='unknown'").fetchone()[0]
 result={'created_at':now(),'backup':str(backup),'applied':len(applied),'applied_ids':applied,'skipped_changed_since_proposal':skipped,'remaining_unclassified':left,'human_labels_unchanged':True,'identity_changes':0}
 (RUN/'applied.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='applied_ids'}),flush=True)

if __name__=='__main__':apply() if '--apply' in sys.argv else propose()
