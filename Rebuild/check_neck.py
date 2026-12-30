"""Check the neck attachment with Blender 5.1 on a freshly built project.
blender -b --factory-startup --python-exit-code 1 --python Rebuild/check_neck.py
This reads Proof/Aona.blend and its surface labels. It does not save a pose.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

PROOF = Path(__file__).resolve().parents[1] / 'Proof'
# Armature-space XYZ degrees (nod, lateral tilt, turn). Include a pure head
# rotation in each direction in addition to coordinated head/neck movement.
ANGLES = [(0, 0, 0), (25, 0, 0), (-25, 0, 0), (0, 20, 0), (0, -20, 0),
          (0, 0, 45), (0, 0, -45), (-16, 12, 25), (16, -12, -25),
          (0, 0, 60), (0, 0, -60), (-35, 0, 0), (35, 0, 0)]
POSES = [(a, .30) for a in ANGLES] + [(a, 0.) for a in ANGLES[1:7]]


def rotate(rig, degrees, share):
    transform = Matrix.Identity(4)
    for name, fraction in [('Neck', share), ('Head', 1.-share)]:
        bone = rig.data.bones[name]
        pivot = Matrix.Translation(bone.head_local)
        spin = Euler(np.radians(degrees)*fraction, 'XYZ').to_matrix().to_4x4()
        transform = transform @ pivot @ spin @ pivot.inverted()
        rig.pose.bones[name].matrix = transform @ bone.matrix_local
        bpy.context.view_layer.update()
        if (rig.pose.bones[name].head - transform @ bone.head_local).length > 1.e-5:
            raise RuntimeError('Unexpected pivot for '+name)


def points(obj, graph=None):
    current = obj.evaluated_get(graph) if graph else obj
    if len(current.data.vertices) != len(obj.data.vertices):
        raise RuntimeError('Topology changed on '+obj.name)
    v = np.empty((len(current.data.vertices), 3), dtype='f')
    current.data.vertices.foreach_get('co', v.ravel())
    t = np.array(current.matrix_world)
    v = v @ t[:3, :3].T + t[:3, 3]
    if not np.isfinite(v).all():
        raise RuntimeError('Non-finite vertices on '+obj.name)
    return v


def triangles(obj):
    obj.data.calc_loop_triangles()
    return np.array([tuple(t.vertices) for t in obj.data.loop_triangles])


def tree(verts, faces):
    return BVHTree.FromPolygons(verts.tolist(), faces.tolist(), all_triangles=True)


def boundary(faces):
    edges = Counter(tuple(sorted(pair)) for a,b,c in faces
                    for pair in ((a,b),(b,c),(c,a)))
    return {edge for edge, count in edges.items() if count == 1}


def main(proof=PROOF, destination=PROOF / 'neck.json'):
    path = proof / 'Aona.blend'
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    rig = bpy.data.objects['Armature']
    rig.hide_set(False)
    body, coat, face, hair = (bpy.data.objects[n] for n in ('Body','Coat','Face','Hair'))
    for obj in (body, coat, face, hair):
        if not any(m.type=='ARMATURE' and m.object==rig and m.show_viewport for m in obj.modifiers):
            raise RuntimeError('Missing armature on '+obj.name)
    data = json.loads((proof/'surfaces.json').read_text(encoding='utf8'))['Body']
    if not np.allclose(points(body), data['verts'], atol=2.e-6, rtol=0):
        raise RuntimeError('Body and surface labels are from different builds')
    labels = np.array(data['labels'])
    tb, tc, tf, th = map(triangles, (body, coat, face, hair))
    mask = (labels[tb]=='Neck').any(axis=1)
    neck = tb[mask]
    rest = tb[~mask]
    rim = boundary(neck)
    collar = rim & boundary(rest)
    cap = sorted({v for edge in rim-collar for v in edge})
    if (len(collar)!=56 or len(cap)!=56 or len(rim)!=112
            or any(labels[i]!='Neck' for i in cap)
            or any(labels[i]!='Shirt' for pair in collar for i in pair)):
        raise RuntimeError('Expected a sewn 56-edge neckline and an upper attachment ring')

    # The two skinned objects overlap intentionally beneath the jaw. Separate
    # that exterior skin contact from contacts with oral and other features.
    palette = json.loads((proof/'palette.json').read_text(encoding='utf8'))
    skin = palette['ffdcbe']
    uv = np.array([x.uv[:] for x in face.data.uv_layers.active.data])
    cells = (uv*16).astype(int)
    tiles = cells[:,0]+16*cells[:,1]
    outer = np.array([tiles[t.loops[0]]==skin for t in face.data.loop_triangles])
    graph = bpy.context.evaluated_depsgraph_get()
    keys = face.data.shape_keys.key_blocks
    base_normals = None
    results = []
    for angles, share in POSES:
        rotate(rig, angles, share)
        for opened in (False, True):
            keys['EXP_02_Laugh'].value = keys['vrc.v_aa'].value = float(opened)
            bpy.context.view_layer.update()
            b,c,f,h = (points(o,graph) for o in (body,coat,face,hair))
            section = tree(b,neck)
            # Shared vertices along the neckline are not interpenetrations.
            own = sum(i<j and not set(neck[i]).intersection(neck[j])
                      for i,j in section.overlap(section))
            other = sum(not set(neck[i]).intersection(rest[j])
                        for i,j in section.overlap(tree(b,rest)))
            skull = tree(f,tf)
            hits = section.overlap(skull)
            clearance = []
            for index in cap:
                point = Vector(b[index])
                q,normal,_,distance = skull.find_nearest(point)
                clearance.append(distance if (point-q).dot(normal)<0 else -distance)
            a,d,e = b[neck].transpose(1,0,2)
            normals = np.cross(d-a,e-a)
            if base_normals is None:
                base_normals = normals
            results.append(dict(degrees_xyz=angles, neck_share=share, laugh_aa=opened,
                self_pairs=own, body_pairs=other, coat_pairs=len(section.overlap(tree(c,tc))),
                hair_pairs=len(section.overlap(tree(h,th))),
                non_skin_face_pairs=sum(not outer[j] for _,j in hits),
                attachment_pairs=sum(bool(outer[j]) for _,j in hits),
                upper_ring_inside_mm=round(1000*min(clearance),4),
                min_area_mm2=round(500000*float(np.linalg.norm(normals,axis=1).min()),6),
                normals_over_90_deg=int(np.count_nonzero((normals*base_normals).sum(axis=1)<=0))))
    maxima = {k:max(row[k] for row in results) for k in
              ('self_pairs','body_pairs','coat_pairs','hair_pairs','non_skin_face_pairs','normals_over_90_deg')}
    minima = {k:min(row[k] for row in results) for k in
              ('attachment_pairs','upper_ring_inside_mm','min_area_mm2')}
    ok = not any(maxima.values()) and all(x>0 for x in minima.values())
    output = dict(blend_sha256=sha256(path.read_bytes()).hexdigest(), samples=len(results),
                  poses=len(POSES), neck_triangles=len(neck), shared_shirt_edges=len(collar),
                  passed=ok, maxima=maxima, minima=minima,
                  scope='Discrete Blender skinning. Neutral face and Laugh + aa, both at 100%. '
                        'Body excludes adjacent triangles. Contact with outer facial skin is required '
                        'at the jaw attachment. Inside distance samples the upper ring against nearest '
                        'face triangles, signed using their normals. No hair dynamics or live tracking.',
                  results=results)
    destination.write_text(json.dumps(output,indent=2)+'\n',encoding='utf8')
    print('Neck samples',len(results),'maxima',maxima,'minima',minima)
    if not ok:
        raise RuntimeError('Check neck measurements in '+destination.name)


if __name__=='__main__':
    main()
