"""Exercise actual skinned layers at matched poses, with and without hem angles.
Run with Blender --factory-startup -b -t 2 --python Rebuild/check_coat.py.
This is a geometric envelope, independent of the SDK's time integrator.
"""
from pathlib import Path
import json,sys,bpy,numpy as np
from hashlib import sha256
from mathutils.bvhtree import BVHTree
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Rebuild'))
from coat_motion import stage, apply_pose,LIMIT
PROOF=ROOT/'Proof'
OUT=PROOF/'coat104'
OUT.mkdir(exist_ok=True)
file=PROOF/'Aona.blend'
bpy.ops.wm.open_mainfile(filepath=str(file),load_ui=False,use_scripts=False)
rig=bpy.data.objects['Armature']
rig.hide_set(False)
meta=json.loads((PROOF/'surfaces.json').read_bytes())
graph=bpy.context.evaluated_depsgraph_get()

def surface(name):
    obj=bpy.data.objects[name]
    obj.data.calc_loop_triangles()
    f=np.array([t.vertices[:] for t in obj.data.loop_triangles])
    labels=np.array(meta[name]['labels'])
    return obj,f,labels

def points(obj):
    g=obj.evaluated_get(graph)
    xyz=np.empty((len(obj.data.vertices),3),'f')
    g.data.vertices.foreach_get('co',xyz.ravel())
    m=np.array(g.matrix_world)
    return xyz@m[:3,:3].T+m[:3,3]

def bvh(p,t):
    return BVHTree.FromPolygons(p.tolist(),t.tolist(),all_triangles=True)

def normals(p,f):
    a,b,c=p[f].transpose(1,0,2)
    return np.cross(b-a,c-a)

def no_shared(pairs,a,b):
    return sum(not set(a[i]).intersection(b[j]) for i,j in pairs)

coat,ct,cl=surface('Coat')
body,bt,bl=surface('Body')
p0=np.array(meta['Coat']['verts'])
hem=p0[:,2]<.69
shell=ct[(cl[ct[:,0]]=='Shell') & (p0[ct][:,:,2].mean(axis=1)<1.04)]
sleeve=ct[cl[ct[:,0]]=='Sleeve']
low=ct[hem[ct].any(axis=1)]
assert len(low)>600 and len(shell)>500 and len(sleeve)>300
sample=np.flatnonzero(p0[:,2]<.57)
assert len(sample)>50
weights=meta['Coat']['weights']
dynamic=np.array([sum(w for k,w in row.items() if 'Coat' in k) for row in weights])
assert not dynamic[~hem].any()
sectors={}
for side,s in [('Left',1),('Right',-1)]:
    for panel,f in [('Front',-1),('Back',1)]:
        sectors[side+panel]=sample[(s*p0[sample,0]>0)&(f*p0[sample,1]>0)]
results=[]
events=[]
def inspect(frame,stress=None):
    apply_pose(rig,frame,False)
    p=points(coat)
    b=points(body)
    n=normals(p,low)
    inside=bvh(b,bt)
    ref=inside.overlap(bvh(p,ct))
    apply_pose(rig,frame,True,stress)
    q=points(coat)
    m=normals(q,low)
    pairs=inside.overlap(bvh(q,ct))
    base=bvh(q,shell)
    contacts=sum(i<j and not set(shell[i]).intersection(shell[j]) for i,j in base.overlap(base))
    arms=no_shared(bvh(q,sleeve).overlap(bvh(q,low)),sleeve,low)
    flips=np.flatnonzero((m*n).sum(axis=1)<=0)
    ratio=np.linalg.norm(m,axis=1)/np.maximum(1.e-14,np.linalg.norm(n,axis=1))
    delta=np.linalg.norm(q-p,axis=1)*1000
    row=dict(frame=frame,phase=stage(frame),limit_direction=stress,
        baseline_pairs=len(ref),body_pairs=len(pairs),sleeve_hem=arms,shell_self=contacts,
        reversed=len(flips),area_ratio=round(float(ratio.min()),5),
        min_area_mm2=round(float(np.linalg.norm(m,axis=1).min()*500000),7),
        above_mm=round(float(delta[~hem].max()),6),max_mm=round(float(delta.max()),5),
        sections_mm={name:round(float(delta[i].max()),5) for name,i in sectors.items()})
    if len(ref) or len(pairs) or arms or contacts or len(flips) or row['above_mm']>.001 or row['min_area_mm2']<1.e-8:
        events.append(dict(frame=frame,stress=stress,baseline=len(ref),hits=len(pairs),
             surfaces=dict(Counter(str(bl[bt[i,0]])+'/'+str(cl[ct[j,0]]) for i,j in pairs)),
             arms=arms,shell=contacts,flips=low[flips[:4]].tolist(),sample=[(i,j) for i,j in pairs[:3]]))
    results.append(row)

for i in range(138):
    inspect(i)
    if i%20==0:print('frames',i,'diagnostics',events[-1:],flush=True)
for i in (0,6,18,30,45,65,70,106,116,127,137):
    for stress in range(10):inspect(i,stress)
summary={k:max(r[k] for r in results) for k in ('baseline_pairs','body_pairs','sleeve_hem','shell_self','reversed','above_mm','max_mm')}
summary.update(min_area_ratio=min(r['area_ratio'] for r in results),min_area_mm2=min(r['min_area_mm2'] for r in results))
peaks={s:max(r['max_mm'] for r in results[:138] if r['phase']==s) for s in set(r['phase'] for r in results)}
rest=results[95]['max_mm']
passed=not events and rest<.001 and min(peaks.values())>0
report=dict(blend_sha256=sha256(file.read_bytes()).hexdigest(),samples=len(results),limit_degrees=LIMIT,
    dynamic_vertices=int((dynamic>0).sum()),weighted_range_z_m=p0[dynamic>0,2][[np.argmin(p0[dynamic>0,2]),np.argmax(p0[dynamic>0,2])]].tolist(),
    hem_share_max=round(float(dynamic.max()),5),summary=summary,scripted_peaks_mm=peaks,rest_mm=rest,
    scope='No client physics. 138 scripted frames including sit and crouch plus ten directions at 11 poses. '
          'Full Body vs Coat, sleeve vs hem and non-adjacent lower shell intersections. Normal flips compare '
          'all hem triangles under motion to the same pose without secondary rotations. Separate pieces '
          'of trim meet the fabric by design. Return is the scripted recovery at frame 95.',
    passed=passed,diagnostics=events,results=results)
(OUT/'coat.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n',encoding='utf8')
print(summary,peaks,rest,len(events),events[:2],flush=True)
if not passed:raise RuntimeError('Review garment diagnostics')
