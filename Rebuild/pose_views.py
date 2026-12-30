"""Render Aona's fitted rig in six poses. Neither edit nor save the source .blend.
blender -b --factory-startup --python-exit-code 1 --python Rebuild/pose_views.py
"""
from math import atan2, cos, degrees, pi, radians, sin
from pathlib import Path
from runpy import run_path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

tools = run_path(str(Path(__file__).with_name('fit_views.py')))
PROOF, BLUE, MUTED, rgb, material, link, label, bar, atlas_colors = (
    tools[k] for k in ('PROOF','BLUE','MUTED','rgb','material','link','label','bar','atlas_colors'))
WIDTH, HEIGHT = 1600, 900
# Name, yaw, left edge, vertical centre, width, height
VIEWS = [
    ('Walking', -42, 24, 393, 358, 738),
    ('Seated', -64, 396, 393, 418, 738),
    ('Flexion', -65, 828, 590, 367, 344),
    ('Extension', -65, 1209, 590, 367, 344),
    ('Turn', -13, 828, 196, 367, 344),
    ('Smile', 9, 1209, 196, 367, 344),
]


def pose(rig, name):
    bones = rig.pose.bones
    rest = rig.data.bones
    for bone in bones:
        bone.matrix_basis = Matrix.Identity(4)

    def joint(key, spin):
        basis = rest[key].matrix_local.to_3x3()
        bones[key].matrix_basis = (basis.inverted() @ spin @ basis).to_4x4()

    def rot(axis, angle):
        return Matrix.Rotation(radians(angle),3,axis)

    def bend(key, angle):
        joint(key, rot('X', angle))

    seated, walk = name == 'Seated', name == 'Walking'
    if seated:
        bend('Spine', 2)
    elif walk:
        joint('Chest', rot('X',.7) @ rot('Z',3) @ rot('Y',-1.6))
    else:
        tilt, turn = {'Flexion': (24, 0), 'Extension': (-18, 0),
                      'Turn': (2, 36), 'Smile': (3, -16)}[name]
        for key, amount in (('Neck',.42), ('Head',.58)):
            joint(key, rot('Z',turn*amount) @ rot('X',tilt*amount))

    for s,n in [(1,'Left'), (-1,'Right')]:
        out = radians(14 if walk else 15)
        reach, elbow = 0, 12
        if seated:
            # Endpoint of check_seated.pose(1, wave=0), correcting for bind slopes.
            femur = rest[n+'LowerLeg'].head_local-rest[n+'UpperLeg'].head_local
            tibia = rest[n+'Foot'].head_local-rest[n+'LowerLeg'].head_local
            thigh = 90+degrees(atan2(femur.y,-femur.z))
            knee = thigh-2-degrees(atan2(tibia.y,-tibia.z))
            bend(n+'UpperLeg', -thigh)
            bend(n+'LowerLeg', knee)
            bend(n+'Foot', thigh-knee)
            joint(n+'Hand', rot('X',s*18))
            reach, elbow = 14, 82
        elif walk:
            hip, knee = 4+17*s, 7
            bend(n+'UpperLeg', -hip)
            bend(n+'LowerLeg', knee)
            bend(n+'Foot', hip-knee)
            reach, elbow = -15*s, 19+5*s
        upper = rest[n+'LowerArm'].head_local-rest[n+'UpperArm'].head_local
        down = upper.rotation_difference(Vector((s*sin(out),0,-cos(out)))).to_matrix()
        joint(n+'UpperArm', rot('X',-reach) @ down)
        joint(n+'LowerArm', down.inverted() @ rot('X',-elbow) @ down)
    bpy.context.view_layer.update()
    if seated:
        root = bones['Hips']
        current = root.matrix.copy()
        current.translation += rest['LeftFoot'].head_local-bones['LeftFoot'].head
        root.matrix = current
        bpy.context.view_layer.update()
        for side in ('Left','Right'):
            a,b,c = [bones[side+k].head for k in ('UpperLeg','LowerLeg','Foot')]
            print(side, 'seated knee', degrees((b-a).angle(c-b)))


def surfaces(path):
    """Pose the actual Armature modifier, then retain independent render copies."""
    names = ['Armature', 'Face', 'Hair', 'Body', 'Coat']
    with bpy.data.libraries.load(str(path), link=False) as (source, data):
        if not set(names) <= set(source.objects):
            raise ValueError(f'Incomplete avatar in {path}')
        data.objects = names.copy()
    rig, *parts = data.objects
    collection = bpy.context.scene.collection.objects
    for obj in data.objects:
        collection.link(obj)
    bpy.context.view_layer.update()
    rig.hide_set(False)
    rig.data.pose_position = 'POSE'
    colors = []
    for part in parts:
        if not any(m.type == 'ARMATURE' and m.show_viewport and m.object == rig
                   for m in part.modifiers):
            raise ValueError('Armature unavailable on '+part.name)
        colors.append(atlas_colors(part.data))
    output = {}
    for name, *_ in VIEWS:
        pose(rig, name)
        parts[0].data.shape_keys.key_blocks['EXP_01_Smile'].value = float(name == 'Smile')
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        output[name] = []
        for part, codes in zip(parts, colors):
            obj = part.evaluated_get(graph)
            src = obj.data
            m = bpy.data.meshes.new(part.name+' posed')
            transform = rig.matrix_world.inverted() @ obj.matrix_world
            m.from_pydata([transform @ v.co for v in src.vertices], [],
                          [p.vertices[:] for p in src.polygons])
            indices = {}
            for code in sorted(set(codes)):
                indices[code] = len(m.materials)
                m.materials.append(material(code))
            for poly, code, original in zip(m.polygons, codes, src.polygons, strict=True):
                poly.material_index = indices[code]
                poly.use_smooth = original.use_smooth
            output[name].append(m)
        print(path.name, name, 'vertices', [len(m.vertices) for m in output[name]])
    for obj in data.objects:
        collection.unlink(obj)
    return output


def frame(mesh, x, z, yaw, target, width, height, span):
    """Crop in 3D only where the mesh extends beyond a panel."""
    turn = Matrix.Rotation(-radians(yaw), 3, 'Z')
    transform = (turn*(width/span)).to_4x4() @ Matrix.Translation(-Vector(target))
    result = mesh.copy()
    result.transform(transform)
    bounds = np.empty((len(result.vertices),3), dtype=np.float32)
    result.vertices.foreach_get('co', bounds.ravel())
    if np.max(abs(bounds[:,0])) > width/2 or np.max(abs(bounds[:,2])) > height/2:
        print('Cropping', mesh.name, 'at yaw', yaw)
        bm = bmesh.new()
        bm.from_mesh(result)
        for n,limit in [((1,0,0), width/2), ((-1,0,0), width/2),
                        ((0,0,1), height/2), ((0,0,-1), height/2)]:
            bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                                   plane_co=-Vector(n)*limit, plane_no=n,
                                   dist=.00001, clear_inner=True)
        bm.normal_update()
        bm.to_mesh(result)
        bm.free()
    result.update()
    obj = link(result)
    obj.location = (x+width/2, 0, z)


def render():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new('Porcelain')
    scene.world.color = rgb('F0F4F6')
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.dither_intensity = 0.
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 72
    scene.display.render_aa = '8'
    scene.view_settings.view_transform = 'Standard'
    sh = scene.display.shading
    sh.light, sh.studio_light = 'STUDIO', 'paint.sl'
    sh.color_type, sh.background_type = 'MATERIAL', 'WORLD'
    sh.show_specular_highlight = False
    sh.show_backface_culling = False  # Match the double-sided Unity coat.
    sh.show_cavity = True
    sh.cavity_type = 'SCREEN'
    sh.curvature_ridge_factor, sh.curvature_valley_factor = .22, .42
    camera = bpy.data.cameras.new('Orthographic')
    camera.type = 'ORTHO'
    camera.ortho_scale = WIDTH
    camera.clip_end = 10000
    scene.camera = link(camera)
    scene.camera.location = (WIDTH/2, -5000, HEIGHT/2)
    scene.camera.rotation_euler.x = pi/2

    label(24, 830, 'AONA', 58, BLUE, tracking=1.05)
    label(225, 830, 'Movement study', 49)
    label(1576, 836, '1.0.2-a1', 28, MUTED, align='RIGHT')
    bar(24, 805, 1552, 2, 'C0CDD5')
    poses = surfaces(PROOF / 'Aona.blend')
    for name, yaw, x, z, w, h in VIEWS:
        meshes = poses[name]
        label(x, z+h/2+13, name, 28)
        if name == 'Seated':
            label(x+w-20, z+h/2+13, '88° knee bend', 23, MUTED, align='RIGHT')
        bar(x, z-h/2, w, h, 'D7E3E9', 1800)
        turn = Matrix.Rotation(-radians(yaw), 3, 'Z')
        if name in ('Walking', 'Seated'):
            points = np.array([turn @ v.co for m in meshes for v in m.vertices])
            target = turn.inverted() @ Vector((points.min(axis=0)+points.max(axis=0))*.5)
            span = 1.075*max(np.ptp(points[:,0]), np.ptp(points[:,2])*w/h)
        else:
            points = np.array([turn @ v.co for m in meshes[:2] for v in m.vertices])
            center = (points.min(axis=0)+points.max(axis=0))*.5
            center[2] = 1.438
            target = turn.inverted() @ Vector(center)
            span = max(.552, 1.080*np.ptp(points[:,0]))
        for mesh in meshes:
            frame(mesh, x, z, yaw, target, w, h, span)
    scene.render.filepath = str(PROOF / 'Aona-exercise.png')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
