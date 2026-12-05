"""Group existing Fight Club identity proposals by nearby film samples."""
from collections import defaultdict
import json
from pathlib import Path
import sys

from PIL import Image, ImageOps

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from database import Store

folder = APP / 'data/film_projects/fight-club'
dataset = json.loads((folder / 'project.json').read_text())['dataset_id']
out = folder / 'character_detection'
path = out / 'review-groups.json'
previous = json.loads(path.read_text()) if path.is_file() else {}
listed = {item['id'] for groups in previous.values() for block in groups for item in block}
sources = [out/'matches.json', out/'second-pass-approved.json']
scores = {(row['frame_id'], row['role']):row['similarity']
          for source in sources if source.is_file() for row in json.loads(source.read_text())}

with Store().connect() as conn:
    rows = conn.execute('''SELECT d.id,d.role,d.status,d.rejected,f.id frame_id,f.time_seconds,f.image_path
        FROM visible_frames f JOIN detection_runs r ON r.id=f.active_run_id
        JOIN detections d ON d.run_id=r.id
        WHERE f.dataset_id=? AND r.kind='fight_club_face_v1'
        ORDER BY d.role,f.time_seconds,d.id''', (dataset,)).fetchall()

groups = defaultdict(list)
current_role = None
last_time = None
last_pixels = None
for row in rows:
    role, seconds = row['role'], row['time_seconds']
    score = scores.get((row['frame_id'],role))
    if row['id'] in listed or row['rejected'] or row['status']!='automatic_role_match' or score is None:
        continue
    with Image.open(row['image_path']) as image:
        gray = ImageOps.grayscale(image.resize((32,14)))
        pixels = gray.tobytes()
    cut = last_pixels is not None and sum(abs(a-b) for a,b in zip(pixels,last_pixels,strict=True))/len(pixels)>39
    if role != current_role or seconds-last_time>2 or cut or len(groups[role][-1])>=8:
        groups[role].append([])
    groups[role][-1].append({'id':row['id'], 'score':score})
    current_role,last_time,last_pixels = role,seconds,pixels

times = {row['id']:row['time_seconds'] for row in rows}
for role,blocks in previous.items():
    groups[role].extend(blocks)
for blocks in groups.values():
    blocks.sort(key=lambda block: min(times.get(item['id'],float('inf')) for item in block))
temp = path.with_suffix('.new')
temp.write_text(json.dumps(groups,separators=(',',':'))+'\n')
temp.replace(path)
print({role: {'groups':len(blocks),'boxes':sum(len(block) for block in blocks)} for role,blocks in groups.items()})
