"""Export The Grand Budapest Hotel study for the Frame Index 3D viewer."""
import json
from math import atan2, hypot
from pathlib import Path
import sqlite3
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_blade_narrative_views import export_mesh

APP = Path(__file__).resolve().parents[1]
OUTPUT = APP / 'static/narrative-space/grand-budapest-hotel'
VIEWS = {
    'E01': ('The reader at the cemetery', 'An open forecourt leads the reader into the first frame.'),
    'E02': ('The author opens the story', 'The writer’s platform sits between the forecourt and the hotel, with a smaller opening beyond it.'),
    'E03': ('The hotel in 1968', 'An almost empty lobby lies below the 1932 gallery on the same axis.'),
    'E04': ('Dinner opens Zero’s recollection', 'Two people sit at the rear of the lower lobby, facing the opening into the remembered hotel.'),
    'E05': ('Madame D. departs', 'The first scene in the 1932 hotel passes through a narrow frame into the larger gallery.'),
    'E06': ('Zero becomes a lobby boy', 'The service passage runs behind the central axis and meets the guest route at the lobby.'),
    'E07': ('The bakery and the news of the death', 'A short side branch joins the route out of the hotel.'),
    'E08': ('The first train inspection', 'A cross wall interrupts the carriage but leaves a way through.'),
    'E09': ('The will and Boy with Apple', 'A screened inheritance hall gives the painting a narrow exit off the main route.'),
    'E10': ('The painting returns and Gustave is arrested', 'The painting takes a side passage as Gustave’s route drops below the hotel.'),
    'E11': ('The prison visiting room', 'Small openings across thick barriers restrict contact to a narrow view.'),
    'E12': ('The escape plan and Agatha’s help', 'A slit links the route from the bakery to the prison below.'),
    'E13': ('Kovacs is followed', 'Staggered screens break the direct route and leave oblique views between them.'),
    'E14': ('The escape and reunion', 'The passage descends into the prison trench, then climbs outside to the meeting point.'),
    'E15': ('The Society of the Crossed Keys', 'Separated concierge openings pass the call across gaps between buildings.'),
    'E16': ('Following the witness', 'A narrow approach climbs from the hotel network toward the mountains.'),
    'E17': ('The cable car and the monastery', 'A narrow span crosses the valley to a pair of rooms divided by a screen.'),
    'E18': ('The chase in the snow', 'An open ramp folds down toward a sharp edge.'),
    'E19': ('Returning to the occupied hotel', 'Offset barriers interrupt the earlier approach to the 1932 lobby.'),
    'E20': ('The second will behind the painting', 'A drop beside the gallery exposes the upper and lower viewpoints.'),
    'E21': ('The wedding', 'The narrow route opens briefly on an outdoor platform.'),
    'E22': ('The second train inspection', 'The same carriage section returns with its threshold closed.'),
    'E23': ('Back in the 1968 hotel', 'The story returns to the nearly empty lower lobby on the same central axis.'),
    'E24': ('Back to the writer and the reader', 'The nested openings lead back to the forecourt where the story began.'),
}
MARKER_OFFSETS = {
    'E01': [-1,-.6,1.9], 'E02': [.15,-.8,2.2], 'E03': [-1.3,-1,1.8],
    'E04': [-.35,-.75,1.8], 'E05': [-.95,0,2.4], 'E06': [-.3,-.35,2.1],
    'E09': [-1,.5,2.2], 'E11': [-.3,-.65,1.7], 'E12': [.55,-.05,2.1],
    'E15': [0,-.35,2.45], 'E19': [.50,-.55,2.75], 'E20': [0,-.35,2.1],
    'E23': [.85,.8,1.75], 'E24': [.8,-.55,1.95],
}


def main():
    data = json.loads((APP / 'data/film_projects/grand-budapest-hotel/architecture-events-draft.json').read_text())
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
            xyz=list(marker.location), eye=[8, -22, 12] if code in {'E03', 'E05', 'E19', 'E23'} else [15, -21, 14], frames=frames,
            markerOffset=MARKER_OFFSETS.get(code, [0, 0, 1.8]),
        ))

    OUTPUT.mkdir(exist_ok=True)
    counts = export_mesh(scene, OUTPUT)
    center = [0, 0, 4.6]
    x, y, z = [position - target for position, target in zip(scene.camera.location, center, strict=True)]
    view = dict(yaw=atan2(y, x), pitch=atan2(z, hypot(x, y)), zoom=1, center=center,
                halfWidth=52, halfHeight=30)
    (OUTPUT / 'study.json').write_text(json.dumps(dict(nodes=nodes, counts=counts, view=view), indent=2) + '\n')


if __name__ == '__main__':
    main()
