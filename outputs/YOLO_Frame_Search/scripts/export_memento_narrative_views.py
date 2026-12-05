"""Publish the Memento model geometry and verified film frame references."""
import json
from math import atan2, hypot
from pathlib import Path
import sqlite3
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_blade_narrative_views import export_mesh

APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / 'static/narrative-space/memento'
DETAILS = {
    'B01': ('Leonard wakes at the motel', 'Repeated walls establish the module he uses to orient himself.'),
    'B02': ('Notes and the phone call', 'The motel module returns with a low slot for communication and a restricted view.'),
    'B03': ('Leonard checks his own notes', 'The openings narrow as Leonard relies more heavily on the clues he has recorded.'),
    'B04': ('The call leads to Jimmy', 'The final motel module opens onto a projecting landing.'),
    'B05': ('Jimmy arrives at the derelict building', 'Two offset walls narrow the approach to the shared platform.'),
    'S01': ('Sammy undergoes memory tests', 'A sunken grid of partitions frames the test. The scene is part of Leonard’s recollection.'),
    'S02': ('Sammy’s wife seeks an answer', 'Offset seats and screens make the conversation visible only at an angle.'),
    'S03': ('The insulin test and care home', 'A series of incomplete partitions ends in a broken connection to the main route.'),
    'J01': ('The Polaroid develops', 'At about 01:39:50, black and white turns to color. Both routes pass through the same platform and vertical slot.'),
    'J02': ('Teddy gives another account', 'Staggered walls allow partial views across a space built for conflicting accounts.'),
    'J03': ('Leonard records Teddy’s license plate', 'An inscription bench links the decision to the later tattoo.'),
    'C01': ('The plate number becomes a tattoo', 'A mark passes from a loose note to a sequence of incised concrete panels.'),
    'C02': ('Leonard meets Natalie at Ferdy’s', 'A counter and a horizontal opening limit what can be seen from either side.'),
    'C03': ('Natalie leaves and returns', 'A return path leads back to the same room through a different opening.'),
    'C04': ('The pursuit reaches Dodd’s door', 'A folded passage exposes one threshold at a time.'),
    'C05': ('Dodd is led out of the motel', 'Staggered openings let the characters converge and then leave in separate directions.'),
    'C06': ('Natalie and Leonard talk about loss', 'Two shallow recesses share a narrow opening.'),
    'C07': ('Natalie hands over the plate lookup', 'A narrow slot places the transfer of information at the center of the room.'),
    'C08': ('Leonard takes Teddy to the building', 'An oblique doorway offers a glimpse of the endpoint before Leonard enters.'),
    'C09': ('Teddy’s death plays in reverse', 'The film opens at the physical end of the route.'),
}
LANES = {'bw': 'Black-and-white strand', 'color': 'Color strand',
         'hinge': 'Convergence', 'memory': 'Disputed recollection'}


def main():
    source = APP / 'data/film_projects/memento/architecture-events-draft.json'
    study = json.loads(source.read_text())
    with sqlite3.connect((APP / 'data/frame_index.sqlite3').as_uri() + '?mode=ro', uri=True) as database:
        times = dict(database.execute('SELECT id,time_seconds FROM visible_frames WHERE dataset_id=?',
                                      (study['dataset_id'],)))
    scene = bpy.context.scene
    nodes = []
    for event in study['events']:
        code = event['id']
        title, reason = DETAILS[code]
        marker = scene.objects[code + ' | Film evidence']
        # Put the representative frame first so it also appears on the model callout.
        frames = [{'id': event['frame'], 'time': event['film_time']}]
        frames.extend({'id': row['frame_id'], 'time': row['seconds']}
                      for row in event['evidence'] if row['frame_id'] != event['frame'])
        if any(times.get(frame['id']) != frame['time'] for frame in frames):
            raise ValueError('Incorrect reference for ' + code)
        nodes.append(dict(id=code, title=title, reason=reason, kind='Turning point',
                          lane=LANES[event['lane']], storyOrder=event['story_order'],
                          time=event['film_start'], end=event['film_end'], xyz=list(marker.location),
                          eye=[12,-22,15], markerOffset=[0,0,6.4 if code=='J01' else 3.25],
                          frames=frames))
    counts = export_mesh(scene, OUTPUT)
    center = [0,0,2.8]
    x,y,z = (coord-target for coord,target in zip(scene.camera.location, center, strict=True))
    view = dict(yaw=atan2(y,x), pitch=atan2(z,hypot(x,y)), zoom=1, center=center,
                halfWidth=52, halfHeight=32, depthRange=66)
    (OUTPUT / 'study.json').write_text(json.dumps(dict(nodes=nodes, counts=counts, view=view, deferUnplacedStory=True), indent=2)+'\n')


if __name__ == '__main__':
    main()
