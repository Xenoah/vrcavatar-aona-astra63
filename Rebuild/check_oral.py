"""Exercise the oral surface under additive FX and speech animation in Blender."""
from pathlib import Path
import sys, json
import bpy, numpy as np
from collections import Counter
from mathutils.bvhtree import BVHTree as Tree
root=Path.cwd()
sys.path.insert(0,str(root/'Rebuild'))
sys.path.insert(0,str(Path(__file__).parent))
from head import KEYS, build

class TestMesh:
    def __init__(self):
        self.verts=[]; self.faces=[]; self.shapes={}; self.colors=[]
    def v(self,v,w):
        self.verts.append(v)
        return len(self.verts)-1
    def f(self,f,c):
        self.faces.append(list(f))
        self.colors.append(c)

m=TestMesh()
build(m,TestMesh(),None)
# Validate both adjacency and orientation from crown to tongue tip.
boundary=m.faces[:m.oral['end'][1]]
edges=Counter((a,b) for face in boundary for a,b in zip(face,face[1:]+face[:1]))
seams=[(a,b) for (a,b),n in edges.items() if n!=1 or edges[b,a]!=1]
euler=m.oral['end'][0]-len(edges)//2+len(boundary)
print('skull topology',len(seams),'inconsistent edges, Euler',euler, seams[:4])
coords=np.asarray(m.verts)
delta={}
for name,changes in m.shapes.items():
    delta[name]=np.zeros_like(coords)
    for i,t in changes.items():
        delta[name][i]=t-coords[i]
me=bpy.data.meshes.new('Diagnostic')
me.from_pydata(coords.tolist(),[],m.faces)
me.calc_loop_triangles()
labels=['skin']*m.oral['end'][1]
for key,(v,f) in m.oral.items():
    labels[f:]=[key]*(len(labels)-f)
tr=[t for t in me.loop_triangles if t.polygon_index<len(labels) and all(coords[i][2]<1.43 for i in t.vertices)]
ids=[list(t.vertices[:]) for t in tr]
groups=[labels[t.polygon_index] for t in tr]
print(m.oral,len(tr),'oral region, face',len(me.loop_triangles))
def inspect(poses):
    vv=coords.copy()
    for k,v in poses.items():vv+=delta[k]*v
    tree=Tree.FromPolygons(vv.tolist(),ids,all_triangles=True)
    hits=[(i,j) for i,j in tree.overlap(tree) if i<j and not set(ids[i]).intersection(ids[j])]
    a,b,c=vv[indices].transpose(1,0,2)
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1)*500000
    return Counter('/'.join(sorted([groups[i],groups[j]])) for i,j in hits),hits,area.min()

indices=np.array(ids)
states=[{}]+[{k:1.} for k in list(KEYS[:15])+list(KEYS[23:])]
states.extend({e:1.,v:1.} for e in KEYS[23:] for v in KEYS[:15])
if '--sweep' in sys.argv:
    for e in [None,*KEYS[23:]]:
        for i,k in enumerate(KEYS[:15]):
            for f in (.25,.5,.75):
                d={k:1-f,KEYS[(i+1)%15]:f}
                if e:d[e]=1.
                states.append(d)
total=Counter()
examples={}
bad=0; min_area=1e8
for state in states:
    count,hits,area=inspect(state)
    if count:
        bad+=1
        total+=count
        for i,j in hits:
            pair='/'.join(sorted([groups[i],groups[j]]))
            examples.setdefault(pair,[i,j,state,ids[i],ids[j]])
    min_area=min(min_area,area)
print('cases',len(states),'failed',bad,'min_area_mm2',min_area,'hits',total)
for k,v in examples.items():print(k,v)
summary=dict(poses=len(states),failures=bad,triangle_pairs=dict(total),min_triangle_area_mm2=float(min_area),
             skull_inconsistent_edges=len(seams),skull_euler=euler,mouth_sections=m.oral,scope='Skull below 1.43 m (fully lower triangles), cheeks, lips, cavity, upper and lower dentition, tongue. No shared-vertex pairs. Facial targets on their own and with 15 speech poses. Sweep includes three interpolations per consecutive viseme pair with each expression and with neutral.')
out=root/'Proof'/'oral.json'
if '--sweep' in sys.argv:
    out.write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
    if seams or euler!=2 or bad or min_area<1e-8:raise RuntimeError('Check oral deformation')
