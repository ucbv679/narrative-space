"""Resumable local CLIP place classification of full-film sampled frames."""
import os,sys,json,time,hashlib,sqlite3
from pathlib import Path
APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP))
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['OMP_NUM_THREADS']='4'
os.environ['MPLCONFIGDIR']=str(APP/'data/matplotlib')
from database import Store,now
from locations import PLACES,initialise

OUT=APP/'data/location_analysis';MODEL=Path('/Users/luoyongsheng/Documents/AI\u89c6\u89c9\u6a21\u578b\u5de5\u4f5c\u574a/workshop2_data/checkpoints/clip-vit-base-patch32')
PROMPTS={
'coach':['A movie frame inside a small horse-drawn stagecoach carriage, upholstered seats and curtained windows.',
 'The interior cabin of an old stagecoach, passengers sitting on benches facing one another.',
 'A close-up inside a horse-drawn carriage with soft padded seats and small windows.',
 'An old enclosed carriage passenger compartment with fabric curtains and seats.'],
'snow':['A movie frame outdoors in snowy mountains, snow-covered ground and trees.',
 'An exterior winter landscape in a snowstorm, a horse-drawn wagon on a snowy road.',
 'People standing outside a wooden cabin in deep snow and freezing weather.',
 'An outdoor scene in a white snowy forest with horses and a stagecoach.'],
'lodge':['A movie frame inside a large rustic wooden tavern, tables, chairs, bar counter and shelves.',
 'The main room of an old wooden frontier trading post, a stove and a fireplace.',
 'People talking in a dim wooden saloon room with beams, merchandise shelves and furniture.',
 'A close-up inside a rustic haberdashery lodge, wooden walls, tables and shelves in the background.'],
'cellar':['A movie frame in a dark cramped cellar beneath wooden floorboards, a trapdoor opening above.',
 'A person hiding under the floor of a wooden building in a small basement.',
 'Inside a dark low-ceilinged cellar, looking up through an open floor hatch.',
 'A small underground storage space under wooden floor planks.'],
'other':['A movie frame inside an ordinary bedroom, kitchen, stable or another interior room.',
 'A close-up with an indistinct dark background and no visible setting.',
 'An indoor room whose location cannot be identified from the image.'],
'titles':['Movie opening titles, end credits, large text on a black background.',
 'A film title card with lettering and no visible story location.',
 'Scrolling white end-credit text on a black screen.']}


def save(name,value):
    p=OUT/name;q=p.with_suffix(p.suffix+'.tmp');q.write_text(json.dumps(value,indent=2));q.replace(p)


def main():
    import numpy as np,torch
    from PIL import Image,ImageOps
    from transformers import CLIPModel,CLIPProcessor
    torch.set_num_threads(4);OUT.mkdir(exist_ok=True);store=Store();initialise(store)
    with store.connect() as c:
        rows=[dict(r) for r in c.execute('SELECT id,image_path,width,height,active_top,active_bottom,time_seconds FROM frames WHERE dataset_id=1 ORDER BY time_seconds')]
        if not (OUT/'before_locations.sqlite3').exists():
            with sqlite3.connect(OUT/'before_locations.sqlite3') as backup:c.backup(backup)
    fingerprint=hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest();done=0
    if (OUT/'progress.json').exists():
        old=json.loads((OUT/'progress.json').read_text())
        if old.get('fingerprint')!=fingerprint:raise ValueError('Frame geometry changed; start a new feature cache.')
        done=old.get('completed',0)
    progress={'completed':done,'fingerprint':fingerprint,'total':len(rows)}
    start=time.monotonic();features=np.lib.format.open_memmap(OUT/'features.npy',mode='r+' if (OUT/'features.npy').exists() else 'w+',dtype='float32',shape=(len(rows),512))
    model=CLIPModel.from_pretrained(MODEL,local_files_only=True).eval();processor=CLIPProcessor.from_pretrained(MODEL,local_files_only=True)
    keys=list(PROMPTS);texts=[p for key in keys for p in PROMPTS[key]]
    with torch.inference_mode():
        output=model.get_text_features(**processor(text=texts,return_tensors='pt',padding=True,truncation=True))
        v=output.pooler_output if hasattr(output,'pooler_output') else output
        v=v/v.norm(dim=-1,keepdim=True);prototypes=[];offset=0
        for key in keys:
            mean=v[offset:offset+len(PROMPTS[key])].mean(0);prototypes.append(mean/mean.norm());offset+=len(PROMPTS[key])
        prototype=torch.stack(prototypes).cpu().numpy()
    for offset in range(done,len(rows),12):
        batch=rows[offset:offset+12];images=[]
        for r in batch:
            with Image.open(r['image_path']) as source:
                im=source.convert('RGB').crop((0,r['active_top'],r['width'],r['active_bottom']))
                images.extend([ImageOps.pad(im,(224,224),color=(127,127,127)),ImageOps.fit(im,(224,224))])
        inputs=processor(images=images,return_tensors='pt',do_resize=False,do_center_crop=False)
        with torch.inference_mode():
            output=model.get_image_features(**inputs);v=output.pooler_output if hasattr(output,'pooler_output') else output
            v=v/v.norm(dim=-1,keepdim=True);v=v.reshape(len(batch),2,512).mean(1);v=v/v.norm(dim=-1,keepdim=True)
        features[offset:offset+len(batch)]=v.cpu().numpy();features.flush()
        progress={'status':'extracting','completed':offset+len(batch),'total':len(rows),'fingerprint':fingerprint,'updated_at':now(),'elapsed_seconds':round(time.monotonic()-start,1)}
        save('progress.json',progress)
        if offset%120==0:print(json.dumps(progress),flush=True)
    np.save(OUT/'prototypes.npy',prototype)
    scores=np.asarray(features)@prototype.T;np.save(OUT/'scores.npy',scores);save('frames.json',rows);save('prompts.json',PROMPTS)
    predictions=[]
    for i,r in enumerate(rows):
        order=np.argsort(scores[i])[::-1];top,second=order[:2];key=keys[top];score=float(scores[i,top]);margin=float(score-scores[i,second])
        label=key if key!='other' and score>=.22 and margin>=.012 else 'unknown'
        if label in ('titles','cellar'):label='unknown'
        predictions.append({'frame_id':r['id'],'time_seconds':r['time_seconds'],'location':label,'suggested':key,'score':score,'margin':margin,'scores':{k:float(scores[i,j]) for j,k in enumerate(keys)}})
    from locations import save_predictions
    save_predictions(store,predictions,'local_clip_location_v1')
    from collections import Counter
    summary={'status':'complete','frames':len(rows),'by_location':dict(Counter(p['location'] for p in predictions)),'method':'Local CLIP, whole-picture and centre views; text ensemble; uncertain images remain unknown.','score_threshold':.22,'margin_threshold':.012,'elapsed_seconds':round(time.monotonic()-start,1),'identity_changes':0}
    save('predictions.json',predictions);save('summary.json',summary);save('progress.json',{**progress,**summary});print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
