"""Exercise Aona's actual skinned eye geometry in Blender 5.1.

blender -b --factory-startup --python-exit-code 1 --python Rebuild/check_eyes.py
For the original v1.0.1 geometry, append -- --baseline. Outputs stay under
Proof/eyes/. No editing or rendering of the saved avatar is involved.
"""
from collections import Counter
from hashlib import sha256
from math import sin, cos, radians
from pathlib import Path
import csv
import json
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'Proof'/'Aona.blend'
OUTPUT = SOURCE.parent/'eyes'
REFERENCE = '--baseline' in sys.argv
if REFERENCE and (OUTPUT/'v101.blend').is_file():
    SOURCE=OUTPUT/'v101.blend'
SIDES = ('Left','Right')
GAZES = {'straight':(0,0), 'left':(12,0), 'right':(-12,0), 'up':(0,8), 'down':(0,-8),
         'left_up':(12,8),'right_up':(-12,8),'left_down':(12,-8),'right_down':(-12,-8)}


def vertex_ranges(face, xyz):
    if REFERENCE:
        # The released eye comprises six rings of white followed by seven
        # independently coloured discs, then two lid/line sets per side.
        ranges={}
        for side in SIDES:
            group = face.vertex_groups[side+'Eye'].index
            driven = [v.index for v in face.data.vertices
                      if any(g.group==group and g.weight>0 for g in v.groups)]
            i = min(driven)
            if driven!=list(range(i,i+496)):
                raise ValueError('The baseline requires the v1.0.1 eye layers')
            end = i+496
            ranges[side] = dict(sclera=(i-192,i), iris=(i,end), pupil=(i+320,i+412),
                lids=[(end,end+210),(end+276,end+486)],
                lashes=[(end+210,end+276),(end+486,end+552)])
        return ranges
    # Read the construction labels but take every measurement from the
    # saved mesh after verifying that both vertex orders are identical.
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(ROOT/'Rebuild'))
    import head
    class Source:
        def __init__(self):
            self.verts=[]
            self.faces=[]
            self.shapes={}
        def v(self,p,w):
            self.verts.append(tuple(p))
            return len(self.verts)-1
        def f(self,f,c):
            self.faces.append(tuple(f))
    model=Source()
    head.build(model,Source(),None)
    if len(model.verts)!=len(xyz) or not np.allclose(model.verts,xyz,atol=2.e-6,rtol=0):
        raise ValueError('Rebuild the Blender master to match the eye labels')
    return model.eye_ranges


def vertices(obj):
    arr = np.empty((len(obj.data.vertices),3),dtype='f')
    obj.data.vertices.foreach_get('co',arr.ravel())
    matrix = np.array(obj.matrix_world)
    xyz = arr @ matrix[:3,:3].T + matrix[:3,3]
    if not np.isfinite(xyz).all():
        raise ValueError('Invalid facial coordinates')
    return xyz


def bvh(xyz,tris):
    return BVHTree.FromPolygons(xyz,tris,all_triangles=True)


def atlas_colours(mesh):
    # Inspect the embedded image instead of assuming palette indices are
    # stable. Each face in this model occupies one 64 x 64 atlas tile.
    image=bpy.data.images['Xenoah_Atlas']
    rgba=np.empty(len(image.pixels),dtype='f')
    image.pixels.foreach_get(rgba)
    swatches=rgba.reshape((1024,1024,4))[32::64,32::64,:3]
    rgb=np.rint(255*swatches).astype(int)
    tiles=(rgb @ np.array([65536,256,1])).ravel()
    uv=np.array([x.uv[:] for x in mesh.uv_layers.active.data])
    ij=np.floor(16*uv).astype(int)
    colors=tiles[ij[:,0]+16*ij[:,1]]
    return np.array([colors[t.loops[0]] for t in mesh.loop_triangles])


def bins(span):
    if type(span[0]) in (tuple,list):
        return np.concatenate([bins(s) for s in span])
    return np.arange(*span)


def curvature(tree,points):
    # Positive bow is a convex outward cap, negative bow an inward bowl.
    # A constant slope (even a strongly tilted eye) cancels in the chord.
    center=(points.max(axis=0)+points.min(axis=0))*.5
    radius=(points.max(axis=0)-points.min(axis=0))*.5
    def depth(p):
        hit=tree.ray_cast((p[0],-.4,p[2]),(0,1,0))[0]
        if hit is None:
            raise ValueError('No triangle under a curvature probe')
        return hit.y
    result={}
    for name,i in [('horizontal',0),('vertical',2)]:
        edge=np.zeros(3)
        edge[i]=.70*radius[i]
        result[name]=round(1000*((depth(center+edge)+depth(center-edge))*.5-depth(center)),4)
    return result


class Eye:
    def __init__(self,side,span,xyz,tris,colors,eye_weights):
        self.side=side
        self.names={}
        for key in ('sclera','iris','lids','lashes'):
            ids=bins(span[key])
            use=np.isin(tris,ids).all(axis=1)
            if not np.any(use):
                raise RuntimeError('Missing region '+key)
            self.names[key]=np.flatnonzero(use)
        self.iris=bins(span['iris'])
        palette=colors[self.names['iris']]
        pupil_mask=np.isin(palette,[0x08192B,0x133354])
        pupil_triangles=self.names['iris'][pupil_mask]
        if not len(pupil_triangles):
            raise ValueError('No dark pupil polygons found')
        self.pupil=np.unique(tris[pupil_triangles])
        self.white=bins(span['sclera'])
        self.regions={k:tris[ids].tolist() for k,ids in self.names.items()}
        self.triangles=tris[self.names['iris']]
        self.centroid=xyz[self.pupil].mean(axis=0)
        self.center=(xyz[self.white].min(axis=0)+xyz[self.white].max(axis=0))*.5
        self.types=np.zeros(len(tris)+1,dtype='i')
        for code,name in enumerate(('sclera','iris','lids','lashes'),1):
            self.types[self.names[name]]=code
        self.types[pupil_triangles]=5
        # Include all other face regions in the occlusion test. The windows
        # are intentionally larger than both the iris and white outlines.
        self.views={}
        self.oblique=65 if side=='Left' else -65
        for tilt in (0,-25,25,self.oblique):
            c,s=cos(radians(tilt)),sin(radians(tilt))
            direction=Vector((-s,c,0))
            step=.001
            origin=Vector(self.center)-.25*direction
            self.views[tilt]=(direction,[origin+Vector((c*i,s*i,j))*step
                                        for j in range(-44,45) for i in range(-44,45)])
        raw=xyz.tolist()
        lens=self.regions['iris']
        edges=Counter(tuple(sorted(pair)) for a,b,c in lens
                      for pair in ((a,b),(b,c),(c,a)))
        arcs=Counter(pair for a,b,c in lens for pair in ((a,b),(b,c),(c,a)))
        p,q,r=xyz[lens].transpose(1,0,2)-self.centroid
        volume=float(np.sum(p*np.cross(q,r))/6)*1e9
        self.geometry=dict(iris_triangles=len(lens),pupil_triangles=len(pupil_triangles),
            pigment_count=len(np.unique(palette)),iris_volume_mm3=round(volume,4) if all(v==2 for v in edges.values()) else None,
            eye_weight_min=round(float(eye_weights[self.iris].min()),5),
            eye_weight_max=round(float(eye_weights[self.iris].max()),5),
            iris_open_edges=sum(v==1 for v in edges.values()),
            iris_inconsistent_edges=sum(arcs[a,b]!=arcs[b,a] for a,b in edges),
            iris_nonmanifold_edges=sum(v>2 for v in edges.values()),
            iris_bow_mm=curvature(bvh(raw,lens),xyz[self.iris]),
            sclera_bow_mm=curvature(bvh(raw,self.regions['sclera']),xyz[self.white]))

    @staticmethod
    def gap_width(grid):
        # Across the central 9 mm of the eye, count non-eye samples between
        # the first visible iris or white and a visible lid or lash.
        mat=grid.reshape(89,89)[40:49]
        peak=0
        for row in mat:
            eye=np.flatnonzero(np.isin(row,[1,2,5]))
            if len(eye):
                for strip in (row[:eye[0]][::-1],row[eye[-1]+1:]):
                    lids=np.flatnonzero(np.isin(strip,[3,4]))
                    if len(lids):
                        peak=max(peak,int(lids[0]))
        return peak

    def inspect(self,xyz,raw,full,closed,profile):
        layers={name:bvh(raw,faces) for name,faces in self.regions.items()}
        lens,white=layers['iris'],layers['sclera']
        other_pairs=sum(self.types[j]==0 for _,j in lens.overlap(full))
        self_pairs=sum(i<j and not set(self.triangles[i]).intersection(self.triangles[j])
                       for i,j in lens.overlap(lens))
        iris_shift=(xyz[self.pupil].mean(axis=0)-self.centroid)*1000
        result=dict(side=self.side,closed=int(closed),
            shift_x_mm=round(float(iris_shift[0]),4), shift_z_mm=round(float(iris_shift[2]),4),
            shift_y_mm=round(float(iris_shift[1]),4),
            iris_white=len(lens.overlap(white)),iris_lids=len(lens.overlap(layers['lids'])),
            iris_lashes=len(lens.overlap(layers['lashes'])),
            white_lids=len(white.overlap(layers['lids'])),
            iris_other_face=int(other_pairs),iris_self=self_pairs,
            sampled_gap_mm=round(1000*min(white.find_nearest(raw[i])[3] for i in self.iris),4))
        visible=0
        angles=(0,-25,25,self.oblique) if closed or profile else (0,)
        result['profile_gap_samples']=0
        result['front_gap_samples']=0
        for tilt in angles:
            direction,origins=self.views[tilt]
            grid=np.fromiter(((idx if (idx:=full.ray_cast(ray,direction)[2]) is not None else -1)
                              for ray in origins),dtype='i',count=len(origins))
            regions=self.types[grid]
            if profile and not closed:
                gap=self.gap_width(regions)
                if tilt==0:
                    result['front_gap_samples']=gap
                elif tilt*self.oblique>0:
                    result['profile_gap_samples']=max(result['profile_gap_samples'],gap)
            if tilt==0:
                lashes=regions.reshape(89,89)[:,36:53]==4
                starts=lashes & ~np.vstack([np.zeros(17,dtype=bool),lashes[:-1]])
                result['double_lash_columns']=int((starts.sum(axis=0)>1).sum())
                result['visible_white']=int((regions==1).sum())
                result['visible_pupil']=int((regions==5).sum())
                regions[regions==5]=2
                result['visible_iris']=int((regions==2).sum())
                result['iris_beyond_white']=sum(white.ray_cast(origins[i],direction)[0] is None
                                                for i in np.flatnonzero(regions==2))
            visible=max(visible,int(((regions==1)|(regions==2)|(regions==5)).sum()))
        result['closed_leaks']=visible if closed else 0
        return result

def schedule():
    expressions=(None,'EXP_01_Smile','EXP_02_Laugh','EXP_03_Wink_R','EXP_04_Wink_L','EXP_05_Surprise',
                 'EXP_06_Worried','EXP_07_Thinking','EXP_08_Shy','EXP_09_Angry','EXP_10_Sad',
                 'EXP_11_Cry','EXP_12_Smug')
    for gaze in GAZES:
        for fx in expressions:
            for blink in ((0.,.5,1.) if fx else (0.,.25,.5,.75,1.)):
                yield gaze,blink,fx


def main():
    digest=sha256(SOURCE.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE),load_ui=False,use_scripts=False)
    face=bpy.data.objects['Face']
    rig=bpy.data.objects['Armature']
    rig.hide_set(False)
    face.data.calc_loop_triangles()
    xyz=vertices(face)
    spans=vertex_ranges(face,xyz)
    tris=np.array([t.vertices[:] for t in face.data.loop_triangles])
    colors=atlas_colours(face.data)
    eyes=[]
    for side in SIDES:
        group=face.vertex_groups[side+'Eye'].index
        weights=np.array([sum(g.weight for g in v.groups if g.group==group) for v in face.data.vertices])
        eyes.append(Eye(side,spans[side],xyz,tris,colors,weights))
    graph=bpy.context.evaluated_depsgraph_get()
    keys=face.data.shape_keys.key_blocks
    rows=[]
    faces=tris.tolist()
    for gaze,blink,fx in schedule():
        yaw,pitch=GAZES[gaze]
        transform=Matrix.Rotation(radians(yaw),3,'Z')@Matrix.Rotation(radians(-pitch),3,'X')
        for side in SIDES:
            name=side+'Eye'
            axes=rig.data.bones[name].matrix_local.to_3x3()
            rig.pose.bones[name].matrix_basis=(axes.inverted()@transform@axes).to_4x4()
        for key in list(keys)[1:]:
            key.value=0.
        keys['Blink'].value=blink
        if fx:
            keys[fx].value=1.
        bpy.context.view_layer.update()
        posed=vertices(face.evaluated_get(graph))
        raw=posed.tolist()
        full=bvh(raw,faces)
        for eye in eyes:
            closed=blink==1 or fx in ('EXP_02_Laugh','EXP_11_Cry',
                                      'EXP_03_Wink_R' if eye.side=='Right' else 'EXP_04_Wink_L')
            row=dict(gaze=gaze,blink=blink,fx=fx or 'neutral')
            row.update(eye.inspect(posed,raw,full,closed,not fx))
            rows.append(row)
    OUTPUT.mkdir(exist_ok=True)
    prefix='before' if REFERENCE else 'eyes'
    with (OUTPUT/(prefix+'.csv')).open('w',encoding='utf8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    checks=['iris_white','iris_lids','iris_lashes','white_lids','iris_self',
            'iris_other_face','iris_beyond_white','closed_leaks']
    stats={name:dict(peak=max(row[name] for row in rows),
                     affected_eye_samples=sum(row[name]>0 for row in rows)) for name in checks}
    diagnostics={name:max(row[name] for row in rows) for name in
                 ('front_gap_samples','profile_gap_samples','double_lash_columns')}
    geometry={e.side:e.geometry for e in eyes}
    open_rows=[r for r in rows if not r['closed']]
    movement=[r for r in rows if r['fx']=='neutral' and not r['blink'] and r['gaze']!='straight']
    def travel(axis):
        return [r['shift_'+('x' if axis==0 else 'z')+'_mm'] * (1 if d>0 else -1)
                for r in movement if (d:=GAZES[r['gaze']][axis])]
    h,v=travel(0),travel(1)
    minima=dict(visible_pupil=min(r['visible_pupil'] for r in open_rows),
                visible_white=min(r['visible_white'] for r in open_rows),
                iris_to_white_sample_mm=min(r['sampled_gap_mm'] for r in rows))
    solid=all(not g['iris_open_edges'] and not g['iris_nonmanifold_edges']
              and not g['iris_inconsistent_edges'] and g['iris_volume_mm3']>0
              and max(g['sclera_bow_mm'].values())<0 and min(g['iris_bow_mm'].values())>0
              and g['eye_weight_min']>0 for g in geometry.values())
    passed=solid and not any(s['peak'] for s in stats.values()) and min(h+v)>0 and min(minima.values())>0
    report=dict(blend_sha256=digest,poses=len(rows)//2,eye_samples=len(rows),passed=passed,
                geometry=geometry,checks=stats,minima=minima,diagnostic_peaks=diagnostics,
                closed_eye_samples=len(rows)-len(open_rows),gaze_yaw_pitch_deg=GAZES,
                pupil_travel_x_mm=[min(h),max(h)],pupil_travel_z_mm=[min(v),max(v)],
                scope='Actual skinned Face mesh; 9 gaze directions, 12 expressions plus neutral, '
                      '0/50/100% blink, plus 25/75% in neutral. Eye bones use armature Z yaw '
                      'after negative X pitch. Curvature uses front depth versus chords at 70% of '
                      'each half-extent. Gap is sampled from iris vertices to white triangles. '
                      'Front 89x89 rays at 1 mm spacing; full closures also inspected at +/-25 and ipsilateral 65 deg. '
                      'Leak means a white or iris ray hit during full closure. Beyond white means '
                      'a visible front iris sample without a white hit on the same ray. '
                      'Separate diagnostics count runs of non-eye samples between lid and white/iris on 9 central rows '
                      'with no FX at 0 deg and ipsilateral 25/65 deg, and front central columns with multiple lash runs. '
                      'Hair, material shading, continuous motion, and tracking are excluded.')

    (OUTPUT/(prefix+'.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(prefix,report,flush=True)
    if not REFERENCE and not passed:
        raise RuntimeError('Eye checks require review. See Proof/eyes/eyes.json')


if __name__=='__main__':
    main()
