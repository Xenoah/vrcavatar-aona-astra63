"""Sample bending into a seated pose on the generated avatar, without an external seat.
blender -b --factory-startup --python-exit-code 1 --python Rebuild/check_seated.py
"""
from pathlib import Path
from math import atan2, sin, cos, radians, degrees, pi
from collections import Counter
from hashlib import sha256
import json

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

PROOF = Path(__file__).resolve().parents[1]/'Proof'
MODEL = PROOF/'Aona.blend'
bpy.ops.wm.open_mainfile(filepath=str(MODEL), load_ui=False, use_scripts=False)
rig = bpy.data.objects['Armature']
rig.hide_set(False)
bones = rig.pose.bones
rest = rig.data.bones
metadata = json.loads((PROOF/'surfaces.json').read_text(encoding='utf8'))


def rotation(axis, angle):
    return Matrix.Rotation(radians(angle),3,axis)


def joint(name, spin):
    axes = rest[name].matrix_local.to_3x3()
    bones[name].matrix_basis = (axes.inverted() @ spin @ axes).to_4x4()


def bend(name, degrees_x):
    joint(name, rotation('X', degrees_x))


def pose(t, wave=0):
    for bone in bones:
        bone.matrix_basis = Matrix.Identity(4)
    # The trunk leans forward through the descent, then returns near upright.
    bend('Spine', 7*sin(pi*t)+2*t)
    bend('Chest', 6*sin(pi*t)+3*wave)
    bend('Neck', -2*sin(pi*t))
    bend('Head', -6*sin(pi*t)-5*wave)
    for s,n in [(1,'Left'), (-1,'Right')]:
        femur = rest[n+'LowerLeg'].head_local-rest[n+'UpperLeg'].head_local
        tibia = rest[n+'Foot'].head_local-rest[n+'LowerLeg'].head_local
        # Use the bind slopes so the final anatomical bend is close to 88 deg.
        thigh = (90+degrees(atan2(femur.y,-femur.z)))*t
        knee = (88+degrees(atan2(femur.y,-femur.z))-degrees(atan2(tibia.y,-tibia.z)))*t
        bend(n+'UpperLeg', -thigh)
        bend(n+'LowerLeg', knee)
        bend(n+'Foot', thigh-knee+8*wave)
        out = radians(15)
        direction = Vector((s*sin(out),0,-cos(out)))
        upper = rest[n+'LowerArm'].head_local-rest[n+'UpperArm'].head_local
        down = upper.rotation_difference(direction).to_matrix()
        joint(n+'UpperArm', rotation('X',-14*t) @ down)
        joint(n+'LowerArm', down.inverted() @ rotation('X',-12-70*t) @ down)
        joint(n+'Hand', rotation('X',s*(18*t+6*wave)) @ rotation('Y',s*12*wave))
    bpy.context.view_layer.update()
    # Preserve ankle position as the hips descend, with no chair constraint.
    shift = rest['LeftFoot'].head_local-bones['LeftFoot'].head
    root = bones['Hips']
    current = root.matrix.copy()
    current.translation += shift
    root.matrix = current
    bpy.context.view_layer.update()


class Surface:
    def __init__(self,name):
        self.obj=bpy.data.objects[name]
        m=self.obj.data
        m.calc_loop_triangles()
        self.ids=np.array([tuple(tri.vertices) for tri in m.loop_triangles])
        self.labels=np.array(metadata[name]['labels'])[self.ids[:,0]]
        self.ref=np.array(metadata[name]['verts'])
        self.centers=self.ref[self.ids].mean(axis=1)
        raw=np.array([v.co[:] for v in m.vertices])
        if not np.allclose(raw,self.ref,atol=2.e-6,rtol=0):
            raise RuntimeError('Inconsistent surface data for '+name)
    def get(self,graph):
        obj=self.obj.evaluated_get(graph)
        xyz=np.empty((len(self.ref),3),dtype='f')
        obj.data.vertices.foreach_get('co',xyz.ravel())
        mat=np.array(obj.matrix_world)
        self.xyz=xyz@mat[:3,:3].T+mat[:3,3]
        return tree(self.xyz,self.ids)


def tree(points,ids):
    return BVHTree.FromPolygons(points.tolist(),ids.tolist(),all_triangles=True)


body,coat=Surface('Body'),Surface('Coat')
graph=bpy.context.evaluated_depsgraph_get()

def doubled_area(points, faces):
    a,b,c = points[faces].transpose(1,0,2)
    return np.linalg.norm(np.cross(b-a,c-a),axis=1)


def component(faces):
    # Main fabric island only. Seams and stitches can meet by construction.
    ids = list(range(int(faces.max())+1))
    def root(j):
        while j!=ids[j]:
            ids[j]=ids[ids[j]]
            j=ids[j]
        return j
    for a,b,c in faces:
        ids[root(b)]=root(a)
        ids[root(c)]=root(a)
    index=np.array([root(a) for a,b,c in faces])
    return faces[index==Counter(index).most_common(1)[0][0]]


def self_pairs(bvh,faces):
    return sum(i<j and not set(faces[i]).intersection(faces[j]) for i,j in bvh.overlap(bvh))


class Hinge:
    def __init__(self, side, knee):
        self.surface = surf = body if knee else coat
        x,y,z = surf.centers.T
        right = x<0 if side=='Right' else x>0
        zone = ((surf.labels=='Trouser') & (z>.310) & (z<.590)) if knee else (
               (surf.labels=='Sleeve') & (abs(x)>.300) & (abs(x)<.510))
        self.faces=component(surf.ids[right & zone])
        self.areas=doubled_area(surf.ref,self.faces)
        if len(self.areas)<100 or self.areas.min()<=1.e-10:
            raise RuntimeError('Incomplete or degenerate joint mesh')
        names=('UpperLeg','LowerLeg','Foot') if knee else ('UpperArm','LowerArm','Hand')
        self.chain=[side+name for name in names]

    def report(self):
        upper,lower,distal = (bones[k] for k in self.chain)
        a,p,b = (rig.matrix_world @ j.head for j in (upper,lower,distal))
        u,v = (p-a).normalized(),(b-p).normalized()
        axis = (u+v).normalized()
        data = self.surface.xyz
        mesh = tree(data,self.faces)
        # Opposing spokes in the plane normal to the segment bisector.
        # This is a sample of the joint cross section, not a volume centroid.
        ex = axis.orthogonal().normalized()
        radii = []
        for i in range(12):
            direction=Matrix.Rotation(i*pi/6,3,axis) @ ex
            hit=mesh.ray_cast(p,direction,.16)
            if hit[0] is not None:
                radii.append(hit[3])
        mid_offset=None
        if len(radii)==12:
            mid_offset=round(500*max(abs(radii[i]-radii[i+6]) for i in range(6)),3)
        area=doubled_area(data,self.faces)
        return dict(flex_deg=round(degrees(u.angle(v)),3),
                    joint_m=[round(float(z),5) for z in p],
                    bone_gap_mm=round(1000*((rig.matrix_world @ upper.tail)-p).length,5),
                    missed_rays=12-len(radii), max_section_midpoint_offset_mm=mid_offset,
                    self_pairs=self_pairs(mesh,self.faces),
                    min_area_ratio=round(float((area/self.areas).min()),6),
                    min_area_mm2=round(500000*float(area.min()),6))


hinges = {s+('Knee' if k else 'Elbow'):Hinge(s,k) for s in ('Left','Right') for k in (True,False)}
lower_shell = coat.ids[(coat.labels=='Shell') & (coat.centers[:,2] < 1.04)]


def evaluate(step,t,wave):
    pose(t,wave)
    left, right = body.get(graph),coat.get(graph)
    hits=left.overlap(right)
    parts=Counter(str(body.labels[a])+'/'+str(coat.labels[b]) for a,b in hits)
    joints={key:value.report() for key,value in hinges.items()}
    flat=sum(int(np.count_nonzero(doubled_area(s.xyz,s.ids)<=1.e-10)) for s in (body,coat))
    ankle=max(1000*(bones[n+'Foot'].head-rest[n+'Foot'].head_local).length
              for n in ('Left','Right'))
    return dict(step=step, descent=round(t,5), seated_wave=round(wave,5),
                hips_height_m=round(float(bones['Hips'].head.z),5),
                max_ankle_drift_mm=round(ankle,4), body_coat_pairs=len(hits),
                pairs_by_part=dict(parts), collapsed_triangles=flat,
                lower_shell_self_pairs=self_pairs(tree(coat.xyz,lower_shell),lower_shell),
                joints=joints)


# Include the endpoints, then flex ankles and wrists, chest and head at full sit.
results = [evaluate(i,i/40,0.) for i in range(41)]
results.extend(evaluate(40+i,1.,sin(i*pi/8)) for i in range(1,17))
summary={}
for name in hinges:
    rows=[r['joints'][name] for r in results]
    offsets=[r['max_section_midpoint_offset_mm'] for r in rows if r['max_section_midpoint_offset_mm'] is not None]
    summary[name]=dict(
        min_area_ratio=min(r['min_area_ratio'] for r in rows),
        min_area_mm2=min(r['min_area_mm2'] for r in rows),
        max_flex_deg=max(r['flex_deg'] for r in rows),
        max_bone_gap_mm=max(r['bone_gap_mm'] for r in rows),
        max_missed_rays=max(r['missed_rays'] for r in rows),
        max_section_midpoint_offset_mm=max(offsets,default=None),
        max_self_pairs=max(r['self_pairs'] for r in rows))
fields=('body_coat_pairs','collapsed_triangles','lower_shell_self_pairs','max_ankle_drift_mm')
maxima={key:max(row[key] for row in results) for key in fields}
ok=(not any(maxima[k] for k in fields[:3]) and maxima['max_ankle_drift_mm']<.1 and
    all(not j['max_missed_rays'] and not j['max_self_pairs'] and j['max_bone_gap_mm']<.1
        and j['min_area_mm2']>0 for j in summary.values()) and
    all(85<=results[40]['joints'][s+'Knee']['flex_deg']<=90 for s in ('Left','Right')))
report=dict(blend_sha256=sha256(MODEL.read_bytes()).hexdigest(), samples=len(results),
    stages=dict(standing=0,light=10,mid=20,deep=30,seated=40,seated_motion=[41,56]),
    passed=ok, maxima=maxima, hinge_summary=summary,
    frames_with_body_coat_hits=sum(row['body_coat_pairs']>0 for row in results),
    first_peak_frame={key:max(results,key=lambda row:row[key])['step'] for key in fields},
    scope='Blender skeletal samples without seat, floor collision, IK or live tracking. '
          'Ankle pivots fixed. At full sit, feet rotate +/-8 degrees, wrists rotate on '
          'two axes and the chest and head flex. Armature-space angles use segment directions. '
          '12 radial samples per joint, 160 mm limit. Section offset uses opposite ray midpoints. '
          'Body/Coat covers all geometry. Self checks cover nonadjacent main fabric triangles '
          'only at elbows, knees and lower coat shell; trim and trouser yoke excluded.',
    results=results)
print('Seated',len(results),maxima,summary,flush=True)
(PROOF/'seated.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
if not ok:
    raise RuntimeError('Review the seated measurements in Proof/seated.json')
