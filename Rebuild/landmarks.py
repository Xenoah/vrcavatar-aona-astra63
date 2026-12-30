"""Check a saved Blender master against drawing landmarks. Does not edit any pixels."""
import bpy,json,sys
from pathlib import Path
import numpy as np
from mathutils import Vector
proof=Path(__file__).resolve().parents[1]/'Proof'
rig=bpy.data.objects['Armature']
obj={k:bpy.data.objects[k]for k in ('Hair','Face','Coat','Body')}
raw=json.loads((proof/'surfaces.json').read_text())
pal=json.loads((proof/'palette.json').read_text())
index=pal['176b65']
atlas=bpy.data.images['Xenoah_Atlas']
i=4*((index%16)*64+32+1024*((index//16)*64+32))
rgb=[round(atlas.pixels[i+k]*255) for k in range(3)]
assert rgb==[23,107,101],rgb
assert len(rig.data.bones)==71
top=max(v.co.z for v in obj['Hair'].data.vertices)
bottom=min(v.co.z for v in obj['Body'].data.vertices)
height=top-bottom
names={'head':(359,min(v.co.z for v in obj['Face'].data.vertices)),
       'eyes':(224,rig.data.bones['LeftEye'].head_local.z),
       'belt':(684,.922),
       'hem':(1037,min(v.co.z for v in obj['Coat'].data.vertices)),
       'trouser':(1421,min(v[2]for v,l in zip(raw['Body']['verts'],raw['Body']['labels']) if l=='Trouser'))}
out={'height_m':height,'shirt_srgb':rgb,'crown_m':top,'soles_m':bottom,'landmarks':{},'meshes':{}}
# Source concept y values with endpoints hand identified, boots vary L/R.
for k,(y,z) in names.items():
    ref=(y-31)/(1518-31);fit=(top-z)/height
    out['landmarks'][k]=dict(reference_y=y,z_m=z,source_pct=ref*100,model_pct=fit*100,delta_pp=(fit-ref)*100)
for name,o in obj.items():
    m=o.data
    assert all(0<len(v.groups)<=4 for v in m.vertices)
    err=max(abs(sum(g.weight for g in v.groups)-1) for v in m.vertices)
    assert err<1e-5
    assert not m.shape_keys or all(k.value==0 for k in list(m.shape_keys.key_blocks)[1:])
    t=np.asarray([p.vertices[:]for p in m.loop_triangles])
    verts=np.asarray([v.co[:]for v in m.vertices])
    a,b,c=verts[t].transpose(1,0,2)
    area=np.linalg.norm(np.cross(b-a,c-a),axis=1)/2
    labelled=(name in raw)
    region=[]
    if labelled:
        mask={'Body':['Shirt'],'Coat':['Shell']}[name]
        labels=np.asarray(raw[name]['labels'])
        region=[p for p in m.polygons if labels[p.vertices[0]]in mask]
    out['meshes'][name]=dict(vertices=len(verts),triangles=len(t),quads=sum(len(p.vertices)==4 for p in m.polygons),faces=len(m.polygons),
        area_below_1e_12=int((area<1e-12).sum()),zero_area=int((area==0).sum()),max_weight_error=err,panel_faces=len(region),
        panel_quads=sum(len(p.vertices)==4 for p in region))
assert all(m['zero_area']==0 for m in out['meshes'].values()),out['meshes']
(proof/'landmarks.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=1))
