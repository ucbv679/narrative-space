"""Compare VGGT and MASt3R using common static image correspondences."""
import json
import sqlite3
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
import torch

APP = Path(__file__).resolve().parents[1]
ROOT = APP / 'data/spatial_layout_trial'
SOURCE = ROOT / 'mast3r_results'
OUT = ROOT / 'vggt_results'
sys.path[:0] = [str(ROOT / 'deps'), str(ROOT / 'vendor/vggt')]
from vggt.models.vggt import VGGT
from vggt.utils.pose_enc import pose_encoding_to_extri_intri

PAIRS = [(2430, 2434), (2430, 2490), (3240, 3300), (2450, 3300)]
W, H = 518, 182
PAD = 7


def prepare(t):
    image = Image.open(ROOT / f'view_{t:06d}.jpg').convert('RGB')
    full_height = round(image.height * W / image.width)
    full = np.asarray(image.resize((W, full_height)))
    top = (full_height - H) // 2
    pixels = full[top:top + H].copy()
    tensor = torch.from_numpy(np.pad(pixels, ((PAD, PAD), (0, 0), (0, 0)), mode='edge'))
    return pixels, tensor.permute(2, 0, 1).float() / 255, full_height, top


def convert(xy, full_height, top):
    # MASt3R takes the central 512×176 crop from a 512×187 resized frame.
    xy = xy.astype(float).copy()
    xy[:, 0] = (xy[:, 0] + .5) * W / 512 - .5
    xy[:, 1] = (xy[:, 1] + 5 + .5) * full_height / 187 - .5 - top + PAD
    return xy


def assess(pair, prediction, images, references):
    depth = prediction['depth'][0, ..., 0].numpy()
    confidence = prediction['depth_conf'][0].numpy()
    extr, intr = pose_encoding_to_extri_intri(prediction['pose_enc'], depth.shape[-2:])
    extr = extr[0].numpy()
    intr = intr[0].numpy()
    yy, xx = np.indices(depth.shape[-2:])
    pixels = np.stack([xx, yy, np.ones_like(xx)], axis=-1)
    world = []
    for d, e, k in zip(depth, extr, intr):
        camera = (pixels @ np.linalg.inv(k).T) * d[..., None]
        world.append((camera - e[:, 3]) @ e[:, :3])

    a, b = [convert(references[f'xy{i}'], *image[2:]) for i, image in enumerate(images, 1)]
    a_sample = np.rint(a).astype(int)
    point = world[0][a_sample[:, 1], a_sample[:, 0]]
    projected = point @ extr[1, :, :3].T + extr[1, :, 3]
    target = projected @ intr[1].T
    with np.errstate(divide='ignore', invalid='ignore'):
        errors = np.linalg.norm(target[:, :2] / target[:, 2:] - b, axis=1) * 512 / W
    valid = np.isfinite(errors) & (projected[:, 2] > 0)
    ids = np.flatnonzero(valid & (errors <= 3))
    coverage = 0.
    if len(ids) >= 3:
        coverage = min(cv2.contourArea(cv2.convexHull(q[ids].astype(np.float32))) / (W * H) for q in (a, b))
    passes = bool(len(ids) >= 30 and len(ids) / max(len(a), 1) >= .35 and coverage >= .04)

    masks = []
    with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro', uri=True) as db:
        for t in pair:
            run, width, top, bottom = db.execute(
                'SELECT active_run_id,width,active_top,active_bottom FROM frames WHERE dataset_id=1 AND time_seconds=?', (t,)
            ).fetchone()
            mask = np.ones((H, W), np.uint8)
            for x1,y1,x2,y2 in db.execute(
                "SELECT x1,y1,x2,y2 FROM detections WHERE run_id=? AND class_name='person' AND rejected=0", (run,)
            ):
                left, right = int(x1*W/width)-4, int(x2*W/width)+4
                upper, lower = int((y1-top)*H/(bottom-top))-4, int((y2-top)*H/(bottom-top))+4
                cv2.rectangle(mask, (left, upper), (right, lower), 0, -1)
            masks.append(mask.astype(bool))
    xyz, rgb = [], []
    for i in range(2):
        conf = confidence[i, PAD:PAD+H]
        p = world[i][PAD:PAD+H]
        keep = np.isfinite(p).all(-1) & (depth[i, PAD:PAD+H] > 0)
        keep &= (conf >= np.quantile(conf, .45))
        keep &= (xx[PAD:PAD+H] % 2 == 0) & (yy[PAD:PAD+H] % 2 == 0)
        keep &= masks[i]
        xyz.append(p[keep])
        rgb.append(images[i][0][keep])
    points, colors = np.concatenate(xyz), np.concatenate(rgb)
    slug = '_'.join(map(str, pair))
    np.savez_compressed(OUT / f'{slug}.npz', points=points, colors=colors, extrinsics=extr, intrinsics=intr, errors=errors)
    sheet = Image.new('RGB', (W * 2, H + 35), '#14221f')
    for i, image in enumerate(images):
        sheet.paste(Image.fromarray(image[0]), (i * W, 0))
    draw = ImageDraw.Draw(sheet)
    for j in ids[::max(1, len(ids)//40)]:
        draw.line((a[j,0], a[j,1]-PAD, b[j,0]+W, b[j,1]-PAD), fill='#97e7b9')
    draw.text((10,H+9), f'VGGT | {len(ids)}/{len(a)} common matches within 3 px', fill='white')
    sheet.save(OUT / f'{slug}_matches.jpg')
    return dict(pair=list(pair), static_reciprocal_matches=len(a), pnp_inliers=len(ids),
                image_coverage=coverage, median_inlier_error_px=float(np.median(errors[ids])) if len(ids) else None,
                median_all_error_px=float(np.median(errors[valid])) if valid.any() else None,
                passes_internal_consistency=passes, points=len(points))


def main():
    OUT.mkdir(exist_ok=True)
    checkpoint = ROOT / 'models/vggt-1b.pt'
    torch.set_num_threads(4)
    print('Loading VGGT on CPU', flush=True)
    weights = torch.load(str(checkpoint), mmap=True, weights_only=True, map_location='cpu')
    model = VGGT(enable_track=False, enable_point=False).eval()
    result = model.load_state_dict(weights, strict=False, assign=True)
    assert not result.missing_keys, result.missing_keys
    del weights
    results = []
    for pair in PAIRS:
        print('Running', pair, flush=True)
        images = [prepare(t) for t in pair]
        with torch.inference_mode():
            prediction = model(torch.stack([image[1] for image in images]))
        with np.load(SOURCE / ('_'.join(map(str, pair)) + '.npz')) as references:
            results.append(assess(pair, prediction, images, references))
        print(json.dumps(results[-1]), flush=True)
    (OUT / 'summary.json').write_text(json.dumps({'model':'facebook/VGGT-1B', 'pairs':results}, indent=2))


if __name__ == '__main__':
    main()
