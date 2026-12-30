"""Render the release mouth study directly from the face generator.

blender -b --factory-startup --python-exit-code 1 --python Rebuild/mouth_views.py
All planes, labels, cuts and lights are part of a temporary Blender scene.
The exported mesh and blend file are never opened or edited.
"""
from pathlib import Path
from math import pi, radians
import sys
import bpy
import bmesh
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'Rebuild'))
import head

POSE = 'EXP_01_Smile'
W, H = 2384, 922
SIDE, IMAGE_Z = 552, 465
NAVY, BLUE, MUTED = '182F46', '136A99', '476176'


class Surface:
    """Implement only the mesh interface used by head.build."""
    def __init__(self):
        self.verts, self.faces, self.colors = [], [], []
        self.shapes = {}

    def v(self, point, weights):
        self.verts.append(tuple(point))
        return len(self.verts) - 1

    def f(self, indices, color):
        self.faces.append(tuple(indices))
        self.colors.append(color.upper())


def linear(hexcode):
    def convert(i):
        c = int(hexcode[i:i+2], 16) / 255
        return c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4
    return tuple(convert(i) for i in (0, 2, 4))


def material(code):
    result = bpy.data.materials.get(code)
    if result is None:
        result = bpy.data.materials.new(code)
        result.diffuse_color = (*linear(code), 1.)
    return result


def link(data, name):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def label(x, z, text, size, color=NAVY, align='LEFT', tracking=1.0):
    curve = bpy.data.curves.new(text, 'FONT')
    curve.body = text
    curve.align_x = align
    curve.size = size
    curve.space_character = tracking
    curve.materials.append(material(color))
    obj = link(curve, text)
    obj.location = (x, -2000, z)
    obj.rotation_euler.x = pi/2


def bar(x, z, width, height, color, depth=-1900):
    mesh = bpy.data.meshes.new('Rule')
    mesh.from_pydata([(x, depth, z), (x+width, depth, z),
                      (x+width, depth, z+height), (x, depth, z+height)],
                     [], [(0, 1, 2, 3)])
    mesh.materials.append(material(color))
    link(mesh, 'Rule')


def bisect(bm, point, normal):
    bmesh.ops.bisect_plane(
        bm, geom=list(bm.verts)+list(bm.edges)+list(bm.faces),
        plane_co=point, plane_no=normal, dist=.00001, clear_inner=True)


def median_section(bm, slots, tongue_start):
    """Section one connected face solid with no exploded parts.

    Boundary edges retain the material on the adjoining original face.
    Close each enamel and tongue run along its root chord, then the gum
    runs. Seal the remaining contiguous head contour last. Added faces
    lie on the cutting plane and exist only in this diagnostic scene.
    """
    # Root and cavity share shaded colors. Tag source faces before
    # bisecting so the tongue remains a single section from tip to root.
    tongue = bm.faces.layers.int.new('Tongue')
    bm.faces.index_update()
    for f in bm.faces:
        f[tongue] = int(f.index >= tongue_start)
    bisect(bm, (0,0,0), (1,0,0))

    def boundary():
        return [e for e in bm.edges if e.is_boundary and
                all(abs(v.co.x) < .0001 for v in e.verts)]

    def tint(poly, code):
        poly.material_index = slots.index(code)
        poly.smooth = False
        poly.normal_update()
        if poly.normal.x > 0:
            poly.normal_flip()

    caps = []
    for surface, tint_code, count in [
            ({'FFF9F0','E3CCBE'}, 'FFF9ED', 2),
            ({'994B4D','FFF9ED'}, 'B9605C', 2),
            ({'tongue'}, 'EC887B', 1)]:
        adjacent = {}
        for edge in boundary():
            original = edge.link_faces[0]
            category = 'tongue' if original[tongue] else slots[original.material_index]
            if category not in surface:
                continue
            a,b = edge.verts
            adjacent.setdefault(a, []).append(b)
            adjacent.setdefault(b, []).append(a)
        starts = [v for v in adjacent if len(adjacent[v]) == 1]
        if len(starts) != count*2:
            raise ValueError(f'Unexpected cut through {surface}: {len(starts)} ends')
        while starts:
            chain = [starts.pop()]
            while True:
                steps = [v for v in adjacent[chain[-1]] if v not in chain]
                if not steps:
                    break
                chain.append(steps[0])
            starts.remove(chain[-1])
            cap = bm.faces.new(chain)
            tint(cap, tint_code)
            caps.append(cap)
    rest = bmesh.ops.holes_fill(bm, edges=boundary(), sides=0)['faces']
    if len(rest) != 1 or boundary():
        raise ValueError('The face did not yield one closed sagittal contour.')
    tint(rest[0], 'F0BC9F')
    caps.extend(rest)
    bmesh.ops.triangulate(bm, faces=caps)
    # Remove the far cheek which may project below the true median jaw.
    outer = [f for f in bm.faces if slots[f.material_index] == head.SKIN]
    bmesh.ops.delete(bm, geom=outer, context='FACES_ONLY')
    print('Sealed section of both dental arches, gums, tongue and head.')


def panel_mesh(src, name, column, angle, centre, span, section=False):
    """Pose the original polygons, section in median space, then frame.

    span and centre are in the drawing units of the model. Every vertex
    uses a single uniform scale in a panel, including the hidden teeth.
    """
    x, y = centre
    scale = SIDE / span
    cx = 52 + column * 576 + SIDE/2
    rotation = Matrix.Rotation(radians(angle), 3, 'Z')
    changes = src.shapes.get(POSE, {})
    last = src.oral['end'][1] if section else len(src.faces)
    source_faces = src.faces[:last]
    colors = src.colors[:last]
    used = sorted({i for face in source_faces for i in face})
    lookup = {idx: local for local, idx in enumerate(used)}
    points = []
    for idx in used:
        a, b, c = changes.get(idx, src.verts[idx])
        points.append((a/head.S, b/head.S, (c-1.666)/head.S-31))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], [[lookup[k] for k in f] for f in source_faces])
    slots = sorted(set(colors) | ({'FFF9ED','B9605C','EC887B','F0BC9F'} if section else set()))
    for code in slots:
        mesh.materials.append(material(code))
    for polygon, code in zip(mesh.polygons, colors):
        polygon.material_index = slots.index(code)
        polygon.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    if section:
        median_section(bm, slots, src.oral['tongue'][1])
    for v in bm.verts:
        q = rotation @ v.co
        v.co = ((q.x-x)*scale, q.y*scale, (q.z+y)*scale)
    # Crop the actual geometry, with no raster cropping or compositing.
    for n in [(1,0,0), (-1,0,0), (0,0,1), (0,0,-1)]:
        bisect(bm, -Vector(n) * SIDE/2, n)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = link(mesh, name)
    obj.location = (cx, 0, IMAGE_Z)


def render():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.world = bpy.data.worlds.new('Neutral')
    sc.world.color = linear('F0F4F6')
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.compression = 72
    sc.display.render_aa = '16'
    sc.view_settings.view_transform = 'Standard'
    sh = sc.display.shading
    sh.light, sh.studio_light = 'STUDIO', 'paint.sl'
    sh.color_type = 'MATERIAL'
    sh.background_type = 'WORLD'
    sh.show_specular_highlight = False
    sh.show_backface_culling = True
    sh.show_cavity = True
    sh.cavity_type = 'SCREEN'
    sh.curvature_ridge_factor, sh.curvature_valley_factor = .10, .18
    camera = bpy.data.cameras.new('Orthographic')
    camera.type = 'ORTHO'
    camera.ortho_scale = W
    camera.clip_end = 10000
    sc.camera = link(camera, 'Orthographic')
    sc.camera.location = (W/2, -5000, H/2)
    sc.camera.rotation_euler.x = pi/2
    face, hair = Surface(), Surface()
    head.build(face, hair, None)
    assert POSE in face.shapes and len(face.shapes) == 35

    label(52, 829, 'AONA', 72, BLUE, tracking=1.05)
    label(300, 829, 'Mouth study', 62)
    label(W-52, 837, POSE, 30, MUTED, align='RIGHT')
    bar(52, 789, W-104, 2, 'C1CDD4')
    for j, title in enumerate(('Three-quarter', 'Front', 'Profile', 'Sagittal section')):
        x = 52 + j*576
        bar(x, IMAGE_Z-SIDE/2, SIDE, SIDE, 'D9E5EA', 1800)
        label(x, 113, f'{j+1:02}', 28, BLUE)
        label(x+57, 110, title, 37)
    for col, deg, origin, span in [
            (0, 28, (-42, 193), 458),
            (1, 0, (0, 316), 99),
            (2, 90, (108, 316), 99)]:
        panel_mesh(face, 'Face', col, deg, origin, span)
        panel_mesh(hair, 'Hair', col, deg, origin, span)
    section_span = 81
    panel_mesh(face, 'Sagittal cut', 3, 90, (99, 301), section_span, section=True)
    for col, span in ((1, 99), (2, 99), (3, section_span)):
        x = 52 + 576*col + SIDE - 136
        line = SIDE*.01/(head.S*span)
        bar(x, 120, line, 3, MUTED)
        bar(x, 115, 2, 13, MUTED)
        bar(x+line-2, 115, 2, 13, MUTED)
        label(x+line+12, 114, '10 mm', 22, MUTED)
    output = ROOT / 'Proof' / 'Aona-mouth.png'
    output.parent.mkdir(exist_ok=True)
    sc.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render()
