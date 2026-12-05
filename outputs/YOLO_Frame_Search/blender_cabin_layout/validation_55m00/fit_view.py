"""Fit a Blender camera to three selected entrance-wall anchors in 55:00."""
from pathlib import Path
import json
import numpy as np
from scipy.optimize import least_squares

OUT = Path(__file__).resolve().parent
WIDTH, HEIGHT = 960, 350
ANCHORS = {
    'Left window center': ([-2.75, 4.215, 1.55], [242, 100]),
    'Right window center': ([2.75, 4.215, 1.55], [775, 109]),
    'Threshold estimate': ([0, 4.03, .07], [508, 202]),
}
TABLE = ([2.02, 1.12, .87], [748, 243])
INITIAL = [0., -2.25, 1.15, 0., 1.15, 23.]

def project(parameters, points):
    x,y,z,target_x,target_z,lens = parameters
    location = np.array((x,y,z))
    forward = np.array((target_x,4.2,target_z)) - location
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0,0,1])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    delta = np.asarray(points) - location
    focal = WIDTH*lens/36
    return np.stack((WIDTH/2 + focal*(delta@right)/(delta@forward),
                     HEIGHT/2 - focal*(delta@up)/(delta@forward)), axis=-1)

def main():
    world, pixels = [np.asarray(values) for values in zip(*ANCHORS.values())]
    candidates = []
    for lens in (21.,23.,25.):
        def residual(position):
            projection = project([*position,lens],world)
            prior = (position-INITIAL[:5])*[4,4,8,4,6]
            return np.r_[(projection-pixels).ravel(),prior]
        fit = least_squares(
            residual,INITIAL[:5],
            bounds=([-2.5,-3.45,.5,-2.,.5],[2.5,-1.25,2.3,2.,2.25]),
        )
        parameters = [*fit.x,lens]
        compared = project(parameters,[TABLE[0]])[0]
        candidates.append(dict(parameters=parameters,table_xy=compared.tolist(),
                               at_height_limit=bool(fit.active_mask[2])))
    parameters = candidates[1]['parameters']
    x,y,z,target_x,target_z,lens = parameters
    records=[]
    for label,(xyz,reference) in [*ANCHORS.items(),('Rectangular tabletop center',TABLE)]:
        predicted=project(parameters,[xyz])[0]
        records.append(dict(label=label, observed=reference, predicted=predicted.tolist(),
                            distance_px=float(np.linalg.norm(predicted-reference)), fit=label in ANCHORS))
    data=dict(time_seconds=3300, resolution=[WIDTH,HEIGHT], location=[x,y,z], target=[target_x,4.2,target_z],
              focal_length_mm=lens, landmarks=records, sensitivity=candidates)
    (OUT/'camera_fit.json').write_text(json.dumps(data,indent=2))
    print(json.dumps(data,indent=2))

if __name__=='__main__':
    main()
