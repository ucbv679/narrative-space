"""Cross-check tabletop placement and infer single-view fixture positions."""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'validation_55m00'))
from fit_view import WIDTH, HEIGHT

wide = json.loads((ROOT.parent/'validation_55m00/camera_fit.json').read_text())
views = [
    dict(time='55:00',location=wide['location'],target=wide['target'],lens=wide['focal_length_mm'],table=[748,243]),
    dict(time='60:00',location=[-1.77,-3.04,1.49],target=[.70,3.95,1.10],lens=25.,table=[756,220]),
]

def basis(view):
    location=np.array(view['location'])
    direction=np.array(view['target'])-location
    direction /= np.linalg.norm(direction)
    right=np.cross(direction,[0,0,1])
    right /= np.linalg.norm(right)
    return location,direction,right,np.cross(right,direction)

def project_point(view, point):
    location,direction,right,up=basis(view)
    delta=np.array(point)-location
    f=WIDTH*view['lens']/36
    return np.array([WIDTH/2+f*(delta@right)/(delta@direction),HEIGHT/2-f*(delta@up)/(delta@direction)])

def intersect_plane(view, pixel, height):
    origin,direction,right,up=basis(view)
    f=WIDTH*view['lens']/36
    ray=direction+(pixel[0]-WIDTH/2)/f*right-(pixel[1]-HEIGHT/2)/f*up
    factor=(height-origin[2])/ray[2]
    if factor<=0:
        raise ValueError('Landmark ray misses the forward floor plane')
    return origin+factor*ray

before=np.array([2.02,1.12,.87])

def residual(xy):
    center=[*xy,before[2]]
    return np.concatenate([project_point(view,center)-view['table'] for view in views])

fit=least_squares(residual,before[:2],bounds=([.35,-.3],[3.5,3.2]))
after=np.array([*fit.x,before[2]])
for view in views:
    for name, point in [('before',before),('after',after)]:
        xy=project_point(view,point)
        view[name]=xy.tolist()
        view[name+'_error_px']=float(np.linalg.norm(xy-view['table']))

# The post foot is obscured. Choose a depth in front of the wall and
# use the image ray to keep its horizontal placement tied to the film.
wide_origin, wide_forward, wide_right, _ = basis(views[0])
post_ray = wide_forward + (242-WIDTH/2)/(WIDTH*views[0]['lens']/36)*wide_right
post_at_depth = wide_origin + ((3.40-wide_origin[1])/post_ray[1])*post_ray
fixtures={
    'Entrance post':dict(point=[float(post_at_depth[0]),3.40,0.],source=[242,100]),
    'Barrel counter':dict(point=intersect_plane(views[0],[125,170],.96).tolist(),source=[125,170]),
}
data=dict(table_before=before.tolist(),table_after=after.tolist(),views=views,fixtures=fixtures)
(ROOT/'refinement.json').write_text(json.dumps(data,indent=2))
print(json.dumps(data,indent=2))
