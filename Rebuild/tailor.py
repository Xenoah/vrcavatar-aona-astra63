"""Small-scale sewing. All offset panels use their parent panel skin weights."""
from math import *
from mathutils import Vector
def bind(m,edge,inside,clr,skin):
    # Narrow folded return around an open panel, no doubled full surface.
    from dress import outfit
    a=[Vector(p)for p in edge];b=[Vector(p)for p in inside]
    outfit(m,[a,[(x+y)*.5+Vector((0,-.0003,.0003))for x,y in zip(a,b)],b],clr,skin,False)
def roll(m,path,bias,width,colour,wt):
    from dress import outfit
    rows=[]
    for p in path:
        x,y,z=p
        rows.append([(x,y-width*.45,z+bias),(x,y-width*1.15,z+bias+width*.6),(x,y-width,z+bias+width),(x,y,z+bias+width)])
    outfit(m,rows,colour,wt,False)
def lapel(m,panel):
    from dress import jacket
    e=[r[-1]for r in panel]
    bind(m,e,[(x,y+.0068,z-.0006)for x,y,z in e],'afc1d0',jacket)
    # Stitch the underside of the wider part of each lapel.
    e=[r[0]for r in panel]
    bind(m,e,[(x,y+.0068,z)for x,y,z in e],'b4c5d1',jacket)
def thigh(m,rows,s):
    from dress import tube,lower,indigo,blue,outfit
    side=7 if s==1 else 21
    # A narrow seam from crease to cuff. Maintain the angular drift of the folds.
    path=[(row[side][0]+s*.00045,*row[side][1:])for row in rows]
    tube(m,path,.00084,'253f56',lower,4)
    cuff=[[(x-s*.001,y*.953,z+.002)for x,y,z in rows[0]],[(x-s*.001,y*.953,z+.007)for x,y,z in rows[0]]]
    outfit(m,[rows[0]]+cuff,'1c3246',lower,flip=True)
    # Vary the trouser fabric along the pressed creases around bent knees.
    for idx in [4,10,13]:
        r=rows[idx]
        start=0 if idx!=10 else 26
        fold=[]
        for k in range(6):
            x,y,z=r[(start+s*k)%28]
            h=sin(pi*(k+.04)/5.08)**1.1
            x+=s*.00045
            z+=(k-2)*(.003 if idx!=13 else -.0026)
            fold.append([(x,y-.00045,z-.004*h),(x+s*.001*h,y-.0021*h-.00046,z),(x,y-.0004,z+.003*h)])
        outfit(m,fold,lambda j,i:'264359' if i==0 else '305169',lower,False,s>0)
def denim(m,rows):
    from dress import tube,lower,outfit,torso
    for s in (-1,1):
        # Oblique pocket opening, running under the jacket.
        points=[]
        for k in range(10):
            t=k/9
            a=.48+t*.79
            x,y,z=rows[7][0];z=.897-t*.067
            w=.135+.018*t;d=.097+.008*t
            points.append((s*(w+.0016)*sin(a),-(d+.0016)*cos(a),z))
        tube(m,points,.0016,'172f45',lower,5)
        tube(m,[(x,y-.0004,z-.003)for x,y,z in points],.0007,'4c6476',lower,4)
        # Narrow actual belt carriers follow the curvature of the waistband.
        for a in (.438,1.45,2.53):
            strips=[]
            for z,r,d in [(.895,.135,.098),(.902,.141,.104),(.906,.142,.107),(.939,.140,.107),(.943,.137,.104),(.949,.129,.095)]:
                row=[]
                for j in range(6):
                    q=a+(j-2.5)*.017
                    row.append((s*r*sin(q),-d*cos(q),z))
                strips.append(row)
            outfit(m,strips,lambda j,i:'1a3347'if i in (0,4)else '36566d',torso,False,s<0)
def cobble(m,rows,s):
    from dress import tube,foot,angles,outfit
    # Rolled toe seam and quarter stitching on the sides of each ankle boot.
    rim=rows[5]
    tube(m,rim+[rim[0]],.001,'20292e',foot,5)
    for i in [6,22]:
        q=[]
        for j in range(5,12):
            x,y,z=rows[j][i]
            q.append((x+.00065*(1 if i==6 else -1),y,z))
        tube(m,q,.00084,'1d282e',foot,4)
    path=[]
    for i in range(-5,6):
        x,y,z=rows[7][i]
        path.append((x,y-.0005,z+.0005))
    tube(m,path,.00085,'202e37',foot,5)
def buttons(m,x,y,z,r,w,c):
    from dress import tube,angles,outfit
    # thread holes and a subtle raised rim on the porcelain buttons.
    for s in [-1,1]:
        ring=[(x+r*(s*.19+.071*cos(a)),y-.49*r,z+.071*r*sin(a))for a in angles(8)]
        outfit(m,[ring,[(u,v-.001,t) for u,v,t in ring]],c,w,cap=True)
def pocket(m,rows):
    from dress import jacket,tube
    path=rows[-1]
    roll(m,path,-.005,.003,'e4ebee',jacket)
    for j in [0,-1]:
        bind(m,[r[j]for r in rows],[(r[j][0]*.98,r[j][1]*.971,r[j][2]) for r in rows],'c2d1dc',jacket)
def collar(m):
    from dress import outfit,torso,tube,edge,shirt,surface
    # Green collar stand and V-shaped neck opening.
    arc=[.77+(tau-1.54)*i/32 for i in range(33)]
    band=[]
    for z,w,d in [(1.255,.053,.056),(1.278,.051,.053),(1.291,.049,.051),(1.294,.047,.050),(1.294,.044,.047)]:
        band.append([(w*sin(t),-d*cos(t),z-.009*cos(t)) for t in arc])
    outfit(m,band,'145e5a',torso,False)
    tube(m,band[-2],.00115,edge,torso,5)
    for s in (-1,1):
        pts=[]
        for i in range(10):
            t=i/9
            x=.0005+.046*t
            z=1.217+.071*t
            pts.append((x*s,surface(shirt,x,z)-.003,z))
        tube(m,pts,.0015,'07574f',torso,5)
def hem(c,rows):
    from dress import jacket,outfit,tube
    # Turn the edge inward, hiding the raw single face and maintaining the flare.
    f=rows[0]
    rim=[f,[(x*.994,y*.991,z-.001)for x,y,z in f],[(x*.985,y*.978,z)for x,y,z in f],[(x*.985,y*.978,z+.009)for x,y,z in f]]
    outfit(c,rim,'a6bac8',jacket,False,True)
    for i in [0,-1]:
        e=[row[i] for row in rows]
        bind(c,e,[(x,y+.0038,z)for x,y,z in e],'8196a6',jacket)
def cuff():
    # One continuous turned edge. Each band uses the previous ring as its
    # start, including both sides of the raised stitch and the inner lip.
    return [(.608,.0518,.0548,1.244),(.609,.05245,.05545,1.244),
            (.610,.05255,.05555,1.244),(.611,.052,.055,1.244),
            (.623,.053,.055,1.244),(.625,.053,.055,1.244),
            (.626,.052,.054,1.244),(.626,.050,.052,1.244),
            (.618,.049,.0515,1.244),(.612,.048,.051,1.244),
            (.58,.046,.049,1.245),(.55,.036,.04,1.246),(.545,.005,.006,1.248)]

def cuff_color(j,cloth):
    # j is indexed from the last ring of the sleeve.
    if -13 <= j <= -11:return 'c0d0dc'
    if -9 <= j <= -8:return '1e3142'
    if j == -7:return 'd4dfe5'
    return 'b7c7d3' if j > -7 else cloth
