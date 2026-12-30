"""Compare saved lower-face geometry; no renderer, export or network access.
blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 --python Rebuild/check_jaw.py
"""
from pathlib import Path
from hashlib import sha256
import json

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

PROOF = Path(__file__).resolve().parents[1] / 'Proof'
OUT = PROOF / 'profile103'
AA, SM, LA = 'vrc.v_aa', 'EXP_01_Smile', 'EXP_02_Laugh'
POSES = {'neutral': {}, 'closed_PP': {'vrc.v_PP': 1.}, 'half_aa': {AA: .5}, 'aa': {AA: 1.},
         'smile': {SM: 1.}, 'smile_aa25': {SM: 1., AA: .25}, 'smile_aa': {SM: 1., AA: 1.},
         'laugh': {LA: 1.}, 'laugh_aa': {LA: 1., AA: 1.}, 'sil': {'vrc.v_sil': 1.},
         'return_neutral': {}}
CUTS = [0, 15, 30, 45, 60, 75, 90, 105, 115]
# Saved Face construction order in oral.skull, auricle.graft and head.build.
SHELL, EAR_END, CHEEK_END, ORAL_END, NOSE = 2772, 3734, 4044, 5185, 8061


def unit(v):
    return v / np.maximum(1.e-12, np.linalg.norm(v, axis=-1, keepdims=True))


def vec_angle(a,b):
    return np.degrees(np.arccos(np.clip(np.sum(a*b, axis=-1), -1, 1)))


def normals(p, t):
    a, b, c = p[t].transpose(1,0,2)
    n = np.cross(b-a, c-a)
    return unit(n), .5*np.linalg.norm(n, axis=1)


def bvh(p, t):
    return BVHTree.FromPolygons(p.tolist(), t.tolist(), all_triangles=True)


def geometry(obj, graph):
    current = obj.evaluated_get(graph)
    mesh = current.data
    if len(obj.data.vertices) != len(mesh.vertices):
        raise ValueError('Unexpected modifier topology on '+obj.name)
    p = np.empty((len(mesh.vertices),3), dtype='f')
    n = np.empty_like(p)
    mesh.vertices.foreach_get('co', p.ravel())
    mesh.vertices.foreach_get('normal', n.ravel())
    m = np.array(current.matrix_world,dtype=float)
    p = (p @ m[:3,:3].T + m[:3,3])*1000.
    n = unit(n @ np.linalg.inv(m[:3,:3]))
    if not np.isfinite(p).all() or not np.isfinite(n).all():
        raise ValueError('Nonfinite coordinates or normals')
    return p, n


def triangles(obj):
    obj.data.calc_loop_triangles()
    return np.array([t.vertices[:] for t in obj.data.loop_triangles], dtype=int)


def masks(p, edges):
    # Correspondence is checked via saved connectivity before any comparison.
    if len(p) != 8083 or not np.all(np.bincount(edges.ravel())[[3252,3733]]==32):
        raise ValueError('Recheck saved Face indexing and the concha fans')
    x,y,z = p.T
    i = np.arange(len(p))
    result = dict(forehead=np.flatnonzero((i<SHELL)&(y<-50)&(z>=1500)),
                  nose=np.flatnonzero(((abs(x)<15)&(y<-112)&(z>=1400)&(z<=1440))|(i>=NOSE)),
                  eyes_brows_accessories=np.arange(ORAL_END,NOSE),
                  lips_and_oral_cavity=np.arange(CHEEK_END,ORAL_END))
    for name,center in [('right_ear',3252),('left_ear',3733)]:
        pinna = np.arange(center-480,center+1)
        border = edges[np.isin(edges,pinna).sum(axis=1)==1]
        result[name] = np.union1d(pinna,border)
        if len(result[name]) != 497:
            raise ValueError('Ear graft changed')
    return result


def lower_arch(p,t):
    # Exact minimum Z of every vertical plane cut lies on an intersected edge.
    edges = np.concatenate([t[:,[i,(i+1)%3]] for i in range(3)])
    a,b = p[edges].transpose(1,0,2)
    def cut(x):
        ok = ((a[:,0] <= x) & (b[:,0] > x)) | ((b[:,0] <= x) & (a[:,0] > x))
        aa,bb = a[ok],b[ok]
        pts = aa+(bb-aa)*((x-aa[:,0])/(bb[:,0]-aa[:,0]))[:,None]
        pts = pts[pts[:,1]<0]
        if not len(pts):
            raise ValueError('Missing mandibular section at X='+str(x))
        return pts[pts[:,2].argmin()]
    left, right = [np.array([cut(s*x) for x in CUTS]) for s in (1,-1)]
    chin = left[0]
    ear = .5*(p[3252]+p[3733])
    avg = .5*(left+right*np.array([-1,1,1]))
    slope = np.degrees(np.arctan2(np.diff(avg[:,2]), np.diff(avg[:,0])))
    return dict(chin=chin, left_xyz=left, right_xyz=right, slope_deg=slope,
                peak_slope_change_deg=np.abs(np.diff(slope)).max(),
                ear_height_above_chin_mm=ear[2]-chin[2], ear_behind_chin_mm=ear[1]-chin[1],
                preauricular_rise_mm=avg[-1,2]-chin[2],
                peak_silhouette_asymmetry_mm=abs(left[:,2]-right[:,2]).max())


def below_ear(shell,p):
    # A vertical section 15 mm anterior to the concha through the mandibular angle.
    y = .5*(p[3252,1]+p[3733,1])-15.
    heights = np.arange(1350,1411,10,dtype=float)
    def flank(sign):
        hits = [shell.ray_cast((sign*200,y,z),(-sign,0,0),200)[0] for z in heights]
        return [abs(q.x) if q is not None else None for q in hits]
    return dict(y=y, z=heights, left_x_abs=flank(1), right_x_abs=flank(-1))


def junction(shell, neck, chin):
    # Intersect measured midsagittal surfaces by bisection along the throat.
    def at(y):
        q,n,_,_ = shell.ray_cast((0,y,1250), (0,0,1), 180)
        if q is None:
            return None
        b,m,_,_ = neck.ray_cast((0,-150,q.z), (0,1,0), 150)
        if b is None:
            return None
        return y-b.y, q, n, m
    last = None
    for y in np.arange(chin[1], -5., 1.):
        hit = at(y)
        if hit is not None and last is not None and last[0] <= 0 <= hit[0]:
            lo,hi = y-1.,y
            for _ in range(12):
                mid = .5*(lo+hi)
                if at(mid)[0] < 0:
                    lo = mid
                else:
                    hi = mid
            _,q,n,m = at(mid)
            return dict(found=True, xyz=list(q), chin_projection_mm=q.y-chin[1],
                        rise_from_chin_mm=q.z-chin[2], surface_angle_deg=n.angle(m)*180/np.pi)
        last = hit
    return dict(found=False)


def surface_check(p, t, neutral, previous):
    n,area = normals(p,t)
    n0,a0 = normals(neutral,t)
    old,_ = normals(previous,t)
    tree = bvh(p,t)
    cross = [(i,j) for i,j in tree.overlap(tree) if i<j and not set(t[i]).intersection(t[j])]
    swing, change = vec_angle(n,n0), vec_angle(n,old)
    return dict(triangles=len(t), min_area_mm2=area.min(), below_1e_8_mm2=(area<1e-8).sum(),
                min_area_ratio=(area/np.maximum(a0,1e-15)).min(),
                flipped_from_neutral=(swing>=90).sum(), peak_from_neutral_deg=swing.max(),
                flipped_from_prejaw=(change>=90).sum(), peak_from_prejaw_deg=change.max(),
                nonadjacent_pairs=len(cross), examples=[[t[i],t[j]] for i,j in cross[:3]])


def shade(p,n,t,body,neck):
    # Sample from below. Mask points hidden by the neck on this view.
    grid = np.mgrid[-64:65:2,-110:-27:2]
    both = bvh(np.vstack((p, body)), np.vstack((t,neck+len(p))))
    samples = []
    for idx,(x,y) in enumerate(grid.reshape(2,-1).T):
        hit,_,i,_ = both.ray_cast((float(x),float(y),1250.), (0,0,1), 110)
        if hit is not None and i<len(t):
            samples.append((idx, tuple(hit), i))
    ids, points, faces = zip(*samples)
    pos = np.array(points)
    tri = t[list(faces)]
    a,b,c = p[tri].transpose(1,0,2)
    w = np.stack([np.linalg.norm(np.cross(u-pos,v-pos),axis=1)
                  for u,v in ((b,c),(c,a),(a,b))],axis=1)
    smooth = unit((w[:,:,None]*n[tri]).sum(axis=1))
    start = pos+.10*smooth
    tangent = unit(np.cross(smooth, np.where((abs(smooth[:,0])<.9)[:,None],
                                            [1.,0.,0.],[0.,1.,0.])))
    bitangent = np.cross(smooth,tangent)
    def hits(rays, distance):
        return np.array([both.ray_cast(a,d,distance)[0] is not None
                         for a,d in zip(start.tolist(),rays.tolist())])
    ao = np.zeros(len(ids))
    for angle in np.arange(8)*(np.pi/4):
        rays = .5*smooth + np.sqrt(.75)*(np.cos(angle)*tangent+np.sin(angle)*bitangent)
        ao += hits(rays,30.)/8
    light = unit(np.array([0.,-1.,.55]))
    diffuse = np.maximum(0,smooth @ light)
    diffuse[hits(np.tile(light,(len(ids),1)),200.)] = 0
    value = .4*(1-ao)+.6*diffuse
    gridids = np.full(grid.shape[1:],-1,dtype=int)
    gridids.flat[list(ids)] = np.arange(len(ids))
    pairs = np.concatenate([np.stack([a.ravel(),b.ravel()],axis=1) for a,b in
                            ((gridids[1:,:],gridids[:-1,:]),(gridids[:,1:],gridids[:,:-1]))])
    i,j = pairs[(pairs>=0).all(axis=1)].T
    jump = abs(value[i]-value[j])
    turn = vec_angle(smooth[i],smooth[j])
    return dict(samples=len(ids), neighbor_pairs=len(i), median_light=np.median(value),
                mean_occlusion=ao.mean(), local_dark_pct=100*(value<=.2).mean(),
                p95_jump=np.percentile(jump,95), peak_jump=jump.max(),
                large_jump_pct=100*(jump>.150000001).mean(), worst_jump_xyz=pos[i[jump.argmax()]],
                smooth_turn_p95_deg=np.percentile(turn,95), smooth_turn_peak_deg=turn.max())


def inspect(path, reference=None):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    face, body = (bpy.data.objects[k] for k in ('Face','Body'))
    graph = bpy.context.evaluated_depsgraph_get()
    edges = np.array([e.vertices[:] for e in face.data.edges])
    if reference is not None and not np.array_equal(reference['edges'],edges):
        raise ValueError('Cannot compare vertex positions: Face connectivity changed')
    loops = np.array([q.vertex_index for q in face.data.loops])
    if reference is not None and not np.array_equal(reference['loops'],loops):
        raise ValueError('Face polygon winding or index order changed')
    ft,bt = triangles(face),triangles(body)
    b,_ = geometry(body,graph)
    neck = bt[b[bt,2].min(axis=1)>1280]
    necktree = bvh(b,neck)
    keys = face.data.shape_keys.key_blocks
    frames, poses = {},{}
    for name,weights in POSES.items():
        for key in list(keys)[1:]:
            key.value = weights.get(key.name,0.)
        if not all(keys[k].value == w and not keys[k].mute for k,w in weights.items()):
            raise ValueError('Shape drive unavailable: '+name)
        bpy.context.view_layer.update()
        p,n = geometry(face,graph)
        frames[name] = p
        if name == 'neutral':
            regions = masks(p,edges) if reference is None else reference['regions']
            basis = p if reference is None else reference['frames']['neutral']
            # Outer skin only. Include cheek rings but no pinna, lips or oral lining.
            keep = ((ft<SHELL) | ((ft>=EAR_END)&(ft<CHEEK_END))).all(axis=1)
            shell = ft[keep]
            centers = basis[shell].mean(axis=1)
            lower = shell[(centers[:,2]<1390)&(centers[:,1]<25)]
            jaw_ids = np.unique(lower)
        old = p if reference is None else reference['frames'][name]
        arch = lower_arch(p, shell)
        skin_tree = bvh(p,shell)
        arch['below_ear'] = below_ear(skin_tree,p)
        seam = junction(skin_tree,necktree,arch['chin'])
        quality = surface_check(p,lower,frames['neutral'],old)
        shadow = shade(p,n,shell,b,neck)
        poses[name] = dict(arch=arch, junction=seam, mesh=quality, under_chin=shadow)
        print(path.name,name,'chin',arch['chin'].round(2),'neck',seam['found'],
              'inversions',quality['flipped_from_neutral'],quality['flipped_from_prejaw'],
              'self',quality['nonadjacent_pairs'],'shade p95',round(shadow['p95_jump'],4))
    summary = dict(sha256=sha256(path.read_bytes()).hexdigest(), file=path.relative_to(PROOF).as_posix(),
                   min_area_mm2=min(q['mesh']['min_area_mm2'] for q in poses.values()),
                   max_normal_turn_deg=max(q['mesh']['peak_from_neutral_deg'] for q in poses.values()),
                   worst_shade_jump_p95=max(q['under_chin']['p95_jump'] for q in poses.values()),
                   missing_junctions=[k for k,q in poses.items() if not q['junction']['found']],
                   return_error_mm=np.linalg.norm(frames['neutral']-frames['return_neutral'],axis=1).max(),
                   poses=poses)
    for key in ('below_1e_8_mm2','flipped_from_neutral','flipped_from_prejaw','nonadjacent_pairs'):
        summary[key] = sum(q['mesh'][key] for q in poses.values())
    return dict(report=summary, frames=frames, regions=regions, edges=edges, loops=loops, jaw=jaw_ids)


def clean(x):
    if isinstance(x,dict):
        return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(tuple,list,np.ndarray)):
        return [clean(v) for v in x]
    if isinstance(x,np.integer):
        return int(x)
    if isinstance(x,(float,np.floating)):
        return round(float(x),9)
    return x


before = inspect(OUT/'prejaw.blend')
after = inspect(PROOF/'Aona.blend',before)
delta = np.stack([np.linalg.norm(after['frames'][k]-before['frames'][k],axis=1) for k in POSES])
motion = {}
for group,ids in dict(before['regions'],lower_skin=before['jaw']).items():
    motion[group] = dict(vertices=len(ids), neutral_max_mm=delta[0,ids].max(),
                         matched_pose_max_mm=delta[:,ids].max(),
                         moved_over_1um=(delta[:,ids].max(axis=0)>.001).sum())
notes = dict(
    purpose='Compare the modeled lower jaw, temple-side transition, throat and local under-chin shading '
            'before and after sculpting. Compare identical expression weights on the saved evaluated meshes.',
    coordinates='World mm. +X avatar left, +Y back, +Z up. Angles in degrees.',
    sections='Lowest anterior skin point (Y<0) in each X plane. Slope is elevation in front projection. '
             'Chin is the central low point. Ear reference is the paired concha floor average. '
             'Below-ear section is 15 mm anterior to this reference, with lateral skin hits at Z 1350..1410. '
             'Silhouette asymmetry measures Z only: the position of the lowest point in depth can vary '
             'with the triangulation diagonal across adjacent quad strips.',
    junction='Midline intersection of lower head skin with anterior neck; separate overlapping meshes. '
             'The reported angle is between their geometric surface normals at the contact.',
    region='Outer cranial skin and cheek rings; neutral triangle centers Z<1390 and Y<25. '
           'No ear, vermilion, teeth or inner mouth triangles. Same frozen triangle indices within each '
           'build. Compare current triangle winding to neutral and to matching pre-jaw pose at >=90 deg. '
           'Self hits exclude triangles sharing a vertex. Forehead Y<-50 Z>=1500. Nose includes accent.',
    light='Diagnostic geometry proxy only. Orthographic below, X -64..64 Y -110..-28 on 2 mm centers, '
          'visible jaw skin only. Interpolated vertex normals, 40% ambient with 8 occlusion rays at '
          '60 degrees up to 30 mm, 60% diffuse front-top (0,-1,.55) with shadow ray. Face skin and neck '
          'occluders. Jumps compare adjacent valid samples on 0..1 scale, large means >.15. '
          'No actual material, display lighting, hair or engine rendering. Review images as well.')
report = dict(scope=notes, same_file_content=before['report']['sha256']==after['report']['sha256'],
              same_face_connectivity_and_winding=True, x_sections_mm=CUTS, shape_weights=POSES, matched_displacement=motion,
              before=before['report'],current=after['report'])
(OUT/'jaw.json').write_text(json.dumps(clean(report),indent=2,allow_nan=False)+'\n',encoding='utf8')
print('Jaw displacement:',clean(motion))
