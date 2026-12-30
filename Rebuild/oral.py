"""Connected cheek, lip, buccal cavity and jaw-driven dental rows.
All sections are in the concept coordinates used by head.py.
"""
from math import sin, cos, exp, pi, sqrt, atan2
from head import (TAU, PROFILE, KEYS, SKIN, sample, profile, sat, surface,
                  lerp, grid, world, blendpoint, occipital)


def skull(m):
    # Leave a real opening in the anterior jaw. Reuse each of the border
    # indices in the cheek loops instead of laying a second surface on top.
    low, high, left, right = 24, 39, 26, 42
    ids = {}
    points = {}
    for j in range(44):
        y=sample(PROFILE,j/43)[0]
        w,c,d=profile(y)
        for i in range(68):
            if 20 < j < 26 and abs(i-34)==16:
                continue
            if low < j < high and left < i < right:
                continue
            a=(i-34)*TAU/68
            x=w*sin(a)
            h=y-sat((y-285)/74)**1.5*max(0,(.77-cos(a)))*22
            z=surface(x,y) if cos(a)>0 else c+d*cos(a)
            # Round the underside of the mandible below the dental arch.
            h+=21*sat((y-317)/42)**2*sat((z-46)/26)*sat((.8-cos(a))/1.35)
            # Round off the low occipital shelf at the nape while
            # retaining the original jaw, ear rims and neck joint.
            u=sat((h-230)/65)*sat((-z-16)/58)
            h-=10*u*u*(3-2*u)
            z=occipital(z,.225)
            points[j,i]=(x,h,z)
            ids[j,i]=m.v(world((x,h,z)),'Head')
    for j in range(43):
        for i in range(68):
            k=(i+1)%68
            q=((j,i),(j+1,i),(j+1,k),(j,k))
            if all(v in ids for v in q):
                m.f([ids[v] for v in q],SKIN)
    m.f([ids[0,i] for i in range(68)],SKIN)
    m.f([ids[43,i] for i in reversed(range(68))],SKIN)
    from auricle import graft
    m.ears=[graft(m,ids,s) for s in (-1,1)]
    rim=[(j,right) for j in range(30,high)]
    rim+=[(high,i) for i in range(right,left,-1)]
    rim+=[(j,left) for j in range(high,low,-1)]
    rim+=[(low,i) for i in range(left,right)]
    rim+=[(j,right) for j in range(low,30)]
    mouth(m,[ids[k] for k in rim],[points[k] for k in rim],ids)


# Half width, half aperture, centre, corner lift, skew, upper arch.
BASE=(25,.36,296,5,0,0)
SPEECH=[
    (24,.31,296,4,0,0),(25,.23,297,1,0,0),(25,4,288,1,0,0),
    (24,6,298,1,0,0),(27,7,298,1,0,0),(26,9,298,2,0,0),
    (20,7,290,0,0,0),(28,3.7,288,2,0,0),(27,5,297,3,0,0),
    (19,9,298,1,0,0),(27,12.5,298,2,0,.12),
    (30,9,298,5,0,.12),(29,7,297,3,0,0),
    (18,12,298,1,0,0),(17,8,298,1,0,0)]
MOODS=[
    (36,23,306,12,0,.18),(40,24,303,13,0,.2),(32,9,297,8,5,.12),(32,9,297,8,-5,.12),
    (17,19,300,0,0,0),(22,1.1,300,-3.4,1,0),(17,.4,298,0,3,0),
    (23,.54,298,5,0,0),(25,1.3,300,-4.5,0,0),(23,1.2,301,-4.5,0,0),
    (27,12,302,-6,0,0),(29,.9,297,5,-4.3,0)]
DRIVES=dict(zip(KEYS[:15]+KEYS[23:],SPEECH+MOODS))


def mouth(m,edge,border,ids):
    span={}
    def start(name):
        span[name]=[len(m.verts),len(m.faces)]
    def pt(fn):
        return blendpoint(m,fn(None),{k:fn(k) for k in DRIVES})
    # Ring starts on the character's left. Five rows of moving cheek
    # join the orbital and chin border to the vermilion ridge.
    n=len(edge)
    assert n==62
    start('cheek')
    prev=edge
    walls=[]
    def layer(fn,col):
        nonlocal prev
        row=[pt(lambda k:fn(i,cos(a),sin(a),k)) for i,a in enumerate(angles)]
        if len(walls)==1:
            for i in range(n):
                if 7<=i<27 or 43<=i<53:continue
                j=(i+1)%n
                m.f([prev[i],row[i],row[j],prev[j]],col)
        else:
            grid(m,[prev,row],col,True)
        prev=row
    angles=[atan2((y-302)/41,x/66) for x,y,z in border]
    angles[0]=0.
    angles[34]=pi
    def lip(t,u,k,dr,dh,depth):
        w,h,y,c,b,f=DRIVES.get(k,BASE)
        x=t*(w+dr)
        q=x/w
        v=y+(h+dh)*u*(1+f*t*t)+b*q-c*q*q
        roll=(2.5 if k in (KEYS[13],KEYS[14]) else .3)
        return x,v,surface(x,v)+depth+roll*(1-t*t)
    for r in (.19,.39,.60,.81,1.):
        def cheek(i,t,u,k):
            x,y,d=lip(t,u,k,3.3,3.2,.65)
            a,b,e=border[i]
            X,Y=lerp(a,x,r),lerp(b,y,r)
            return X,Y,surface(X,Y)+r*(d-surface(x,y))
        layer(cheek,SKIN)
    start('lips')
    for w,h,d,color in [(1.8,1.65,1.6,SKIN),(1.1,1.05,1.95,'F7BA9F'),
                        (.3,.4,1.8,'603131'),(0,0,.4,'461E27'),
                        (0,.45,-1.6,'603137')]:
        layer(lambda i,t,u,k:lip(t,u,k,w,h,d),color)
    start('cavity')
    # The inside folds under the lips and expands around the teeth.
    for radius,depth,top,bottom,color in [(43,99,29,26,'733539'),
                                           (42,88,30,26,'8A4547'),
                                           (37,74,28,22,'984F4D'),
                                           (26,67,22,16,'904343')]:
        def inside(i,t,u,k):
            opening=DRIVES.get(k,BASE)[1]-BASE[1]
            floor=bottom+.51*opening*sat((depth-66)/19)
            return radius*t,300+(floor if u>0 else top)*u,depth-9*t*t
        layer(inside,color)
        walls.append(prev)
    # Two strips of the cavity wall are turned into dental arches. Every
    # tooth root and both gum lines reuse vertices from the palate or floor.
    for upper in (True,False):
        start('upper' if upper else 'lower')
        lo,hi=(43,53) if upper else (7,27)
        rows=[]
        for i in range(21):
            t=(i-10)/10*(1 if upper else -1)
            def enamel(k,dy,dz):
                h=DRIVES.get(k,BASE)[1]
                shift=(h-BASE[1])*.63+(6.2 if k in (KEYS[23],KEYS[24]) else 0)
                incisor=286 if upper else 308+shift
                scallop=.25*cos(7*pi*t)
                height=incisor+(-2*t*t if upper else -7*t*t)
                return ((23 if upper else 20)*t,height+(-1 if upper else 1)*(dy+scallop),
                        (94 if upper else 92)-(10 if upper else 4.6)*t*t-dz)
            crown=6 if upper else 4
            ring=[pt(lambda k:enamel(k,dy,dz)) for dy,dz in
                  [(crown,0),(.65,0),(0,.8),(.6,3.5),(crown,3.5)]]
            rows.append(ring)
        grid(m,list(zip(*rows)),lambda j,i:'FFF9F0' if j<2 else 'E3CCBE')
        A,B=walls[:2]
        for i in range(20):
            a=lo+i*(hi-lo)//20
            b=lo+(i+1)*(hi-lo)//20
            m.f([A[a],rows[i][0],rows[i+1][0]]+([A[b]] if b!=a else []),'994B4D')
            m.f([rows[i][-1],B[a]]+([B[b]] if b!=a else [])+[rows[i+1][-1]],'994B4D')
        for i,k in [(lo,0),(hi,-1)]:
            loop=[A[i],*rows[k],B[i]]
            m.f(loop[::-1] if k==0 else loop,'994B4D')

    start('tongue')
    # The root blends into the posterior wall. A longitudinal groove
    # leads to the rounded tip, lifted towards the incisors for speech.
    for f in (-1.,0.,.40,.72,.92,1.):
        def lingual(i,t,u,k):
            h=DRIVES.get(k,BASE)[1]
            lift=5 if k in (KEYS[3],KEYS[4],KEYS[8]) else 0
            if f<0:return 18*t,303+10*u,70-5*t*t
            depth=79+f*(6.4+(3 if k==KEYS[3] else 0))
            breadth=(20+.31*h)*(1-.22*f**5)
            centre=300+2.5*f+h*.34-lift*f+(4 if k in (KEYS[23],KEYS[24]) else 0)
            return breadth*t,centre+(6+h*.21-3*f**5+(2 if k in (KEYS[23],KEYS[24]) else 0))*u+.9*exp(-(t/.23)**2),depth-3.5*t*t
        # The tongue root sits in shade behind the raised blade.
        layer(lingual,'904343' if f<0 else '984F4D' if f==0 else
              (lambda j,i:'E98074' if i>=34 else 'BE5557'))
    centre=pt(lambda k:(0,303+DRIVES.get(k,BASE)[1]*.34+(4 if k in (KEYS[23],KEYS[24]) else 0)-(5 if k in (KEYS[3],KEYS[4],KEYS[8]) else 0),
                        86+(3 if k==KEYS[3] else 0)))
    for i,p in enumerate(prev):
        m.f([p,centre,prev[(i+1)%n]],'E98074')
    span['end']=[len(m.verts),len(m.faces)]
    m.oral=span
    # Shape the mental pad after laying out the lip circles. Keep the
    # local coordinates of the vermilion fixed when fitting the chin.
    from head import S
    def curve(p):
        x,y,z=p
        v=31+(1.666-z)/S
        d=-y/S
        t=sat((v-304)/50)
        w=t*t*(3-2*t)
        # Taper cheeks and soften the tip where it becomes the throat.
        pad=exp(-((v-343)/12)**2)*sat((d-56)/45)
        return (x*(1-.052*w),y+S*(7*w*w-1.5*pad),z+S*(4.5*w*w-1.0*pad))
    for i in range(span['lips'][0]):
        m.verts[i]=curve(m.verts[i])
        for changes in m.shapes.values():
            if i in changes: changes[i]=curve(changes[i])
    # The last cranial latitude used to collapse into a sharp vertical
    # fan in profile. Turn four loops into a rounded submental cap with
    # a horizontal pole. The lower lip border at row 39 is preserved.
    for i in range(68):
        x,y,z=m.verts[ids[39,i]]
        for j,factor in enumerate((.79,.55,.285,.047),40):
            k=ids[j,i]
            a=factor
            end=world((0,355.5,77.5))
            m.verts[k]=(x*a,end[1]+a*(y-end[1])-S*9*a*(1-a),
                        end[2]+a**1.62*(z-end[2]))
    # Reshape the mandibular body in sagittal sections. At the midline
    # carry the soft underside back to the throat. Laterally the angle
    # rises toward the ramus, leaving the concha and nape attachment set.
    def ease(t):
        t=sat(t)
        return t*t*(3-2*t)
    def jaw(p,strength):
        x,y,z=p
        v,d=31+(1.666-z)/S,-y/S
        # Tuck the low occiput just behind the neck. Keep its upper
        # profile and the hair anchor independent of the jaw line.
        nape=ease((v-244)/48)*ease((-d-26)/56)
        y-=S*12*nape
        z+=S*4*nape
        if v<=282:return x,y,z
        lateral=abs(x)/S
        angle=ease((v-282)/43)*(.28+.72*ease((lateral-15)/62))*(1-ease((d+12)/88))
        throat=ease((v-304)/33)*(1-ease((v-337)/21))
        throat*=ease((d-9)/32)*(1-ease((d-65)/29))*(1-ease(lateral/67))
        pad=ease((v-311)/37)*ease((d-50)/40)
        return x*(1-.042*angle),y-S*(6.6*strength*pad+2.4*angle),z+S*(15.5*angle-10.2*throat)
    pinna={k for ear in m.ears for f in m.faces[ear['start']:ear['end']] for k in f}
    for i in range(span['lips'][0]):
        if i in pinna:continue
        # Fade out the pad across five loops before the vermilion.
        row=(i-span['cheek'][0])//n
        strength=1. if row<0 else (1.,.99,.91,.72,.54)[row]
        m.verts[i]=jaw(m.verts[i],strength)
        for changes in m.shapes.values():
            if i in changes:changes[i]=jaw(changes[i],strength)
    # Blend the lower cheek and chin around the line between the two
    # condyles, ahead of the ear canals. Keep the dental occlusion and
    # inner cavity independent of this external soft-tissue correction.
    from head import S
    for i,(x,y,z) in enumerate(m.verts[:span['lips'][0]]):
        down=31+(1.666-z)/S
        front=-y/S
        t=sat((down-309)/39)
        amount=t*t*(3-2*t)*ease((front+22)/78)
        if amount<=0:continue
        for k,p in DRIVES.items():
            angle=amount*.0032*max(0.,p[1]-.4)
            if angle==0:continue
            a,b,c=m.shapes[k].get(i,(x,y,z))
            u,v=down-250,front-29
            m.shapes[k][i]=(a,b+S*(u*sin(angle)+v*(1-cos(angle))),
                              c-S*(v*sin(angle)-u*(1-cos(angle))))
    # Fair the arch across successive cheek and chin loops. The same
    # linear filter is applied to each pose, so morph interpolation
    # commutes with smoothing. Keep the lip loops, ears and pole fixed.
    import numpy as np
    count=span['lips'][0]
    base=np.array(m.verts[:count])
    v=31+(1.666-base[:,2])/S
    weight=np.array([ease((h-281)/39) for h in v])
    # Do not pull the soft tissue back through the moving dental arch.
    for j,factor in enumerate((.46,.11,.04,.015,0.)):
        q=span['cheek'][0]+j*n
        weight[q:q+n]*=factor
    weight[[ids[43,i] for i in range(68)]]=0
    weight[list(pinna)]=0
    edges={(a,b) for f in m.faces[:span['lips'][1]] for a,b in zip(f,f[1:]+f[:1])}
    edges.update([(b,a) for a,b in edges])
    a,b=np.array(sorted((a,b) for a,b in edges if weight[a]>0)).T
    w=np.maximum(1.8,np.linalg.norm(base[a]-base[b],axis=1)/S)**(-.72)
    w*=.74*weight[a]/np.bincount(a,w,minlength=count)[a]
    active=np.nonzero(weight)[0]
    def fair(p):
        for _ in range(7):
            delta=(p[b]-p[a])*w[:,None]
            for j in range(3):
                p[:,j]+=np.bincount(a,delta[:,j],minlength=count)
        return p
    neutral=fair(base.copy())
    for k in DRIVES:
        changes=m.shapes[k]
        pose=base.copy()
        for i,p in changes.items():
            if i<count:pose[i]=p
        blend=fair(pose)
        for i in active:
            if i in changes or np.linalg.norm(blend[i]-neutral[i])>1e-8:
                changes[int(i)]=tuple(blend[i])
    for i in active:m.verts[i]=tuple(neutral[i])
