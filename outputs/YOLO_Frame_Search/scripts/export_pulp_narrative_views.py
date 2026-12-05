"""Export the Pulp Fiction Blender study for the local Frame Index viewer."""
import json
from pathlib import Path
import sqlite3
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_blade_narrative_views import export_mesh

app = Path(__file__).resolve().parents[1]
project = app / 'data/film_projects/pulp-fiction'
output = app / 'static/narrative-space/pulp-fiction'
views = [
    ('Coffee shop prologue', 'Enter on the side of Pumpkin and Honey Bunny. A screen keeps the second booth out of sight.', (9,-17,11)),
    ('The drive to the apartment', 'A narrow space for two people approaches a recessed entrance.', (-6,-12,8)),
    ('First apartment entrance', 'A long corridor ends in a shared room. An offset wall hides the adjoining compartment.', (10,-14,11)),
    ('The fight deal', 'A small room at the edge of a crossing puts Butch and Marsellus face to face.', (8,-13,9)),
    ('The first visit to Lance', 'An offset entrance establishes a sequence that Vincent will return through later that night.', (10,-13,10)),
    ('Vincent and Mia go out', 'A low, private route opens onto the dance floor and becomes visible from several sides.', (8,-15,11)),
    ('The emergency return', 'Vincent turns back to the earlier threshold. A shorter route leads to the inner room.', (9,-14,9)),
    ('The gold watch', 'A low chamber holds the earliest event. A narrow path connects it to the adult storyline.', (9,-15,11)),
    ('Leaving the fight', 'The route follows the exit from the arena and skips the event inside it.', (8,-14,11)),
    ('The turn at the motel', 'A turn just before the exit brings Butch back toward his apartment.', (6,-13,10)),
    ('Returning for the watch', 'Two blind corners create a sudden encounter on a short approach.', (9,-13,10)),
    ('The street crossing', 'Paths converge at a corner and continue through the same doorway.', (7,-13,9)),
    ('Turning back in the pawnshop', 'One staircase leads down. The other keeps the exit visible when Butch decides to go back.', (9,-12,12)),
    ('Butch and Fabienne leave', 'Their route reaches the edge of the site, away from the film’s final room.', (8,-13,10)),
    ('Second apartment entrance', 'A second approach enters the compartment hidden on the first visit and opens onto the same shared room.', (-12,12,11)),
    ('The car accident', 'A narrow continuation branches away from the earlier route toward an unplanned stop.', (-8,-12,10)),
    ('Jimmie’s house', 'The house, garage and yard form a service route. The change of clothing explains a detail shown earlier in the film.', (8,-15,11)),
    ('The handover', 'The service route ends. Jules and Vincent take the path toward the coffee shop.', (7,-13,10)),
    ('The other booth', 'The same room is seen from Jules and Vincent’s table. The two conversations take place during the same breakfast.', (8,-14,11)),
    ('The coffee shop returns', 'The two booth approaches meet in a common aisle. The final scene continues the robbery that opened the film.', (8,-13,11)),
]
marker_offsets = {
    'E01':[-.7,-.4,1.85], 'E03':[.45,-.25,2.15],
    'E06':[.65,.65,1.75], 'E09':[-.6,-.3,1.8], 'E10':[.8,-.26,2.75],
    'E12':[.35,-.7,2.05], 'E13':[.35,-.9,2.35], 'E15':[-.85,.48,2.85],
    'E17':[0,.4,2.8], 'E18':[.6,.8,2.5], 'E19':[.8,0,1.85], 'E20':[0,.5,2.4],
}


def main():
    output.mkdir(exist_ok=True)
    data = json.loads((project/'architecture-events-draft.json').read_text())
    scene = bpy.context.scene
    nodes = []
    database = (app/'data/frame_index.sqlite3').as_uri()
    with sqlite3.connect(database+'?mode=ro', uri=True) as connection:
        references = dict(connection.execute('SELECT id,time_seconds FROM visible_frames WHERE dataset_id=?',
                                            (data['dataset_id'],)))
    for event, (title, reason, eye) in zip(data['events'], views, strict=True):
        code = event['id']
        marker = scene.objects[code+' | Film evidence']
        frames = [dict(id=frame['frame_id'],time=frame['seconds']) for frame in event['evidence']]
        if any(references.get(frame['id']) != frame['time'] for frame in frames):
            raise ValueError('Film frame reference does not match the project: '+code)
        nodes.append(dict(id=code,title=title,reason=reason,kind='Turning point',
                          time=event['film_start'],end=event['film_end'],storyOrder=event['story_order'],
                          early=code=='E08',xyz=list(marker.location),eye=eye,frames=frames,
                          markerOffset=marker_offsets.get(code,[0,0,2.1])))
    counts = export_mesh(scene,output)
    (output/'study.json').write_text(json.dumps(dict(
        nodes=nodes,counts=counts,view=dict(yaw=-.908,pitch=.567,zoom=1,center=[1,-.45,0],
                                           halfWidth=45,halfHeight=28)
    ),indent=2)+'\n')


if __name__ == '__main__':
    main()
