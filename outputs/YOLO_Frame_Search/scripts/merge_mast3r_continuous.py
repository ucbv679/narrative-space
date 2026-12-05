"""Align accepted local patches through shared-frame 3D points, with held-out checks."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
APP=Path(__file__).resolve().parents[1]
ROOT=APP/'data/spatial_layout_trial';OUT=ROOT/'mast3r_results'

def sim3(a,b):
    ac=a-a.mean(0);bc=b-b.mean(0)
    u,s,vt=np.linalg.svd(bc.T@ac/len(a));sign=np.eye(3);sign[2,2]=np.linalg.det(u@vt)
    r=u@sign@vt;scale=np.sum(s*np.diag(sign))/np.mean(np.sum(ac*ac,axis=1))
    return scale,r,b.mean(0)-scale*(a.mean(0)@r.T)

def transform(p,t):
    s,r,b=t;return s*(p@r.T)+b

def fit_checked(a,b,pixels):
    finite=np.isfinite(a).all(1)&np.isfinite(b).all(1)&(a[:,2]>0)&(b[:,2]>0)
    a,b,pixels=a[finite],b[finite],pixels[finite]
    if len(a)<100:return None,{'accepted':False,'reason':'Too few shared background samples.'}
    spread=float(np.linalg.norm(np.quantile(b,.95,axis=0)-np.quantile(b,.05,axis=0)))
    train=np.arange(len(a))%4!=0;test=~train;keep=train.copy()
    for _ in range(7):
        t=sim3(a[keep],b[keep]);err=np.linalg.norm(transform(a,t)-b,axis=1)
        keep=train & (err<=np.quantile(err[train],.7))
    err=np.linalg.norm(transform(a,t)-b,axis=1)/max(spread,1e-8)
    med=float(np.median(err[test]));q90=float(np.quantile(err[test],.9));fraction=float(np.mean(err[test]<.05))
    accepted=bool(.5<t[0]<2 and med<.025 and q90<.08 and fraction>.7)
    metrics={'accepted':accepted,'scale_factor':float(t[0]),'shared_samples':len(a),'held_out_samples':int(test.sum()),'held_out_median_relative_error':med,'held_out_p90_relative_error':q90,'held_out_fraction_below_5pct':fraction,'normalizer':'5th–95th percentile 3D scene diagonal; not real-world units'}
    return t,metrics

def main():
    summary=json.loads((OUT/'summary.json').read_text());by_pair={tuple(r['pair']):r for r in summary['pairs']}
    base=np.load(OUT/'2430_2434.npz')
    clouds=[base['points']];colors=[base['colors']]
    world={2430:base['points1'],2434:base['points2']};masks={}
    for pair in [(2430,2440),(2440,2460),(2460,2470),(2470,2490)]:
        file=OUT/f'{pair[0]}_{pair[1]}.npz'
        if not file.exists():continue
        z=np.load(file)
        for n,t in enumerate(pair,1):masks[t]=z[f'mask{n}']
    steps=[];accepted_pairs=[]
    for pair in [(2430,2440),(2440,2460),(2460,2470),(2470,2490)]:
        record=by_pair.get(pair);file=OUT/f'{pair[0]}_{pair[1]}.npz'
        if not record or not file.exists():continue
        if not record['passes_internal_consistency']:
            steps.append({'pair':list(pair),'accepted':False,'reason':'Failed independent camera / image-coverage check.'});continue
        a,b=pair
        if a not in world:
            steps.append({'pair':list(pair),'accepted':False,'reason':'No verified connection to the reference patch.'});continue
        z=np.load(file);h,w=z['points1'].shape[:2];yy,xx=np.indices((h,w))
        mask=z['mask1'] & (z['conf1']>2) & (yy%3==0) & (xx%3==0)
        if a in masks:mask &= masks[a]
        t,metrics=fit_checked(z['points1'][mask],world[a][mask],np.stack([xx[mask],yy[mask]],axis=-1))
        steps.append({'pair':list(pair),**metrics})
        if not metrics['accepted']:continue
        clouds.append(transform(z['points'],t));colors.append(z['colors']);world[b]=transform(z['points2'],t)
        accepted_pairs.append(list(pair))
    points=np.concatenate(clouds);rgb=np.concatenate(colors)
    diagonal=float(np.linalg.norm(np.quantile(base['points'],.95,axis=0)-np.quantile(base['points'],.05,axis=0)))
    voxel=diagonal*.004
    keys=np.floor(points/voxel).astype('int64');_,indices=np.unique(keys,axis=0,return_index=True)
    original_voxels=len(np.unique(np.floor(base['points']/voxel).astype('int64'),axis=0))
    points=points[indices];rgb=rgb[indices]
    np.savez_compressed(OUT/'continuous_merged.npz',points=points,colors=rgb)
    with (OUT/'continuous_merged.ply').open('w') as f:
        f.write('ply\nformat ascii 1.0\ncomment MASt3R pilot; scale and floor plane unverified\nelement vertex '+str(len(points))+'\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
        for p,c in zip(points,rgb):f.write(' '.join(map(str,[*p,*map(int,c)]))+'\n')
    times=sorted(world)
    contact=Image.new('RGB',(960,((len(times)+1)//2)*200),'#f3f3ed');d=ImageDraw.Draw(contact)
    for i,t in enumerate(times):
        im=Image.open(ROOT/f'view_{t:06d}.jpg');im.thumbnail((470,173));x=i%2*480;y=i//2*200;contact.paste(im,(x,y));d.text((x+6,y+175),f'{t//60:02}:{t%60:02} | connected source view',fill='#213b34')
    contact.save(OUT/'continuous_sources.jpg')
    report={'status':'complete','reference_pair':[2430,2434],'source_times':times,'accepted_added_pairs':accepted_pairs,'steps':steps,'points':len(points),'reference_occupied_voxels':original_voxels,'additional_occupied_voxels':len(points)-original_voxels,'voxel_size_relative_to_reference_diagonal':.004,'floor_plane_verified':False,'metric_scale_verified':False,'meaning':'Merged only camera-consistent pairs with a shared-frame 3D alignment check. No unseen architecture has been added.'}
    (OUT/'continuous_summary.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=='__main__':main()
