"""Draw Aona's neutral eye from two real Blender meshes and their sagittal cuts.
Use Proof/eyes/v101.blend built from v1.0.1 and Proof/Aona.blend from this tag.
No postprocessing or camera-space displacement of the model is applied.
"""
import sys
from pathlib import Path
from math import pi
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ear_views as ui
import check_eyes as qa

folder=ui.PROOF/'eyes'
folder.mkdir(exist_ok=True)
samples=[]
for old,path in [(True,folder/'v101.blend'),(False,ui.PROOF/'Aona.blend')]:
    qa.REFERENCE=old
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    face=bpy.data.objects['Face']
    mesh=face.data
    ranges=qa.vertex_ranges(face,qa.vertices(face))['Left']
    # Intersect real triangles with x = 56.1 mm. A tiny offset avoids radial seams.
    mesh.calc_loop_triangles()
    curves=[]
    for k,color in [('sclera','526888'),('iris','047FA8')]:
        start,end=ranges[k]
        points=[mesh.vertices[i].co.copy() for i in range(start,end)]
        lines=[]
        for tri in mesh.loop_triangles:
            if not all(start<=i<end for i in tri.vertices):
                continue
            a,b,c=[mesh.vertices[i].co.copy() for i in tri.vertices]
            seg=[]
            for p,q in [(a,b),(b,c),(c,a)]:
                if (p.x<.0561)!=(q.x<.0561):
                    seg.append(p.lerp(q,(.0561-p.x)/(q.x-p.x)))
            if seg: lines.append(seg)
        assert lines
        wires=[tuple(points[i-start] for i in e.vertices)
               for e in mesh.edges if all(start<=i<end for i in e.vertices)]
        curves.append((color,wires,lines))
    samples.append((path,curves))

def strokes(pairs,code,thickness):
    obj=bpy.data.curves.new(code,'CURVE')
    obj.dimensions='3D'
    obj.bevel_depth=thickness
    obj.bevel_resolution=1
    obj.materials.append(ui.material(code))
    for seg in pairs:
        line=obj.splines.new('POLY')
        line.points.add(1)
        for v,p in zip(line.points,seg):
            v.co=(*p,1.)
    ui.link(obj)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.world=bpy.data.worlds.new('Paper')
sc.world.color=ui.rgb('F3F7FA')
sc.render.engine='BLENDER_WORKBENCH'
sc.render.resolution_x,sc.render.resolution_y=1660,1220
sc.render.resolution_percentage=100
sc.render.dither_intensity=0.
sc.render.image_settings.color_mode='RGB'
sc.display.render_aa='16'
sc.view_settings.view_transform='Standard'
sh=sc.display.shading
sh.light,sh.color_type,sh.background_type='FLAT','MATERIAL','WORLD'
sh.show_specular_highlight=sh.show_backface_culling=False
cam=bpy.data.cameras.new('Orthographic')
cam.type='ORTHO'
cam.ortho_scale=1660
cam.clip_end=20000
sc.camera=ui.link(cam)
sc.camera.location=(830,-8000,610)
sc.camera.rotation_euler.x=pi/2
ui.PANEL_W=510
ui.PANEL_H=452
ui.label(42,1126,'AONA',60,ui.BLUE)
ui.label(245,1126,'Eye geometry',55)
ui.label(1618,1132,'Left eye    /    Neutral',30,ui.MUTED,'RIGHT')
ui.bar(42,1096,1576,2,'B7CBD8')
for x,name in [(220,'Front'),(748,'Mesh   /   front'),(1276,'Vertical section')]:
    ui.label(x,1045,name,33)
for index,(path,curves) in enumerate(samples):
    z=794-470*index
    ui.label(40,z+20,('Before','After')[index],33,ui.BLUE if index else ui.NAVY)
    ui.label(40,z-17,('v1.0.1','v1.0.2')[index],27,ui.MUTED)
    ui.bar(220,z-226,510,452,'DBE6EF',1800)
    ui.bar(748,z-226,510,452,'DFEAF1',1800)
    ui.bar(1276,z-226,342,452,'FFFFFF',1800)
    for mesh in ui.load_meshes(path):
        ui.frame(mesh,220,z,(.057,-.122,1.457),0,0,.113)
    for code,edges,section in curves:
        def wire(p):
            return (1003+(p.x-.057)*4900,p.y*1000,z+(p.z-1.457)*4900)
        def cut(p):
            return (1447+(p.y+.12)*4900,0,z+(p.z-1.457)*4900)
        strokes([list(map(wire,e)) for e in edges],code,.56)
        strokes([list(map(cut,e)) for e in section],code,1.9)
ui.label(220,44,'1 : 1 proportions',24,ui.MUTED)
ui.bar(748,50,36,5,'526888')
ui.label(795,44,'Sclera',26,'526888')
ui.bar(949,50,36,5,'047FA8')
ui.label(996,44,'Iris + pupil',26,'047FA8')
ui.label(1276,44,'<  Front',24,ui.MUTED)
ui.bar(1490,51,49,3,ui.MUTED)
ui.label(1548,44,'10 mm',22,ui.MUTED)
sc.render.filepath=str(folder/'Aona-eye-section.png')
bpy.ops.render.render(write_still=True)
