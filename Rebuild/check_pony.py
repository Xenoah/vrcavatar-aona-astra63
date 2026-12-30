"""Sweep Aona's ponytail on the actual generated mesh and armature.

Run after main.py using
blender -b --factory-startup --python-exit-code 1 --python Rebuild/check_pony.py

Reads Proof/Aona.blend, writes Proof/pony.json and never saves the scene.
The scripted poses test the skinning and geometry. They do not evaluate
or emulate a VRChat PhysBone solver.
"""
from math import cos, radians, sin, tau
from pathlib import Path
import json

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


ROOT = Path(__file__).resolve().parents[1]
CHAIN = [f'Ponytail{i}' for i in range(1, 7)]
STEPS = 32


def group_weights(obj):
    names = [g.name for g in obj.vertex_groups]
    return [{names[g.group]: g.weight for g in v.groups if g.weight > 0}
            for v in obj.data.vertices]


def triangles(obj):
    obj.data.calc_loop_triangles()
    return [tuple(t.vertices) for t in obj.data.loop_triangles]


def deformed(obj, graph):
    evaluated = obj.evaluated_get(graph)
    assert len(evaluated.data.vertices) == len(obj.data.vertices)
    world = evaluated.matrix_world
    return [world @ v.co for v in evaluated.data.vertices]


def bvh(points, faces):
    assert faces
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def rotate(pivot, x, y, z):
    return (Matrix.Translation(pivot) @ Matrix.Rotation(radians(z), 4, 'Z')
            @ Matrix.Rotation(radians(x), 4, 'X')
            @ Matrix.Rotation(radians(y), 4, 'Y')
            @ Matrix.Translation(-pivot))


def pose(rig, sample):
    """Set world-axis rotations relative to the armature bind pose."""
    phase = (sample-1) * tau / STEPS
    head = rig.data.bones['Head']
    t = Matrix.Identity(4) if not sample else rotate(
        head.head_local, 9*sin(phase), 6*sin(2*phase), 22*cos(phase))
    root = t.copy()
    bones = rig.pose.bones
    bones['Head'].matrix = t @ head.matrix_local
    bpy.context.view_layer.update()
    for j, name in enumerate(CHAIN):
        bone = rig.data.bones[name]
        if sample:
            a = 2*phase - .17*j
            t = t @ rotate(bone.head_local, 2*sin(a), 2*cos(a), .8*sin(phase))
        bones[name].matrix = t @ bone.matrix_local
        bpy.context.view_layer.update()
        assert (bones[name].head - t @ bone.head_local).length < .00001
    return rig.matrix_world @ root @ rig.matrix_world.inverted()


def main():
    proof = ROOT / 'Proof'
    path = proof / 'Aona.blend'
    if not path.exists():
        raise FileNotFoundError('Run Rebuild/main.py before the ponytail check.')
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    rig = scene.objects['Armature']
    rig.hide_set(False)
    hair = scene.objects['Hair']
    others = {k: scene.objects[k] for k in ('Face', 'Body', 'Coat')}
    for obj in (hair, *others.values()):
        assert any(m.type == 'ARMATURE' and m.object == rig for m in obj.modifiers)
    joints = []
    for idx, name in enumerate(CHAIN):
        bone = rig.data.bones[name]
        assert bone.use_deform and bone.parent.name == ('Head' if not idx else CHAIN[idx-1])
        if idx:
            assert (bone.head_local - bone.parent.tail_local).length < .00001
        joints.append(list(rig.matrix_world @ bone.head_local))
    joints.append(list(rig.matrix_world @ bone.tail_local))

    # Partition the actual hair by connectivity, not vertex numbering.
    weights = group_weights(hair)
    assert all(1 <= len(w) <= 4 and abs(sum(w.values())-1) < .0001 for w in weights)
    counts = {name: sum(name in w for w in weights) for name in CHAIN}
    assert min(counts.values()) > 0
    weighted = {i for i,w in enumerate(weights) if any(k in w for k in CHAIN)}
    neighbours = [[] for _ in weights]
    for edge in hair.data.edges:
        i, j = edge.vertices
        neighbours[i].append(j)
        neighbours[j].append(i)
    whole = set(weighted)
    pending = list(whole)
    while pending:
        for i in neighbours[pending.pop()]:
            if i not in whole:
                whole.add(i)
                pending.append(i)
    free = {i for i in weighted if 'Head' not in weights[i] and CHAIN[0] not in weights[i]}
    cap = set(range(len(weights))) - whole
    hair_faces = triangles(hair)
    parts = {name: [tri for tri in hair_faces if all(i in group for i in tri)]
             for name, group in [('all', whole), ('cap', cap), ('free', free)]}
    assert len(parts['all']) + len(parts['cap']) == len(hair_faces)
    other_faces = {k: triangles(v) for k,v in others.items()}
    samples = []
    graph = bpy.context.evaluated_depsgraph_get()
    for idx in range(STEPS+1):
        rigid = pose(rig, idx)
        current = deformed(hair, graph)
        if not idx:
            bind = current
        row = {'sample': idx}
        # Include the anchor rings in body and coat checks. Test the freely
        # moving hair against the head without counting the attached base.
        moving = bvh(current, parts['free'])
        complete = bvh(current, parts['all'])
        row['cap_pairs'] = len(moving.overlap(bvh(current, parts['cap'])))
        for name, obj in others.items():
            tree = bvh(deformed(obj, graph), other_faces[name])
            test = moving if name == 'Face' else complete
            row[name+'_pairs'] = len(test.overlap(tree))
            if name != 'Face':
                row[name+'_vertex_mm'] = round(1000 * min(
                    tree.find_nearest(current[i])[3] for i in whole), 3)
        row['relative_travel_mm'] = round(1000 * max(
            (current[i] - rigid @ bind[i]).length for i in whole), 3)
        samples.append(row)

    keys = list(samples[0])[1:]
    summary = {
        'mesh_vertices': {o.name: len(o.data.vertices) for o in (hair, *others.values())},
        'poses': len(samples),
        'joint_points_m': joints,
        'bone_influence_counts': counts,
        'weighted_vertices': len(weighted), 'whole_vertices': len(whole),
        'free_vertices': len(free),
        'front_overhang_mm': round(1000 * (min(bind[i].x for i in cap) -
                                           min(bind[i].x for i in whole)), 3),
        'rear_overhang_mm': round(1000 * (max(bind[i].y for i in whole) -
                                          max(bind[i].y for i in cap)), 3),
        'minima': {k: min(row[k] for row in samples) for k in keys},
        'maxima': {k: max(row[k] for row in samples) for k in keys},
    }
    summary['pass'] = all(summary['maxima'][name+'_pairs'] == 0 for name in others)
    summary['pass'] &= summary['maxima']['relative_travel_mm'] > 1
    document = {
        'scope': 'Bind plus 32 scripted Blender poses. No live PhysBone solver. '
                 'Head XYZ amplitudes 9, 6, 22 degrees. Per-joint XYZ amplitudes '
                 '2, 2, 0.8 degrees. Torso and shoulders remain in T pose. '
                 'Face and hair cap use free hair beyond the root influence. '
                 'Body and coat use all ponytail components. Vertex distances '
                 'sample vertices against triangles, not a continuous clearance bound. '
                 'Hair-on-hair layering is recorded separately from the pass criteria.',
        'summary': summary, 'samples': samples}
    (proof / 'pony.json').write_text(json.dumps(document, indent=2)+'\n', encoding='utf8')
    print(json.dumps(summary, indent=2))
    if not summary['pass']:
        raise RuntimeError('Ponytail sweep failed. See Proof/pony.json.')


if __name__ == '__main__':
    main()
