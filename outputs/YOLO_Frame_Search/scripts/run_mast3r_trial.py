"""MASt3R pair reconstruction with independent correspondence/PnP checks."""
import os, sys, json, time, gc, sqlite3
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
ROOT=APP/'data/spatial_layout_trial'
sys.path[:0]=[str(ROOT/'deps'),str(ROOT/'vendor/mast3r')]
os.environ['MPLCONFIGDIR']=str(APP/'data/matplotlib')
os.environ['OMP_NUM_THREADS']='4'
import numpy as np
import torch, cv2
from PIL import Image,ImageDraw
from mast3r.model import AsymmetricMASt3R
from mast3r.fast_nn import fast_reciprocal_NNs
from dust3r.utils.image import load_images, rgb
from dust3r.inference import inference
from dust3r.post_process import estimate_focal_knowing_depth

OUT=ROOT/'mast3r_results'
PAIRS=[(2430,2434),(2430,2490),(3240,3300),(2450,3300),
       (2430,2440),(2440,2460),(2460,2470),(2470,2490)]

def write_json(name,value):
    p=OUT/name;p.write_text(json.dumps(value,indent=2))

def static_mask(t,shape):
    h,w=shape;mask=np.ones((h,w),bool)
    with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro',uri=True) as c:
        r=c.execute('SELECT active_run_id,width,active_top,active_bottom FROM frames WHERE dataset_id=1 AND time_seconds=?',(t,)).fetchone()
        run,iw,top,bottom=r
        # load_images crops image centre to multiples of 16, so use actual prepared image geometry.
        source=Image.open(ROOT/f'view_{t:06d}.jpg');nw=512;nh=round(source.height*nw/source.width)
        dx=(nw-w)/2;dy=(nh-h)/2
        for x1,y1,x2,y2 in c.execute("SELECT x1,y1,x2,y2 FROM detections WHERE run_id=? AND class_name='person' AND rejected=0",(run,)):
            xa=max(0,int(x1/iw*nw-dx)-4);xb=min(w,int(x2/iw*nw-dx)+4)
            ya=max(0,int((y1-top)/(bottom-top)*nh-dy)-4);yb=min(h,int((y2-top)/(bottom-top)*nh-dy)+4)
            mask[ya:yb,xa:xb]=False
    return mask

def main():
    OUT.mkdir(parents=True,exist_ok=True);torch.set_num_threads(4)
    checkpoint=ROOT/'models/MASt3R_ViTLarge_BaseDecoder_512_catmlpdpt_metric.pth'
    print('Loading MASt3R on CPU',flush=True);start=time.monotonic()
    model=AsymmetricMASt3R.from_pretrained(str(checkpoint)).eval()
    report=json.loads((OUT/'summary.json').read_text())['pairs'] if (OUT/'summary.json').exists() else []
    for ta,tb in PAIRS:
        if any(r['pair']==[ta,tb] for r in report):continue
        for t in (ta,tb):
            target=ROOT/f'view_{t:06d}.jpg'
            if not target.exists():
                with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro',uri=True) as c:
                    r=c.execute('SELECT image_path,width,active_top,active_bottom FROM frames WHERE dataset_id=1 AND time_seconds=?',(t,)).fetchone()
                im=Image.open(r[0]).convert('RGB').crop((0,r[2],r[1],r[3]));im.thumbnail((960,960));im.save(target)
        name=f'{ta}_{tb}';print(f'PAIR {name}',flush=True)
        ims=load_images([str(ROOT/f'view_{t:06d}.jpg') for t in (ta,tb)],size=512)
        pred=inference([(ims[0],ims[1]),(ims[1],ims[0])],model,'cpu',batch_size=1)
        a,b=pred['pred1'],pred['pred2']
        p1=a['pts3d'][0].numpy();p2=b['pts3d_in_other_view'][0].numpy()
        h,w=p1.shape[:2];h2,w2=p2.shape[:2]
        f1=float(estimate_focal_knowing_depth(a['pts3d'][0:1],torch.tensor([[w/2,h/2]]),focal_mode='weiszfeld')[0])
        f2=float(estimate_focal_knowing_depth(a['pts3d'][1:2],torch.tensor([[w2/2,h2/2]]),focal_mode='weiszfeld')[0])
        xy1,xy2=fast_reciprocal_NNs(a['desc'][0],b['desc'][0],subsample_or_initxy1=12,device='cpu')
        m1=static_mask(ta,(h,w));m2=static_mask(tb,(h2,w2))
        valid=m1[xy1[:,1],xy1[:,0]] & m2[xy2[:,1],xy2[:,0]]
        valid &= (xy1[:,0]>8)&(xy1[:,0]<w-8)&(xy1[:,1]>8)&(xy1[:,1]<h-8)&(xy2[:,0]>8)&(xy2[:,0]<w2-8)&(xy2[:,1]>8)&(xy2[:,1]<h2-8)
        xy1=xy1[valid];xy2=xy2[valid]
        xyz=p1[xy1[:,1],xy1[:,0]]
        K=np.float64([[f2,0,w2/2],[0,f2,h2/2],[0,0,1]])
        cv2.setRNGSeed(42)
        ok,rvec,tvec,inl=cv2.solvePnPRansac(xyz.astype('float64'),xy2.astype('float64'),K,None,iterationsCount=2000,reprojectionError=3,confidence=.999,flags=cv2.SOLVEPNP_EPNP) if len(xyz)>=8 else (False,None,None,None)
        ids=inl.ravel() if ok else np.array([],int)
        errors=[];pose=None;coverage=0
        if ok:
            projected=cv2.projectPoints(xyz,rvec,tvec,K,None)[0].reshape(-1,2)
            errors=np.linalg.norm(projected-xy2,axis=1)
            R=cv2.Rodrigues(rvec)[0];pose=np.eye(4);pose[:3,:3]=R.T;pose[:3,3]=-R.T@tvec.ravel()
            coverage=min(cv2.contourArea(cv2.convexHull(np.float32(xy1[ids])))/(w*h),cv2.contourArea(cv2.convexHull(np.float32(xy2[ids])))/(w2*h2))
        consistent=bool(ok and len(ids)>=30 and len(ids)/max(1,len(xy1))>=.35 and coverage>=.04)
        images=[np.uint8(rgb(ims[k]['img'][0])*255) for k in range(2)]
        points=[];colors=[]
        for p,conf,col,mask in zip([p1,p2],[a['conf'][0].numpy(),b['conf'][0].numpy()],images,[m1,m2]):
            selected=mask & np.isfinite(p).all(-1) & (p[...,2]>0) & (conf>max(2,float(np.quantile(conf[mask],.45))))
            yy,xx=np.indices(mask.shape);selected &= (xx%2==0)&(yy%2==0)
            points.append(p[selected]);colors.append(col[selected])
        points=np.concatenate(points);colors=np.concatenate(colors)
        np.savez_compressed(OUT/f'{name}.npz',points=points,colors=colors,points1=p1,points2=p2,conf1=a['conf'][0].numpy(),conf2=b['conf'][0].numpy(),mask1=m1,mask2=m2,xy1=xy1,xy2=xy2,inliers=ids,pose2=pose if pose is not None else np.eye(4),focals=[f1,f2])
        with (OUT/f'{name}.ply').open('w') as f:
            f.write('ply\nformat ascii 1.0\ncomment MASt3R uncalibrated model prediction; scale not verified\nelement vertex '+str(len(points))+'\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
            for p,c in zip(points,colors):f.write(' '.join(map(str,[*p,*map(int,c)]))+'\n')
        canvas=Image.new('RGB',(w+w2,max(h,h2)+45),'#13211f');canvas.paste(Image.fromarray(images[0]),(0,0));canvas.paste(Image.fromarray(images[1]),(w,0));draw=ImageDraw.Draw(canvas)
        for k in ids[::max(1,len(ids)//45)]:
            x,y=xy1[k];u,v=xy2[k];draw.line((int(x),int(y),int(u+w),int(v)),fill='#99f0bd',width=1)
        draw.text((10,h+8),f'{ta//60:02}:{ta%60:02} to {tb//60:02}:{tb%60:02} | {len(ids)}/{len(xy1)} PnP inliers | spatial consistency: {consistent}',fill='white')
        canvas.save(OUT/f'{name}_matches.jpg')
        record={'pair':[ta,tb],'static_reciprocal_matches':len(xy1),'pnp_inliers':len(ids),'pnp_inlier_ratio':len(ids)/max(1,len(xy1)),'image_coverage':coverage,'median_inlier_error_px':float(np.median(errors[ids])) if len(ids) else None,'focals_pixels':[f1,f2],'passes_internal_consistency':consistent,'points':len(points),'pose2':pose.tolist() if pose is not None else None,'meaning':'Internal image consistency only. Scale, floor plane and architectural dimensions remain unverified.'}
        report.append(record);write_json('summary.json',{'model':'naver/MASt3R','status':'running','pairs':report,'elapsed_seconds':round(time.monotonic()-start,1)})
        print(json.dumps(record),flush=True)
        del pred,a,b;gc.collect()
    write_json('summary.json',{'model':'naver/MASt3R','status':'complete','pairs':report,'elapsed_seconds':round(time.monotonic()-start,1),'database_changes':0})

if __name__=='__main__':main()
