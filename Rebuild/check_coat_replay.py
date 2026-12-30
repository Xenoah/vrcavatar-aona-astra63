"""Inspect Unity's recorded, posed Body and Coat triangles using Blender BVHs.
First run AonaCoatPlayQA.Run and AonaCoatReplay.Run from the project root.
The local geometry cache is not needed to use the avatar.
"""
from pathlib import Path
from hashlib import sha256
import json,csv
import numpy as np
from mathutils.bvhtree import BVHTree

out=Path(__file__).resolve().parents[1]/'Proof'/'coat104'
def i32():
    return int.from_bytes(cache.read(4),'little')
def surface():
    n,t=i32(),i32()
    assert 5000<n<50000 and 5000<t<30000
    ix=np.fromfile(cache,dtype='<i4',count=t*3).reshape(-1,3)
    assert ix.min()>=0 and ix.max()<n
    return n,ix
def coords(n):
    p=np.fromfile(cache,dtype='<f4',count=n*3).reshape(n,3)
    assert np.isfinite(p).all()
    return p.astype('d')
def tree(p,t):
    return BVHTree.FromPolygons(p.tolist(),t.tolist(),all_triangles=True)
def normals(p,t):
    a,b,c=p[t].transpose(1,0,2)
    return np.cross(b-a,c-a)
def h(name):return sha256((out/name).read_bytes()).hexdigest()

with (out/'play.csv').open(encoding='utf-8-sig') as fp:
    rows=list(csv.DictReader(fp))
assert len(rows)==1920 and len(set(row['frame'] for row in rows))==480
checks=[]
with (out/'surfaces.bin').open('rb') as cache:
    assert cache.read(4)==b'ACS1' and i32()==480
    nb,b=surface()
    nc,c=surface()
    assert len(b)==18658 and len(c)==18976
    for frame in range(480):
        assert i32()==frame
        body,base,live=coords(nb),coords(nc),coords(nc)
        inside=tree(body,b)
        ref=inside.overlap(tree(base,c))
        hit=inside.overlap(tree(live,c))
        a,d=normals(base,c),normals(live,c)
        area=np.linalg.norm(d,axis=1)
        dot=np.sum(a*d,axis=1)
        move=np.linalg.norm(live-base,axis=1)*1000
        checks.append(dict(frame=frame,phase=rows[4*frame]['phase'],static=len(ref),driven=len(hit),
             flips=int((dot<=0).sum()),min_area_mm2=round(float(area.min()*500000),7),
             min_area_ratio=round(float((area/np.maximum(np.linalg.norm(a,axis=1),1e-15)).min()),6),
             peak_mm=round(float(move.max()),5),examples=[list(pair) for pair in hit[:2]]))
        if frame%60==0:print(checks[-1],flush=True)
    assert not cache.read(1)
phases={}
for name in ('walk','stop','jump','turn','settle'):
    series=[r for r in checks if r['phase']==name]
    phases[name]=dict(samples=len(series),peak_mm=max(r['peak_mm'] for r in series),
         max_body_pairs=max(r['driven'] for r in series),max_flips=max(r['flips'] for r in series))
summary=dict(samples=len(checks),body_triangles=len(b),coat_triangles=len(c),
    peak_mm=max(r['peak_mm'] for r in checks),final_mm=checks[-1]['peak_mm'],
    min_area_mm2=min(r['min_area_mm2'] for r in checks),min_ratio=min(r['min_area_ratio'] for r in checks),
    static_pairs=sum(r['static'] for r in checks),driven_pairs=sum(r['driven'] for r in checks),
    reversed=sum(r['flips'] for r in checks))
passed=not any(summary[k] for k in ('static_pairs','driven_pairs','reversed')) and summary['final_mm']<.01 and summary['min_area_mm2']>0
print(summary,phases)
report=dict(scope='SDK Play Mode local joint rotations replayed on Unity skinned meshes. Blender BVH '
                  'checks all baked Body vs Coat triangles. Normal reversals measured relative to matching '
                  'undriven pose. Discrete samples only. No client, network, tracking or other avatars.',
            play_sha256=h('play.csv'),phases=phases,summary=summary,passed=passed,results=checks)
(out/'replay-check.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
if not passed:raise RuntimeError('Review contacts in replay-check.json')
