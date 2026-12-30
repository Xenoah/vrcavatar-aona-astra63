"""Build from the immutable release FBX. Run from project root, see README."""
from pathlib import Path
import bpy, math, numpy as np, sys, json, subprocess, os
from mathutils import Vector, Matrix
root=Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0,str(root/'Rebuild'))
import dress
proof=root/'Proof'
proof.mkdir(exist_ok=True)
original=proof/'v1.fbx'
src='Assets/Xenoah_PC_Ready/Xenoah.fbx'
if not original.exists():
    original.write_bytes(subprocess.check_output(['git','show','v1.0.0:'+src]))
assert subprocess.check_output(['git','hash-object',str(original)])==subprocess.check_output(['git','rev-parse','v1.0.0:'+src])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(original),use_prepost_rot=True)
rig=bpy.data.objects['Armature']
old=bpy.data.objects['Body']
keys=list(bpy.data.objects['Face'].data.shape_keys.key_blocks.keys())[1:]
palette={}
class Mesh:
    def __init__(self,name):
        self.name=name
        self.verts=[];self.faces=[];self.weights=[];self.labels=[];self.colors=[];self.shapes={}
        self.label=name
    def v(self,p,w):
        w={w:1.} if isinstance(w,str) else {k:float(v) for k,v in w.items() if v>.0001}
        assert 0<len(w)<=4 and all(k in rig.data.bones for k in w),w
        d=sum(w.values())
        self.weights.append({k:v/d for k,v in w.items()})
        self.labels.append(self.label);self.verts.append(tuple(map(float,p)))
        return len(self.verts)-1
    def f(self,face,col):
        assert len(set(face))==len(face) and len(face)>=3
        self.faces.append(tuple(face))
        col=col.strip('#').lower()
        self.colors.append(palette.setdefault(col,len(palette)))
    def write(self,mat):
        me=bpy.data.meshes.new(self.name+' | Refit')
        me.from_pydata(self.verts,[],self.faces,shade_flat=False)
        me.update()
        assert not me.validate(),self.name
        t=np.array([tri.vertices[:]for tri in me.loop_triangles])
        a,b,c=np.asarray(self.verts,dtype=np.float32)[t].transpose(1,0,2)
        assert np.all(np.linalg.norm(np.cross(b-a,c-a),axis=1)>0),self.name+' degenerate triangles'
        obj=bpy.data.objects.new(self.name,me)
        bpy.context.collection.objects.link(obj)
        obj.parent=rig
        mod=obj.modifiers.new('Armature','ARMATURE')
        mod.object=rig
        used={k for w in self.weights for k in w}
        groups={b.name:obj.vertex_groups.new(name=b.name) for b in rig.data.bones if b.name in used}
        grouped={}
        for i,w in enumerate(self.weights):
            for k,x in w.items():grouped.setdefault((k,x),[]).append(i)
        for (k,x),indices in grouped.items():groups[k].add(indices,x,'REPLACE')
        if self.shapes:
            obj.shape_key_add(name='Basis')
            for name,delta in self.shapes.items():
                key=obj.shape_key_add(name=name,from_mix=False)
                key.value=0
                arr=np.asarray(self.verts,dtype=np.float32)
                for i,p in delta.items():arr[i]=p
                key.data.foreach_set('co',arr.ravel())
        me.materials.append(mat)
        uv=me.uv_layers.new(name='Atlas')
        # Populate a single contiguous UV buffer, preserving the palette
        # rectangle for every corner without costly per-loop RNA updates.
        corners=np.empty((len(me.loops),2),dtype=np.float32)
        cursor=0
        for face,c in zip(self.faces,self.colors):
            for idx in face:
                x,y,z=self.verts[idx]
                corners[cursor]=((c%16+.5+.16*x+.057*y)/16,(c//16+.5+.14*(z-.83)+.04*y)/16)
                cursor+=1
        uv.data.foreach_set('uv',corners.ravel())
        print(self.name,len(me.vertices),len(me.polygons),len(me.loop_triangles),len(self.shapes),flush=True)
        return obj

preview='--draft' in sys.argv
import head, coat_sway
bpy.context.view_layer.objects.active=rig
bpy.ops.object.mode_set(mode='EDIT')
ed=rig.data.edit_bones
for b in ed:b.use_connect=False
for b in ed:
    if b.head.z>1.27 and (abs(b.head.x)>.11 or 'Shoulder' in b.name):
        b.translate(Vector((0,0,-.053)))
for k,a,b in [('Spine',.945,1.092),('Chest',1.092,1.266),('Neck',1.266,1.358),('Head',1.358,1.535)]:
    ed[k].head.z=a;ed[k].tail.z=b
for s,n in [(1,'Left'),(-1,'Right')]:
    ed[n+'Shoulder'].head=(s*.035,.002,1.261)
    ed[n+'UpperArm'].head=(s*.1805,0,1.2555)
    ed[n+'Shoulder'].tail=ed[n+'UpperArm'].head
    for k,a,b in [('UpperLeg',(.086,.002,.847),(.094,-.013,.454)),('LowerLeg',(.094,-.013,.454),(.101,0,.097))]:
        ed[n+k].head=(a[0]*s,*a[1:]);ed[n+k].tail=(b[0]*s,*b[1:])
if hasattr(head,'bones'):
    for k,(a,b) in head.bones().items():ed[k].head=a;ed[k].tail=b
# Retain the stock thigh children and the Humanoid's leg hierarchy.
for name,(parent,base,end) in coat_sway.bones().items():
    b=ed[name]
    assert b.parent.name==parent
    b.head,b.tail=base,end
    b.roll=0.
bpy.ops.object.mode_set(mode='OBJECT')
face,hair,body,coat=[Mesh(k) for k in ['Face','Hair','Body','Coat']]
dress.build(body,coat,old)
from dressform import fit
for garment in body,coat:fit(garment)
coat_sway.apply(coat)
(proof/'surfaces.json').write_text(json.dumps({m.name:{k:getattr(m,k) for k in ['verts','faces','weights','labels']} for m in [body,coat]}))
for o in list(bpy.context.scene.objects):
    if o!=rig:bpy.data.objects.remove(o,do_unlink=True)
head.build(face,hair,rig)
assert list(face.shapes)==keys,(list(face.shapes),keys)

for mat in list(bpy.data.materials):bpy.data.materials.remove(mat,do_unlink=True)
assert len(palette)<=256,len(palette)
mat=bpy.data.materials.new('Xenoah • Atelier')
mat.use_nodes=True
node=mat.node_tree.nodes.new('ShaderNodeTexImage')
node.location=(-620,285)
img=bpy.data.images.new('Xenoah_Atlas',1024,1024,alpha=False)
rgba=np.ones((16,16,4),np.float32)
for col,i in palette.items():rgba[i//16,i%16,:3]=np.array(list(bytes.fromhex(col)))/255
img.pixels.foreach_set(rgba.repeat(64,0).repeat(64,1).ravel())
img.filepath_raw=str(proof/'Xenoah_Atlas.png');img.file_format='PNG';img.save()
(proof/'palette.json').write_text(json.dumps(palette,indent=2))
node.image=img;mat.node_tree.nodes.active=node
bs=mat.node_tree.nodes.get('Principled BSDF')
mat.node_tree.links.new(node.outputs[0],bs.inputs['Base Color'])
objs=[m.write(mat) for m in (hair,face,coat,body)]
bpy.context.view_layer.update()
stats={'bones':len(rig.data.bones),'palette':len(palette),'meshes':{m.name:dict(v=len(m.verts),f=len(m.faces),quads=sum(len(f)==4 for f in m.faces),triangles=sum(len(f)-2 for f in m.faces),max_weights=max(map(len,m.weights)),keys=list(m.shapes)) for m in [hair,face,coat,body]}}
(proof/'metrics.json').write_text(json.dumps(stats,indent=2))
print('Triangles',sum(m['triangles'] for m in stats['meshes'].values()),'colors',len(palette))
if not preview:
    # Only Unity's existing material carries the texture. Do not serialize file-system paths.
    node.image=None
    bpy.ops.export_scene.fbx(filepath=str(proof/'Xenoah.fbx'),object_types={'ARMATURE','MESH'},apply_scale_options='FBX_SCALE_ALL',use_mesh_modifiers=False,mesh_smooth_type='FACE',add_leaf_bones=False,bake_anim=False,path_mode='STRIP',axis_forward='-Z',axis_up='Y')
    node.image=img
img.pack()
img.filepath_raw='//Xenoah_Atlas.png'
sc=bpy.context.scene
sc.view_settings.view_transform='Standard'
sc.render.engine='BLENDER_WORKBENCH'
sh=sc.display.shading
sh.light='STUDIO';sh.color_type='TEXTURE';sh.show_specular_highlight=False
sh.show_object_outline=True;sh.object_outline_color=(.015,.024,.043)
sc.world=bpy.data.worlds.new('Porcelain');sc.world.color=(.74,.815,.91)
sc.render.film_transparent=False
sc.render.image_settings.color_mode='RGB'
sc.render.image_settings.compression=60
sc.render.dither_intensity=0.0
sc.render.resolution_percentage=100
sc.display.render_aa='8'
rig.hide_render=True
rig.hide_set(True)
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        v=area.spaces.active
        v.overlay.show_overlays=False;v.shading.color_type='TEXTURE'
        v.region_3d.view_location=(0,0,.833);v.region_3d.view_distance=2.0
        v.region_3d.view_rotation=(.7071068,.7071068,0,0);v.region_3d.view_perspective='ORTHO'
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(proof/'Aona.blend'))
if '--render' in sys.argv:
    import portrait
    portrait.render(rig,proof,preview)
