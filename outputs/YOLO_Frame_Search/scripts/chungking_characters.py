"""Find the four Chungking Express leads with reference crops and local models."""
import argparse
from collections import Counter
import json

from fight_club_characters import APP, assign_boxes, read_frames, scan

PROJECT = APP / 'data/film_projects/chungking-express'
CACHE = PROJECT / 'character_detection'
ROLES = {'Cop 223': 'CE223', 'Cop 663': 'CE663', 'Woman in the Blonde Wig': 'CEW', 'Faye': 'CEF'}
RUN_KIND = 'chungking_face_v1'
# The overlapping interval leaves room for the brief handover between storylines.
STORY_WINDOWS = {'Cop 223': (0, 2770), 'Cop 663': (2350, 6012),
                 'Woman in the Blonde Wig': (0, 2500), 'Faye': (2350, 6012)}


def match(*, partial=False):
    import numpy as np

    frames = {frame['id']: frame for frame in read_frames(PROJECT)}
    chunks = sorted(CACHE.glob('faces-*.npz'))
    if not chunks:
        raise ValueError('No face scan batches are available.')
    arrays = {key: [] for key in ['ids', 'boxes', 'features', 'scanned']}
    for path in chunks:
        with np.load(path) as batch:
            for key in arrays:
                arrays[key].append(batch[key])
    ids, boxes, vectors, scanned = (np.concatenate(values) for values in arrays.values())
    if not partial and list(scanned) != list(frames):
        raise ValueError('Face scan is incomplete or the project frames changed.')

    definitions = json.loads((CACHE/'references.json').read_text())
    timestamps = np.asarray([frames[fid]['time_seconds'] for fid in ids])
    centers = (boxes[:, :2]+boxes[:, 2:])/2
    sizes = (boxes[:, 2:]-boxes[:, :2]).min(axis=1)

    def reference_indices(refs):
        indices = []
        for ref in refs:
            options = np.flatnonzero(timestamps == ref['time'])
            if not len(options):
                if partial and ref['time'] not in timestamps:
                    continue
                raise ValueError(f"No reference face at {ref['time']} seconds.")
            distance = np.linalg.norm(centers[options]-ref['center'], axis=1)
            if distance.min() > 24:
                raise ValueError(f"Reference face moved at {ref['time']} seconds.")
            indices.append(options[distance.argmin()])
        return indices

    competing = reference_indices(definitions.get('Other faces', []))
    background = (vectors @ vectors[competing].T).max(axis=1) if competing else np.zeros(len(ids))
    scores = []
    support = []
    for name in ROLES:
        refs = reference_indices(definitions[name])
        if not refs:
            scores.append(np.full(len(ids), -1.0))
            support.append(np.full(len(ids), -1.0))
            continue
        similarities = vectors @ vectors[refs].T
        best = similarities.argmax(axis=1)
        from_another_shot = np.abs(timestamps[refs][None,:]-timestamps[refs][best,None]) >= 12
        scores.append(similarities.max(axis=1))
        support.append(np.where(from_another_shot, similarities, -1).max(axis=1))

    scores = np.stack(scores, axis=1)
    support = np.stack(support, axis=1)
    order = scores.argsort(axis=1)
    picks = {}
    keys = list(ROLES)
    for i, (best, runner_up) in enumerate(zip(order[:,-1], order[:,-2], strict=True)):
        name = keys[best]
        start, end = STORY_WINDOWS[name]
        if not start <= timestamps[i] <= end:
            continue
        similarity = scores[i, best]
        margin = similarity - max(scores[i, runner_up], background[i])
        # Require evidence from a different scene for matches of modest similarity.
        if not (margin >= .13 and sizes[i]>=24 and
                (similarity >= .58 or (similarity >= .50 and support[i, best] >= .39))):
            continue
        frame_id, role = int(ids[i]), ROLES[name]
        record = dict(frame_id=frame_id, time=int(timestamps[i]), role=role,
                      similarity=round(float(similarity),4), margin=round(float(margin),4),
                      face=boxes[i].tolist())
        key = (frame_id, role)
        if key not in picks or picks[key]['similarity'] < record['similarity']:
            picks[key] = record
    result = list(picks.values())
    output = CACHE / ('partial-matches.json' if partial else 'matches.json')
    temp = output.with_suffix('.new')
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    temp.replace(output)
    print(f'{len(scanned)} frames scanned; {dict(Counter(row["role"] for row in result))}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('step', choices=['scan','match','boxes'])
    parser.add_argument('--partial', action='store_true', help='Inspect provisional matches while scanning.')
    args = parser.parse_args()
    CACHE.mkdir(exist_ok=True)
    if args.step == 'scan':
        scan(PROJECT, CACHE)
    elif args.step == 'match':
        match(partial=args.partial)
    else:
        assign_boxes(project=PROJECT, cache=CACHE, role_keys=ROLES,
                     run_kind=RUN_KIND, face_box_method='chungking_face_box_v1')
