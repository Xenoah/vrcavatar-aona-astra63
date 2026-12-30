"""Compare the neck, shoulders and coat in two matched, rigged Aona models.

From the project root:
blender -b --factory-startup --python-exit-code 1 --python Rebuild/fit_views.py

Reads Proof/alpha3/before.blend and Proof/Aona.blend into a temporary scene.
The two source scenes are never saved. Produces only Proof/Aona-fit.png.
"""
from math import cos, pi, radians, sin
from pathlib import Path
from runpy import run_path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


# Use the same colour conversion and type as the ear comparison sheet.
sheet = run_path(str(Path(__file__).with_name('ear_views.py')))
PROOF, NAVY, BLUE, MUTED = (sheet[key] for key in ('PROOF', 'NAVY', 'BLUE', 'MUTED'))
rgb, material, link, label, bar = (sheet[key] for key in ('rgb','material','link','label','bar'))

WIDTH, HEIGHT = 2120, 1812
PANEL_H = 755
X0, GAP = 155, 18
ROWS = [
    ('Before', '1.1.0-a2', PROOF / 'alpha3' / 'before.blend', 1237),
    ('After', '1.0.2-a1', PROOF / 'Aona.blend', 464),
]
# Label, yaw from -Y towards +X, arm swing, target, pixel width, view width in metres.
VIEWS = [
    ('Front', 0, 0, (0,0,.832), 376, .90),
    ('Profile', -90, 40, (0,-.085,.832), 376, .90),
    ('Back', 180, 0, (0,0,.832), 376, .90),
    ('Neck and shoulders', 32, 0, (0,0,1.084), 748, .54),
]


def pose(armature, swing):
    """15 degrees out from vertical, then forward in the profile panel."""
    rest = armature.data.bones
    for bone in armature.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    out = radians(15)
    forward = Matrix.Rotation(-radians(swing), 3, 'X')
    for side, sign in (('Left', 1), ('Right', -1)):
        name = side+'UpperArm'
        basis = rest[name].matrix_local.to_3x3()
        arm = rest[side+'LowerArm'].head_local-rest[name].head_local
        target = Vector((sign*sin(out), 0, -cos(out)))
        turn = forward @ arm.rotation_difference(target).to_matrix()
        armature.pose.bones[name].matrix_basis = (basis.inverted() @ turn @ basis).to_4x4()
    bpy.context.view_layer.update()
    for side, sign in (('Left', 1), ('Right', -1)):
        bones = armature.pose.bones
        arm = (bones[side+'LowerArm'].head-bones[side+'UpperArm'].head).normalized()
        goal = forward @ Vector((sign*sin(out), 0, -cos(out)))
        if (arm-goal).length > .0001:
            raise ValueError(f'Unexpected upper arm angle for {side}')


def atlas_colors(mesh):
    """Resolve each polygon against its own release's packed atlas."""
    image = next(n.image for n in mesh.materials[0].node_tree.nodes
                 if n.type == 'TEX_IMAGE' and n.image)
    if not image.packed_file:
        raise ValueError('Missing packed atlas')
    w,h = image.size
    pixels = np.empty(4*w*h, dtype=np.float32)
    image.pixels.foreach_get(pixels)
    pixels = np.rint(pixels.reshape((h,w,4))[:,:,:3]*255).astype(np.uint8)
    uv = mesh.uv_layers.active.data
    colors = []
    for face in mesh.polygons:
        u,v = uv[face.loop_start].uv
        colors.append(pixels[int(v*h),int(u*w)].tobytes().hex().upper())
    return colors


def surfaces(path, expressions=None):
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
    for swing in sorted({v[2] for v in VIEWS}):
        if expressions:
            for key in parts[0].data.shape_keys.key_blocks[1:]:
                key.value=float(key.name==expressions[swing])
        pose(rig, 0 if expressions else swing)
        graph = bpy.context.evaluated_depsgraph_get()
        output[swing] = []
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
            output[swing].append(m)
        print(path.name, 'forward', swing, 'vertices', [len(m.vertices) for m in output[swing]])
    for obj in data.objects:
        collection.unlink(obj)
    return output


def frame(mesh, x, z, yaw, target, width, span):
    """Crop in 3D only where the mesh extends beyond a panel."""
    turn = Matrix.Rotation(-radians(yaw), 3, 'Z')
    transform = (turn*(width/span)).to_4x4() @ Matrix.Translation(-Vector(target))
    result = mesh.copy()
    result.transform(transform)
    bounds = np.empty((len(result.vertices),3), dtype=np.float32)
    result.vertices.foreach_get('co', bounds.ravel())
    if np.max(abs(bounds[:,0])) > width/2 or np.max(abs(bounds[:,2])) > PANEL_H/2:
        print('Cropping', mesh.name, 'at yaw', yaw)
        bm = bmesh.new()
        bm.from_mesh(result)
        for n,limit in [((1,0,0), width/2), ((-1,0,0), width/2),
                        ((0,0,1), PANEL_H/2), ((0,0,-1), PANEL_H/2)]:
            bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                                   plane_co=-Vector(n)*limit, plane_no=n,
                                   dist=.00001, clear_inner=True)
        bm.normal_update()
        bm.to_mesh(result)
        bm.free()
    result.update()
    obj = link(result)
    obj.location = (x+width/2, 0, z)


def render(jaw=False):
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
    scene.display.render_aa = '16'
    scene.view_settings.view_transform = 'Standard'
    sh = scene.display.shading
    sh.light, sh.studio_light = 'STUDIO', 'paint.sl'
    sh.color_type, sh.background_type = 'MATERIAL', 'WORLD'
    sh.show_specular_highlight = False
    sh.show_backface_culling = False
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

    label(38, 1722, 'AONA', 62, BLUE, tracking=1.05)
    label(253, 1722, 'Jaw and neckline' if jaw else 'Shoulder fit', 55)
    label(WIDTH-38, 1727, 'Closed    /    Speech    /    Smile' if jaw else 'Arms 15° out    /    Profile 40° forward', 29, MUTED, align='RIGHT')
    bar(38, 1687, WIDTH-76, 2, 'C0CDD5')
    x = X0
    for title, yaw, swing, target, width, span in VIEWS:
        label(x, 1639, title, 32)
        label(x+width, 1641, f'{abs(yaw)}°', 27, MUTED, align='RIGHT')
        scale = .1*width/span
        bar(x, 43, scale, 3, MUTED)
        bar(x, 38, 2, 13, MUTED)
        bar(x+scale-2, 38, 2, 13, MUTED)
        label(x+scale+12, 37, '10 cm', 22, MUTED)
        x += width+GAP
    for name, version, path, z in ROWS:
        parts = surfaces(path, [None,'vrc.v_aa','EXP_01_Smile'] if jaw else None)
        label(38, z+4, name, 31, BLUE if name == 'After' else NAVY)
        label(38, z-31, version, 24, MUTED)
        x = X0
        for title, yaw, swing, target, width, span in VIEWS:
            bar(x, z-PANEL_H/2, width, PANEL_H, 'D7E3E9', 1800)
            for mesh in parts[swing]:
                frame(mesh, x, z, yaw, target, width, span)
            x += width+GAP
    scene.render.filepath = str(PROOF / ('Aona-jaw.png' if jaw else 'Aona-fit.png'))
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
    VIEWS=[('Closed',0,0,(0,-.042,1.393),461,.353),
           ('Closed',-90,0,(0,-.01,1.393),461,.343),
           ('Open',-90,1,(0,-.01,1.393),461,.343),
           ('Smile',-39,2,(0,-.014,1.393),480,.36)]
    render(jaw=True)
