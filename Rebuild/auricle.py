"""Auricle sections in concept coordinates. Both ears share the cranial skin."""
from math import exp, cos, sin, tau
from head import SKIN, world, grid, sample, sat, profile

# Posterior edge, downward to lobule, anterior notch, and superior helix.
OUTLINE=[(18,0),(16,10),(11,19),(6,27),(-1,30),(-8,28),(-12,21),(-12,11),
         (-15,0),(-17,-10),(-14,-21),(-7,-28),(2,-31),(12,-29),(18,-22),(20,-12)]

def section(i,r):
    path=OUTLINE[-1:]+OUTLINE+OUTLINE[:2]
    u,v=sample(path,(i/2+1)/(len(path)-1))
    return -4+r*(u+4),3+r*(v-3)

def relief(u,v,r):
    def bell(a,b,w,h):
        return exp(-((u-a)/w)**2-((v-b)/h)**2)
    def ridge(w,*pts):
        best=1e6
        for (a,b),(x,y) in zip(pts,pts[1:]):
            dx,dy=x-a,y-b
            t=sat(((u-a)*dx+(v-b)*dy)/(dx*dx+dy*dy))
            best=min(best,(u-a-t*dx)**2+(v-b-t*dy)**2)
        return exp(-best/w**2)
    # The antihelix bifurcates around the triangular fossa. A separate
    # crus turns from the helical root across the upper conchal bowl.
    arch=ridge(3.0,(1,13),(6,9),(9,2),(10,-6),(8,-12),(4,-17),(2,-21))
    fork=ridge(2.7,(9,-9),(5,-12),(0,-13),(-4,-14))
    crus=ridge(2.4,(-13,-10),(-10,-6),(-6,-4),(0,-4))
    notch=bell(-6,10,2.8,3.7)
    tragus=bell(-10,4,3.6,5.4)
    antitragus=bell(-1,13,4.1,3.7)
    lobe=sat((v-13)/10)
    roll=exp(-((r-.876)/.099)**2)*sat((21-v)/12)*sat((u+15+max(0,-v-6))/7)
    bowl=bell(-2,4,8,8)+.36*bell(-3,-9,6,3.6)
    canal=bell(-5,4,3.8,4.2)
    z=3.0+4.4*roll+4.4*max(arch,fork)+3.4*crus+6*tragus+4*antitragus
    z+=3.7*lobe-1.8*notch-4*bowl-3.2*canal
    return z

def graft(m,ids,s):
    # Open the temporal skin on a 2 x 6 quad patch and reuse all 16 edges.
    col=lambda k:34+s*k
    rim=[(j,17) for j in range(23,26)]+[(26,17),(26,16),(26,15)]
    rim+=[(j,15) for j in range(25,20,-1)]+[(20,15),(20,16),(20,17),(21,17),(22,17)]
    root=[ids[j,col(i)] for j,i in rim]
    # Round the transition into the cheek; leave enough room behind
    # the tragus for the thin postauricular fold.
    for i,index in enumerate(root):
        a=tau*i/16
        y=252+21.8*sin(a)
        d=10.2-9.7*cos(a)
        w,c,h=profile(y)
        x=w*(1-((d-c)/h)**2)**.5
        m.verts[index]=world((s*x,y,d))
    def put(u,v,z):
        # Tilt posterior helix away from the skull. The lobe sits closer in.
        x=129.6+.44*u+.90*z-.14*v
        d=10-.90*u+.44*z
        return m.v(world((s*x,252+v,d)),'Head')
    def face(f,c):
        m.f(f if s>0 else f[::-1],c)
    start=len(m.faces)
    # The posterior fold curves back to a narrower attachment.
    inner=[put(*section(i,.775),-5.2) for i in range(0,32,2)]
    # One short tangent ring keeps the welded fold from pulling a square
    # patch of shading across the surrounding temporal region.
    fold=[]
    for i in range(16):
        a=tau*i/16
        y=252+19*sin(a)
        d=10.2-7.3*cos(a)
        w,c,h=profile(y)
        x=w*(1-((d-c)/h)**2)**.5+.68
        fold.append(m.v(world((s*x,y,d)),'Head'))
    grid(m,[root,fold,inner],SKIN,True,s<0)
    prev=[put(*section(i,.95),-2.5) for i in range(32)]
    for i in range(16):
        j=(i+1)%16
        face([inner[i],prev[2*i],prev[2*i+1]],'F6C09E')
        face([inner[i],prev[2*i+1],prev[2*j],inner[j]],'F6C09E')
    loops=[]
    for r in (1.,.979,.933,.876,.805,.733,.655,.575,.49,.405,.32,.23,.14):
        row=[]
        for i in range(32):
            u,v=section(i,r)
            z=relief(u,v,r)
            if r==1:z=.15
            elif r==.979:z=2.9
            row.append((put(u,v,z),z,u,v))
        for i in range(32):
            j=(i+1)%32
            z,u,v=[(a+b)*.5 for a,b in zip(row[i][1:],row[j][1:])]
            tone=SKIN
            if r==1:tone='FBC6A7'
            elif r<.81 and v<18:
                tone=('C87B68' if z< -2.4 else 'E1967F' if z<.65 else 'F2B296'
                      if z<2.75 else 'FBCDAD' if z<4.6 else SKIN)
            face([prev[i],row[i][0],row[j][0],prev[j]],tone)
        prev=[p[0] for p in row]
        loops.append(prev)
    center=put(-4,3,relief(-4,3,0))
    for i in range(32):
        face([prev[i],center,prev[(i+1)%32]],'C87B68')
    return dict(side=s,root=root,start=start,end=len(m.faces),center=center,outer=loops[0],roll=loops[3])
