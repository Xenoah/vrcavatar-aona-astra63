"""Panel and cross-section construction in metres. X points to the avatar's left."""
from math import *
from mathutils import Vector
import bmesh, tailor, pattern
skin='ffdcbe';shade='efaf8d';white='fffdf8';indigo='2e4e65';blue='203d54';ink='1e3142'
teal='176B65';edge='16484b';seam='70849a'
def smooth(a,b,x):
    t=min(1,max(0,(x-a)/(b-a)))
    return t*t*(3-2*t)
def mix(a,b,t):return (1-t)*a+t*b
def weights(a,b,t):return {a:1-t,b:t}
def side(x):return 'Right' if x<0 else 'Left'
def torso(x,y,z):
    if z<1.015:return weights('Hips','Spine',smooth(.84,1.015,z))
    return weights('Spine','Chest',smooth(1.015,1.159,z))
def jacket(x,y,z):
    if z>=.93:return torso(x,y,z)
    l=smooth(-.065,.065,x)
    t=smooth(.920,.590,z)
    secondary=.055*t
    return {'Hips':1-t,'LeftUpperLeg':l*(t-secondary),'RightUpperLeg':(1-l)*(t-secondary),
        side(x)+'Coat'+('Front' if y<0 else 'Back')+('1' if z>.724 else '2'):secondary}
def lower(x,y,z):
    n=side(x)
    if z>.61:
        # Blend the centre rise across both femurs. Let the top of the
        # waistband stay with the pelvis as the thighs rotate to seated.
        t=smooth(.840,.620,z)
        l=mix(float(x>0),smooth(-.052,.052,x),smooth(.72,.79,z))
        return {'Hips':1-t,'LeftUpperLeg':t*l,'RightUpperLeg':t*(1-l)}
    return weights(n+'UpperLeg',n+'LowerLeg',smooth(.564,.344,z))
def foot(x,y,z):
    n=side(x)
    return weights(n+'Foot',n+'Toes',smooth(-.084,-.161,y))
def outfit(m,rows,col,wt,closed=True,flip=False,cap=False):
    rings=[]
    for row in rows:
        rings.append([m.v(p,wt(*p) if callable(wt)else wt) for p in row])
    n=len(rings[0])
    for j,(a,b) in enumerate(zip(rings,rings[1:])):
        for i in range(n-int(not closed)):
            k=(i+1)%n
            f=[a[i],a[k],b[k],b[i]]
            m.f(f[::-1] if flip else f,col(j,i) if callable(col)else col)
    if cap:
        for r,rev in [(rings[0],not flip),(rings[-1],flip)]:
            for i in range(1,n-1):
                q=[r[0],r[i],r[i+1]]
                m.f(q[::-1] if rev else q,col(0,0)if callable(col)else col)
    return rings
def tube(m,path,r,col,wt,n=5):
    rows=[];u=None
    for i,p in enumerate(path):
        t=(Vector(path[min(i+1,len(path)-1)])-Vector(path[max(0,i-1)])).normalized()
        if u is None:u=t.orthogonal().normalized()
        v=t.cross(u).normalized();u=v.cross(t)
        rows.append([Vector(p)+r*(cos(a)*u+sin(a)*v)for a in angles(n)])
    outfit(m,rows,col,wt)
def angles(n):return [tau*i/n for i in range(n)]
def button(m,p,r,col,rim,wt):
    x,y,z=p
    rows=[[(x+r*k*cos(a),y-d*r,z+r*k*sin(a)) for a in angles(16)] for k,d in [(1,0),(1,.25),(.85,.4),(.66,.44),(.09,.5)]]
    outfit(m,rows,lambda j,i:rim if j<2 else col,wt,cap=True)
def profile(rows,z):
    for a,b in zip(rows,rows[1:]):
        if z<=b[0]:return [mix(p,q,max(0,(z-a[0])/(b[0]-a[0])))for p,q in zip(a[1:],b[1:])]
    return rows[-1][1:]
def vert(rows,n):
    return [[(x+w*sin(a),y-d*cos(a),z) for a in angles(n)]for z,x,y,w,d in rows]
def hands(m,old):
    m.label='Hand'
    bm=bmesh.new();bm.from_mesh(old.data)
    bm.verts.index_update()
    seen=set()
    for v in bm.verts:
        if v in seen:continue
        todo=[v];vs=set()
        while todo:
            q=todo.pop()
            if q in vs:continue
            vs.add(q);todo.extend(e.other_vert(q)for e in q.link_edges)
        seen|=vs
        if min(abs(w.co.x) for w in vs)<.593:continue
        ids={}
        for q in sorted(vs,key=lambda q:q.index):
            vw=old.data.vertices[q.index]
            x,y,z=vw.co
            w={old.vertex_groups[g.group].name:g.weight for g in vw.groups}
            # Ease the thumb pad away from the index in the Humanoid fist.
            thumb=sum(value for bone,value in w.items() if 'Thumb' in bone)
            x-=copysign(.0035,x)*smooth(.666,.715,abs(x))*thumb
            ids[q]=m.v((x,y,z-.053),w)
        for f in sorted({f for q in vs for f in q.link_faces},key=lambda f:f.index):
            m.f([ids[w]for w in f.verts],'ffe3d7' if len(vs)==40 else skin)
    bm.free()
def shoes(m,s):
    m.label='Shoe'
    rows=[]
    # Raised welt, thick sole and leather vamp lofted over an asymmetric last.
    for z,r,d,y in [(0,.051,.114,-.068),(.004,.054,.118,-.068),(.014,.055,.119,-.068),(.018,.0555,.1195,-.068),(.021,.053,.117,-.068),(.031,.052,.115,-.068),(.043,.051,.111,-.067),(.055,.049,.103,-.061),(.063,.047,.082,-.044),(.078,.043,.063,-.023),(.097,.04,.049,-.007),(.125,.038,.043,-.002),(.139,.037,.041,0)]:
        row=[]
        for a in angles(28):
            X=copysign(abs(sin(a))**.81,sin(a));Y=copysign(abs(cos(a))**.78,cos(a))
            yy=y-d*Y
            row.append((s*(.101-max(-.19,yy)*.117)+r*X*(.935+.1*Y),yy,z+.005*max(0,Y)**4))
        rows.append(row)
    outfit(m,rows,lambda j,i:['171f25','25313b','141d24','4c585d','242c32','343e44','394249','394249','343d43','31393e','30373d','272e33'][j],foot,cap=True)
    tailor.cobble(m,rows,s)
    tube(m,rows[3]+[rows[3][0]],.0016,'151f28',foot)
def trousers(m):
    m.label='Trouser'
    # Separate knee loops connect to the trouser yoke along a common fork.
    for s in (-1,1):
        rows=[]
        for z,c,y,r,d in [(.098,.101,0,.052,.059),(.102,.101,0,.054,.06),(.112,.101,0,.054,.061),(.15,.101,0,.054,.061),(.168,.101,0,.055,.06),(.184,.101,0,.053,.059),(.207,.099,.002,.052,.058),(.28,.098,.003,.054,.06),(.36,.096,-.003,.055,.059),(.405,.095,-.01,.055,.061),(.427,.094,-.012,.057,.063),(.44,.094,-.013,.058,.064),(.454,.094,-.013,.059,.065),(.47,.093,-.013,.059,.066),(.485,.093,-.012,.06,.067),(.509,.092,-.01,.062,.069),(.552,.09,-.007,.064,.073),(.605,.088,0,.068,.078),(.66,.086,0,.071,.084),(.708,.083,0,.076,.092),(.744,.081,0,.08,.097),(.765,.08,0,.08,.101)]:
            row=[]
            for a in angles(28):
                wrinkle=exp(-((z-.17)/.034)**2)*.0012*sin(4*a+z*125)+exp(-((z-.45)/.04)**2)*.0012*cos(3*a-z*96)
                row.append((s*c+sin(a)*(r+wrinkle),y-cos(a)*(d+wrinkle),z+wrinkle))
            rows.append(row)
        outfit(m,rows,lambda j,i:blue if j==0 or i==(7 if s>0 else 20) else indigo,lower)
        tailor.thigh(m,rows,s)
        tube(m,rows[0]+[rows[0][0]],.0015,ink,lower)
        shoes(m,s);m.label='Trouser'
    # Sella-shaped rise, with front seam and folded fly.
    rows=[]
    for z,r,d in [(.73,.154,.093),(.748,.158,.097),(.767,.161,.1),(.79,.16,.104),(.82,.156,.105),(.855,.149,.102),(.88,.141,.1),(.9,.134,.096),(.938,.131,.094),(.952,.129,.094)]:
        row=[]
        for a in angles(40):
            t=smooth(.796,.73,z)
            row.append((r*sin(a),-d*cos(a)*(1+t*.47*sin(2*a)**2-t*.32*cos(a)**12),z+.026*t*abs(sin(a))))
        rows.append(row)
    outfit(m,rows,lambda j,i:blue if j==6 else indigo,lower)
    tailor.denim(m,rows)
    tube(m,[(.012,-.1,.929),(.012,-.102,.885),(.012,-.106,.85),(.011,-.108,.816),(.009,-.106,.79),(.002,-.102,.77)],.0015,blue,lower)
    m.label='Belt'
    rows=vert([(z,0,0,r,d)for z,r,d in [(.902,.136,.099),(.905,.138,.102),(.91,.138,.103),(.937,.135,.103),(.94,.133,.101)]],44)
    outfit(m,rows,lambda j,i:'182631' if j in (0,3) else '343f44',torso)
    path=[]
    for i,(x,z)in enumerate([(.019,.015),(-.019,.015),(-.019,-.015),(.019,-.015)]):
        for k in range(4):
            a=pi*.5*(i+k/3)
            path.append((x+.005*cos(a),-.107,.922+z+.005*sin(a)))
    tube(m,path+[path[0]],.004,'172632',torso,8)
    tube(m,[(x,y-.002,z)for x,y,z in path+[path[0]]],.00285,'c9dce4',torso,8)
    tube(m,[(-.024,-.11,.922),(-.014,-.111,.922)],.0026,'c9dce4',torso,8)

# z, half-width, anterior, posterior. Coat includes aperture half-width.
shirt=[(.92,.124,.089,.084),(.95,.129,.093,.085),(.97,.131,.094,.086),(1.01,.126,.09,.087),(1.05,.128,.093,.09),(1.09,.136,.107,.092),(1.125,.145,.119,.093),(1.147,.147,.118,.093),(1.175,.148,.112,.092),(1.2,.149,.101,.09),(1.23,.148,.087,.083),(1.25,.14,.073,.07),(1.27,.12,.06,.061),(1.279,.07,.053,.054),(1.29,.05,.047,.047)]
shell=[(.543,.216,.147,.162,.109),(.565,.215,.147,.162,.108),(.628,.209,.144,.159,.099),(.72,.201,.14,.151,.084),(.806,.186,.136,.142,.074),(.86,.17,.129,.133,.07),(.92,.154,.121,.117,.065),(.96,.147,.115,.111,.062),(1,.141,.112,.107,.06),(1.055,.146,.117,.112,.061),(1.1,.154,.13,.112,.061),(1.14,.162,.143,.111,.06),(1.19,.166,.131,.109,.055),(1.23,.17,.111,.1,.051),(1.253,.167,.095,.09,.05),(1.273,.151,.082,.078,.051),(1.282,.116,.068,.068,.052),(1.292,.078,.062,.06,.05),(1.3,.063,.057,.056,.047)]
def at(P,z,i,r=0):
    w,d,b,*opening=profile(P,z)
    t=asin(min(.99,opening[0]/w))if opening else 0
    a=t+i*(tau-2*t)
    x=w*sin(a);y=-cos(a)*(d if cos(a)>0 else b)
    if P is shirt:
        y-=.004*exp(-((z-1.13)/.065)**2)*sin(a*3)**2*max(0,cos(a))
    if P is shell:
        # Room for the inside of a lowered sleeve. Keep the lapels fixed.
        x*=1-.205*smooth(1.01,1.145,z)*smooth(1.291,1.258,z)*abs(sin(a))**6
        y+=.005*smooth(.92,.55,z)*cos(7*a)*sin(a)**2
        z-=.009*exp(-((z-1.183)/.067)**2)*smooth(.096,.128,abs(x))
    return (x+r*sin(a),y-r*cos(a),z)
def surface(P,x,z):
    w,d,b,*_=profile(P,z)
    a=asin(min(.999,abs(x)/w))
    return -d*cos(a)-(.004*exp(-((z-1.13)/.065)**2)*sin(a*3)**2*cos(a)if P is shirt else 0)
def front(m,P,rows,col,wt,s=1,pad=.004):
    mesh=[]
    for z,left,right in rows:
        mesh.append([(s*x,surface(P,x,z)-pad,z)for x in [mix(left,right,k/6)for k in range(7)]])
    outfit(m,mesh,col,wt,False,s<0)
    return mesh
def neckline(m,rim):
    # Underlap the turned collar. Use its existing shirt rim so that the
    # V opening remains sealed, including in a raised-chin pose.
    # Carry the shirt opening up the clavicles, then under the jaw. The back
    # of the nape is longer than the front of the throat. Keep the top ring
    # inside the skull and let it follow the head through turns and nods.
    m.label='Neck'
    prev=rim
    for i,a in enumerate(angles(len(rim))):
        x,y,z=m.verts[rim[i]]
        inset=smooth(.25,.80,acos(cos(a)))
        m.verts[rim[i]]=(mix(x,.040*sin(a),inset),mix(y,-.042*cos(a),inset),z)
    for j in range(1,7):
        ring=[]
        for i,a in enumerate(angles(len(rim))):
            s,c=sin(a),cos(a)
            x0,y0,z0=m.verts[rim[i]]
            front=max(c,0)
            if j<=2:
                t=j/2
                x=mix(x0,.038*s,t)
                y=mix(y0,.0015-.041*c,t)
                z=mix(z0,1.302-.006*c,t)
                # The clavicles rise away from the jugular notch.
                hollow=exp(-(x/.008)**2)
                y+=front*sin(pi*t)*(.007+.003*hollow)
                z+=front*sin(pi*t)*(.003-.003*hollow)
            else:
                # z, width, anterior/posterior radius, sagittal centre, slope
                z,w,d,cy,rake=[(1.317,.037,.040,-.0005,.004),
                    (1.332,.038,.042,-.002,.005),
                    (1.351,.042,.045,-.004,.009),
                    (1.368,.044,.047,-.004,.008)][j-3]
                x=w*s
                y=cy-d*c
                z-=rake*c
                # Widen the throat just below the mandibular arch.
                y-=front**2*(.0007,.0027,.0032,.001)[j-3]
            # Paired sternal bands fan out toward the mastoids. Blend
            # their relief into the posterior sweep of the trapezius.
            t=smooth(1.243,1.353,z)
            band=exp(-((acos(c)-(.29+1.09*t))/.255)**2)
            relief=.0024*band*smooth(1.226,1.265,z)*(1-smooth(1.33,1.36,z))
            back=max(0,-c)*smooth(1.326,1.285,z)
            x+=s*(relief+.002*back)
            y-=c*relief
            move=smooth(1.300,1.334,z)
            front_arc=front**2
            head=smooth(1.309-.003*front_arc,1.349-.004*front_arc,z)
            ring.append(m.v((x,y,z),{'Chest':1-move,'Neck':move*(1-head),'Head':move*head}))
        for i in range(len(ring)):
            k=(i+1)%len(ring)
            # The shadow under the chin curves up behind the jaw.
            color=shade if j>=6 else skin
            m.f([ring[k],ring[i],prev[i],prev[k]],color)
        prev=ring
def top(b,c):
    b.label='Shirt'
    zz=sorted({round(value,6) for value in [r[0]for r in shirt]+[1+i*.01 for i in range(27)]})
    rows=[]
    for z in zz:
        row=[]
        for i in range(56):
            x,y,h=at(shirt,z,i/56)
            if abs(x)>.065:
                x=copysign(mix(abs(x),.065+.035*tanh((abs(x)-.065)/.035),smooth(1.04,1.12,z)),x)
            if y<0 and z>1.168:
                t=max(0,(z-1.168)/.122)*max(0,1-abs(x)/.047)
                h-=.073*t
                if t>0:y=surface(shirt,x,h)
            row.append((x,y,h))
        rows.append(row)
    neckline(b,outfit(b,rows,teal,torso)[-1])
    b.label='Detail'
    front(b,shirt,[(z,-.010,.010)for z in zz if z<=1.22],lambda j,i:edge if i==0 or i==5 else '19746c',torso,pad=.002)
    for z in [.976,1.074,1.17]:
        button(b,(0,surface(shirt,0,z)-.003,z),.006,'2b827a',edge,torso)
    for s in (-1,1):
        mesh=front(b,shirt,[(1.201,.041,.043),(1.221,.026,.053),(1.238,.012,.054),(1.257,.024,.055),(1.278,.038,.053),(1.289,.042,.049)],'14615b',torso,s,.006)
        for i in (0,-1):tube(b,[j[i]for j in mesh],.0013,edge,torso)
    tailor.collar(b)
    c.label='Shell'
    zz=sorted({round(value,6) for value in [r[0]for r in shell]+[.56+i*.02 for i in range(36)]+[1.045+i*.01 for i in range(20)]})
    rows=[[at(shell,z,i/56) for i in range(57)]for z in zz]
    rims=pattern.armhole(c,rows,zz,white,jacket)
    c.label='Trim'
    tailor.hem(c,rows)
    for i in (0,-1):
        tube(c,[r[i] for r in rows],.0019,ink,jacket,5)
    tube(c,rows[0],.0017,seam,jacket,5)
    tube(c,[at(shell,z,.5,.001)for z in zz],.001,'a3b1bf',jacket,4)
    for s in (-1,1):
        panel=[(1.0,.06,.062),(1.05,.061,.074),(1.11,.061,.093),(1.156,.059,.11),(1.191,.055,.12),(1.199,.054,.121),(1.216,.053,.094),(1.226,.052,.115),(1.252,.05,.092),(1.274,.051,.078),(1.292,.049,.059),(1.3,.046,.05)]
        rr=front(c,shell,panel,lambda j,i:'f0f3f5' if j>6 else 'ffffff',jacket,s,.007)
        tailor.lapel(c,rr)
        tube(c,[r[-1]for r in rr],.0012,ink,jacket)
        tube(c,[rr[6][-1],rr[6][5],rr[6][4]],.00087,'73879c',jacket)
        tube(c,[r[0]for r in rr],.0012,ink,jacket)
        c.label='Pocket'
        rows=[]
        for i in range(10):
            z=.735+.015*i
            row=[]
            for j in range(11):
                t=.045+j*.011
                x,y,h=at(shell,z,t,.004)
                row.append((s*x,y,h+(.004 if i==0 and j in (0,10)else 0)))
            rows.append(row)
        outfit(c,rows,lambda j,i:'f2f3f3' if j==8 else white,jacket,False,s<0)
        tailor.pocket(c,rows)
        for path in (rows[0],rows[-1],[r[0]for r in rows],[r[-1]for r in rows]):
            tube(c,path,.0014,'526377',jacket)
        c.label='Trim'
    for z in [.788,.95]:
        x=-profile(shell,z)[3]-.021
        button(c,(x,surface(shell,x,z)-.004,z),.0115,white,'526c80',jacket)
        tailor.buttons(c,x,surface(shell,x,z)-.004,z,.0115,jacket,'566e83')
    return rims
def sleeves(m,rims):
    m.label='Sleeve'
    for s in (-1,1):
        n=side(s)
        def arm(x,y,z):
            x=abs(x)
            # A broad, near-linear transfer keeps the inside of the sleeve
            # regular through elbow flexion. The short end spans ease to zero
            # velocity before the cap and before the rolled cuff.
            t=max(0.,min(1.,(x-.274)/.272))
            zone=.125
            if t<zone:f=t*t/(2*zone*(1-zone))
            elif t>1-zone:f=1-(1-t)**2/(2*zone*(1-zone))
            else:f=(t-zone/2)/(1-zone)
            return weights(n+'UpperArm',n+'LowerArm',f)
        rows=[]
        for x,r,d,h in [(.278,.051,.055,1.246),(.318,.05,.054,1.249),(.356,.049,.053,1.249),(.374,.05,.054,1.249),(.389,.05,.054,1.25),(.402,.051,.055,1.25),(.41,.052,.055,1.25),(.421,.051,.054,1.25),(.436,.05,.054,1.249),(.45,.049,.053,1.249),(.474,.048,.052,1.248),(.51,.048,.052,1.247),(.571,.05,.053,1.245),*tailor.cuff()]:
            row=[]
            for a in angles(48):
                fold=.0018*exp(-((x-.41)/.065)**2)*sin(102*x+3*a)
                row.append((x*s,(d+fold)*sin(a)+.004*exp(-((x-.4)/.12)**2),h-(r+fold)*cos(a)+.0045*smooth(.49,.61,x)))
            rows.append(row)
        pattern.sew(m,rims[s],rows,s,n,white,arm)
def build(b,c,old):
    hands(b,old);trousers(b);rims=top(b,c);sleeves(c,rims)
