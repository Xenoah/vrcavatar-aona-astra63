"""Matched Aona head and jaw profiles, with identical arm and facial poses.

blender -b --factory-startup -t 2 --python-exit-code 1 --python Rebuild/jaw_views.py

Reads Proof/profile103/prejaw.blend and Proof/Aona.blend. The only output
is Proof/profile103/Aona-jaw-profile.png. No model or scene is saved.
"""
from math import pi, radians
from pathlib import Path
from runpy import run_path

import bmesh
import bpy
from mathutils import Matrix, Vector


# Use the same palette, font and checked arm-lowering routine as the fit sheet.
fit = run_path(str(Path(__file__).with_name('fit_views.py')))
PROOF, BLUE, NAVY, MUTED = (fit[k] for k in ('PROOF', 'BLUE', 'NAVY', 'MUTED'))
rgb, link, label, bar, material = (fit[k] for k in ('rgb', 'link', 'label', 'bar', 'material'))
OUT = PROOF / 'profile103'
ROWS = [('Before', OUT / 'prejaw.blend', 865), ('After', PROOF / 'Aona.blend', 339)]
PANEL_W, PANEL_H, GAP, LEFT = 500, 510, 16, 146
SCALE = 1000.0  # one pixel per millimetre on the final orthographic sheet
PROFILE = (0, .046, 1.455)
OBLIQUE = (-.012, .009, 1.455)
OPEN = {'EXP_01_Smile': 1.0, 'vrc.v_aa': .25}
# Camera yaw from frontal -Y toward the model's left (+X). Zero elevation.
# The two side panels share one pose, target and projection. Only Hair is hidden.
VIEWS = [
    ('Left profile', 90, PROFILE, True, False),
    ('Left profile, hair hidden', 90, PROFILE, False, False),
    ('Front', 0, (-.014, 0, 1.455), True, False),
    ('Three-quarter', 40, OBLIQUE, True, False),
    ('Open smile', 40, OBLIQUE, True, True),
]
WIDTH = LEFT + len(VIEWS)*PANEL_W + (len(VIEWS)-1)*GAP + 30
HEIGHT = 1300


def posed_parts(path):
    """Evaluate one actual rig, then extract the neutral and open-smile meshes."""
    names = ['Armature', 'Face', 'Hair', 'Body', 'Coat']
    with bpy.data.libraries.load(str(path), link=False) as (source, data):
        if not set(names).issubset(source.objects):
            raise ValueError('Expected Armature, Face, Hair, Body and Coat in '+path.name)
        data.objects = names.copy()
    rig, *parts = data.objects
    collection = bpy.context.scene.collection.objects
    for obj in data.objects:
        collection.link(obj)
    try:
        bpy.context.view_layer.update()
        rig.hide_set(False)
        rig.data.pose_position = 'POSE'
        fit['pose'](rig, 0)  # 15 degrees out from vertical, in every panel
        keys = parts[0].data.shape_keys.key_blocks
        if not set(OPEN).issubset(keys.keys()):
            raise ValueError('Missing smile or aa shape in '+path.name)
        for part in parts:
            if not any(m.type == 'ARMATURE' and m.object == rig and m.show_viewport
                       for m in part.modifiers):
                raise ValueError('No enabled armature on '+part.name)
        palette = {name: fit['atlas_colors'](part.data)
                   for name, part in zip(names[1:], parts, strict=True)}
        output = {}
        for opened in (False, True):
            for key in keys[1:]:
                key.value = OPEN.get(key.name, 0.) if opened else 0.
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            current = output[opened] = {}
            for name, part in zip(names[1:], parts, strict=True):
                # Only Face changes. Keep all other geometry exactly registered.
                if opened and name != 'Face':
                    current[name] = output[False][name]
                    continue
                obj = part.evaluated_get(graph)
                src = obj.data
                to_rig = rig.matrix_world.inverted() @ obj.matrix_world
                mesh = bpy.data.meshes.new(name+' posed')
                mesh.from_pydata([to_rig @ v.co for v in src.vertices], [],
                                 [p.vertices[:] for p in src.polygons])
                colors = palette[name]
                slots = {}
                for code in sorted(set(colors)):
                    slots[code] = len(mesh.materials)
                    mesh.materials.append(material(code))
                for p, q, code in zip(mesh.polygons, src.polygons, colors, strict=True):
                    p.material_index = slots[code]
                    p.use_smooth = q.use_smooth
                mesh.update()
                current[name] = mesh
        neutral, opened = output[False]['Face'], output[True]['Face']
        delta = max((a.co-b.co).length for a,b in zip(neutral.vertices, opened.vertices, strict=True))
        if delta < .001:
            raise ValueError('Open smile did not move the face in '+path.name)
        print(path.name, 'maximum smile displacement (mm)', round(delta*1000, 3))
        return output
    finally:
        for obj in data.objects:
            collection.unlink(obj)


def panel(mesh, x, z, yaw, target):
    """Crop 3D copies to the panel border, without scaling to the individual mesh."""
    rotation = Matrix.Rotation(-radians(yaw), 4, 'Z')
    result = mesh.copy()
    result.transform(Matrix.Scale(SCALE, 4) @ rotation @ Matrix.Translation(-Vector(target)))
    # Clip the long coat and body first. Arms are lowered by their own rig.
    bm = bmesh.new()
    try:
        bm.from_mesh(result)
        for normal, width in [((0,0,1), PANEL_H), ((0,0,-1), PANEL_H),
                              ((1,0,0), PANEL_W), ((-1,0,0), PANEL_W)]:
            n = Vector(normal)
            if not any(v.co.dot(n) < -width/2 for v in bm.verts):
                continue
            bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                                   plane_co=n*(-width/2), plane_no=n,
                                   dist=.00001, clear_inner=True)
        bm.normal_update()
        bm.to_mesh(result)
    finally:
        bm.free()
    result.update()
    link(result).location = (x+PANEL_W/2, 0, z)


def render():
    for _, path, _ in ROWS:
        if not path.is_file():
            raise FileNotFoundError(path.name)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new('Porcelain')
    scene.world.color = rgb('F0F4F6')
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = WIDTH, HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.compression = 65
    scene.render.use_stamp = False
    scene.render.use_stamp_filename = False
    scene.render.use_stamp_date = False
    scene.render.dither_intensity = 0.
    scene.display.render_aa = '16'
    scene.view_settings.view_transform = 'Standard'
    shading = scene.display.shading
    shading.light, shading.studio_light = 'STUDIO', 'paint.sl'
    shading.color_type, shading.background_type = 'MATERIAL', 'WORLD'
    shading.show_specular_highlight = False
    shading.show_backface_culling = False
    shading.show_cavity = True
    shading.cavity_type = 'SCREEN'
    shading.curvature_ridge_factor, shading.curvature_valley_factor = .18, .32
    camera = bpy.data.cameras.new('Scale reference')
    camera.type = 'ORTHO'
    camera.ortho_scale = WIDTH
    camera.clip_end = 10000
    scene.camera = link(camera)
    scene.camera.location = (WIDTH/2, -5000, HEIGHT/2)
    scene.camera.rotation_euler.x = pi/2

    label(30, 1212, 'AONA', 62, BLUE, tracking=1.05)
    label(246, 1212, 'Jaw profile', 55)
    label(WIDTH-30, 1217, 'Standard   /   v1.0.3', 30, MUTED, align='RIGHT')
    bar(30, 1178, WIDTH-60, 2, 'C0CDD5')
    for i, (title, yaw, *_) in enumerate(VIEWS):
        x = LEFT + i*(PANEL_W+GAP)
        label(x, 1138, title, 32)
        label(x+PANEL_W, 1140, f'{yaw}\u00b0', 27, MUTED, align='RIGHT')
    for caption, path, z in ROWS:
        parts = posed_parts(path)
        label(26, z-9, caption, 31, BLUE if caption == 'After' else NAVY)
        for i, (_, yaw, target, hair, smile) in enumerate(VIEWS):
            x = LEFT + i*(PANEL_W+GAP)
            bar(x, z-PANEL_H/2, PANEL_W, PANEL_H, 'D7E3E9', 1800)
            for name, mesh in parts[smile].items():
                if hair or name != 'Hair':
                    panel(mesh, x, z, yaw, target)
    length = .1*SCALE
    bar(LEFT, 42, length, 3, MUTED)
    for x in (LEFT, LEFT+length-2):
        bar(x, 37, 2, 13, MUTED)
    label(LEFT+length+14, 36, '100 mm    /    All views at the same scale', 24, MUTED)
    label(WIDTH-30, 36, 'Open smile    /    Smile 100%   +   aa 25%', 24, MUTED, align='RIGHT')
    scene.render.filepath = str(OUT / 'Aona-jaw-profile.png')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
