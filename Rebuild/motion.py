"""Inspect the ordinary Aona rig in Blender 5.1, without saving posed geometry.

Run from the Unity project root after the local model build:
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/motion.py
"""
import hashlib
import json
from math import cos, sin, radians, tau
from pathlib import Path
from runpy import run_path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


PROJECT = Path(__file__).resolve().parent.parent
PROOF = PROJECT / 'Proof'
MODEL = PROOF / 'Aona.blend'
if Path(bpy.data.filepath).resolve() != MODEL.resolve():
    raise RuntimeError('Open the freshly built Proof/Aona.blend from this project.')
pose_for_illustration = run_path(str(PROJECT / 'Rebuild' / 'portrait.py'))['point']
metadata = json.loads((PROOF / 'surfaces.json').read_text(encoding='utf8'))
skeleton = bpy.data.objects['Armature']
skeleton.hide_set(False)
joints = skeleton.pose.bones
rest = skeleton.data.bones


class Layer:
    def __init__(self, name):
        self.obj = bpy.data.objects[name]
        mesh = self.obj.data
        if mesh.shape_keys and len(mesh.shape_keys.key_blocks) > 1:
            raise RuntimeError('Expected a skeletal garment mesh only: '+name)
        if not any(m.type == 'ARMATURE' and m.object == skeleton and m.show_viewport
                   for m in self.obj.modifiers):
            raise RuntimeError('Missing active armature on '+name)
        base = metadata[name]
        self.n = len(mesh.vertices)
        self.original = np.array(base['verts'], dtype=float)
        raw = np.empty((self.n, 3), dtype='f')
        mesh.vertices.foreach_get('co', raw.ravel())
        if self.original.shape != raw.shape or np.max(np.abs(self.original-raw)) > 2e-6:
            raise RuntimeError('Surface metadata differs from '+name)
        mesh.calc_loop_triangles()
        self.faces = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=int)
        self.indices = self.faces.tolist()
        self.labels = np.array(base['labels'])[self.faces[:, 0]]
        self.count = len(self.faces)

    def evaluate(self, graph):
        obj = self.obj.evaluated_get(graph)
        if len(obj.data.vertices) != self.n:
            raise RuntimeError('Topology changed under deformation')
        points = np.empty((self.n, 3), dtype='f')
        obj.data.vertices.foreach_get('co', points.ravel())
        relative = np.asarray(skeleton.matrix_world.inverted() @ obj.matrix_world)
        points = points @ relative[:3,:3].T + relative[:3,3]
        if not np.isfinite(points).all():
            raise ArithmeticError('Non-finite skinned coordinates')
        a,b,c = points[self.faces].transpose(1,0,2)
        twice_area = np.linalg.norm(np.cross(b-a, c-a), axis=1)
        return points, int(np.count_nonzero(twice_area <= 1e-10))


def bvh(points, indices):
    return BVHTree.FromPolygons(points, indices, all_triangles=True)


body, outer = Layer('Body'), Layer('Coat')
sleeves = np.flatnonzero(outer.labels == 'Sleeve')
panels = np.flatnonzero(outer.labels != 'Sleeve')
if not len(sleeves) or not len(panels):
    raise RuntimeError('Missing garment sections')
# Distinguish overlapping upper-arm attachment panels from the free sleeve below the elbow.
lower_arm = {i for i,g in enumerate(outer.obj.vertex_groups)
             if g.name in ('LeftLowerArm', 'RightLowerArm')}
weighted = np.array([any(g.group in lower_arm and g.weight > .01 for g in v.groups)
                     for v in outer.obj.data.vertices])
forearm = weighted[outer.faces[sleeves]].any(axis=1)
if not forearm.any():
    raise RuntimeError('No forearm-weighted sleeve triangles')
sleeve_faces = outer.faces[sleeves].tolist()
panel_faces = outer.faces[panels].tolist()
shirt_faces = body.faces[np.isin(body.labels, ['Shirt','Detail'])].tolist()
front = np.unique(outer.faces[np.isin(outer.labels,['Shell','Trim'])])
x,y,z = outer.original[front].T
front = front[(np.abs(x)<.13) & (y<-.06) & (z>1.05) & (z<1.208)]
if not len(front) or not shirt_faces:
    raise RuntimeError('Missing front panels')


def rotate(axis, degrees):
    return Matrix.Rotation(radians(degrees), 3, axis)


def joint(name, delta):
    # Delta is expressed in the standing avatar frame, independent of bone roll.
    basis = rest[name].matrix_local.to_3x3()
    joints[name].matrix_basis = (basis.inverted() @ delta @ basis).to_4x4()


def key_pose(mode, t):
    for bone in joints:
        bone.matrix_basis = Matrix.Identity(4)
    if mode == 't_pose':
        return
    if mode == 'point':
        pose_for_illustration(skeleton)
        skeleton.hide_set(False)
        return
    moving = mode in ('walk','run')
    fast = mode == 'run'
    a = tau*t
    ease = (1-cos(a))/2
    if moving:
        yaw = (5 if fast else 3)*sin(a)
        tilt = (6 if fast else 2)+1.3*cos(2*a)
        joint('Chest', rotate('X',tilt) @ rotate('Z',yaw) @ rotate('Y',1.6*cos(a)))
    if mode == 'torso':
        joint('Spine', rotate('X',10*sin(a)) @ rotate('Y',4*cos(a)))
        joint('Chest', rotate('Z',10*sin(2*a)) @ rotate('X',7*sin(a)))
    for prefix,sign in [('Left',1),('Right',-1)]:
        out = {'rest':10, 'close':6, 'arms':12+115*ease}.get(mode,14)
        reach = 0
        elbow = 105*ease if mode == 'elbows' else 0
        if moving:
            swing = sign*sin(a)
            recovery = max(0.,sign*cos(a))
            lift = (24 if fast else 11)*recovery**2
            hip = 4+(26 if fast else 17)*swing + lift
            knee = 7+(62 if fast else 36)*recovery**2
            joint(prefix+'UpperLeg', rotate('X',-hip))
            joint(prefix+'LowerLeg', rotate('X',knee))
            joint(prefix+'Foot', rotate('X',hip-knee+.55*lift))
            reach = -(24 if fast else 15)*swing
            elbow = (60 if fast else 19)+5*swing
        direction = Vector((sign*sin(radians(out)),0,-cos(radians(out))))
        shoulder = rest[prefix+'UpperArm'].head_local
        down = (rest[prefix+'LowerArm'].head_local-shoulder).rotation_difference(direction).to_matrix()
        joint(prefix+'UpperArm', rotate('X',-reach) @ down)
        joint(prefix+'LowerArm', down.inverted() @ rotate('X',-elbow) @ down)


def inspect(sequence, samples):
    peak = dict(body_coat=0, forearm_panel=0, upper_arm_panel=0,
                degenerate_body=0, degenerate_coat=0)
    gap = float('inf')
    for i in range(samples):
        key_pose(sequence,i/samples)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        inside,flat_body = body.evaluate(graph)
        outside,flat_coat = outer.evaluate(graph)
        ins,outs = inside.tolist(),outside.tolist()
        between = bvh(ins,body.indices).overlap(bvh(outs,outer.indices))
        joins = bvh(outs,sleeve_faces).overlap(bvh(outs,panel_faces))
        distal = sum(int(forearm[j]) for j,_ in joins)
        for key,value in [('body_coat',len(between)),('forearm_panel',distal),
                          ('upper_arm_panel',len(joins)-distal),('degenerate_body',flat_body),
                          ('degenerate_coat',flat_coat)]:
            peak[key] = max(peak[key],value)
        shirt = bvh(ins,shirt_faces)
        gap = min(gap,min(shirt.find_nearest(v)[3] for v in outside[front]))
    print(sequence,samples,peak,flush=True)
    return dict(samples=samples, peak_pairs_or_triangles=peak, sampled_front_gap_mm=round(gap*1000,4))


plan = {'t_pose':1, 'rest':1, 'walk':56, 'run':48, 'arms':32, 'elbows':30,
        'torso':30, 'point':1, 'close':1}
results = {kind:inspect(kind,count) for kind,count in plan.items()}
keys = ('body_coat','forearm_panel','upper_arm_panel','degenerate_body','degenerate_coat')
maximum = {k:max(row['peak_pairs_or_triangles'][k] for row in results.values()) for k in keys}
ok = not any(maximum[k] for k in keys if k!='upper_arm_panel')
output = dict(blender=bpy.app.version_string, blend_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
              triangles={'Body':body.count,'Coat':outer.count}, poses=sum(plan.values()),
              tested_pairs_and_areas_pass=ok, peaks=maximum,
              minimum_sampled_front_gap_mm=min(row['sampled_front_gap_mm'] for row in results.values()),
              scope='Discrete skeletal poses. Full Body/Coat BVH intersections. Upper sleeve attachment overlaps are reported separately. Forearm means >1% lower-arm weight on any sleeve triangle vertex. Degenerate area <=5e-11 square metres. Front clearance sampled at anterior coat vertices only.',
              series=results)
(PROOF/'motion.json').write_text(json.dumps(output,indent=2)+'\n',encoding='utf8')
if not ok:
    raise RuntimeError('Review contacts or collapsed triangles in Proof/motion.json')
print('Skeleton QA passed for',output['poses'],'poses.')
