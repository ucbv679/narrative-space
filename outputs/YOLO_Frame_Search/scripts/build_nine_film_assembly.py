"""Split spatial studies into event modules and assemble them on a seeded three-axis grid."""
import ast
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
from random import Random
import re
import sys

import bpy
from mathutils import Vector

APP = Path(__file__).resolve().parents[1]
arguments = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
remove_source_routes = '--remove-source-routes' in arguments
direct_contact = remove_source_routes or '--direct-contact' in arguments
original_scale = direct_contact or '--original-scale' in arguments
SEED = next((int(arg) for arg in arguments if arg.lstrip('-').isdigit()), 71)
output_variant = ('_no_paths' if remove_source_routes else '_direct_contact' if direct_contact
                  else '_original_scale' if original_scale else '')
OUTPUT = APP / ('blender_nine_film_assembly'+output_variant)
OUTPUT.mkdir(exist_ok=True)
FILMS = {
    'hateful-eight': ('The Hateful Eight', 'HT', 'blender_event_architecture_expanded/Expanded_Event_Narrative.blend'),
    'blade-runner-2049': ('Blade Runner 2049', 'BR', 'blender_blade_runner_2049_narrative/Blade_Runner_2049_Narrative.blend'),
    'fight-club': ('Fight Club', 'FC', 'blender_fight_club_narrative/Fight_Club_Narrative.blend'),
    'pulp-fiction': ('Pulp Fiction', 'PF', 'blender_pulp_fiction_narrative/Pulp_Fiction_Narrative.blend'),
    'chungking-express': ('Chungking Express', 'CE', 'blender_chungking_express_narrative/Chungking_Express_Narrative.blend'),
    'birdman': ('Birdman', 'BI', 'blender_birdman_narrative/Birdman_Narrative.blend'),
    'lock-stock': ('Lock, Stock and Two Smoking Barrels', 'LS', 'blender_lock_stock_narrative/Lock_Stock_Narrative.blend'),
    'grand-budapest-hotel': ('The Grand Budapest Hotel', 'GB', 'blender_grand_budapest_narrative/Grand_Budapest_Narrative.blend'),
    'memento': ('Memento', 'ME', 'blender_memento_narrative/Memento_Narrative.blend'),
}

EXCLUDED_COLLECTIONS = re.compile(r'^(Site |Presentation|Circulation|Changes of direction|The main story route)')
EXCLUDED_OBJECTS = re.compile(
    r'ground datum|structural pier|earlier layer support|\b(?:in-story route|recessed pier|'
    r'roof route|side route|lower lane|upper return|route path|floor number|'
    r'film evidence|branch|piloti)\b', re.I)


RIBBON_BUILDERS = {
    'birdman': ('build_birdman_narrative.py', 1),
    'chungking-express': ('build_chungking_narrative.py', 1),
    'grand-budapest-hotel': ('build_grand_budapest_narrative.py', 1),
    'lock-stock': ('build_lock_stock_narrative.py', 1),
    'pulp-fiction': ('build_pulp_fiction_narrative.py', 0),
}
CIRCULATION_BY_FILM = {
    'hateful-eight': {'Access to offset viewpoint'},
    'blade-runner-2049': {'Submerged crossing'},
    'fight-club': {'Bridge across the interior void','Visible stair','Jack passage tread',
                   'Tyler passage tread','Tracks meet in a shared strip','Parallel track before merge'},
    'pulp-fiction': {'Continuous cross-aisle'},
    'chungking-express': {'Disappearing spur','Split at the west approach'},
    'birdman': {'Narrow rehearsal bridge','Final approach slab','Far lip across the break'},
    'lock-stock': {'Steps down inside the court','Bridge railing west','Bridge railing east',
                   'Shelf below the bridge edge'},
    'grand-budapest-hotel': {'Double stair | left','Double stair | right','1932 | Walking ledge along the void'},
    'memento': {'S01 to S02 | Recollection','S02 to S03 | Recollection','Incomplete link up to the story'},
}
removed_source_routes=defaultdict(list)


def source_circulation(slug):
    names=set(CIRCULATION_BY_FILM[slug])
    if slug in RIBBON_BUILDERS:
        filename,index=RIBBON_BUILDERS[slug]
        tree=ast.parse((APP/'scripts'/filename).read_text())
        for call in ast.walk(tree):
            if (isinstance(call,ast.Call) and isinstance(call.func,ast.Name)
                    and call.func.id=='ribbon' and len(call.args)>index):
                label=call.args[index]
                if isinstance(label,ast.Constant) and isinstance(label.value,str):
                    names.add(label.value)
    return names


def read_source(slug, filename):
    static = APP / 'static/narrative-space'
    if slug != 'hateful-eight':
        static /= slug
    events = json.loads((static / 'study.json').read_text())['nodes']
    centers = {e['id']: tuple(e['xyz']) for e in events}
    bpy.ops.wm.open_mainfile(filepath=str(APP / filename),load_ui=False)
    if slug == 'hateful-eight':
        bpy.context.window.scene = bpy.data.scenes['01 · Event-driven architecture']
    deps = bpy.context.evaluated_depsgraph_get()
    pieces = []
    circulation = source_circulation(slug) if remove_source_routes else set()
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH' or '→' in obj.name or EXCLUDED_OBJECTS.search(obj.name):
            continue
        names = [group.name for group in obj.users_collection]
        if re.sub(r'\.\d+$','',obj.name) in circulation:
            removed_source_routes[slug].append(obj.name)
            continue
        if any(EXCLUDED_COLLECTIONS.search(name) for name in names):
            continue
        group_id = next((name.split(' ',1)[0] for name in names if name.split(' ',1)[0] in centers),None)
        name_id = obj.name.split(' ',1)[0]
        tagged = group_id or (name_id if name_id in centers else None)
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            verts = [tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices]
            if not verts:
                continue
            low = tuple(min(v[axis] for v in verts) for axis in range(3))
            high = tuple(max(v[axis] for v in verts) for axis in range(3))
            size = tuple(b-a for a,b in zip(low,high))
            if not tagged and max(size[:2])>20 and size[2]<1.3:
                continue
            mat = mesh.materials[0] if len(mesh.materials) else None
            tone = mat.diffuse_color[0] if mat else .6
            pieces.append(dict(name=obj.name,tag=tagged,verts=verts,low=low,high=high,size=size,
                               faces=[tuple(p.vertices) for p in mesh.polygons], tone=tone))
        finally:
            evaluated.to_mesh_clear()
    return events,centers,pieces


def separation(piece, center):
    low,high=piece['low'],piece['high']
    xy = sum((min(max(c,a),b)-c)**2 for c,a,b in zip(center[:2],low[:2],high[:2]))
    midpoint = sum(((a+b)/2-c)**2 for a,b,c in zip(low[:2],high[:2],center[:2]))
    elevation = min(abs(low[2]-center[2]),abs(high[2]-center[2]))
    if low[2] <= center[2] <= high[2]:
        elevation = 0
    return xy + .29 * midpoint + 2.3 * elevation**2


def assign_pieces(events, centers, pieces):
    assigned = defaultdict(list)
    for piece in pieces:
        key = piece['tag'] or min(centers,key=lambda code:separation(piece,centers[code]))
        assigned[key].append(piece)
    result = []
    for event in events:
        code=event['id']
        src=assigned[code]
        substantial = any(p['size'][2]>.60 for p in src)
        borrowed = []
        if not src or not substantial:
            # A shared room can be used by several source events; preserve a copy of a
            # nearby element when the event has no walls of its own.
            nearby=sorted((p for p in pieces if p not in src and p['size'][2]>.68
                           and max(p['size'][:2])<15),key=lambda p:separation(p,centers[code]))
            borrowed=nearby[:(1 if src else 2)]
        assert src or borrowed,code
        result.append((event,src+borrowed,[p['name'] for p in borrowed]))
    return result


modules=[]
for slug,(title,prefix,filename) in FILMS.items():
    events,centers,pieces=read_source(slug,filename)
    for event,geometry,shared in assign_pieces(events,centers,pieces):
        modules.append(dict(slug=slug,film=title,prefix=prefix,event=event,shared=shared,geometry=geometry))
    print(f'{title}: {len(events)} events, {len(pieces)} source objects',flush=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene
scene.name = ('Nine Films | Direct contact, no paths' if remove_source_routes else
              'Nine Films | Direct contact' if direct_contact else 'Nine Films | Original-scale assembly'
              if original_scale else 'Nine Films | Recombined Event Architecture')
scene.unit_settings.system='METRIC'
rng=Random(SEED)


def group(name, parent=None):
    col=bpy.data.collections.new(name)
    (parent or scene.collection).children.link(col)
    return col


def paint(name,tone,roughness=.76):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(tone,tone,tone,1)
    mat.use_nodes=True
    shader=mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value=mat.diffuse_color
    shader.inputs['Roughness'].default_value=roughness
    return mat


concrete=[paint('Concrete '+str(i),v) for i,v in enumerate((.16,.34,.49,.61,.73,.83))]
plinth=paint('Charcoal site',.048)
structure=paint('Ribbed graphite',.18)
card=paint('Label inserts',.74)
ink=paint('Carbon lettering',.033)
earth=group('Site and sectional landings')
if not original_scale:
    connections=group('New links')
    crosswise=group('X | Horizontal bridges',connections)
    longwise=group('Y | Longitudinal bridges',connections)
    upright=group('Z | Vertical cores',connections)
ids=group('Source labels')
studio=group('Cameras and lighting')
film_groups={slug:group(title) for slug,(title,_,_) in FILMS.items()}


def mesh_obj(name, verts, faces, parent, materials):
    data=bpy.data.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    o=bpy.data.objects.new(name,data)
    parent.objects.link(o)
    for material in materials:
        data.materials.append(material)
    return o


def block(name, group, x,y,z, w,d,h, material):
    a,b=w/2,d/2
    return mesh_obj(name,[(x+sx*a,y+sy*b,z+layer*h)
                         for layer in (0,1) for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))],
                    [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],
                    group,[material])


def lettering(text,x,y,z,size,mat,parent=ids):
    font=bpy.data.curves.new(text,'FONT')
    font.body=text
    font.size=size
    font.align_x='CENTER'
    obj=bpy.data.objects.new(text,font)
    parent.objects.link(obj)
    obj.location=x,y,z
    font.materials.append(mat)
    return obj


# Three inhabited bands with irregular side courts and two taller anchor stacks.
def lattice(count):
    ground={(x,y,0) for y in (-3,0,3) for x in range(-7,8)
            if not (y==0 and -2<=x<=2)}
    ground|={(x,y,0) for x in (-5,4) for y in range(-4,5)}
    upper={(x,y,1) for y in (-2,2) for x in range(-6,7)}
    upper|={(x,y,1) for x in (-5,4) for y in range(-3,4)}
    upper|={(x,y,2) for x in range(-5,5) for y in (2,)}
    upper|={(x,y,2) for x in (-5,4) for y in range(-3,4)}
    upper|={(x,y,3) for x in (-5,4) for y in range(-1,3)}
    upper|={(-5,2,4),(4,2,4)}
    fixed=ground|upper
    # Each remaining cell must touch the assembly; high locations taper inward.
    limits=((-7,7,-4,4),(-6,6,-4,4),(-5,5,-3,3),(-5,5,-2,2),(-5,4,-2,2))
    def neighbors(cell):
        for axis in range(3):
            for sign in (-1,1):
                yield tuple(v+sign*(index==axis) for index,v in enumerate(cell))
    while len(fixed)<count:
        frontier=set()
        for pos in fixed:
            for cell in neighbors(pos):
                x,y,z=cell
                if cell in fixed or not 0<=z<len(limits):
                    continue
                west,east,south,north=limits[z]
                if not west<=x<=east or not south<=y<=north:
                    continue
                if -2<=x<=2 and -1<=y<=1 and z<2:
                    continue
                frontier.add(cell)
        cells=sorted(frontier)
        if not cells:
            raise ValueError('The assembly has no free connected cells.')
        weights=[(1+sum(n in fixed for n in neighbors(c))) * (1.5 if c[2] in (1,2) else 1.0)
                 for c in cells]
        fixed.add(rng.choices(cells,weights=weights)[0])
    return sorted(fixed)


def positions_at_original_scale(bounds):
    # Keep the same cell assignment and orientation, with spacing determined by
    # the actual footprint at each column, row and level.
    footprints = [defaultdict(float), defaultdict(float), defaultdict(float)]
    for cell, dimensions in bounds.items():
        for axis, (coordinate, size) in enumerate(zip(cell, dimensions, strict=True)):
            footprints[axis][coordinate] = max(footprints[axis][coordinate], size)
    coords = []
    previous_end = 0
    for axis, sizes in enumerate(footprints):
        values = {}
        end = 0
        for key, size in sorted(sizes.items()):
            values[key] = end if axis == 2 else end+size/2
            end += size + (2.4 if axis==2 else 1.8)
        if axis < 2:
            coords.append({key: value-(end-1.8)/2 for key,value in values.items()})
        else:
            coords.append({key: value+.2 for key,value in values.items()})
            previous_end = end-2.4
    result = {cell: tuple(coords[axis][key] for axis,key in enumerate(cell)) for cell in bounds}
    dimensions = tuple(max(result[cell][axis]+size[axis]/2 for cell,size in bounds.items())*2+8
                       for axis in (0,1))
    return result,dimensions,previous_end


def touching_positions(bounds, top_points, targets):
    """Join modules by side contact between trays, or by bearing on source geometry."""
    placed={}
    joints={}
    occupied=[]
    order=sorted(bounds,key=lambda c:(c[2],abs(c[0])+abs(c[1]),c))
    for index,cell in enumerate(order):
        w,d,extent=bounds[cell]
        top=extent-.02
        tx,ty,tz=targets[cell]
        choices=[]
        preferred_vertical=cell[2]>0 and index%3!=0

        def consider(x,y,z,other,axis):
            box=(x-w/2,x+w/2,y-d/2,y+d/2,z-.20,z+top)
            for left,right,front,back,bottom,roof in occupied:
                if (min(box[1],right)-max(box[0],left)>.0001
                        and min(box[3],back)-max(box[2],front)>.0001
                        and min(box[5],roof)-max(box[4],bottom)>.0001):
                    return
            target_error=(x-tx*.49)**2+(y-ty*.49)**2+2.1*(z-tz*.72)**2
            level_bias=190 if (axis==2)!=preferred_vertical else 0
            score=target_error+.012*(x*x+y*y)+level_bias
            choices.append((score,x,y,z,other,axis,box))

        if not placed:
            consider(0,0,.20,None,0)
        else:
            for other,(x,y,z) in placed.items():
                ow,od,oh=bounds[other]
                if (cell[2]==0)==(z<.21):
                    for direction in (-1,1):
                        for offset in (-.38,0,.38):
                            consider(x+direction*(w+ow)/2,y+offset*(d+od),z,other,0)
                            consider(x+offset*(w+ow),y+direction*(d+od)/2,z,other,1)
                if cell[2]>0:
                    sx,sy,surface=top_points[other]
                    ux,uy=x+sx,y+sy
                    for dx,dy in ((0,0),(-w*.32,0),(w*.32,0),(0,-d*.32),(0,d*.32)):
                        consider(ux+dx,uy+dy,z+surface+.20,other,2)
        if not choices:
            raise ValueError(f'Could not attach module at {cell}')
        _,x,y,z,other,axis,box=min(choices,key=lambda c:c[0])
        placed[cell]=(x,y,z)
        occupied.append(box)
        if other is not None:
            joints[cell]=(other,axis)

    low_x=min(r[0] for r in occupied)-4
    high_x=max(r[1] for r in occupied)+4
    low_y=min(r[2] for r in occupied)-4
    high_y=max(r[3] for r in occupied)+4
    mid_x,mid_y=(low_x+high_x)/2,(low_y+high_y)/2
    positions={cell:(x-mid_x,y-mid_y,z) for cell,(x,y,z) in placed.items()}
    return positions,(high_x-low_x,high_y-low_y),max(r[5] for r in occupied),joints


X,Y,Z=6.75,7.0,6.9
cells=lattice(len(modules))
assert len(cells)==len(modules)
positions={cell:(cell[0]*X,cell[1]*Y,1+cell[2]*Z) for cell in cells}
if not original_scale:
    block('Single cut base',earth,0,0,-1.45,108,69,1.36,plinth)
    block('Front edge index strip',earth,0,-32.7,-.085,103,1.0,.1,structure)
    lettering('N I N E   F I L M S    /    R E C O M B I N E D   E V E N T S',-25,-32.90,.023,1.0,card)
    lettering(f'{len(modules)}   MODULES     |     SEED   {SEED:03d}',31,-32.75,.023,.57,card)

# Shuffle the source nodes independently from the layout. Avoid a same-film cluster
# when a different film fits, while keeping the shuffle reproducible.
rng.shuffle(modules)
placements={}
table=[]
anchors={}
bounds={}
top_points={}
codes={}
for index,cell in enumerate(cells,1):
    neighbors = [tuple(v-(j==axis) for j,v in enumerate(cell)) for axis in range(3)]
    used={placements[c] for c in neighbors if c in placements}
    choice=next((i for i,module in enumerate(modules) if module['slug'] not in used),0)
    m=modules.pop(choice)
    placements[cell]=m['slug']
    event=m['event']
    code=f"{m['prefix']}-{event['id']}"
    codes[cell]=code
    parent=group(code,film_groups[m['slug']])
    x,y,z=positions[cell]
    anchor=bpy.data.objects.new(code,None)
    parent.objects.link(anchor)
    anchor.location=(x,y,z)
    anchor.empty_display_size=.3
    anchor['film']=m['film']
    anchor['event']=event['id']
    anchor['event_title']=event['title']
    anchor['film_time_seconds']=event['time']
    frame = (event.get('frames') or [{'id':event.get('frame')}])[0]['id']
    if frame:
        anchor['film_frame']=str(frame)
    if m['shared']:
        anchor['shared_geometry_source']=', '.join(m['shared'])
    objects=m['geometry']
    if remove_source_routes:
        anchor['source_geometry']='; '.join(obj['name'] for obj in objects)
    xmin,ymin,zmin=(min(o['low'][a] for o in objects) for a in range(3))
    xmax,ymax,zmax=(max(o['high'][a] for o in objects) for a in range(3))
    turn=rng.choice((0,math.pi/2,math.pi,3*math.pi/2))
    sx,sy=(xmax-xmin,ymax-ymin) if round(turn/(math.pi/2))%2==0 else (ymax-ymin,xmax-xmin)
    scale=1 if original_scale else min(4.98/max(sx,.1),4.50/max(sy,.1),5.55/max(zmax-zmin,.1))
    width,depth=(max(sx+.6,.9),max(sy+1.1,1.5)) if original_scale else (5.60,5.40)
    block('Module tray',parent,0,0,-.20 if original_scale else -.23,width,depth,
          .20 if original_scale else .23,structure).parent=anchor
    anchors[cell]=anchor
    bounds[cell]=(width,depth,(zmax-zmin)*scale+.065)
    mx,my=(xmin+xmax)/2,(ymin+ymax)/2
    c,s=math.cos(turn),math.sin(turn)
    verts,faces,tones=[],[],[]
    for obj in objects:
        start=len(verts)
        for px,py,pz in obj['verts']:
            dx,dy=px-mx,py-my
            verts.append(((dx*c-dy*s)*scale,(dx*s+dy*c)*scale,(pz-zmin)*scale+.045))
        faces.extend(tuple(n+start for n in face) for face in obj['faces'])
        tones.extend([min(5,max(0,round(obj['tone']*5)))]*len(obj['faces']))
    if direct_contact:
        high=max(v[2] for v in verts)
        tips=[v for v in verts if abs(v[2]-high)<1e-6]
        # Use a real vertex on the highest occupied surface as the touchdown.
        mean_x=sum(v[0] for v in tips)/len(tips)
        mean_y=sum(v[1] for v in tips)/len(tips)
        top_points[cell]=min(tips,key=lambda v:(v[0]-mean_x)**2+(v[1]-mean_y)**2)
    model=mesh_obj(code+' | Original geometry',verts,faces,parent,concrete)
    model.parent=anchor
    for polygon,tone in zip(model.data.polygons,tones,strict=True):
        polygon.material_index=tone
    label_size=min(.32,width/(len(code)*.75))
    lettering(code,0,-depth/2+.17,.025,label_size,card,parent).parent=anchor
    table.append(dict(module=code,film=m['film'],event=event['title'],film_time=event['time'],
                      frame_id=frame,x=cell[0],y=cell[1],level=cell[2]+1,
                      rotation=round(math.degrees(turn)),objects=len(objects),
                      shared_geometry=', '.join(m['shared'])))

if original_scale:
    positions, (site_width, site_depth), height = positions_at_original_scale(bounds)
    if direct_contact:
        positions,(site_width,site_depth),height,joints=touching_positions(bounds,top_points,positions)
    for cell, anchor in anchors.items():
        anchor.location=positions[cell]
    for row in table:
        cell=(row['x'],row['y'],row['level']-1)
        x,y,z=positions[cell]
        width,depth,tall=bounds[cell]
        row.update(world_x=round(x,4),world_y=round(y,4),world_z=round(z,4),geometry_scale=1,
                   width=round(width,4),depth=round(depth,4),height=round(tall-.065,4))
        if direct_contact:
            joint=joints.get(cell)
            row.update(touches=codes[joint[0]] if joint else '', contact_axis='XYZ'[joint[1]] if joint else '')
    block('Presentation datum',earth,0,0,-1.34,site_width,site_depth,1.34,plinth)
    lettering('N I N E   F I L M S  /  D I R E C T   C O N T A C T' if direct_contact else
             'N I N E   F I L M S  /  O R I G I N A L   S C A L E',
             -site_width*.24, -site_depth/2+1.49, -.02, 1.4, card)
    lettering(f'{len(table)}   M O D U L E S',site_width*.29,-site_depth/2+1.49,-.02,1.03,card)

# Add a new connection only where neighboring cells are occupied.
link_counts=Counter()
if not original_scale:
    for cell in cells:
        x,y,z=positions[cell]
        if cell[2]==0:
            block('Low footing',earth,x,y,-.09,1.12,1.22,z+.05,structure)
        for axis,col in enumerate((crosswise,longwise,upright)):
            other=tuple(v+(i==axis) for i,v in enumerate(cell))
            if other not in positions:
                continue
            link_counts[axis]+=1
            ox,oy,oz=positions[other]
            if axis==0:
                block('Cross gallery',col,(x+ox)/2,y,z-.21,X-5.50,1.36,.20,concrete[3])
            elif axis==1:
                block('Long gallery',col,x,(y+oy)/2,z-.21,1.42,Y-5.30,.20,concrete[3])
            else:
                for offset in (-.4,.4):
                    block('Stack pier',col,x+offset,y+2.25,z,.21,.34,Z-.24,structure)
                for tier in range(1,9):
                    block('Core ladder rung',col,x,y+2.22,z+tier*.71,.78,.15,.10,concrete[3])
        if cell[2]>0 and (cell[0],cell[1],cell[2]-1) not in positions and cell[2]<=2 and rng.random()<.42:
            block('Slender secondary support',earth,x,y+2,-.09,.36,.50,z-.14,structure)

    assert all(link_counts[axis]>0 for axis in range(3))
assert len({row['module'] for row in table})==len(table)==sum(len(json.loads(
    ((APP/'static/narrative-space')/(slug if slug!='hateful-eight' else '')/'study.json').read_text())['nodes']) for slug in FILMS)
with (OUTPUT/'Node_Index.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(table[0]))
    writer.writeheader()
    writer.writerows(table)
(OUTPUT/'Assembly_Index.json').write_text(json.dumps(dict(seed=SEED,counts=Counter(row['film'] for row in table),
                                                        links=dict(zip('XYZ',[link_counts[i] for i in range(3)])),
                                                        contacts=dict(Counter(row['contact_axis'] for row in table if row.get('contact_axis'))),
                                                        removed_source_routes=dict(removed_source_routes), nodes=table),indent=2,ensure_ascii=False)+'\n')
print('Assembly',len(table),'modules;',dict(link_counts),'links;',sum(map(len,removed_source_routes.values())),
      'source circulation objects excluded',flush=True)

world=bpy.data.worlds.new('Neutral gray ambient')
scene.world=world
world.use_nodes=True
world.node_tree.nodes.get('Background').inputs[0].default_value=(.32,.32,.32,1)
world.node_tree.nodes.get('Background').inputs[1].default_value=.7
sun=bpy.data.lights.new('Studio daylight','SUN')
sun.energy=3.1
sun.angle=.115
light=bpy.data.objects.new('Studio daylight',sun)
studio.objects.link(light)
light.rotation_euler=Vector((.34,.56,-.72)).to_track_quat('-Z','Y').to_euler()


def camera(name,where,target,scale):
    data=bpy.data.cameras.new(name)
    data.type='ORTHO'
    data.ortho_scale=scale
    data.clip_end=max(350,4*scale)
    camera=bpy.data.objects.new(name,data)
    studio.objects.link(camera)
    camera.location=where
    camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
    return camera


views=[
    ('Assembly_Axonometric',camera('01 Axonometric',(73,-114,108),(0,0,8.1),136),(1730,1230)),
    ('Assembly_Plan',camera('02 Plan',(0,0,155),(0,0,0),115),(1610,1100)),
    ('Assembly_Elevation',camera('03 Elevation',(35,-150,52),(0,0,12),126),(1550,930)),
]
if original_scale:
    diagonal=math.hypot(site_width,site_depth)
    views=[
        ('Assembly_Axonometric',camera('01 Axonometric original scale',
         (diagonal*.49,-diagonal*.77,diagonal*.79),(0,0,height*.35),diagonal*1.08),(1820,1320)),
        ('Assembly_Plan',camera('02 Plan original scale',(0,0,diagonal),
         (0,0,0),max(site_width*1.09,site_depth*1.65)),(1760,1140)),
        ('Assembly_Elevation',camera('03 Elevation original scale',
         (diagonal*.19,-diagonal*.94,diagonal*.32),(0,0,height*.42),diagonal*.95),(1740,1050)),
    ]
scene.render.engine='CYCLES'
scene.cycles.samples=12
scene.cycles.use_denoising=True
scene.render.threads_mode='FIXED'
scene.render.threads=7
scene.render.film_transparent=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGBA'
scene.view_settings.view_transform='AgX'
scene.camera=views[0][1]
scene.render.resolution_x,scene.render.resolution_y=views[0][2]
scene.render.filepath='//Assembly_Axonometric.png'
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            area.spaces.active.region_3d.view_perspective='CAMERA'
            area.spaces.active.overlay.show_overlays=False
bpy.context.preferences.filepaths.save_version=0
blend_name = ('Nine_Films_No_Paths.blend' if remove_source_routes else
              'Nine_Films_Direct_Contact.blend' if direct_contact else
              'Nine_Films_Original_Scale.blend' if original_scale else 'Nine_Films_Assembly.blend')
bpy.ops.wm.save_as_mainfile(filepath=str(OUTPUT/blend_name))
for name,view,size in views:
    scene.camera=view
    scene.render.resolution_x,scene.render.resolution_y=size
    scene.render.filepath='//'+name+'.png'
    bpy.ops.render.render(write_still=True)
