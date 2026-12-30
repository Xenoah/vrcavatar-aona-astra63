"""Inspect actual hair contact and eye coverage in the generated Blender avatar.

blender -b --factory-startup --offline-mode -t 1 --python-exit-code 1 --python Rebuild/check_hair.py

Add -- --before to record a reference. If present, Proof/hair102/before.blend
is used for this option, otherwise the current Proof/Aona.blend is measured.
The face vertex order and the Body labels must match the reference.
"""
from collections import Counter
from hashlib import sha256
from math import cos, sin, radians, tau
from pathlib import Path
import json
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT=Path(__file__).resolve().parents[1]
PROOF=ROOT/'Proof'
OUT=PROOF/'hair102'
BEFORE='--before' in sys.argv
MODEL=OUT/'before.blend' if BEFORE and (OUT/'before.blend').exists() else PROOF/'Aona.blend'
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'Rebuild'))
from check_eyes import vertices, bvh, atlas_colours, GAZES
from head import KEYS, eye
from oral import skull


class Regions:
    """Reconstruct only the saved face labels, never the hairstyle."""
    def __init__(self):
        self.verts=[]
        self.faces=[]
        self.shapes={name:{} for name in KEYS}
        self.eye_ranges={}
        skull(self)
        for sign in (-1,1):
            eye(self,sign)
    def v(self,p,w):
        self.verts.append(tuple(p))
        return len(self.verts)-1
    def f(self,f,color):
        self.faces.append(tuple(f))


def classify(face, ft):
    source=Regions()
    base=vertices(face)
    if not np.allclose(base[:len(source.verts)],source.verts,rtol=0,atol=2.e-6):
        raise ValueError('Facial vertex order differs from the build')
    mesh=face.data
    poly=np.array([tri.polygon_index for tri in mesh.loop_triangles])
    centers=base[ft].mean(axis=1)
    x,y,z=centers.T
    names=np.full(len(ft),'detail',dtype='<U16')
    skin=poly<source.ears[0]['start']
    # Define the intended attachment zone from the skull, independent of
    # the hairstyle under test. Keep orbital pieces and ears separate.
    zone=(y>=0)|(z>=1.510)|((np.abs(x)>.093)&(y>-.075))
    names[skin & zone]='scalp'
    names[skin & ~zone]='face_skin'
    for ear in source.ears:
        names[(poly>=ear['start'])&(poly<ear['end'])]='ear'
    oral=source.oral
    names[(poly>=oral['cheek'][1])&(poly<oral['lips'][1])]='cheek'
    names[(poly>=oral['lips'][1])&(poly<oral['end'][1])]='mouth'
    for side,regions in source.eye_ranges.items():
        for key in ('sclera','iris','lids','lashes'):
            lo,hi=regions[key]
            names[((ft>=lo)&(ft<hi)).all(axis=1)]=key
    colors=atlas_colours(mesh)
    names[(names=='iris') & np.isin(colors,[0x08192B,0x133354])]='pupil'
    names[(names=='detail') & np.isin(colors,[0x142033,0x135B89])]='brow'
    # The outer, skin-coloured parts of the eyelid masks extend onto the
    # temple. Separate them from polygons over the actual white projection.
    lid_ids=np.flatnonzero(names=='lids')
    white=bvh(base.tolist(),ft[names=='sclera'].tolist())
    def aperture(p):
        return white.ray_cast((p[0],-.4,p[2]),(0,1,0))[0] is not None
    for index in lid_ids:
        if not aperture(centers[index]) and not any(aperture(base[i]) for i in ft[index]):
            names[index]='outer_lids'
    names[(names=='face_skin') & (abs(x)>.086)]='temple'
    return names,centers


def triangles(obj):
    obj.data.calc_loop_triangles()
    return np.array([tri.vertices[:] for tri in obj.data.loop_triangles])


def cases():
    yield 'bind','straight',0.,None,None,0
    for gaze in GAZES:
        for blink in (0.,.5,1.):
            if not blink and gaze=='straight':
                continue
            yield 'gaze',gaze,blink,None,None,0
    for i,fx in enumerate(KEYS[23:]):
        yield 'expression',list(GAZES)[i%9],(.5 if i%3==1 else 0.),fx,'vrc.v_aa',0
    # A combined turn with mild side-lock motion and lag along the ponytail.
    # This complements the separate ponytail-only sweep in check_pony.py.
    for i in range(24):
        yield 'turn',list(GAZES)[i%9],(0.,.5,0.,0.)[i%4],KEYS[23+i%12],'vrc.v_TH',tau*i/24


def pose(rig,face,case):
    stage,gaze,blink,fx,viseme,t=case
    def turn(joint,x=0,y=0,z=0):
        basis=rig.data.bones[joint].matrix_local.to_3x3()
        r=(Matrix.Rotation(radians(z),3,'Z') @ Matrix.Rotation(radians(y),3,'Y')
           @ Matrix.Rotation(radians(x),3,'X'))
        rig.pose.bones[joint].matrix_basis=(basis.inverted() @ r @ basis).to_4x4()
    moving=stage=='turn'
    yaw,pitch=GAZES[gaze]
    for side,sign in (('Left',1),('Right',-1)):
        turn(side+'Eye',x=-pitch,z=yaw)
        for k in (1,2):
            if moving:
                turn(side+'Fringe'+str(k),x=sin(t-.25*k),z=sign*cos(t-.25*k))
    if moving:
        for name,share in [('Neck',.3),('Head',.7)]:
            turn(name,share*9*sin(2*t),share*6*sin(t),share*35*cos(t))
        for j in range(6):
            phase=t-.18*j
            turn('Ponytail'+str(j+1),2*sin(phase),2*cos(phase),.8*sin(2*phase))
    keys=face.data.shape_keys.key_blocks
    for key in list(keys)[1:]:
        key.value=0.
    keys['Blink'].value=blink
    if fx:
        keys[fx].value=1.
    if viseme:
        keys[viseme].value=1.
    bpy.context.view_layer.update()
    return (rig.matrix_world @ rig.pose.bones['Head'].matrix @
            rig.data.bones['Head'].matrix_local.inverted() @ rig.matrix_world.inverted())


def visible_eyes(hair,face,centers,regions,transform):
    # Only count white, iris or pupil rays that were visible before adding
    # hair. A shut lid or an oblique nose never counts as a hair blockage.
    direction=transform.to_3x3() @ Vector((0,1,0))
    dx=transform.to_3x3() @ Vector((.001,0,0))
    dz=transform.to_3x3() @ Vector((0,0,.001))
    report={}
    for side,center in centers.items():
        total=Counter()
        hidden=Counter()
        corner=transform @ center-.35*direction-40*dx-43*dz
        for j in range(87):
            start=corner+j*dz
            for i in range(81):
                origin=start+i*dx
                _,_,index,dist=face.ray_cast(origin,direction)
                if index is not None and regions[index]:
                    part=regions[index]
                    total[part]+=1
                    if hair.ray_cast(origin,direction,dist)[0] is not None:
                        hidden[part]+=1
        report[side]=dict(visible_without_hair=dict(total),covered_by_hair=dict(hidden))
    return report


def hair_projection(tree):
    # Sample the hair alone, including portions hidden behind the head.
    # Areas describe the silhouette from each axis, not a solid volume.
    footprint={}
    for name,axis in [('front',(0,1,0)),('side',(1,0,0)),('top',(0,0,-1))]:
        direction=Vector(axis)
        dx=direction.orthogonal().normalized()*.002
        dy=direction.cross(dx)
        corner=Vector((0,.04,1.51))-.6*direction-180*dx-180*dy
        hits=0
        for j in range(361):
            first=corner+j*dy
            hits+=sum(tree.ray_cast(first+i*dx,direction)[0] is not None for i in range(361))
        footprint[name]=round(hits*.04,2)
    return footprint


def run():
    digest=sha256(MODEL.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(MODEL),load_ui=False,use_scripts=False)
    rig=bpy.data.objects['Armature']
    rig.hide_set(False)
    hair,face,body,coat=[bpy.data.objects[s] for s in ('Hair','Face','Body','Coat')]
    ht,ft,bt,ct=map(triangles,(hair,face,body,coat))
    groups,centers=classify(face,ft)

    # Labels are authored before the coat and Body are exported.
    body_meta=json.loads((PROOF/'surfaces.json').read_text(encoding='utf8'))['Body']
    if not np.allclose(vertices(body),body_meta['verts'],rtol=0,atol=2.e-6):
        raise ValueError('Body and surface labels belong to different builds')
    neck=(np.array(body_meta['labels'])[bt]=='Neck').any(axis=1)
    del body_meta
    regions=[str(x) if x in ('pupil','iris','sclera') else None for x in groups]
    for name in ('ear','pupil','iris','sclera','mouth','lashes','lids'):
        if name not in groups:
            raise ValueError('Missing labelled facial region: '+name)
    views={}
    for side,sign in (('Left',1),('Right',-1)):
        region=(groups=='sclera') & (centers[:,0]*sign>0)
        points=centers[region]
        views[side]=Vector((points.max(axis=0)+points.min(axis=0))*.5)
    graph=bpy.context.evaluated_depsgraph_get()
    targets={k:np.unique(ft[groups==k]) for k in ('ear','sclera','iris','pupil','mouth')}
    probes=np.unique(bt[neck])
    distances={}
    hfaces=ht.tolist()
    ffaces=ft.tolist()
    samples=[]
    kinds=sorted(map(str,set(groups)))
    worst={}
    expected={'scalp','temple','brow','outer_lids'}
    for index,case in enumerate(cases()):
        head=pose(rig,face,case)
        hv,fv,bv,cv=(vertices(obj.evaluated_get(graph)) for obj in (hair,face,body,coat))
        if not index:
            size=[round(1000*float(x),3) for x in np.ptp(hv,axis=0)]
        htree=bvh(hv.tolist(),hfaces)
        fv_list=fv.tolist()
        ftree=bvh(fv_list,ffaces)
        if not index:
            footprint=hair_projection(htree)
        # The minimum over sampled vertices is not a clearance guarantee.
        for key,ids in targets.items():
            value=min(htree.find_nearest(fv_list[i])[3] for i in ids)
            distances[key]=min(distances.get(key,float('inf')),value)
        value=min(htree.find_nearest(bv[i])[3] for i in probes)
        distances['neck']=min(distances.get('neck',float('inf')),value)
        contacts=htree.overlap(ftree)
        areas=Counter(str(groups[j]) for _,j in contacts)
        parts={key:areas[key] for key in kinds}
        for key in areas:
            if key not in expected and areas[key]>worst.get(key,{}).get('count',0):
                pairs=[(i,j) for i,j in contacts if groups[j]==key]
                points=centers[[j for _,j in pairs]]
                worst[key]=dict(frame=index,count=areas[key],example_triangles=pairs[:4],
                    bind_face_centers_mm=[np.round(1000*fn(points,axis=0),2).tolist() for fn in (np.min,np.max)])
        # Rule out triangles strictly below the lowest hair vertex before
        # creating the two clothing BVHs. This keeps temporary memory low.
        low=hv[:,2].min()-.00001
        bi=np.flatnonzero(bv[bt,2].max(axis=1)>=low)
        ci=np.flatnonzero(cv[ct,2].max(axis=1)>=low)
        hits=htree.overlap(bvh(bv.tolist(),bt[bi].tolist())) if len(bi) else []
        parts['neck']=sum(bool(neck[bi[j]]) for _,j in hits)
        parts['body_other']=len(hits)-parts['neck']
        parts['coat']=len(htree.overlap(bvh(cv.tolist(),ct[ci].tolist()))) if len(ci) else 0
        front=visible_eyes(htree,ftree,views,regions,head)
        fixed=None
        if case[0]=='turn':
            # The original frontal camera stays parallel to world +Y while
            # the eye centres turn with the head. Use the same 1 mm grid.
            turned={name:head @ center for name,center in views.items()}
            fixed=visible_eyes(htree,ftree,turned,regions,Matrix.Identity(4))
        stage,gaze,blink,fx,mouth,t=case
        samples.append(dict(index=index,stage=stage,gaze=gaze,blink=blink,fx=fx,mouth=mouth,
            phase_deg=round(t*360/tau,2),contacts=parts,frontal=front,world=fixed))
    peaks={key:max(row['contacts'][key] for row in samples) for key in samples[0]['contacts']}
    coverage={}
    for view in ('frontal','world'):
        windows=[w for row in samples if row[view] for w in row[view].values()]
        coverage[view]={}
        for part in ('pupil','iris','sclera'):
            total=[w['visible_without_hair'].get(part,0) for w in windows]
            lost=[w['covered_by_hair'].get(part,0) for w in windows]
            coverage[view][part]=dict(visible_eye_samples=sum(n>0 for n in total),
                occluded_eye_samples=sum(n>0 for n in lost),max_occluded_rays=max(lost),
                max_fraction=round(max(n/d for n,d in zip(lost,total) if d),5))
    required=('ear','sclera','iris','pupil','mouth','neck','body_other','coat','lashes','lids','cheek','face_skin')
    passed=not any(peaks[k] for k in required) and not any(
        view['pupil']['max_occluded_rays'] for view in coverage.values())
    report=dict(blend_sha256=digest,poses=len(samples),stages=dict(Counter(s['stage'] for s in samples)),
        hair_vertices=len(hv),hair_triangles=len(ht),hair_span_xyz_mm=size,
        hair_only_silhouette_cm2=footprint,
        min_sampled_vertex_to_hair_mm={k:round(1000*v,4) for k,v in distances.items()},
        passed=passed,contact_peaks=peaks,coverage=coverage,contact_examples=worst,
        scope='Skinned Hair against all Face, Body and Coat triangles, both ears included. '
              'Counts are triangle pairs, not area. Eye, lash, inner lid, cheek, central face, ear, mouth, neck, '
              'clothing and pupil occlusion from either view determine pass. Other contact and '
              'coverage counts are separate diagnostics. Attachment zone uses bind skull '
              'centres at y>=0, z>=1.510 m or |x|>.093 m with y>-.075 m. Outside this '
              'zone temple denotes lateral skin beyond |x|=.086 m. Outer lids have no '
              'vertex or triangle centre projected onto the white in bind. '
              'Hair-only silhouette uses 2 mm orthographic samples in bind pose. Distances are sampled '
              'from target vertices to hair triangles. Head-relative and world-frontal 1 mm rays compare visible '
              'face regions with and without hair. Head/neck share 35 deg turn, 9 deg '
              'nod and 6 deg tilt. Each ponytail joint has 2/2/.8 deg amplitudes and '
              'each side lock has 1 deg X/Z. Scripted poses only. No live solver, '
              'material transparency, outlines, or continuous collision.',
        results=samples)
    OUT.mkdir(exist_ok=True)
    name='hair-before.json' if BEFORE else 'hair.json'
    (OUT/name).write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(name,{k:v for k,v in report.items() if k not in ('results','scope')},flush=True)
    if not BEFORE and not passed:
        raise RuntimeError('Review hair contacts in Proof/hair102/hair.json')


if __name__=='__main__':
    run()
