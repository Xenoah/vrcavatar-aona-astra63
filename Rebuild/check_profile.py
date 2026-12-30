"""Neutral head profile and temple coverage from two actual saved Blender meshes.

Run Blender in background with --python Rebuild/check_profile.py [-- --before].
Keep a v1.0.2 Proof/profile103/before.blend. Default current input is Proof/Aona.blend.
Coordinates and projected lengths are millimetres, +X avatar left, +Y back, +Z up.
No view, renderer, generator modules or runtime simulation are used.
"""
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'Proof/profile103'
BEFORE = OUT / 'before.blend'
CURRENT = ROOT / 'Proof/Aona.blend'
SIDES = {'Left': 1, 'Right': -1}
# Y relative to concha, Z relative to upper rim. Half-open cells, 1 mm spacing.
ZONES = {'above_ear': (-14, 22, 1, 26), 'temple': (-66, -20, -20, 43),
         'behind_ear': (22, 58, 1, 50), 'upper_side': (-52, 45, 26, 72)}


def mesh(obj):
    """Use the saved Basis and actual neutral object transform. No evaluated poses."""
    points = np.array([obj.matrix_world @ v.co for v in obj.data.vertices], dtype=float) * 1000
    obj.data.calc_loop_triangles()
    tris = np.array([t.vertices[:] for t in obj.data.loop_triangles], dtype=np.int32)
    edges = np.array([e.vertices[:] for e in obj.data.edges], dtype=np.int32)
    return points, tris, edges


def flood(edges, seeds, n):
    neighbours = [[] for _ in range(n)]
    for a, b in edges:
        neighbours[a].append(b)
        neighbours[b].append(a)
    seen = np.zeros(n, dtype=bool)
    todo = list(seeds)
    seen[todo] = True
    while todo:
        for j in neighbours[todo.pop()]:
            if not seen[j]:
                seen[j] = True
                todo.append(j)
    return seen


def bvh(points, tris, mask=None):
    if mask is not None:
        tris = tris[mask[tris].all(axis=1)]
    return BVHTree.FromPolygons(points.tolist(), tris.tolist(), all_triangles=True)


def cast(tree, axis, sign, pos):
    """First coordinate on the near half only, expressed as unsigned outward depth."""
    ray = [0, 0, 0]
    ray[axis] = -sign
    pos[axis] = sign * 400
    hit = tree.ray_cast(pos, ray, 400)[0]
    return sign * hit[axis] if hit is not None else np.nan


def ears(face, edges):
    # auricle.graft ends each pinna in a unique degree-32 concha floor fan.
    # This is a surface landmark near the auditory canal, not a modelled inner canal.
    degree = np.bincount(edges.ravel(), minlength=len(face))
    result = {}
    for side, sign in SIDES.items():
        x, y, z = face.T
        center, = np.flatnonzero((degree == 32) & (x * sign > 120)
                                  & (abs(y) < 40) & (z > 1380) & (z < 1470))
        # Two attachment rings of 16, 14 rings of 32, then the fan centre.
        pinna = np.arange(center - 480, center + 1)
        border = edges[np.isin(edges, pinna).sum(axis=1) == 1]
        root = np.setdiff1d(border, pinna)
        if len(root) != 16 or np.any(face[pinna, 0] * sign < 100):
            raise ValueError('Ear topology changed. Recheck concha and seam indices.')
        result[side] = (face[center], face[pinna, 2].max(), np.r_[pinna, root])
    return result


def relief(values, valid):
    # Deviation from a 12-mm horizontal chord, only across contiguous hair rays.
    mask = np.lib.stride_tricks.sliding_window_view(valid, 13, axis=1).all(axis=-1)
    delta = (values[:, 6:-6] - .5 * (values[:, :-12] + values[:, 12:]))[mask]
    return dict(chords=len(delta), rms_mm=np.sqrt(np.mean(delta**2)) if len(delta) else None,
                abs_p90_mm=np.percentile(abs(delta), 90) if len(delta) else None)


def cover(skull, hair, signs, base):
    """Orthographic views. Count hair only if it lies in front of a head hit."""
    reports, scans = {}, {}
    for side, sign in signs.items():
        center, top, _ = base[side]
        reports[side], scans[side] = {}, {}
        for zone, (y0, y1, z0, z1) in ZONES.items():
            samples = [[0, center[1]+y+.5, top+z+.5]
                       for z in range(z0, z1) for y in range(y0, y1)]
            skin, cap = [np.array([cast(tree, 0, sign, p) for p in samples])
                         .reshape(z1-z0, y1-y0) for tree in (skull, hair)]
            visible = cap > skin
            n = np.isfinite(skin).sum()
            thick = (cap - skin)[visible]
            reports[side][zone] = dict(
                skin_rays=n, hair_rays=visible.sum(), exposed_cells=n-visible.sum(),
                coverage_pct=100*visible.sum()/n if n else None,
                median_hair_over_skin_mm=np.median(thick) if thick.size else None,
                relief=relief(cap, visible))
            scans[side][zone] = cap, visible
    return reports, scans


def vec(x):
    return [float(t) for t in x]


def measure(path, baseline=None):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    obj = bpy.data.objects
    face, ft, fe = mesh(obj['Face'])
    hair, ht, he = mesh(obj['Hair'])
    body, bt, be = mesh(obj['Body'])
    landmarks = ears(face, fe)
    # The skin, lips and both welded ears are one island. Eye parts, brows and
    # the small painted nose accent are separate geometry, not the nose surface.
    head = flood(fe, [landmarks['Left'][2][480]], len(face))
    if not head[landmarks['Right'][2][480]]:
        raise ValueError('Expected both conchae to be welded to the head')
    groups = {g.index for g in obj['Hair'].vertex_groups if g.name.startswith('Ponytail')}
    seeds = [v.index for v in obj['Hair'].data.vertices
             if any(g.group in groups and g.weight > 1e-6 for g in v.groups)]
    cap = ~flood(he, seeds, len(hair))
    if not seeds or not cap.any():
        raise ValueError('Cannot separate ponytail and head hair')
    rig = obj['Armature']
    bones = {name: np.array([rig.matrix_world @ p for p in
                             (rig.data.bones[name].head_local, rig.data.bones[name].tail_local)],
                            dtype=float) * 1000
             for name in ('Neck', 'Head', 'LeftEye', 'RightEye')}
    ear = np.mean([p[0] for p in landmarks.values()], axis=0)
    nose_region = face[head & (abs(face[:, 0]) <= 12) & (abs(face[:, 2]-ear[2]) < 20)]
    nose = nose_region[nose_region[:, 1].argmin()]
    back = face[head][face[head, 1].argmax()]
    rear_hair = hair[cap][hair[cap, 1].argmax()]
    front_hair = hair[cap][hair[cap, 1].argmin()]
    scalp, locks, neck = bvh(face, ft, head), bvh(hair, ht, cap), bvh(body, bt)
    height = bones['Neck'][:, 2].mean()
    front, rear = [-s * cast(neck, 1, -s, [0, 0, height]) for s in (1, -1)]
    neck_y = .5*(front + rear)
    skin_mid, cap_mid = [cast(t, 1, 1, [0, 0, ear[2]]) for t in (scalp, locks)]
    dimensions = dict(nose_to_skull_back=back[1]-nose[1], nose_to_hair_back=rear_hair[1]-nose[1],
                      fringe_to_hair_back=rear_hair[1]-front_hair[1],
                      nose_to_ear=ear[1]-nose[1], ear_to_skull_back=back[1]-ear[1],
                      ear_to_hair_back=rear_hair[1]-ear[1], hair_overhang=rear_hair[1]-back[1],
                      ear_to_neck_center=neck_y-ear[1], ear_to_head_pivot=bones['Head'][0, 1]-ear[1],
                      ear_to_midline_scalp_at_ear_z=skin_mid-ear[1],
                      ear_to_midline_hair_at_ear_z=cap_mid-ear[1])
    zones, scans = cover(scalp, locks, SIDES, landmarks if baseline is None else baseline['ears'])
    result = dict(source=path.relative_to(ROOT).as_posix(),
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  vertices=dict(face=len(face), hair=len(hair), excluded_pony=(~cap).sum()),
                  ear_floor={s: vec(v[0]) for s,v in landmarks.items()},
                  ear_top_z={s: v[1] for s,v in landmarks.items()},
                  bones_head_tail={k: v.tolist() for k,v in bones.items()},
                  neck_midsection=dict(z=height, front_y=front, rear_y=rear, center_y=neck_y),
                  skin_nose=vec(nose), face_frontmost=vec(face[face[:, 1].argmin()]),
                  skull_back=vec(back), hair_back=vec(rear_hair), hair_front=vec(front_hair),
                  projected_y_mm=dimensions, side_views=zones)
    print(path.name, 'Y mm:', {k: round(float(v), 3) for k,v in dimensions.items()})
    return dict(report=result, face=face, body=body, ears=landmarks, bones=bones, scans=scans,
                face_edges=fe, body_edges=be)

def distances(a, b):
    d = np.linalg.norm(a-b, axis=1)
    return dict(samples=len(d), max_mm=d.max(), moved_over_1um=(d>.001).sum())


def compare(a, b):
    same_face = np.array_equal(a['face_edges'], b['face_edges'])
    same_body = np.array_equal(a['body_edges'], b['body_edges'])
    shifts = dict(rig=distances(np.vstack(list(a['bones'].values())),
                                np.vstack(list(b['bones'].values()))))
    if same_face:
        f0, f1 = a['face'], b['face']
        shifts['whole_face_object'] = distances(f0, f1)
        front = (f0[:, 1] < -35) & (f0[:, 2] < 1595)
        shifts['anterior_y_below_minus35_z_below1595'] = distances(f0[front], f1[front])
        for s in SIDES:
            ix = a['ears'][s][2]
            shifts[s+'_pinna_and_seam'] = distances(f0[ix], f1[ix])
    if same_body:
        ix = a['body'][:, 2] >= 1310
        shifts['body_z_at_least1310'] = distances(a['body'][ix], b['body'][ix])
    p, q = a['report']['projected_y_mm'], b['report']['projected_y_mm']
    common = {}
    for s in SIDES:
        common[s] = {}
        for z in ZONES:
            ca, va = a['scans'][s][z]
            cb, vb = b['scans'][s][z]
            common[s][z] = dict(hair_gained_cells=(vb & ~va).sum(), hair_lost_cells=(va & ~vb).sum(),
                                before_relief=relief(ca, va & vb), current_relief=relief(cb, va & vb))
    return dict(same_face_edges=same_face, same_body_edges=same_body, displacement=shifts,
                projected_y_change_mm={k:q[k]-p[k] for k in p}, common_side_views=common)


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k,v in value.items()}
    if isinstance(value, (tuple, list)):
        return [clean(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return round(float(value), 5) if np.isfinite(value) else None
    return value


before_only = '--' in sys.argv and '--before' in sys.argv[sys.argv.index('--')+1:]
a = measure(BEFORE)
report = dict(
    coordinates='Neutral Basis in world mm, +X Left, +Y posterior, +Z up. Y distances are projected.',
    ear='Mean Y of concha floor fan centers, a canal proxy. Pinna checks include the welded seam.',
    hair='Exclude complete islands with any Ponytail bone weight. Keep fringe and scalp sweeps.',
    neck='Midpoint of anterior and posterior Body hits at X=0, halfway up the Neck bone.',
    sampling='Side rays on 1 mm cells. Y bounds relative to original concha, Z relative to original '
             'upper rim. Count hair in front of skin. No shading, textures or simulated motion.',
    zones_y0_y1_z0_z1=ZONES,
    relief='Hair surface depth deviation from a 12 mm horizontal chord, contiguous hair rays only. '
           'Common comparison uses identical rays covered by hair in both versions. Not a quality score.',
    before=a['report'])
if not before_only:
    b = measure(CURRENT, a)
    report.update(current=b['report'], change=compare(a,b))
dest = OUT / ('profile-before.json' if before_only else 'profile.json')
dest.write_text(json.dumps(clean(report), indent=2, allow_nan=False)+'\n', encoding='utf-8')
print('Profile QA:', dest)
