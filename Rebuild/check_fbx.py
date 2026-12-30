"""Check the generated FBX against the saved Blender bind pose, including all facial targets.

Run from the project root after main.py. This comparison measures a local
Blender FBX round trip and is independent of the Unity importer.
"""
import bpy
from pathlib import Path
import numpy as np
import json
from hashlib import sha256
P=Path(__file__).resolve().parents[1]/'Proof'
(P/'profile103').mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(P/'Aona.blend'),load_ui=False,use_scripts=False)
def capture():
    R=next(o for o in bpy.context.scene.objects if o.type=='ARMATURE')
    joints={b.name:[list(R.matrix_world @ b.head_local),b.parent.name if b.parent else ''] for b in R.data.bones}
    parts={}
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH':continue
        me=obj.data
        me.calc_loop_triangles()
        coords=np.array([obj.matrix_world@v.co for v in me.vertices])
        keys={b.name:np.array([obj.matrix_world@v.co for v in b.data]) for b in me.shape_keys.key_blocks[1:]} if me.shape_keys else {}
        weights=np.zeros((len(coords),len(joints)))
        names=sorted(joints)
        for v in me.vertices:
            for g in v.groups:
                weights[v.index,names.index(obj.vertex_groups[g.group].name)]=g.weight
        parts[obj.name]=(coords,len(me.loop_triangles),keys,weights)
    return parts,joints
src,bones=capture()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(P/'Xenoah.fbx'),use_prepost_rot=True)
dst,b2=capture()
assert set(bones)==set(b2) and len(bones)==71 and set(src)==set(dst)
assert all(bones[k][1]==b2[k][1] for k in bones)
def error_mm(a,b):return round(float(np.max(np.linalg.norm(np.array(a)-np.array(b),axis=-1)))*1000,6)
e=max(error_mm(a[0],b2[k][0]) for k,a in bones.items())
report={'fbx_sha256':sha256((P/'Xenoah.fbx').read_bytes()).hexdigest(),'bones':len(bones),'max_joint_mm':e,'surfaces':{}}
print(len(bones),'bone drift',e)
for name,(a,t,keys,w) in src.items():
    v,T,shape,weights=dst[name]
    assert len(a)==len(v) and t==T and list(keys)==list(shape),(name,len(a),len(v),t,T,list(keys),list(shape))
    n=error_mm(a,v)
    d=max([error_mm(data,shape[k]) for k,data in keys.items()]+[0])
    drift=round(float(np.max(abs(w-weights))),9)
    report['surfaces'][name]=dict(verts=len(a),triangles=t,shapes=len(keys),vertex_mm=n,shape_mm=d,weight_error=drift)
    print(name,report['surfaces'][name],flush=True)
    assert max(n,d)<.02 and drift<2e-5
assert e<.02 and sum(k['triangles'] for k in report['surfaces'].values())<70000
(P/'profile103/fbx-roundtrip.json').write_text(json.dumps(report,indent=2)+'\n')
