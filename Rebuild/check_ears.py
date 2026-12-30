"""Check both ears, the temporal attachments and hair contact in the saved model."""
from pathlib import Path
import bpy, json, sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from collections import Counter
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'Rebuild'))
from oral import skull
class Topology:
    def __init__(self):
        self.verts=[];self.faces=[];self.shapes={}
    def v(self,v,w):
        self.verts.append(v)
        return len(self.verts)-1
    def f(self,f,c):
        self.faces.append(tuple(f))
from head import KEYS
m=Topology()
m.shapes={k:{} for k in KEYS}
skull(m)
face=bpy.data.objects['Face']
hair=bpy.data.objects['Hair']
for ob in (face,hair):
    ob.data.calc_loop_triangles()
coords=[v.co.copy() for v in face.data.vertices]
assert max((p-Vector(q)).length for p,q in zip(coords,m.verts))<1e-6
def tree(p,f):
    return BVHTree.FromPolygons(p,f,all_triangles=True)
hair_tree=tree([v.co for v in hair.data.vertices],[t.vertices[:] for t in hair.data.loop_triangles])
skin=tree(coords,[t.vertices[:] for t in face.data.loop_triangles])
report={}
mirrors=[]
for info in m.ears:
    lo,hi=info['start'],info['end']
    faces=[tuple(t.vertices) for t in face.data.loop_triangles if lo<=t.polygon_index<hi]
    ear=tree(coords,faces)
    vertices=sorted(set(i for tri in faces for i in tri))
    pts=[coords[i] for i in vertices]
    mirrors.append([coords[i] for i in info["root"]+sorted(set(vertices)-set(info["root"]))])
    distance=min(hair_tree.find_nearest(p)[3] for p in pts)
    hits=ear.overlap(hair_tree)
    stray=[(i,j) for i,j in ear.overlap(skin) if not set(faces[i]).intersection(face.data.loop_triangles[j].vertices)]
    joint={face.vertex_groups[g.group].name for i in vertices for g in face.data.vertices[i].groups if g.weight>0}
    seam=Counter(tuple(sorted((i,j))) for f in m.faces for i,j in zip(f,f[1:]+f[:1]))
    rim=info['root']
    assert all(seam[tuple(sorted(pair))]==2 for pair in zip(rim,rim[1:]+rim[:1]))
    center=coords[info['center']]
    roll=[coords[i] for i in info['roll']]
    normal=Vector((.9*info['side'],-.44,0))
    relief=max((p-center).dot(normal) for p in roll)
    row=dict(joint=sorted(joint),triangles=len(faces),shared_edges=len(rim),height_mm=round(1000*(max(p.z for p in pts)-min(p.z for p in pts)),3),
             helix_to_concha_projection_mm=round(1000*relief,3),hair_intersections=len(hits),
             skin_or_self_nonadjacent=len(stray),sampled_hair_clearance_mm=round(1000*distance,3))
    report['left' if info['side']>0 else 'right']=row
    print(row,flush=True)
    if hits or stray:
        print('Examples',[(i,tuple(round(v*1000,2) for v in coords[faces[i][0]]))for i,j in (hits+stray)[:8]])
err=max((Vector((-p.x,p.y,p.z))-q).length for p,q in zip(*mirrors))
report['mirror_vertex_residual_mm']=round(err*1000,6)
report['scope']='Rest mesh; exact shared root edges, non-adjacent triangle pairs and nearest hair surface at ear vertices. Hair rig sweep is a separate test.'
(root/'Proof'/'ears.json').write_text(json.dumps(report,indent=2)+'\n')
assert err<1e-6
assert all(not row['hair_intersections'] and not row['skin_or_self_nonadjacent'] and row['joint']==['Head'] for row in [report['left'],report['right']])
