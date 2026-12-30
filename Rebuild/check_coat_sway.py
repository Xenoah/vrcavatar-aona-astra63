"""Exhaustive cardinal-direction stress cases for the fitted white coat hem.

Run python -B Rebuild/check_coat_sway.py after rebuilding Proof/surfaces.json.
Uses the saved weights directly and the authored bind pivots from coat_sway.
This geometric test neither runs a physics solver nor checks leg collisions.
"""
from hashlib import sha256
from itertools import product
from math import cos, radians, sin, sqrt
from pathlib import Path
from types import SimpleNamespace
import json

import coat_sway

PROOF = Path(__file__).resolve().parents[1] / 'Proof'
SOURCE = PROOF / 'surfaces.json'
DIRECTIONS = ('+X', '-X', '+Y', '-Y')
SEAM = (5170, 5171, 5175)  # Centre-back piping at the bottom edge.


def normal(a, b, c):
    x,y,z = b[0]-a[0], b[1]-a[1], b[2]-a[2]
    u,v,w = c[0]-a[0], c[1]-a[1], c[2]-a[2]
    nx,ny,nz = y*w-z*v, z*u-x*w, x*v-y*u
    return nx, ny, nz, sqrt(nx*nx+ny*ny+nz*nz)


def spin(p, origin, angle, axis):
    x,y,z = [v-o for v,o in zip(p,origin)]
    c,s = cos(angle),sin(angle)
    if axis=='X':
        y,z = y*c-z*s, z*c+y*s
    else:
        x,z = x*c+z*s, z*c-x*s
    return x+origin[0],y+origin[1],z+origin[2]


def displacements(vertices, weights, bones, chains, ids, degrees):
    """Linear blend skinning: rotate the tip at its joint, then the parent."""
    result = {}
    for first in chains:
        second = first[:-1]+'2'
        root,joint = bones[first][1:]
        for direction in DIRECTIONS:
            angle = radians(degrees if direction[0]=='+' else -degrees)
            axis = direction[1]
            changes = {}
            for i in ids:
                w1,w2 = weights[i].get(first,0.), weights[i].get(second,0.)
                if not w1+w2:
                    continue
                p = vertices[i]
                a = spin(p,root,angle,axis)
                b = spin(spin(p,joint,angle,axis),root,angle,axis)
                changes[i] = tuple(w1*(u-v)+w2*(w-v) for u,w,v in zip(a,b,p))
            result[first,direction] = changes
    return result


def inspect(mesh, bones, chains, triangles, ids, angle):
    p = mesh.verts
    offsets = displacements(p,mesh.weights,bones,chains,ids,angle)
    rest = [normal(p[i],p[j],p[k]) for i,j,k in triangles]
    if min(v[3] for v in rest)<=1e-14:
        raise ValueError('Degenerate triangle in rest hem')
    count = degenerate = reversed_ = 0
    low = {k:dict(value=2.) for k in ('area_ratio','normal_dot','seam_area_ratio','seam_normal_dot')}
    peak = [0.,0.,0.]
    max_dist = 0.
    for pose in product(DIRECTIONS, repeat=len(chains)):
        count += 1
        q = p.copy()
        for group,direction in zip(chains,pose):
            for i,(dx,dy,dz) in offsets[group,direction].items():
                x,y,z = q[i]
                q[i] = x+dx,y+dy,z+dz
        for i in ids:
            dx,dy,dz = (abs(q[i][j]-p[i][j]) for j in range(3))
            peak = [max(peak[0],dx),max(peak[1],dy),max(peak[2],dz)]
            max_dist = max(max_dist,sqrt(dx*dx+dy*dy+dz*dz))
        for tri,(x,y,z,w) in zip(triangles,rest):
            i,j,k = tri
            a,b,c,d = normal(q[i],q[j],q[k])
            ratio = d/w
            dot = (x*a+y*b+z*c)/(w*d) if d else 0.
            degenerate += d<=1e-14
            reversed_ += dot<=0 and d>1e-14
            if ratio<low['area_ratio']['value']:
                low['area_ratio'] = dict(value=ratio,vertices=tri,pose=pose)
            if dot<low['normal_dot']['value']:
                low['normal_dot'] = dict(value=dot,vertices=tri,pose=pose)
            if tri==SEAM:
                if ratio<low['seam_area_ratio']['value']:
                    low['seam_area_ratio'] = dict(value=ratio,vertices=tri,pose=pose)
                if dot<low['seam_normal_dot']['value']:
                    low['seam_normal_dot'] = dict(value=dot,vertices=tri,pose=pose)
    return dict(degrees_per_joint=angle, poses=count, triangle_tests=count*len(triangles),
                degenerate=degenerate, turned_at_least_90_deg=reversed_,
                max_displacement_mm=1000*max_dist, peak_xyz_mm=[v*1000 for v in peak], **low)


def main():
    raw = SOURCE.read_bytes()
    mesh = SimpleNamespace(name='Coat',**json.loads(raw)['Coat'])
    bones = coat_sway.bones()
    chains = [key for key in bones if key.endswith('1')]
    if len(chains)!=4 or any(len(w)>4 or min(w.values())<=0. or abs(sum(w.values())-1.)>1.e-7
                            for w in mesh.weights):
        raise ValueError('Unexpected chain count or invalid skin weights')
    # A second application must preserve the rebuilt skin. Never silently
    # substitute fresh weights for a stale surface export.
    check = SimpleNamespace(name='Coat',verts=mesh.verts,weights=mesh.weights.copy())
    coat_sway.apply(check)
    residual = max(abs(a.get(k,0.)-b.get(k,0.)) for a,b in zip(check.weights,mesh.weights)
                   for k in a.keys()|b.keys())
    reference = PROOF/'coat104/baseline/surfaces.json'
    preservation = None
    if reference.exists():
        earlier = json.loads(reference.read_bytes())['Coat']
        def collapse(weights):
            totals = {}
            for name,weight in weights.items():
                while name in bones:
                    name = bones[name][0]
                totals[name] = totals.get(name,0.)+weight
            return totals
        if earlier['verts']!=mesh.verts or earlier['faces']!=mesh.faces:
            raise ValueError('Coat geometry differs from the optional baseline')
        preservation = max(abs(a.get(k,0.)-b.get(k,0.))
                           for a,b in zip(map(collapse,earlier['weights']),map(collapse,mesh.weights))
                           for k in a.keys()|b.keys())
    faces = [f for f in mesh.faces if any(mesh.verts[i][2]<.690 for i in f)]
    triangles = [(f[0],f[j],f[j+1]) for f in faces for j in range(1,len(f)-1)]
    if SEAM not in triangles or any(mesh.labels[i]!='Trim' for i in SEAM):
        raise ValueError('Check centre-back piping indices')
    ids = sorted({v for f in triangles for v in f})
    tests = [inspect(mesh,bones,chains,triangles,ids,a) for a in (6.,7.)]
    ok = (preservation is None or preservation < 1e-7) and residual < 1e-7
    ok &= not any(t['degenerate'] or t['turned_at_least_90_deg'] for t in tests)
    report = dict(
        scope='Fixed thigh bind pose. Each chain independently swings about +X, -X, +Y or -Y, '
              'same direction and angle on both joints. 6 degrees nominal, 7 stress only. '
              'Armature axes. Saved polygons touching Z below 690 mm triangulated as fans. '
              'No dynamics, garment collisions, diagonal sweeps or Unity import tested here.',
        surfaces_sha256=sha256(raw).hexdigest(), configured_share=coat_sway.HEM_SHARE,
        optional_baseline_parent_weight_error=preservation,
        max_reapplication_error=residual, order=chains, triangles=len(triangles), tests=tests,
        centre_seam_xyz_mm=[[round(v*1000,6) for v in mesh.verts[i]] for i in SEAM], passed=ok)
    (PROOF/'coat104').mkdir(exist_ok=True)
    (PROOF/'coat104/trim.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf8')
    for t in tests:
        print(t['degrees_per_joint'],'degrees:', t['poses'],'poses, minimum area ratio',
              t['area_ratio'], 'centre seam', t['seam_area_ratio'])
    if not ok:
        raise RuntimeError('Inspect Proof/coat104/trim.json. Rebuild if max_reapplication_error > 1e-7.')


if __name__=='__main__':
    main()
