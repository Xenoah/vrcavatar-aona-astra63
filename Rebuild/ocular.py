"""Recessed sclera, independent domed iris shell and paired eyelid masks.
Local coordinates and conversion to metres are defined in head.py.
"""
from math import sin, cos, pi, sqrt
from head import TAU, KEYS, SKIN, sat, lerp, side, surface, world, blendpoint, grid, disc


def plane(x):
    return -4.0-.44*(abs(x)-53)


def sculpt(m, s, close, moves):
    ranges = m.eye_ranges[side(s)] = {}
    def mark(name, start):
        ranges[name] = (start, len(m.verts))

    # The white curves away from the viewer towards the middle of the orbit.
    start = len(m.verts)
    def white(a,r,k):
        x = 53+32.5*r*cos(a)
        y = 221+36*r*sin(a)+2*r*cos(a)
        return s*x, y, plane(x)+101.5+2.35*r*r
    disc(m, white, lambda j,i: 'DBDFE4' if j>=3 and i>=16 else 'FFFEFA', 32,5,flip=s<0)
    rim = list(range(len(m.verts)-32,len(m.verts)))
    return_edge = []
    for i in range(32):
        a=TAU*i/32
        x=53+32.45*cos(a)
        return_edge.append(m.v(world((s*x,221+35.7*sin(a)+2*cos(a),plane(x)+115.22)), 'Head'))
    grid(m,[rim,return_edge],lambda j,i:'DBDFE4' if i>=16 else 'FFFEFA',True,s>0)
    mark('sclera', start)

    # Build one watertight component per eye. Pupil and catchlights occupy
    # faces of the same convex front sheet, without stacked decals.
    start = len(m.verts)
    weight = {side(s)+'Eye':.32, 'Head':.68}
    def lens(x,y,z):
        def point(k):
            u,v = x,y
            if k=='LookUp':
                v-=1.15
            if k=='LookDown':
                v+=1.15
            if k==KEYS[27]:
                u*=.83
                v*=.81
            if k==KEYS[29]:
                u+=1.4*s
            if k in (KEYS[28],KEYS[29],KEYS[30],KEYS[31],KEYS[32],KEYS[34]):
                v*=.94 if k!=KEYS[31] else .86
            return s*(51+u),224+v,plane(51+u)+z
        return blendpoint(m,point(None),{k:point(k) for k in moves},weight)
    def cap(x,y):
        return lens(x,y,111.25-2.10*((x/15.8)**2+(y/24.4)**2))

    colors = ['0C2B4B','0E3B61','104E78','075B91','006CB2','007DBF','008FD1','19A8DC','38BCE5']
    def pigment(x,y):
        if (x+6*s)**2+(y-14)**2<9:
            return '7DDBED'
        r = (x/15.8)**2+(y/24.4)**2
        if r<.301**2:
            return '133354'
        if r<.415**2:
            return '08192B'
        return colors[round(sat((y/24.4+.9)/1.85)*8)]

    def patch(f,col):
        m.f(f if s<0 else f[::-1],col)
    n = 32
    radii = [.18,.30,.41,.53,.65,.77,.90,1.]
    # Cut out a sector to inset a smoothly bounded highlight. Keep every
    # vertex shared with the neighbouring blue and dark pupil polygons.
    a0 = (27 if s>0 else 21)-4
    a1 = a0+8
    def xy(j,i):
        a = TAU*i/n
        return 15.8*radii[j]*cos(a),24.4*radii[j]*sin(a)
    top = cap(0,0)
    rings = [[cap(*xy(j,i)) if not (0<j<6 and a0<i<a1) else None
              for i in range(n)] for j in range(len(radii))]
    for i in range(n):
        q=(i+1)%n
        patch([top,rings[0][i],rings[0][q]],'133354')
        for j,(a,b) in enumerate(zip(rings,rings[1:])):
            if j<6 and a0<=i<a1:
                continue
            x,y=xy(j,i)
            u,v=xy(j+1,q)
            col='071725' if j==6 else pigment((x+u)/2,(y+v)/2)
            patch([a[i],b[i],b[q],a[q]],col)

    border = ([(6,i) for i in range(a0,a1)]+[(j,a1) for j in range(6,0,-1)]
              +[(0,i) for i in range(a1,a0,-1)]+[(j,a0) for j in range(6)])
    cx,cy = 5*s,-12.3
    outer = [rings[j][i] for j,i in border]
    outline,light,bridge = [],[],[]
    for j,i in border:
        x,y=xy(j,i)
        u,v=x-cx,y-cy
        k=min(.89,1/sqrt((u/5.3)**2+(v/7.3)**2))
        vec=(cx+u*k,cy+v*k)
        outline.append(cap(*vec))
        light.append(cap(cx+u*k*.85,cy+v*k*.85))
        bridge.append(pigment((x+vec[0])/2,(y+vec[1])/2))
    grid(m,[outline,outer],lambda j,i:bridge[i],True,s>0)
    grid(m,[light,outline],'102638',True,s>0)
    bright=cap(cx,cy)
    for i in range(len(light)):
        patch([bright,light[i-1],light[i]],'FFFFFF')
    mark('iris_front',start)

    rear = len(m.verts)
    back = [[lens(15.8*r*cos(TAU*i/n),24.4*r*sin(TAU*i/n),108.6) for i in range(n)]
            for r in (1.,.53)]
    grid(m,[rings[-1]]+back,'071725',True,s>0)
    center = lens(0,0,108.6)
    for i in range(n):
        patch([center,back[-1][i],back[-1][i-1]],'071725')
    mark('iris_back',rear)
    mark('iris',start)

    # Each lid is a continuous skin patch between the orbital rim and
    # moving aperture. The two independent masks allow SDK and FX closure
    # simultaneously, with no additive overshoot of the closed lid.
    def edge(a, direction, key, group):
        x = 53+31.4*cos(a)
        y = 221+2*cos(a)+direction*33.3*sin(a)
        if key in group:
            y = 221+2*cos(a)+(-5.7+1.1*cos(a)**2-1.6*direction)*sin(a)
        elif key in ('LookUp','LookDown'):
            y += (-1 if key=='LookUp' else 1)*sin(a)
        elif key==KEYS[27]:
            y -= (1.7 if direction<0 else 0)*sin(a)
        elif key in moves:
            tilt = {KEYS[28]:.06, KEYS[29]:-.1*s, KEYS[30]:.03,
                    KEYS[31]:-.22, KEYS[32]:.15, KEYS[34]:-.12*s}[key]
            y += sin(a)*((-6 if key==KEYS[31] else -3)*direction+tilt*(x-53))
        return x,y
    start = len(m.verts)
    groups = (close[:2],close[2:])
    for g,group in enumerate(groups):
        for direction in (-1,1):
            rows=[]
            for j in range(5):
                row=[]
                for i in range(25):
                    a=pi*(1-i/24)
                    def lid(key):
                        x,y=edge(a,direction,key,group)
                        u,v = 53+45*cos(a),221+direction*48*sin(a)+2*cos(a)
                        if j==0:
                            return s*u,v,plane(u)+112.30-.1*g
                        if j==1:
                            u,v = 53+37*cos(a),221+direction*40*sin(a)+2*cos(a)
                            return s*u,v,plane(u)+115.5-.1*g
                        x=lerp(53+37*cos(a),x,(j-1)/3)
                        y=lerp(221+direction*40*sin(a)+2*cos(a),y,(j-1)/3)
                        return s*x,y,plane(x)+115.5+.1*(j-1)/3-.1*g
                    row.append(blendpoint(m,lid(None),{k:lid(k) for k in group+moves}))
                rows.append(row)
            grid(m,rows,SKIN,flip=s*direction>0)
    mark('lids',start)
    start = len(m.verts)
    for g,group in enumerate(groups):
        rows=[]
        for j in range(33):
            t=j/32
            a=pi*lerp(.98,-.16,t)
            w=.045+6.2*sin(pi*t)**.67
            def lash(i,key):
                x,y=edge(a,-1,key,group)
                if key in group:
                    x=22+62*t
                    a2=2*t-1
                    y=221+2*a2-5.7*(1-a2*a2)-i*w
                    return s*x,y,plane(x)+121.55-.05*g
                x+=i*w*cos(a)
                y+=i*w*(-sin(a))
                d = 110.25 if key in close else 115.77
                return s*x,y,plane(x)+d-.05*g
            rows.append([blendpoint(m,lash(i,None),{k:lash(i,k) for k in moves+close}) for i in (-.55,.45)])
        grid(m,rows,'1A2028',flip=s<0)
    mark('lashes',start)
