"""Continuous sleeves for the structured coat, in metres."""
from math import cos, pi, sin, tau
from mathutils import Vector

def armhole(m, rows, zz, cloth, wt):
    # Remove ten columns across fourteen rows. Each border has 48 vertices,
    # enumerated around the arm axis, starting under the arm.
    j0,j1=zz.index(1.185),zz.index(1.282)
    assert j1-j0==14
    def in_hole(i,j):
        return j0<j<j1 and any(lo<i<lo+10 for lo in (7,39))
    rim={}; pts={}
    for j,row in enumerate(rows):
        for i,p in enumerate(row):
            if in_hole(i,j):
                continue
            pts[i,j]=Vector(p)
    for s in (-1,1):
        edge=[(i,j0) for i in range(12,17)]+[(17,j) for j in range(j0,j1)]
        edge+=[(i,j1) for i in range(17,7,-1)]+[(7,j) for j in range(j1,j0,-1)]+[(i,j0) for i in range(7,12)]
        rim[s]=[(i if s>0 else 56-i,j) for i,j in edge]
        # Round the four corners of the cutout, fairing the seam itself.
        ring=rim[s]
        for _ in range(5):
            p=[pts[k] for k in ring]
            for i,k in enumerate(ring):
                pts[k]=.25*p[i-1]+.5*p[i]+.25*p[(i+1)%48]
    ids={k:m.v(p,wt(*p)) for k,p in pts.items()}
    for j in range(len(rows)-1):
        for i in range(56):
            cell=[(i,j),(i+1,j),(i+1,j+1),(i,j+1)]
            if all(k in ids for k in cell):
                m.f([ids[k]for k in cell],cloth)
    return {s:[ids[k] for k in ring]for s,ring in rim.items()}

def sew(m, edge, rows, s, name, cloth, arm):
    # Sew a lofted, eased sleeve cap directly into the body with a single
    # index per shared vertex. No hidden wall or overlay seam at the socket.
    from dress import smooth, outfit
    from tailor import cuff_color
    prev=edge
    def join(row):
        nonlocal prev
        for i in range(48):
            k=(i+1)%48
            # Start the face with a sleeve vertex for panel diagnostics.
            q=[row[k],row[i],prev[i],prev[k]]
            m.f(q if s>0 else [q[1],q[0],q[3],q[2]],cloth)
        prev=row
    for x,rf,rb,hd,hu,weight in [(.155,.061,.060,1.166,1.278,.12),
                                   (.166,.063,.061,1.181,1.279,.28),
                                   (.181,.064,.062,1.193,1.282,.47),
                                   (.199,.064,.062,1.201,1.286,.68),
                                   (.224,.061,.060,1.206,1.291,.87),
                                   (.249,.058,.057,1.207,1.294,.98)]:
        rr=[]
        for i,index in enumerate(edge):
            a=tau*i/48
            mid=(hd+hu)*.5
            target=Vector((s*x,(rf if sin(a)<0 else rb)*sin(a),mid-(hu-hd)*.5*cos(a)))
            start=Vector(m.verts[index])
            t=smooth(.125,.213,x)
            pos=start.lerp(target,t) if x<.213 else target
            f=weight
            g=.35*sin(pi*f)
            rr.append(m.v(pos,{'Chest':(1-f)*(1-g),name+'Shoulder':g,name+'UpperArm':f*(1-g)}))
        join(rr)
    bands=outfit(m,rows,lambda j,i:cuff_color(j-len(rows),cloth),arm,True,s<0)
    join(bands[0])
