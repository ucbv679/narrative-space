"""Refine local CLIP predictions with visually checked film-specific place references."""
import sys,json,sqlite3
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps,ImageDraw
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP))
from database import Store,now
from locations import PLACES
OUT=APP/'data/location_analysis'
REFERENCES={
 'coach':[480,654,786,888,1020,1476,1680,1920,2040],
 'snow':[240,438,720,960,1200,1440,2160,2220,2640,7200,7920],
 'lodge':[2280,2340,2400,2460,2520,2580,2880,3120,3360,3600,3840,4080,4320,4800,5040,5280,5520,5760,6000,6240,6480,6720,6960,7440,7680,8160,8220,8250,8280,8310,8340,8370,8430,8460,8490,8520,8550,8580,8610,8640,8880,9120,9360,9600],
 'stable':[2700],
 'titles':[9840],
}

def main(write=False):
 s=Store();n=json.loads((OUT/'progress.json').read_text())['completed']
 with s.connect() as c:rows=[dict(r) for r in c.execute('SELECT * FROM frames WHERE dataset_id=1 ORDER BY time_seconds')]
 x=np.load(OUT/'features.npy',mmap_mode='r')[:n];text=x@np.load(OUT/'prototypes.npy').T
 refs={k:[min(range(len(rows)),key=lambda i:abs(rows[i]['time_seconds']-t)) for t in ts] for k,ts in REFERENCES.items()}
 refs={k:[i for i in ids if i<n] for k,ids in refs.items()};keys=[k for k,ids in refs.items() if ids]
 similarities=[]
 for k in keys:
  sim=x@x[refs[k]].T
  # Use the nearest two checked views, avoiding dilution by different shot angles.
  similarities.append(np.sort(sim,axis=1)[:,-min(2,sim.shape[1]):].mean(axis=1))
 scores=np.stack(similarities,axis=1);pred=[]
 for i,row in enumerate(rows[:n]):
  rank=np.argsort(scores[i])[::-1];j=rank[0];key=keys[j];score=float(scores[i,j]);gap=float(score-scores[i,rank[1]])
  label=key if score>=.72 and gap>=.025 else 'unknown'
  if label=='stable' and score<.94:label='unknown'
  # Cellars need explicit evidence from the text classifier, rather than darkness alone.
  tr=np.argsort(text[i])[::-1];tgap=float(text[i,tr[0]]-text[i,tr[1]])
  if tr[0]==3 and text[i,3]>=.28 and tgap>=.06 and (score<.80 or label=='unknown'):label='cellar'
  if label=='unknown' and tr[0]==5 and tgap>=.025 and text[i,5]>=.27:label='titles'
  if label in ('titles','cellar'):label='unknown'
  pred.append({'frame_id':row['id'],'time_seconds':row['time_seconds'],'location':label,'suggested':key,'score':score,'margin':gap})
 from collections import Counter
 print(dict(Counter(p['location'] for p in pred)),flush=True)
 (OUT/'reference_predictions.json').write_text(json.dumps(pred,indent=2))
 (OUT/'references.json').write_text(json.dumps({'method':'Visually checked frame locations; CLIP nearest reference views','timestamps':REFERENCES,'frame_ids':{k:[rows[i]['id'] for i in v] for k,v in refs.items()}},indent=2))
 canvas=Image.new('RGB',(1200,len(PLACES)*150),'white');d=ImageDraw.Draw(canvas)
 for ki,k in enumerate(PLACES):
  inds=[i for i,p in enumerate(pred) if p['location']==k];inds=[inds[j] for j in np.linspace(0,len(inds)-1,min(5,len(inds)),dtype=int)] if inds else []
  for j,i in enumerate(inds):
   r=rows[i];p=pred[i]
   with Image.open(r['image_path']) as src:im=ImageOps.contain(src.crop((0,r['active_top'],r['width'],r['active_bottom'])),(235,110))
   canvas.paste(im,(j*240,ki*150));d.text((j*240,ki*150+112),f'{k} {r["time_seconds"]/60:.1f}m {p["score"]:.2f} gap{p["margin"]:.2f}',fill='black')
 canvas.save(OUT/'reference_quality.jpg')
 if write:
  if n!=len(rows):raise ValueError('Wait for full-film feature extraction to finish.')
  from locations import save_predictions
  save_predictions(s,pred,'local_clip_film_reference_v2')
  (OUT/'reference_summary.json').write_text(json.dumps({'frames':len(pred),'by_location':dict(Counter(p['location'] for p in pred)),'method':'local_clip_film_reference_v2','identity_changes':0},indent=2))
if __name__=='__main__':main('--apply' in sys.argv)
