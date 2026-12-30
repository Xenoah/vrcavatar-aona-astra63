"""Compare Aona Standard v1.0.2 and the current jaw at 90 and 40 degrees.
blender -b --factory-startup -t 2 --python-exit-code 1 --python Rebuild/jaw_lighting.py
Each sheet contains the same three poses under studio light and unlit silhouettes.
"""
from math import pi, radians
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

OUT = Path(__file__).resolve().parents[1] / "Proof" / "profile103"
PROOF = OUT.parent
fit = run_path(str(PROOF.parent / 'Rebuild' / 'fit_views.py'))
BLUE, NAVY, MUTED = (fit[k] for k in ('BLUE', 'NAVY', 'MUTED'))
rgb, link, label, bar, material = (fit[k] for k in ('rgb', 'link', 'label', 'bar', 'material'))
STATES = [None, 'EXP_01_Smile', 'vrc.v_aa']
PANEL_W, PANEL_H, LEFT, GAP = 636, 422, 158, 14
WIDTH, HEIGHT, SCALE = 2124, 1050, 2000.
ROWS = [('Before', 'v1.0.2', OUT/'before.blend', 682),
        ('After', 'v1.0.3', PROOF/'Aona.blend', 248)]


def posed_parts(path):
    """Evaluate one actual rig, with separate expression and viseme channels."""
    names = ['Armature', 'Face', 'Body', 'Coat']
    with bpy.data.libraries.load(str(path), link=False) as (source, data):
        if not set(names).issubset(source.objects):
            raise ValueError('Expected Armature, Face, Body and Coat in '+path.name)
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
        if not set(STATES[1:]).issubset(keys.keys()):
            raise ValueError('Missing smile or aa shape in '+path.name)
        for part in parts:
            if not any(m.type == 'ARMATURE' and m.object == rig and m.show_viewport
                       for m in part.modifiers):
                raise ValueError('No enabled armature on '+part.name)
        palette = {name: fit['atlas_colors'](part.data)
                   for name, part in zip(names[1:], parts, strict=True)}
        output = {}
        for opened in STATES:
            for key in keys[1:]:
                key.value = float(key.name == opened)
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            current = output[opened] = {}
            for name, part in zip(names[1:], parts, strict=True):
                # Only Face changes. Keep all other geometry exactly registered.
                if opened and name != 'Face':
                    current[name] = output[None][name]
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
        for expression in STATES[1:]:
            neutral = output[None]['Face'].vertices
            posed = output[expression]['Face'].vertices
            delta = max((a.co-b.co).length for a,b in zip(neutral, posed, strict=True))
            if delta < .001:
                raise ValueError('Face did not move for '+expression)
            print(path.name, expression, 'max displacement, mm', round(delta*1000, 3))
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
    obj = link(result)
    obj.location = (x+PANEL_W/2, 0, z)
    return obj


def render_view(yaw, target, suffix):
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
    scene.display.render_aa = '8'
    scene.view_settings.view_transform = 'Standard'
    shading = scene.display.shading
    shading.light, shading.studio_light = 'STUDIO', 'paint.sl'
    shading.color_type, shading.background_type = 'MATERIAL', 'WORLD'
    shading.show_specular_highlight = False
    shading.show_backface_culling = False
    shading.show_cavity = False
    shading.cavity_type = 'SCREEN'
    shading.curvature_ridge_factor, shading.curvature_valley_factor = .18, .32
    camera = bpy.data.cameras.new('Scale reference')
    camera.type = 'ORTHO'
    camera.ortho_scale = WIDTH
    camera.clip_end = 10000
    scene.camera = link(camera)
    scene.camera.location = (WIDTH/2, -5000, HEIGHT/2)
    scene.camera.rotation_euler.x = pi/2

    shading.show_shadows = False
    shading.show_object_outline = False
    label(29, 981, 'AONA', 49, BLUE, tracking=1.05)
    label(WIDTH-30, 984, 'Left profile    /    90 deg' if yaw == 90 else 'Three-quarter    /    40 deg',
          30, MUTED, align='RIGHT')
    bar(30, 955, WIDTH-60, 2, 'B2C7D5')
    for i, title in enumerate(('Neutral', 'Smile   100%', 'vrc.v_aa   100%')):
        x = LEFT+i*(PANEL_W+GAP)
        label(x, 911, title, 32)
    bar(LEFT, 17, .05*SCALE, 3, MUTED)
    label(LEFT+.05*SCALE+12, 11, '50 mm', 22, MUTED)
    models=[]
    for caption, version, path, z in ROWS:
        label(23, z+3, caption, 32, BLUE if caption == 'After' else NAVY)
        label(23, z-32, version, 27, MUTED)
        parts = posed_parts(path)
        for i, key in enumerate(STATES):
            x = LEFT+i*(PANEL_W+GAP)
            bar(x, z-PANEL_H/2, PANEL_W, PANEL_H, 'D8E5EC', 1800)
            for mesh in parts[key].values():
                models.append(panel(mesh, x, z, yaw, target))
    # Only the model changes material. Keep captions and the millimetre bar intact.
    if len(models)!=18:
        raise RuntimeError('No geometry on the model plane')
    prior = set(scene.objects)
    label(207, 981, 'Jaw profile    /    Studio lighting', 44)
    studio = [o for o in scene.objects if o not in prior]
    canvas = np.empty((2*HEIGHT, WIDTH, 4), dtype=np.float32)
    with TemporaryDirectory(dir=OUT, prefix='jaw-passes-') as scratch:
        for row in (1, 0):
            if not row:
                for obj in studio:
                    obj.hide_render = True
                label(207, 981, 'Jaw profile    /    Silhouette', 44)
                shading.light = 'FLAT'
                shading.show_cavity = False
                shading.show_shadows = False
                shading.show_object_outline = False
                flat = material('102F47')
                for obj in models:
                    for slot in obj.material_slots:
                        slot.material = flat
            # Reuse the exact geometry and projection for both exposures.
            file = Path(scratch)/f'pass-{row}.png'
            scene.render.filepath = str(file)
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(str(file), check_existing=False)
            try:
                img.colorspace_settings.name='sRGB'
                if tuple(img.size) != (WIDTH, HEIGHT):
                    raise ValueError('Unexpected render size')
                img.pixels.foreach_get(canvas[row*HEIGHT:(row+1)*HEIGHT].reshape(-1))
            finally:
                bpy.data.images.remove(img)
    # Stack the complete native frames, bottom-up in Blender image coordinates.
    sheet = bpy.data.images.new('Jaw comparison', WIDTH, 2*HEIGHT, alpha=False, float_buffer=True)
    sheet.colorspace_settings.name='Linear Rec.709'
    sheet.pixels.foreach_set(canvas.reshape(-1))
    sheet.update()
    output = OUT / ('Aona-jaw-'+suffix+'.png')
    sheet.save_render(str(output), scene=scene)
    print('Saved', output.name, WIDTH, 2*HEIGHT)


if __name__ == '__main__':
    render_view(90, (0, -.029, 1.36), 'side')
    render_view(40, (-.010, -.035, 1.36), 'quarter')
