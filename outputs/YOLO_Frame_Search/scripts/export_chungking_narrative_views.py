"""Export the Chungking Express study for the Frame Index 3D viewer."""
import json
from math import atan2, hypot
from pathlib import Path
import sqlite3
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_blade_narrative_views import export_mesh

APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / 'static/narrative-space/chungking-express'
VIEWS = {
    'E01': ('The first near encounter', 'Two narrow passages briefly share a sightline before pulling apart.'),
    'E02': ('Waiting by the counter', 'A single approach leads to a small platform facing the counter.'),
    'E03': ('The search for the couriers', 'Several branches leave one platform. Some end at a doorway.'),
    'E04': ('An expiration date for waiting', 'A series of portals narrows until only one opening remains.'),
    'E05': ('Side by side at the bar', 'Two paths share a counter and face in the same direction.'),
    'E06': ('A brief stay at the hotel', 'A low room separates the place to rest from a narrow exit.'),
    'E07': ('The run and the birthday message', 'A rising loop takes the runner away from the other routes.'),
    'E08': ('The two stories meet at the counter', 'A second approach to the counter carries the film from 223 to Faye.'),
    'E09': ('The same order again', 'Repeated visits follow a fixed counter with offset openings.'),
    'E10': ('The letter and the keys', 'An opening lets objects pass between the two sides of a wall while blocking a direct view.'),
    'E11': ('663 talks to household objects', 'Narrow openings give glimpses between the separated spaces of the apartment.'),
    'E12': ('Faye rearranges the apartment', 'A second floor repeats the apartment footprint, with its own entrance and shifted openings.'),
    'E13': ('The flooded apartment', 'Upper and lower routes meet at a shallow sunken pool.'),
    'E14': ('The two Californias', 'The two platforms face each other across an open gap. Each has a separate approach.'),
    'E15': ('A boarding pass in the rain', 'A rising path turns back toward the fast-food counter.'),
    'E16': ('Back at the counter one year later', 'The return approaches the same counter from the other side.'),
}
MARKER_OFFSETS = {
    'E02': [-.75, -.45, 1.55],
    'E08': [-.30, .15, 2.35],
    'E09': [0, -.45, 1.5],
    'E10': [.45, .10, 2.5],
    'E11': [-.75, -.70, 1.45],
    'E12': [.35, .40, 1.85],
    'E16': [.65, -.60, 1.55],
}


def main():
    data = json.loads((APP / 'data/film_projects/chungking-express/architecture-events-draft.json').read_text())
    database = (APP / 'data/frame_index.sqlite3').as_uri()
    with sqlite3.connect(database + '?mode=ro', uri=True) as connection:
        references = dict(connection.execute(
            'SELECT id,time_seconds FROM visible_frames WHERE dataset_id=?', (data['dataset_id'],)
        ))

    scene = bpy.context.scene
    nodes = []
    for event in data['events']:
        code = event['id']
        title, reason = VIEWS[code]
        marker = scene.objects[code + ' | Film evidence']
        frames = [dict(id=frame['frame_id'], time=frame['seconds']) for frame in event['evidence']]
        if any(references.get(frame['id']) != frame['time'] for frame in frames):
            raise ValueError('Film frame reference does not match the project: ' + code)
        nodes.append(dict(
            id=code, title=title, reason=reason, kind='Turning point',
            time=event['film_start'], end=event['film_end'], storyOrder=event['story_order'],
            xyz=list(marker.location), eye=[9, -14, 10], frames=frames,
            markerOffset=MARKER_OFFSETS.get(code, [0, 0, 1.8]),
        ))

    OUTPUT.mkdir(exist_ok=True)
    counts = export_mesh(scene, OUTPUT)
    center = [.35, 0, 1.55]
    x, y, z = [position - target for position, target in zip(scene.camera.location, center, strict=True)]
    view = dict(yaw=atan2(y, x), pitch=atan2(z, hypot(x, y)), zoom=1, center=center,
                halfWidth=40.35, halfHeight=24)
    (OUTPUT / 'study.json').write_text(json.dumps(dict(nodes=nodes, counts=counts, view=view), indent=2) + '\n')


if __name__ == '__main__':
    main()
