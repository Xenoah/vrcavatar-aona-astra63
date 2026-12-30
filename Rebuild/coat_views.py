"""Render the scripted Standard coat comparison from the local Aona model.

blender -b --factory-startup --python-exit-code 1 --python Rebuild/coat_views.py
Append -- --start 24 --count 1 for a single frame at the first stop.
Sequence: Proof/coat104/frames/coat-000.png through coat-095.png, 24 fps.

This is a visual bone-angle probe in Blender. It does not run the VRChat solver.
"""
import argparse
from math import pi, radians
from pathlib import Path
from runpy import run_path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / 'Proof' / 'Aona.blend'
FRAMES = MODEL.parent / 'coat104' / 'frames'
WIDTH, HEIGHT, FPS, COUNT = 1280, 720, 24, 96
PHASES = [(0, 'Walk'), (24, 'Stop'), (40, 'Turn'), (60, 'Jump'), (80, 'Settle')]
# One orthographic camera. Rotate both panels together relative to the
# camera, never relative to the moving hips. The feet can leave the crop.
VIEW = (Matrix.Scale(640 / .744, 4)
        @ Matrix.Rotation(radians(3), 4, 'X')
        @ Matrix.Rotation(radians(-146), 4, 'Z')
        @ Matrix.Translation(Vector((0, 0, -.700))))

ui = run_path(str(HERE / 'fit_views.py'))
link, label, bar, material = (ui[k] for k in ('link', 'label', 'bar', 'material'))


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 0, COUNT-1
    scene.world = bpy.data.worlds.new('Mist')
    scene.world.color = ui['rgb']('C7D7E1')
    render = scene.render
    render.engine = 'BLENDER_WORKBENCH'
    render.resolution_x, render.resolution_y = WIDTH, HEIGHT
    render.resolution_percentage, render.fps = 100, FPS
    render.image_settings.file_format = 'PNG'
    render.image_settings.color_mode = 'RGB'
    render.image_settings.compression = 20
    render.dither_intensity = 0
    render.use_stamp = False
    scene.view_settings.view_transform = 'Standard'
    scene.display.render_aa = '8'
    shading = scene.display.shading
    shading.light, shading.studio_light = 'STUDIO', 'paint.sl'
    shading.color_type, shading.background_type = 'MATERIAL', 'WORLD'
    shading.show_specular_highlight = False
    shading.show_backface_culling = False
    shading.show_shadows = False
    shading.show_cavity = True
    shading.cavity_type = 'SCREEN'
    shading.curvature_ridge_factor, shading.curvature_valley_factor = .16, .34
    camera = bpy.data.cameras.new('Matched rear three-quarter')
    camera.type, camera.ortho_scale, camera.clip_end = 'ORTHO', WIDTH, 10000
    scene.camera = link(camera)
    scene.camera.location = (WIDTH/2, -5000, HEIGHT/2)
    scene.camera.rotation_euler.x = pi / 2
    return scene


def legend(scene):
    bar(0, 657, WIDTH, 63, '152D47')
    bar(639, 55, 2, HEIGHT-55, 'F4F9FC', -1920)
    for x, title, accent in ((0, 'Standard skinning', 'A9C3D7'),
                             (640, 'Hem motion probe', '54E0D1')):
        label(x+320, 677, title, 37, 'FFFFFF', align='CENTER')
        bar(x, 653, 640, 4, accent)
    bar(0, 0, WIDTH, 55, 'F4F9FC')
    label(24, 18, 'Blender   /   scripted bone angles', 27, '334C65')
    def dynamic(text, x, size, color, align):
        present = set(scene.objects)
        label(x, 17, text, size, color, align=align)
        obj, = set(scene.objects) - present
        return obj.data
    phase = dynamic('Walk', WIDTH/2, 31, '116680', 'CENTER')
    counter = dynamic('Frame 000', WIDTH-24, 26, '334C65', 'RIGHT')
    bar(0, 51, WIDTH, 4, 'A2B6C4', -1920)
    present = set(scene.objects)
    bar(0, 51, WIDTH, 4, '107F91', -1940)
    progress, = set(scene.objects) - present
    def update(frame):
        phase.body = next(title for first, title in reversed(PHASES) if frame >= first)
        counter.body = f'Frame {frame:03d} / {COUNT-1:03d}     {FPS} fps'
        progress.scale.x = (frame+1)/COUNT
    return update


def load_avatar(scene):
    names = ['Armature', 'Body', 'Coat']
    with bpy.data.libraries.load(str(MODEL), link=False) as (source, requested):
        if not set(names) <= set(source.objects):
            raise ValueError('Incomplete Standard avatar in Proof/Aona.blend')
        requested.objects = names.copy()
    rig, *parts = requested.objects
    for obj in requested.objects:
        scene.collection.objects.link(obj)
        obj.hide_render = True  # Only the two evaluated snapshots are rendered.
        obj.hide_viewport = False
    bpy.context.view_layer.update()
    for obj in requested.objects:
        obj.hide_set(False)
    rig.data.pose_position = 'POSE'
    panels = []
    for obj in parts:
        if not any(m.type == 'ARMATURE' and m.show_viewport and m.object == rig
                   for m in obj.modifiers):
            raise RuntimeError('Missing active armature on ' + obj.name)
        # Recover exact swatches per polygon from this model's packed UV atlas.
        mesh = obj.data.copy()
        codes = ui['atlas_colors'](obj.data)
        mesh.materials.clear()
        palette = {c: i for i, c in enumerate(sorted(set(codes)))}
        for code in palette:
            mesh.materials.append(material(code))
        for polygon, code in zip(mesh.polygons, codes, strict=True):
            polygon.material_index = palette[code]
        pair = []
        for x, base in ((320, mesh), (960, mesh.copy())):
            display = link(base)
            display.location = (x, 0, 354)
            pair.append((display, base))
        panels.append((obj, pair))
    return rig, panels


def update_panel(display, base, points, sign):
    """Clip an outstretched hand only if it would enter the opposite panel."""
    if display.data != base:
        previous = display.data
        display.data = base
        bpy.data.meshes.remove(previous)
    base.vertices.foreach_set('co', np.ascontiguousarray(points, dtype='f').ravel())
    base.update()
    if np.max(sign * points[:, 0]) <= 320:
        return
    bm = bmesh.new()
    try:
        bm.from_mesh(base)
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                              plane_co=(320*sign, 0, 0), plane_no=(sign, 0, 0),
                              dist=.00001, clear_outer=True)
        bm.normal_update()
        cropped = base.copy()
        bm.to_mesh(cropped)
        cropped.update()
        display.data = cropped
    finally:
        bm.free()


def capture(rig, panels, enabled):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    snapshots = []
    for source, pair in panels:
        display, base = pair[int(enabled)]
        obj = source.evaluated_get(graph)
        if len(obj.data.vertices) != len(base.vertices):
            raise ValueError('Unexpected topology change on ' + source.name)
        points = np.empty((len(base.vertices), 3), dtype='f')
        obj.data.vertices.foreach_get('co', points.ravel())
        matrix = np.asarray(VIEW @ rig.matrix_world.inverted() @ obj.matrix_world)
        points = points @ matrix[:3, :3].T + matrix[:3, 3]
        if not np.isfinite(points).all():
            raise ArithmeticError('Non-finite pose on ' + source.name)
        snapshots.append((display, base, points))
    for display, base, points in snapshots:
        update_panel(display, base, points, -1 if enabled else 1)


def render():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', type=int, default=0)
    parser.add_argument('--count', type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    end = COUNT if args.count is None else args.start + args.count
    if not 0 <= args.start < end <= COUNT:
        parser.error('Requested range must be inside frames 0 through 95')
    scene = setup_scene()
    rig, panels = load_avatar(scene)
    annotate = legend(scene)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    apply_pose = run_path(str(HERE / 'coat_motion.py'))['apply_pose']
    FRAMES.mkdir(parents=True, exist_ok=True)
    for frame in range(args.start, end):
        scene.frame_set(frame)
        for enabled in (False, True):
            apply_pose(rig, frame, enabled)
            capture(rig, panels, enabled)
        annotate(frame)
        bpy.context.view_layer.update()
        scene.render.filepath = str(FRAMES / f'coat-{frame:03d}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
