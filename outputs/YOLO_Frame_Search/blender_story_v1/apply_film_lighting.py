"""Create an editable film-inspired lighting variant without changing the original scene."""
import bpy,math
from pathlib import Path
from mathutils import Vector
ROOT=Path('/Users/luoyongsheng/Documents/ChatGPT/coding skill/outputs/YOLO_Frame_Search/blender_story_v1')
source=bpy.context.scene
scene=source.copy();scene.name='The Hateful Eight - Film Lighting v2'
objects={}
for original in list(scene.collection.objects):
    obj=original.copy()
    if original.data:obj.data=original.data.copy()
    scene.collection.objects.unlink(original);scene.collection.objects.link(obj);objects[original]=obj
for original,obj in objects.items():
    if original.parent in objects:obj.parent=objects[original.parent]
scene.camera=objects.get(source.camera,source.camera)
scene.world=source.world.copy();bpy.context.window.scene=scene
# Materials are independent of v1; character hues are retained for identification.
materials={}
for obj in scene.objects:
    if not obj.data or not hasattr(obj.data,'materials'):continue
    for i,old in enumerate(obj.data.materials):
        if old is None:continue
        if old not in materials:materials[old]=old.copy();materials[old].name=old.name+' - Film'
        obj.data.materials[i]=materials[old]
        bsdf=next((n for n in materials[old].node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
        if bsdf and obj.name.startswith(('Character -','Moving marker -')):
            if 'Emission Strength' in bsdf.inputs:bsdf.inputs['Emission Strength'].default_value=.19
            bsdf.inputs['Roughness'].default_value=.42

bg=next(n for n in scene.world.node_tree.nodes if n.type=='BACKGROUND')
bg.inputs['Color'].default_value=(.14,.205,.27,1);bg.inputs['Strength'].default_value=.13
scene.view_settings.exposure=-.1
# A muted walnut surface picks up warm light without turning every character orange.
plinth=next(o for o in scene.objects if o.name.startswith('Exhibition plinth'))
m=plinth.data.materials[0];nt=m.node_tree;n=nt.nodes;links=nt.links
bsdf=next(q for q in n if q.type=='BSDF_PRINCIPLED');bsdf.inputs['Roughness'].default_value=.53;bsdf.inputs['Metallic'].default_value=.12
tex=n.new('ShaderNodeTexNoise');tex.label='Subtle wood surface';tex.inputs['Scale'].default_value=3;tex.inputs['Detail'].default_value=2
coord=n.new('ShaderNodeTexCoord');mapping=n.new('ShaderNodeMapping');mapping.inputs['Scale'].default_value=(2,25,1)
ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.025,.016,.01,1);ramp.color_ramp.elements[1].color=(.095,.062,.033,1)
links.new(coord.outputs['Generated'],mapping.inputs['Vector']);links.new(mapping.outputs['Vector'],tex.inputs['Vector']);links.new(tex.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],bsdf.inputs['Base Color'])

def aim(obj,target):obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
lights=[o for o in scene.objects if o.type=='LIGHT']
for obj in lights:
    if obj.name.startswith('Key'):
        obj.name='Film - Amber key';obj.location=(-7,-7,15);obj.data.color=(1,.72,.39);obj.data.energy=2600;obj.data.size=7
    elif obj.name.startswith('Fill'):
        obj.name='Film - Blue window';obj.location=(6,8,14);obj.data.color=(.49,.72,1);obj.data.energy=1800;obj.data.size=6
    else:
        obj.name='Film - Cold rim';obj.location=(-11,4,12);obj.data.color=(.65,.8,1);obj.data.energy=950;obj.data.size=5
    aim(obj,(0,0,4))

def area(name,pos,color,power,size,target):
    data=bpy.data.lights.new(name,'AREA');data.color=color;data.energy=power;data.size=size
    obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj);obj.location=pos;aim(obj,target)
area('Film - Cabin lamp pool',(-5.1,.5,8),(1,.59,.24),520,3,(-5.1,1.1,1))
area('Film - Snow bounce',(5,-3,7),(.55,.77,1),380,4,(4,-4,1))
# Named, editable compositor nodes: restrained split tone, S-curve and soft vignette.
scene.use_nodes=True;nt=scene.node_tree;nt.nodes.clear();nodes=nt.nodes;links=nt.links
render=nodes.new('CompositorNodeRLayers');render.location=(-850,180);render.label='Original scene lighting'
balance=nodes.new('CompositorNodeColorBalance');balance.location=(-610,180);balance.label='01 - Cool shadows / warm highlights'
balance.lift=(.99,.998,1.012);balance.gamma=(1.008,1,.99);balance.gain=(1.035,1.012,.982)
links.new(render.outputs['Image'],balance.inputs['Image'])
curves=nodes.new('CompositorNodeCurveRGB');curves.location=(-370,180);curves.label='02 - Gentle film contrast'
curves.mapping.curves[3].points.new(.22,.18);curves.mapping.curves[3].points.new(.72,.77);curves.mapping.update();links.new(balance.outputs['Image'],curves.inputs['Image'])
sat=nodes.new('CompositorNodeHueSat');sat.location=(-100,180);sat.label='03 - Restrained saturation';sat.inputs['Saturation'].default_value=.91;links.new(curves.outputs['Image'],sat.inputs['Image'])
glare=nodes.new('CompositorNodeGlare');glare.location=(120,180);glare.label='04 - Subtle highlight bloom'
valid=[i.identifier for i in glare.bl_rna.properties['glare_type'].enum_items]
if 'FOG_GLOW' in valid:glare.glare_type='FOG_GLOW'
glare.threshold=1.6;glare.mix=-.94;links.new(sat.outputs['Image'],glare.inputs['Image'])
mask=nodes.new('CompositorNodeEllipseMask');mask.location=(-180,-180);mask.width=.91;mask.height=.87;mask.label='Vignette shape'
blur=nodes.new('CompositorNodeBlur');blur.location=(60,-180);blur.size_x=180;blur.size_y=180;blur.label='Soft corners';links.new(mask.outputs['Mask'],blur.inputs['Image'])
mix=nodes.new('CompositorNodeMixRGB');mix.location=(360,180)
valid=[i.identifier for i in mix.bl_rna.properties['blend_type'].enum_items]
if 'MULTIPLY' in valid:mix.blend_type='MULTIPLY'
mix.label='05 - Subtle vignette';mix.inputs[0].default_value=.16;links.new(glare.outputs['Image'],mix.inputs[1]);links.new(blur.outputs['Image'],mix.inputs[2])
output=nodes.new('CompositorNodeComposite');output.location=(590,180);links.new(mix.outputs['Image'],output.inputs['Image'])
scene['lighting_reference']='Actual film samples 05:04 snow, 14:10 coach, 58:24 stable, 96:02 cabin. Film_Lighting_References.jpg'
scene['look']='Cool blue-grey environment and window light; amber cabin key; dark walnut; restrained saturation; gentle S-curve; soft vignette. Artistic match, not a recovered production LUT.'
scene['original_scene']=source.name
scene.cycles.samples=64;scene.cycles.use_denoising=True;scene.frame_set(1200)
scene.render.filepath=str(ROOT/'Film_Lighting_v2_Preview.png')
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'The_Hateful_Eight_Film_Lighting_v2.blend'))
print('Created',scene.name,'lights',len([o for o in scene.objects if o.type=='LIGHT']),'original preserved',source.name)
