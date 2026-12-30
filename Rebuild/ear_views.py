"""Compare Aona's ear mesh revisions in matched, orthographic lighting.

From the project root:
blender -b --factory-startup --python-exit-code 1 --python Rebuild/ear_views.py

The script reads two finished .blend files and renders Proof/Aona-ears.png.
The source files are not opened for editing. No external images are needed.
"""
from math import pi, radians
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


PROOF = Path(__file__).resolve().parents[1] / 'Proof'
WIDTH, HEIGHT = 1800, 1300
PANEL_W, PANEL_H = 518, 500
X0, GAP = 168, 20
NAVY, BLUE, MUTED = '172E47', '116998', '50667A'

# Yaw is the camera's direction from the front (-Y) towards +X.
# The avatar's right is -X. Elevation is positive above the ear.
# Fixed anatomical target, yaw, elevation and width in metres.
VIEWS = [
    ('Right profile', (-.131, -.019, 1.424), -90, 0, .151),
    ('Right oblique', (-.114, -.044, 1.436), -46, 5, .211),
    ('Left close-up', (.131, -.018, 1.424), 68, -6, .116),
]
ROWS = [
    ('Before', '1.1.0-a2', PROOF / 'alpha3' / 'before.blend', 853),
    ('After', '1.0.1-a1', PROOF / 'Aona.blend', 333),
]


def rgb(code):
    def linear(i):
        c = int(code[i:i+2], 16) / 255
        return c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4
    return tuple(linear(i) for i in (0, 2, 4))


def material(code):
    mat = bpy.data.materials.get(code)
    if mat is None:
        mat = bpy.data.materials.new(code)
        mat.diffuse_color = (*rgb(code), 1)
    return mat


def link(data):
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def label(x, z, text, size, color=NAVY, align='LEFT', tracking=1.):
    curve = bpy.data.curves.new(text, 'FONT')
    curve.body = text
    curve.align_x = align
    curve.size = size
    curve.space_character = tracking
    curve.materials.append(material(color))
    obj = link(curve)
    obj.location = (x, -2000, z)
    obj.rotation_euler.x = pi/2


def bar(x, z, w, h, code, y=-1900):
    mesh = bpy.data.meshes.new('Rule')
    mesh.from_pydata([(x,y,z), (x+w,y,z), (x+w,y,z+h), (x,y,z+h)],
                     [], [(0,1,2,3)])
    mesh.materials.append(material(code))
    link(mesh)


def load_meshes(path):
    """Read neutral surfaces and resolve their own packed palette.

    The two revisions may allocate the atlas cells in different orders.
    All corners of a release polygon lie in one solid-color swatch.
    """
    with bpy.data.libraries.load(str(path), link=False) as (source, data):
        data.meshes = [name for name in source.meshes
                       if name.split(' | ')[0] in ('Hair', 'Face')]
    if len(data.meshes) != 2:
        raise ValueError(f'Expected the face and hair meshes in {path.name}')
    meshes = []
    for src in data.meshes:
        atlas = next(n.image for n in src.materials[0].node_tree.nodes
                     if n.type == 'TEX_IMAGE' and n.image)
        if not atlas.packed_file:
            raise ValueError(f'Missing packed atlas in {path.name}')
        w,h = atlas.size
        pixels = np.empty(4*w*h, dtype=np.float32)
        atlas.pixels.foreach_get(pixels)
        pixels = np.rint(pixels.reshape((h,w,4))[:,:,:3]*255).astype(np.uint8)
        uv = src.uv_layers.active.data
        colors = []
        for face in src.polygons:
            u,v = uv[face.loop_start].uv
            colors.append(pixels[int(v*h),int(u*w)].tobytes().hex().upper())
        m = bpy.data.meshes.new(src.name.split(' | ')[0]+' neutral')
        m.from_pydata([v.co[:] for v in src.vertices], [],
                      [p.vertices[:] for p in src.polygons])
        indices = {}
        for color in sorted(set(colors)):
            indices[color] = len(m.materials)
            m.materials.append(material(color))
        for poly, code, original in zip(m.polygons, colors, src.polygons):
            poly.material_index = indices[code]
            poly.use_smooth = original.use_smooth
        meshes.append(m)
        print(path.name, src.name, len(m.vertices), 'vertices')
    return meshes


def frame(mesh, x, z, target, yaw, elev, span):
    """Position actual 3D mesh copies in a single orthographic scene."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    rotation = Matrix.Rotation(radians(elev), 3, 'X') @ Matrix.Rotation(-radians(yaw), 3, 'Z')
    focus = Vector(target)
    for v in bm.verts:
        v.co = (rotation @ (v.co-focus))*(PANEL_W/span)
    for n,limit in [((1,0,0), PANEL_W/2), ((-1,0,0), PANEL_W/2),
                    ((0,0,1), PANEL_H/2), ((0,0,-1), PANEL_H/2)]:
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
                               plane_co=-Vector(n)*limit, plane_no=n,
                               dist=.00001, clear_inner=True)
    bm.normal_update()
    result = mesh.copy()
    bm.to_mesh(result)
    bm.free()
    result.update()
    obj = link(result)
    obj.location = (x+PANEL_W/2, 0, z)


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
    scene.display.render_aa = '16'
    scene.view_settings.view_transform = 'Standard'
    sh = scene.display.shading
    sh.light, sh.studio_light = 'STUDIO', 'paint.sl'
    sh.color_type, sh.background_type = 'MATERIAL', 'WORLD'
    sh.show_specular_highlight = False
    sh.show_backface_culling = True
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

    label(38, 1210, 'AONA', 62, BLUE, tracking=1.05)
    label(253, 1210, 'Ear study', 55)
    label(WIDTH-38, 1215, 'Neutral pose', 29, MUTED, align='RIGHT')
    bar(38, 1175, WIDTH-76, 2, 'C0CDD5')
    for i,(title, target, yaw, elev, span) in enumerate(VIEWS):
        x = X0+i*(PANEL_W+GAP)
        label(x, 1127, title, 32)
        label(x+PANEL_W, 1129, f'{abs(yaw)}°', 27, MUTED, align='RIGHT')
        scale = .01*PANEL_W/span
        bar(x, 43, scale, 3, MUTED)
        bar(x, 38, 2, 13, MUTED)
        bar(x+scale-2, 38, 2, 13, MUTED)
        label(x+scale+12, 37, '10 mm', 22, MUTED)
    for name, version, path, z in ROWS:
        parts = load_meshes(path)
        label(38, z+4, name, 31, BLUE if name == 'After' else NAVY)
        label(38, z-31, version, 24, MUTED)
        for i, (title, target, yaw, elev, span) in enumerate(VIEWS):
            x = X0+i*(PANEL_W+GAP)
            bar(x, z-PANEL_H/2, PANEL_W, PANEL_H, 'D7E3E9', 1800)
            for mesh in parts:
                frame(mesh, x, z, target, yaw, elev, span)
    scene.render.filepath = str(PROOF / 'Aona-ears.png')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
