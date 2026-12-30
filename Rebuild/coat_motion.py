"""Deterministic 24 Hz garment skinning probe. No PhysBone solver is emulated."""
from math import sin,cos,radians,pi,tau,exp
from mathutils import Matrix,Vector
import bpy

LIMIT=6.0

def stage(frame):
    return ('walk' if frame<24 else 'stop' if frame<40 else 'turn' if frame<60
            else 'jump' if frame<80 else 'settle' if frame<96 else 'crouch' if frame<117 else 'sit')

def apply_pose(rig,frame,enabled=True,stress=None):
    """Bend joints in the standing frame. Keep the stock leg and coat parenting."""
    mode=stage(frame)
    bones=rig.pose.bones
    rest=rig.data.bones
    rot=lambda a,deg:Matrix.Rotation(radians(deg),3,a)
    def turn(name,m):
        b=rest[name].matrix_local.to_3x3()
        bones[name].matrix_basis=(b.inverted()@m@b).to_4x4()
    for bone in bones:bone.matrix_basis=Matrix.Identity(4)
    t=frame/24.
    lean=yaw=drop=flex=0.
    spin=0.
    if mode=='walk':
        lean=2+1.25*cos(2*tau*t)
        yaw=3*sin(tau*t)
        drop=.009*sin(2*tau*t)
    elif mode=='stop':
        lean=3.25*max(0.,1-(frame-24)/7)
    elif mode=='turn':
        u=(frame-40)/20.
        spin=30*sin(pi*u)**2
        yaw=6*sin(tau*u)
    elif mode=='jump':
        u=(frame-60)/20.
        flex=sin(pi*min(1.,u/.3))**2+.78*sin(pi*max(0.,(u-.70)/.30))**2
        drop=.065*max(0.,1-((u-.5)/.24)**2)-.037*flex
        lean=7*flex
    elif mode in ('sit','crouch'):
        flex=sin(.5*pi*(frame-(96 if mode=='crouch' else 117))/20)**2
        lean=(13 if mode=='crouch' else 4)*flex
    turn('Hips',rot('Z',spin))
    turn('Spine',rot('X',lean*.4))
    turn('Chest',rot('Z',yaw)@rot('X',lean*.6))
    for n,s in [('Left',1),('Right',-1)]:
        hip=knee=arm=0.
        elbow=12.
        if mode in ('walk','stop'):
            weight=1. if mode=='walk' else max(0.,1.-(frame-24)/7.)
            a=tau*min(1.,t)
            swing=sin(a)*s
            recovery=max(0,s*cos(a))**2
            hip=(4+17*swing+11*recovery)*weight
            knee=(7+36*recovery)*weight
            arm=-15*swing*weight
            elbow+=(7+5*swing)*weight
        elif mode=='turn':
            hip=knee=max(0.,s*sin(tau*u))*9.
            arm=8*sin(tau*u)*s
        elif mode=='jump':
            hip=21*flex+7*max(0.,drop/.065)
            knee=37*flex+14*max(0.,drop/.065)
            arm=16*sin(tau*u)
        elif mode in ('crouch','sit'):
            hip=(57 if mode=='crouch' else 87.8)*flex
            knee=(87 if mode=='crouch' else 83.3)*flex
            arm=(27 if mode=='crouch' else 14)*flex
            elbow+= (30 if mode=='crouch' else 70)*flex
        turn(n+'UpperLeg',rot('X',-hip))
        turn(n+'LowerLeg',rot('X',knee))
        turn(n+'Foot',rot('X',hip-knee))
        out=radians(15)
        d=Vector((s*sin(out),0,-cos(out)))
        down=(rest[n+'LowerArm'].head_local-rest[n+'UpperArm'].head_local).rotation_difference(d).to_matrix()
        turn(n+'UpperArm',rot('X',-arm)@down)
        turn(n+'LowerArm',down.inverted()@rot('X',-elbow)@down)
        if not enabled:continue
        for region,f in [('Front',-1),('Back',1)]:
            for j in (1,2):
                # Discrete offsets deliberately lag behind the parent leg.
                # The endpoint taper makes the second link slightly softer.
                ph=frame-(j-1)*1.35
                if stress is not None:
                    a,b=[(1,0),(-1,0),(0,1),(0,-1),(-f,0),(f,0),(0,s),(0,-s),(-.7071*f,.7071*s),(.7071*f,-.7071*s)][stress]
                elif mode=='walk':
                    a=s*.86*cos(tau*ph/24)+.08*f
                    b=-.22*s*sin(tau*ph/12)
                elif mode=='stop':
                    q=max(0.,ph-24)
                    a=(s*.86+.08*f)*exp(-q/4.0)*cos(q*.63)
                    b=.12*s*exp(-q/4.0)*sin(q*.63)
                elif mode=='turn':
                    q=max(0.,ph-40)/20.
                    a=-.61*s*sin(tau*q)
                    b=-.69*f*sin(tau*q)
                elif mode=='jump':
                    q=max(0.,ph-60)/20.
                    a=f*(.48*sin(2*tau*q)+.40*sin(pi*q)**2)
                    b=-.35*s*sin(2*tau*q)
                elif mode=='settle':
                    q=max(0.,ph-80)
                    a=f*.5*exp(-q/3.7)*sin(q*.61) if frame<94 else 0.
                    b=-s*a*.35
                else:
                    a=f*.4*sin(pi*flex)
                    b=-s*.24*flex
                mag=LIMIT/(max(1.,(a*a+b*b)**.5))
                angle=mag*(a*a+b*b)**.5
                m=rot(Vector((a,b,0)).normalized(),angle) if angle>1e-7 else Matrix.Identity(3)
                turn(n+'Coat'+region+str(j),m)
    bpy.context.view_layer.update()
    if mode in ('sit','crouch'):
        delta=rest['LeftFoot'].head_local-bones['LeftFoot'].head
    else:delta=Vector((0,0,drop))
    root=bones['Hips']
    matrix=root.matrix.copy()
    matrix.translation+=delta
    root.matrix=matrix
    bpy.context.view_layer.update()
