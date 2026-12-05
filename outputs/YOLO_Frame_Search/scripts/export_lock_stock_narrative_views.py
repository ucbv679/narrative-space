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
OUTPUT = APP / 'static/narrative-space/lock-stock'
VIEWS = {
    'E01': ('The street sale and escape', 'A public platform narrows into an alley with exits facing away from one another.'),
    'E02': ('Putting together the stake', 'Three short branches converge on the entrance to the game. A separate sightline marks the phone call.'),
    'E03': ('The two houses next door', 'Two parallel floors share one thick wall. Their entrances face different ways.'),
    'E04': ('The Sloane house', 'A narrow entry leads to a separate courtyard and rooms divided by a grille.'),
    'E05': ('From the bar to the boxing gym', 'The open meeting platform narrows to a single entrance.'),
    'E06': ('The guns leave the country house', 'A separate route passes through a collection room with only one exit.'),
    'E07': ('The game and the debt', 'Successively narrower portals descend to the room where Eddy takes on the debt.'),
    'E08': ('News of the debt spreads', 'The chamber has two exits, one toward Eddy’s friends and one toward Harry’s office.'),
    'E09': ('Overhearing the neighbors', 'A horizontal slit carries sound across the shared wall without allowing passage.'),
    'E10': ('Planning the intercept', 'A turning route on Eddy’s side creates a pocket to wait in.'),
    'E11': ('The guns reach Tom', 'The guns follow an elevated route past the houses, above the route used for the stolen goods.'),
    'E12': ('Dog’s group enters the Sloane house', 'The court and stairs divide people among rooms that remain partly visible to each other.'),
    'E13': ('The goods leave the Sloane house', 'The exits from the separate rooms feed into a shared return route.'),
    'E14': ('Eddy’s group intercepts the goods', 'Two approaches meet on a narrow landing by the neighboring house.'),
    'E15': ('Rory follows the goods back', 'Separate approaches turn back toward the same pair of houses.'),
    'E16': ('Different routes, one address', 'Routes cross at different heights as separate groups turn toward the houses.'),
    'E17': ('A passage through the wall', 'A breach in the same wall now lets people cross between the two houses.'),
    'E18': ('Arriving after the clash', 'Two offset thresholds let the same platform register different arrivals.'),
    'E19': ('The guns return to Harry', 'Several routes meet again on a smaller platform representing Harry’s office.'),
    'E20': ('The bag leaves by car', 'A descending route skirts the office and heads back toward the bar.'),
    'E21': ('The bag brings back a clue', 'The return to JD’s bar opens a sightline toward the bridge.'),
    'E22': ('The call on the bridge', 'The bridge cantilevers over a gap, leaving Tom’s decision unresolved.'),
}
MARKER_OFFSETS = {
    'E01': [-.8, -.6, 1.8], 'E03': [-1.15, 0, 2.0], 'E05': [-.5, -1.0, 2.0],
    'E09': [0, -.6, 3.4], 'E10': [-1.05, .3, 1.7], 'E12': [0, .4, 2.5],
    'E14': [.2, -1.4, 1.7], 'E15': [.5, .3, 1.75], 'E17': [.25, .5, 2.7],
    'E18': [-.75, .3, 1.5], 'E21': [0, -1.05, 1.7], 'E22': [.45, -.5, 1.8],
}


def main():
    data = json.loads((APP / 'data/film_projects/lock-stock/architecture-events-draft.json').read_text())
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
            xyz=list(marker.location), eye=[13, -25, 12] if code == 'E22' else [15, -20, 12], frames=frames,
            markerOffset=MARKER_OFFSETS.get(code, [0, 0, 1.8]),
        ))

    OUTPUT.mkdir(exist_ok=True)
    counts = export_mesh(scene, OUTPUT)
    center = [0, 0, 3.8]
    x, y, z = [position - target for position, target in zip(scene.camera.location, center, strict=True)]
    view = dict(yaw=atan2(y, x), pitch=atan2(z, hypot(x, y)), zoom=1, center=center,
                halfWidth=46.25, halfHeight=27)
    (OUTPUT / 'study.json').write_text(json.dumps(dict(nodes=nodes, counts=counts, view=view), indent=2) + '\n')


if __name__ == '__main__':
    main()
