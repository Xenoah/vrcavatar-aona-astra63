"""Orthographic review cameras and pointing gesture, only applied after saving bind file."""
import bpy, math
from mathutils import Matrix, Vector
def point(rig):
    rig.hide_set(False)
    p=rig.pose.bones
    def orient(k,rot):
        bone=p[k]
        bpy.context.view_layer.update()
        m=rot.to_4x4()@bone.bone.matrix_local
        m.translation=bone.head
        bone.matrix=m
        bpy.context.view_layer.update()
    def aim(k,d):
        orient(k,(p[k].bone.tail_local-p[k].bone.head_local).rotation_difference(Vector(d)).to_matrix())
    def rot(k,a):return Matrix.Rotation(math.radians(a),3,k)
    for n,s in [('Left',1),('Right',-1)]:
        arm=n+'UpperArm';fore=n+'LowerArm';hand=n+'Hand'
        aim(arm,(.115,-.058,-.223) if s>0 else (-.153,-.054,-.203))
        aim(fore,(.025,-.152,.172)if s>0 else(.052,-.153,-.154))
        # Palm plane, index side and curled fingers
        if s>0:
            orient(hand,rot('Z',-18)@rot('Y',-83)@rot('X',-113))
            for j,name in enumerate(['Middle','Ring','Little']):
                for i,k in enumerate(['Proximal','Intermediate','Distal']):
                    b=p[n+name+k]
                    bpy.context.view_layer.update()
                    v=b.matrix.to_3x3()@b.bone.matrix_local.to_3x3().inverted()
                    orient(b.name,v@rot('Y',[47+j*5,66,41][i]))
        else:
            orient(hand,rot('Z',163)@rot('Y',-14)@rot('X',-91))
    aim('RightUpperLeg',(-.06,-.017,-.385))
    aim('RightLowerLeg',(-.039,.015,-.357))
    aim('LeftUpperLeg',(.011,-.013,-.385))
    aim('LeftLowerLeg',(.023,.013,-.357))
    for n in ['Left','Right']:orient(n+'Foot',rot('Z',12 if n=='Left' else -7))
    rig.hide_set(True)
def render(rig,proof,preview=False):
    sc=bpy.context.scene
    sc.render.use_stamp_filename=False
    sc.render.use_stamp_date=False
    sh=sc.display.shading;sh.light='FLAT'
    sc.display.render_aa='8'
    f=bpy.data.objects['Face'].data.shape_keys
    if f:f.key_blocks['EXP_01_Smile'].value=1
    cam=bpy.data.cameras.new('Orthographic')
    cam.type='ORTHO'
    o=bpy.data.objects.new('Ortho',cam)
    bpy.context.collection.objects.link(o)
    sc.camera=o
    def shot(tag,angle,rw,rh,span,at=(0,0,.832)):
        sc.render.resolution_x=rw;sc.render.resolution_y=rh
        a=math.radians(angle)
        o.location=Vector(at)+Vector((math.sin(a)*4,-math.cos(a)*4,0))
        o.rotation_euler=(Vector(at)-o.location).to_track_quat('-Z','Y').to_euler()
        cam.ortho_scale=span
        sc.render.filepath=str(proof/(tag+'.png'))
        bpy.ops.render.render(write_still=True)
    if preview:
        shot('Early-T',0,890,900,1.8)
        point(rig)
        shot('Early-Aona',-14,680,1024,1.75)
        return
    shot('Aona-front',0,1440,1440,1.78)
    shot('Aona-side',-90,660,1440,1.78)
    shot('Aona-back',180,1440,1440,1.78)
    point(rig)
    shot('Aona-comparison',-14,1024,1536,1.742)
    shot('Aona-smile',-12,1080,1080,.546,(0,-.03,1.433))
