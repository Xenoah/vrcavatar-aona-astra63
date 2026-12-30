"""Render a two-second, 24 fps orthographic jaw comparison with one pass per frame.
blender -b --factory-startup --offline-mode --python-exit-code 1 --python Rebuild/jaw_clip.py
"""
from math import pi, cos, radians
from pathlib import Path
from runpy import run_path

import bpy
from mathutils import Matrix, Vector
from mathutils.kdtree import KDTree

HERE = Path(__file__).resolve().parents[1] / "Proof" / "profile103"
OUTPUT = HERE / 'jaw-video'
views = run_path(str(HERE.parents[1] / 'Rebuild' / 'jaw_views.py'))
posed, panel = views['posed_parts'], views['panel']
link, bar, label, rgb = [views[k] for k in ('link', 'bar', 'label', 'rgb')]
W, H, SCALE = 628, 328, 1560.
# Reuse precisely the static comparison's evaluated rig, atlas decoding and crop.
# This run has only one active shape target, with no smile mixed into the pose.
views['OPEN'].clear()
views['OPEN']['vrc.v_aa'] = 1.
panel.__globals__.update(PANEL_W=W, PANEL_H=H, SCALE=SCALE)


def animate(face, rest, opened, yaw, target):
    # The four crop borders are static. Transfer the actual evaluated shape
    # deltas by coordinates so bisecting the shoulders cannot reorder the jaw.
    basis = face.shape_key_add(name='Basis', from_mix=False)
    aa = face.shape_key_add(name='vrc.v_aa', from_mix=False)
    aa.value = 0.
    tree = KDTree(len(basis.data))
    for i,v in enumerate(basis.data):
        tree.insert(v.co, i)
    tree.balance()
    transform = Matrix.Scale(SCALE, 4) @ Matrix.Rotation(-radians(yaw), 4, 'Z')
    matched = 0
    for a,b in zip(rest.vertices, opened.vertices, strict=True):
        delta = transform.to_3x3() @ (b.co-a.co)
        if delta.length < .001:
            continue
        where = transform @ (a.co-Vector(target))
        _, i, d = tree.find(where)
        if d > .01:
            if abs(where.x) >= W/2 or abs(where.z) >= H/2:
                continue
            raise RuntimeError('Mouth vertex lost inside the crop')
        aa.data[i].co = basis.data[i].co + delta
        matched += 1
    if matched < 200:
        raise RuntimeError('Unexpectedly small aa shape')
    return aa


def render():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new('Paper')
    scene.world.color = rgb('F3F6F8')
    r = scene.render
    r.engine = 'BLENDER_WORKBENCH'
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1280, 720, 100
    r.fps = 24
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.compression = 20
    r.use_stamp = False
    r.dither_intensity = 0.
    scene.display.render_aa = '5'
    scene.view_settings.view_transform = 'Standard'
    sh = scene.display.shading
    sh.light, sh.studio_light = 'STUDIO', 'paint.sl'
    sh.color_type, sh.background_type = 'MATERIAL', 'WORLD'
    sh.show_specular_highlight = sh.show_cavity = sh.show_shadows = False
    sh.show_backface_culling = False
    cam = bpy.data.cameras.new('Matched orthographic views')
    cam.type, cam.ortho_scale, cam.clip_end = 'ORTHO', 1280, 10000
    scene.camera = link(cam)
    scene.camera.location = (640,-5000,360)
    scene.camera.rotation_euler.x = pi/2
    drivers = []
    for x, title, path in [(8, 'v1.0.2    /    Before', HERE/'before.blend'),
                            (644, 'v1.0.3    /    After', HERE.parent/'Aona.blend')]:
        parts = posed(path)
        label(x+6,688,title,26,views['BLUE'])
        for z,yaw,target,hair in [(510,90,(0,.002,1.378),False),
                                  (172,45,(0,-.025,1.378),True)]:
            bar(x,z-H/2,W,H,'DCE7EE',1800)
            for name,mesh in parts[False].items():
                if name=='Hair' and not hair:
                    continue
                existing = set(scene.objects)
                panel(mesh,x,z,yaw,target)
                if name=='Face':
                    face, = set(scene.objects)-existing
                    drivers.append(animate(face,mesh,parts[True][name],yaw,target))
    label(1262,688,'Profile   /   Three-quarter',20,views['MUTED'],align='RIGHT')
    existing = set(scene.objects)
    label(624,688,'000%',24,views['MUTED'],align='RIGHT')
    counter, = set(scene.objects)-existing
    OUTPUT.mkdir(exist_ok=True)
    for frame in range(48):
        t = min(1., max(0., (min(frame,47-frame)-3)/17.))
        weight = .5-.5*cos(pi*t)
        for key in drivers:
            key.value = weight
        counter.data.body = f'aa   {weight*100:.0f}%'
        bpy.context.view_layer.update()
        r.filepath = str(OUTPUT/f'jaw-{frame:03}.png')
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
