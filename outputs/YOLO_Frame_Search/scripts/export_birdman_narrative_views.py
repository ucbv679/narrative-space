"""Export the Birdman study for the Frame Index 3D viewer."""
import json
from math import atan2, hypot
from pathlib import Path
import sqlite3
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_blade_narrative_views import export_mesh

APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / 'static/narrative-space/birdman'
VIEWS = {
    'E01': ('Falling and levitating', 'A suspended platform marks Riggan’s first appearance in the dressing room.'),
    'E02': ('The first passage to the stage', 'A low backstage corridor opens into the full height of the stage.'),
    'E03': ('The rehearsal breaks off', 'An opening through the stage floor marks the interruption.'),
    'E04': ('Back to the dressing room', 'An inner path returns to the same private room.'),
    'E05': ('Mike joins the rehearsal', 'A second approach leads back to the shared stage.'),
    'E06': ('The work behind the stage', 'Narrow service rooms open onto the backstage circuit.'),
    'E07': ('The preview from the wings', 'The wings and the stage share a view through a narrow opening.'),
    'E08': ('The first trip outside', 'A short branch leaves backstage and reaches the bar.'),
    'E09': ('Sam confronts Riggan', 'A low room turns away from the central stage.'),
    'E10': ('Another preview', 'The same route passes a second group of side rooms.'),
    'E11': ('Sam and Mike on the rooftop', 'The backstage passage rises to a narrow platform open to the sky.'),
    'E12': ('A return to the rooftop', 'A second approach reaches the same roof edge above the stage.'),
    'E13': ('Locked out at the side door', 'A blind wall cuts off the short route back inside.'),
    'E14': ('The street detour', 'The route runs from the side door to the front entrance and back to the stage through the auditorium.'),
    'E15': ('Riggan and the critic', 'The bar becomes a place for two people to face each other.'),
    'E16': ('The flight sequence', 'An open-ended span gives form to the film’s shift into subjective imagery.'),
    'E17': ('Before opening night', 'The inner circuit returns from the dressing room to an opening facing the stage.'),
    'E18': ('The performance breaks', 'The final approach to the stage ends at a break in the floor.'),
    'E19': ('The hospital visit', 'The hospital sits apart from the theater on its own raised platform.'),
    'E20': ('Sam at the window', 'Two openings frame a drop. The space beyond the window is left empty.'),
}
MARKER_OFFSETS = {
    'E01': [-1.4, -1.6, 2.6], 'E02': [0, -.9, 1.5], 'E03': [.3, -1.7, 1.8],
    'E04': [-1.2, 1.2, 2.25], 'E07': [-1.15, -.45, 2.35], 'E08': [1.6, -.7, 1.9],
    'E11': [-.5, -.5, 2.5], 'E12': [.6, 1.25, 1.9], 'E15': [-.6, -.55, 1.55],
    'E19': [-.35, .25, 2.75], 'E20': [.85, .4, 2.45],
}


def main():
    data = json.loads((APP / 'data/film_projects/birdman/architecture-events-draft.json').read_text())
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
            xyz=list(marker.location), eye=[27, -13, 10] if code in {'E19', 'E20'} else [11, -16, 10], frames=frames,
            markerOffset=MARKER_OFFSETS.get(code, [0, 0, 1.8]),
        ))

    OUTPUT.mkdir(exist_ok=True)
    counts = export_mesh(scene, OUTPUT)
    center = [0, 0, 5.8]
    x, y, z = [position - target for position, target in zip(scene.camera.location, center, strict=True)]
    view = dict(yaw=atan2(y, x), pitch=atan2(z, hypot(x, y)), zoom=1, center=center,
                halfWidth=45.75, halfHeight=26)
    (OUTPUT / 'study.json').write_text(json.dumps(dict(nodes=nodes, counts=counts, view=view), indent=2) + '\n')


if __name__ == '__main__':
    main()
