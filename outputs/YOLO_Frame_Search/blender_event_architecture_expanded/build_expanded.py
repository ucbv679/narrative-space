"""Add small, film-referenced architectural events to the nine primary turns."""
import json
import sqlite3
from pathlib import Path

import bpy
from mathutils import Vector

OUT = Path(__file__).resolve().parent
APP = OUT.parent
BASE = APP / 'blender_event_architecture'
primary = json.loads((BASE / 'Event_Architecture_Evidence.json').read_text())
# Each position starts with a point on the circulation route, followed by a
# side-alcove position. Film time is sampled; the placement is interpretive.
beats = [
    (250, 1, 'Pause', 'Opening isolation', 'Opening isolation',  'The wide opening holds a single isolated presence.', '', (-14,-9,0), (-15.6,-5.7,0)),
    (810, 4, 'Meeting', 'Shared ride', 'Shared ride',  'Marquis is now inside the shared carriage.', 'A', (-8.9,-9,0), (-8.6,-11.5,0)),
    (1590, 11, 'Meeting', 'An opening for Chris', 'An opening for Chris',  'The doorway becomes the point of entry for another traveller.', 'BE', (-2.4,-8.6,0), (-2.3,-11.3,0)),
    (2126, 16, 'Pause', 'Approach in the snow', 'Approach in the snow',  'The distant movement suspends the encounter before arrival.', '', (-.9,-8.35,0), (.15,-2.9,0)),
    (2980, 23, 'Reveal', 'An occupant comes into focus', 'An occupant comes into focus',  'The close-up singles out an occupant from the room.', 'O', (5,-7.3,0), (5.95,-9.9,0)),
    (3500, 26, 'Separation', 'A separate exchange', 'A separate exchange',  'The action moves away from the shared room to an exchange outside.', 'G', (6.23,-6.08,0), (6.25,-4.17,0)),
    (4980, 30, 'Pause', 'A moment at the table', 'A moment at the table',  'An isolated reaction slows the pace inside the shared enclosure.', '', (6.80,-5.50,0), (9.5,-7.2,0)),
    (5470, 31, 'Reveal', 'The listener becomes the focus', 'The listener becomes the focus',  'The reaction close-up redirects attention to the listener.', 'H', (7.50,-4.05,0), (11.2,-4.9,0)),
    (5830, 34, 'Reveal', 'Daisy watches', 'Daisy watches',  'The camera cuts to Daisy after the concealed action.', '', (9.55,-.91,0), (6.9,1.25,0)),
    (6100, 36, 'Separation', 'The room breaks apart', 'The room breaks apart',  'The wider framing shows people separated across the room.', '', (10.45,.55,0), (13.3,-.55,0)),
    (6680, 36, 'Separation', 'A divided room', 'A divided room',  'Positions spread across opposed parts of the frame.', 'ACE', (11.40,6.2,.61), (14.6,4.4,.61)),
    (7300, 38, 'Reveal', 'An earlier approach', 'An earlier approach',  'The earlier carriage arrival appears on the flashback layer.', '', (8.0,9.1,3.39), (8.95,11.7,3.39)),
    (7680, 39, 'Meeting', 'An earlier introduction', 'An earlier introduction',  'A person at the work counter shares the frame with an arrival.', 'I', (2.2,9.1,4.2), (.15,10.95,4.2)),
    (8110, 43, 'Separation', 'A withdrawn exchange', 'A withdrawn exchange',  'The framing isolates this exchange within the earlier occupation.', 'K', (2,4.4,4.2), (4.5,3.6,4.2)),
    (8266, 47, 'Reveal', 'A conspirator in close-up', 'A conspirator in close-up',  'A single face is foregrounded before the threshold is revisited.', 'K', (2,.8,4.2), (4.4,-.25,4.2)),
    (8430, 50, 'Separation', 'Back to the confrontation', 'Back to the confrontation',  'The flashback ends and the camera returns to the confrontation.', '', (-.1,-5.7,3.67), (-2.55,-6.1,3.67)),
    (8736, 51, 'Meeting', 'A reduced group', 'A reduced group',  'Two remaining participants share the foreground of the reduced group.', 'AE', (-2.15,-2.22,1.28), (-4.65,-2.7,1.28)),
    (9310, 51, 'Pause', 'The room after the struggle', 'The room after the struggle',  'A wide, low frame lets the rearranged room hold the gaze.', '', (-7,1.4,0), (-7.65,-.86,0)),
    (9680, 51, 'Reveal', 'The letter is read', 'The letter is read',  'The open letter becomes visible between the remaining allies.', '', (-10.45,4.58,0), (-7.95,5.18,0)),
]

scenes = list(bpy.data.scenes)
study = bpy.data.collections.new('Secondary events · Show or hide')
for scene in scenes:
    scene.collection.children.link(study)

def category(name, rgb):
    collection = bpy.data.collections.new(name)
    study.children.link(collection)
    material = bpy.data.materials.new('Secondary · ' + name)
    material.diffuse_color = (*rgb, 1)
    return collection, material

categories = {
    'Meeting': category('Meeting', (.22,.71,.58)),
    'Separation': category('Separation', (.68,.30,.40)),
    'Pause': category('Pause', (.36,.55,.72)),
    'Reveal': category('Reveal', (.88,.60,.20)),
}
ink = bpy.data.materials.new('Secondary · Number')
ink.diffuse_color = (.91,.94,.95,1)
pad = bpy.data.materials.new('Secondary · Foundation')
pad.diffuse_color = (.20,.25,.26,1)

def line(name, coordinates, material, collection, width=.033, cyclic=False):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = width
    curve.bevel_resolution = 2
    curve.materials.append(material)
    add_spline(curve, coordinates, cyclic)
    obj = bpy.data.objects.new(name, curve)
    collection.objects.link(obj)
    return obj

def add_spline(curve, coordinates, cyclic=False):
    spline = curve.splines.new('POLY')
    spline.points.add(len(coordinates)-1)
    for point, coordinate in zip(spline.points, coordinates):
        point.co = (*coordinate, 1)
    spline.use_cyclic_u = cyclic

def platform(name, points, collection):
    bottom = [v - Vector((0,0,.12)) for v in points]
    mesh = bpy.data.meshes.new(name)
    n = len(points)
    faces = [tuple(range(n)), tuple(reversed(range(n,2*n)))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
    mesh.from_pydata(points+bottom, [], faces)
    mesh.update()
    mesh.materials.append(pad)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj

def label(value, location, collection):
    font = bpy.data.curves.new(value, 'FONT')
    font.body = value
    font.align_x = 'CENTER'
    font.size = .29
    font.extrude = .006
    font.materials.append(ink)
    obj = bpy.data.objects.new(value, font)
    obj.location = location
    collection.objects.link(obj)

with sqlite3.connect(f'file:{APP}/data/frame_index.sqlite3?mode=ro',uri=True) as db, sqlite3.connect(
    f'file:{APP}/data/screenplay/alignment.sqlite3?mode=ro',uri=True) as script:
    records = []
    for index, (time, scene_id, kind, title, title_zh, rationale, role_ids, join, center) in enumerate(beats,1):
        code = f'S{index:02}'
        frame, image, top, bottom = db.execute(
            'SELECT id,image_path,active_top,active_bottom FROM frames WHERE dataset_id=1 AND time_seconds=?',
            (time,)).fetchone()
        source_roles = dict(db.execute('SELECT role,source FROM frame_roles WHERE frame_id=?', (frame,)))
        assert set(role_ids) <= source_roles.keys(), (code,role_ids,source_roles)
        alignment = script.execute(
            "SELECT status FROM scene_links WHERE scene_id=? AND dataset_id=1 AND start_seconds<=? AND end_seconds>=? AND status!='rejected'",
            (scene_id,time,time)).fetchone()
        assert alignment and Path(image).is_file(), (code,scene_id,time,image)
        collection, material = categories[kind]
        center, join = Vector(center), Vector(join)
        outward = (center-join).normalized()
        lateral = Vector((-outward.y,outward.x,0))

        def at(distance, width, z=.06):
            return center + outward*distance + lateral*width + Vector((0,0,z))

        platform(code+' · Branch', [join-lateral*.19,center-lateral*.19,center+lateral*.19,join+lateral*.19], collection)
        outline = [(-.52,-.39),(.28,-.53),(.53,-.31),(.53,.31),(.28,.53),(-.52,.39)]
        node = platform(code+' · '+title, [at(x,y,.035) for x,y in outline], collection)
        node['Secondary node'] = code
        node['Film seconds'] = time
        node['Frame ID'] = frame
        node['Frame image'] = image
        node['Event type'] = kind
        node['Event rationale'] = rationale
        node['Script scene'] = scene_id
        node['Alignment status'] = alignment[0]
        node['Earlier story layer'] = primary['flashback'][0] <= time < primary['flashback'][1]
        node['Sampled role records'] = json.dumps(source_roles)

        def detail(suffix, coordinates, cyclic=False, width=.046):
            line(code+' · '+suffix, [at(*p) for p in coordinates], material, collection, width, cyclic)

        if kind == 'Meeting':
            detail('Converging edges', [(-.49,-.32),(-.14,-.30),(.17,0),(-.14,.30),(-.49,.32)])
            detail('Joined edge', [(.17,0),(.47,0)])
        elif kind == 'Separation':
            detail('Fork', [(.48,-.30,.28),(.20,-.25,.23),(-.14,0),(.20,.25,.23),(.48,.30,.28)])
            detail('Single approach', [(-.49,0),(-.14,0)])
        elif kind == 'Pause':
            detail('Resting enclosure', [(-.34,-.29),(.38,-.29),(.38,.29),(-.34,.29)], True)
        else:
            for side in (-1,1):
                detail('Slit flank',[(.14,side*.12,.065),(.14,side*.12,.57),
                        (.14,side*.40,.57),(.14,side*.40,.065)],True)
        label(code, at(.76,0,.10), collection)
        for offset, role_id in enumerate(role_ids):
            role = primary['roles'][role_id]['name'] + (' · group' if role_id == 'I' else '')
            path = bpy.data.objects[role]
            lane = (offset-(len(role_ids)-1)/2)*.14
            # Short traces use the corresponding named path’s color and follow
            # the visibility of the secondary layer.
            trace = line(f'{code} · {role}', [at(x,lane,.09) for x in (-.81,-.57,-.35)],
                         path.data.materials[0],collection,.027)
            trace['Character path'] = path.name
        records.append(dict(code=code, time=time, frame_id=frame, image=image, crop=[top,bottom], title=title,
                            title_zh=title_zh, kind=kind, rationale=rationale, script_scene=scene_id,
                            alignment=alignment[0], source_roles=source_roles, shown_roles=list(role_ids),
                            earlier_story_layer=bool(node['Earlier story layer']), position=list(center)))

ordered = sorted(records, key=lambda event: (not event['earlier_story_layer'],event['time']))
for scene in scenes:
    scene['Secondary node count'] = len(records)
    scene['Secondary story order'] = ' → '.join(event['code'] for event in ordered)
    scene['Secondary events method'] = 'Frame-linked interpretive branches. Scene alignments carry their current review status.'
    scene.cycles.samples = 12
overview = bpy.data.scenes['01 · Event-driven architecture']
plan = bpy.data.scenes['02 · Event plan']
views = [(overview,'Expanded_Overview.png',1380,980),(plan,'Expanded_Plan.png',1320,1080)]
for scene,name,width,height in views:
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = str(OUT/name)

(OUT/'Expanded_Event_Evidence.json').write_text(json.dumps({**primary,'secondary':records},indent=2,ensure_ascii=False))
bpy.context.window.scene = overview
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'Expanded_Event_Narrative.blend'))
for scene, *_ in views:
    bpy.ops.render.render(scene=scene.name,write_still=True)
