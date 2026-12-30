"""Inspect the ordinary Aona rig in Blender 5.1, without saving posed geometry.

Run from the Unity project root after the local model build:
blender --background --factory-startup Proof/Aona.blend --python-exit-code 1 --python Rebuild/motion.py
"""
from collections import Counter
import hashlib
import sys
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
ARCHIVE = PROOF / 'alpha2'
SOURCE = Path(bpy.data.filepath).resolve().parent
BASELINE = SOURCE.parent == ARCHIVE.resolve()
if SOURCE != PROOF and not BASELINE:
    raise RuntimeError('Use the project model or a locally saved comparison in Proof/alpha2.')
trace = '--diagnose' in sys.argv
findings = []
MODEL = SOURCE / 'Aona.blend'
if Path(bpy.data.filepath).resolve() != MODEL.resolve():
    raise RuntimeError('Open the freshly built Proof/Aona.blend from this project.')
source_pose = SOURCE / 'portrait.py' if BASELINE else PROJECT / 'Rebuild' / 'portrait.py'
pose_for_illustration = run_path(str(source_pose))['point']
metadata = json.loads((SOURCE / 'surfaces.json').read_text(encoding='utf8'))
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
# Use the whole polygon to classify bridge quads. Their opening vertices are
# shared with the shell, so the first vertex of a tessellated triangle is ambiguous.
sleeve_vertex = np.asarray(metadata['Coat']['labels']) == 'Sleeve'
worn = np.array([sleeve_vertex[list(p.vertices)].any() for p in outer.obj.data.polygons])
is_sleeve = worn[[tri.polygon_index for tri in outer.obj.data.loop_triangles]]
sleeves = np.flatnonzero(is_sleeve)
panels = np.flatnonzero(~is_sleeve)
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
# Adjacency depends on the topological vertex ID, not spatial proximity.
# Thus an unwelded overlap, even at an identical coordinate, remains measurable.
sleeve_ids = list(map(frozenset,sleeve_faces))
panel_ids = list(map(frozenset,panel_faces))
span = np.abs(outer.original[outer.faces[sleeves],0])
near = span.min(axis=1) <= .320


def triangle_edges(indices):
    return Counter((min(i,j),max(i,j)) for a,b,c in indices for i,j in [(a,b),(b,c),(c,a)])


def seam_report():
    side_edges = triangle_edges(sleeve_faces)
    torso_edges = triangle_edges(panel_faces)
    common = side_edges.keys() & torso_edges.keys()
    report = {}
    for side,sign in [('left',1),('right',-1)]:
        edges = [(a,b) for a,b in common if sign*outer.original[a,0] > 0]
        degree = Counter(i for edge in edges for i in edge)
        graph = {v:set() for v in degree}
        for a,b in edges:
            graph[a].add(b)
            graph[b].add(a)
        seen,stack = set(),list(graph)[:1]
        while stack:
            v = stack.pop()
            if v not in seen:
                seen.add(v)
                stack.extend(graph[v]-seen)
        closed = bool(edges) and len(seen)==len(degree) and all(d==2 for d in degree.values())
        report[side] = dict(edges=len(edges),vertices=len(degree),closed_loop=closed,
            nonmanifold_edges=sum(side_edges[e]!=1 or torso_edges[e]!=1 for e in edges))
    return report


def fabric_components():
    # Sleeve piping and stitches are separate islands. Keep their collisions in
    # the all-geometry diagnostic and isolate the main connected fabric per side.
    parents = list(range(outer.n))
    def root(v):
        while v != parents[v]:
            parents[v] = parents[parents[v]]
            v = parents[v]
        return v
    for i,j,k in sleeve_faces:
        parents[root(j)] = root(i)
        parents[root(k)] = root(i)
    groups = np.array([root(f[0]) for f in sleeve_faces])
    centers = outer.original[outer.faces[sleeves],0].mean(axis=1)
    biggest = [Counter(groups[centers*s>0]).most_common(1)[0][0] for s in (1,-1)]
    return np.isin(groups,biggest)


fabric = fabric_components()
seams = seam_report()


# A cuff return attached to the same island remains part of the main fabric.
# Detached cuff piping and other detail islands are reported separately.
crease = outer.faces[sleeves[fabric & (span.mean(axis=1) >= .300) & (span.mean(axis=1) <= .510)]]
def areas(xyz):
    a,b,c = xyz[crease].transpose(1,0,2)
    return np.linalg.norm(np.cross(b-a,c-a),axis=1)

reference_area = areas(outer.original)
if not len(reference_area) or not np.all(reference_area > 1e-10):
    raise ValueError('Missing or degenerate bind-pose elbow surface')


def shoulder_diagnostics(points,sequence,index):
    tree = bvh(points,sleeve_faces)
    raw = tree.overlap(bvh(points,panel_faces))
    actual = [(i,j) for i,j in raw if sleeve_ids[i].isdisjoint(panel_ids[j])]
    distal = sum(int(forearm[i]) for i,_ in actual)
    # A single BVH returns both orders on some Blender versions. Deduplicate
    # before counting. At least one triangle must be in the shoulder region.
    full = {(min(i,j),max(i,j)) for i,j in tree.overlap(tree)
            if i!=j and sleeve_ids[i].isdisjoint(sleeve_ids[j])}
    pairs = [(i,j) for i,j in full if near[i] or near[j]]
    cloth = sum(int(fabric[i] and fabric[j]) for i,j in pairs)
    main = [(i,j) for i,j in full if fabric[i] and fabric[j]]
    cuff = sum(int(min(span[i].min(),span[j].min()) >= .510) for i,j in main)
    if trace and (actual or main):
        findings.append(dict(motion=sequence,frame=index,
            sleeve_panel=[[int(sleeves[i]),int(panels[j])] for i,j in sorted(actual)],
            fabric=[[int(sleeves[i]),int(sleeves[j])] for i,j in sorted(main)]))
    return dict(sleeve_panel_raw=len(raw),shared_vertex_pairs=len(raw)-len(actual),
                sleeve_panel_nonadjacent=len(actual),forearm_panel=distal,
                upper_arm_panel=len(actual)-distal,
                upper_arm_panel_raw=sum(not forearm[i] for i,_ in raw),
                shoulder_self_nonadjacent=len(pairs),shoulder_fabric_self=cloth,
                shoulder_detail_self=len(pairs)-cloth,
                full_fabric_self=len(main),full_detail_self=len(full)-len(main),
                cuff_return_fabric_self=cuff)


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
    peak,events,worst = {}, Counter(), {}
    gap = float('inf')
    worst_ratio = float('inf')
    largest_ratio = 0.
    for i in range(samples):
        key_pose(sequence,i/samples)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        inside,flat_body = body.evaluate(graph)
        outside,flat_coat = outer.evaluate(graph)
        ins,outs = inside.tolist(),outside.tolist()
        between = bvh(ins,body.indices).overlap(bvh(outs,outer.indices))
        counts = shoulder_diagnostics(outs,sequence,i)
        relative_area = areas(outside)/reference_area
        worst_ratio = min(worst_ratio,float(relative_area.min()))
        largest_ratio = max(largest_ratio,float(relative_area.max()))
        counts['elbow_below_5pct_area'] = int(np.count_nonzero(relative_area < .05))
        counts.update(body_coat=len(between),degenerate_body=flat_body,degenerate_coat=flat_coat)
        for key,value in counts.items():
            if value > peak.get(key,0):
                worst[key] = i
            peak[key] = max(peak.get(key,0),value)
            if value:
                events[key] += 1
        shirt = bvh(ins,shirt_faces)
        gap = min(gap,min(shirt.find_nearest(v)[3] for v in outside[front]))
    print(sequence,samples,peak,flush=True)
    return dict(samples=samples, peak_pairs_or_triangles=peak, affected_frames=events,
                elbow_area_ratio_to_bind=[round(worst_ratio,6),round(largest_ratio,6)],
                first_peak_frame=worst, sampled_front_gap_mm=round(gap*1000,4))


plan = {'t_pose':1, 'rest':1, 'walk':56, 'run':48, 'arms':32, 'elbows':30,
        'torso':30, 'point':1, 'close':1}
results = {kind:inspect(kind,count) for kind,count in plan.items()}
keys = results['rest']['peak_pairs_or_triangles'].keys()
maximum = {k:max(row['peak_pairs_or_triangles'][k] for row in results.values()) for k in keys}
affected = {k:sum(row['affected_frames'].get(k,0) for row in results.values()) for k in keys}
core = ('body_coat','forearm_panel','degenerate_body','degenerate_coat')
ok = not any(maximum[k] for k in core)
joined = all(s['closed_loop'] and not s['nonmanifold_edges'] for s in seams.values())
shoulders_ok = joined and not maximum['upper_arm_panel'] and not maximum['shoulder_self_nonadjacent']
output = dict(blender=bpy.app.version_string, blend_sha256=hashlib.sha256(MODEL.read_bytes()).hexdigest(),
              triangles={'Body':body.count,'Coat':outer.count}, poses=sum(plan.values()),
              tested_pairs_and_areas_pass=ok, shoulders_pass=shoulders_ok, shoulder_seams=seams,
              peaks=maximum, affected_frames=affected,
              full_fabric_pass=not maximum['full_fabric_self'],
              elbow_area_ratio_to_bind=[min(v['elbow_area_ratio_to_bind'][0] for v in results.values()),
                                        max(v['elbow_area_ratio_to_bind'][1] for v in results.values())],
              minimum_sampled_front_gap_mm=min(row['sampled_front_gap_mm'] for row in results.values()),
              scope=('Discrete skeletal poses. Primary checks cover full Body/Coat, distal sleeve/coat and '
                     'triangle areas <=5e-11 square metres. Shoulder diagnostics have a separate pass flag. '
                     'Raw sleeve/panel hits include adjacency. Nonadjacent hits exclude shared vertex IDs. '
                     'Self hits count unique nonadjacent sleeve pairs with at least one bind vertex at '
                     '|x| <= 0.320 m. Fabric counts use the largest sleeve island per side; detail counts '
                     'include the remaining islands. Full counts cover the entire sleeve. Connected cuff '
                     'returns are included in fabric. Elbow areas compare triangles at mean |x| 0.300-0.510 m '
                     'against the same triangle at bind. Forearm means >1% lower-arm weight on any triangle '
                     'vertex. Front gap is sampled at anterior coat vertices only. Each peak is independent.'),
              series=results)
dest = ARCHIVE/('motion-'+SOURCE.name+'.json') if BASELINE else PROOF/'motion.json'
if trace:
    ARCHIVE.mkdir(exist_ok=True)
    ids = {n for hit in findings for tag in ['sleeve_panel','fabric'] for pair in hit[tag] for n in pair}
    faces = {i:outer.indices[i] for i in sorted(ids)}
    coords = {idx:outer.original[idx].round(6).tolist() for idx in sorted({idx for f in faces.values() for idx in f})}
    details = dict(blend_sha256=output['blend_sha256'], rest_m=coords, triangles=faces, hits=findings)
    (ARCHIVE/('pairs-'+output['blend_sha256'][:8]+'.json')).write_text(json.dumps(details)+'\n',encoding='utf8')
dest.write_text(json.dumps(output,indent=2)+'\n',encoding='utf8')
if not ok:
    raise RuntimeError('Review primary contacts or collapsed triangles in '+str(dest))
print('Primary checks passed for',output['poses'],'poses. Shoulder diagnostics:',shoulders_ok)
