"""Procedural Aona portrait and swept side pony.

Coordinates used while sculpting are (screen x from centre, screen y, depth
towards viewer), in units of the 1024x1536 concept.  Only the very last
step maps these to metric, right-handed Blender world coordinates.  All
colours are sRGB.  The generation has no dependency on a drawing or texture.
"""
from math import sin, cos, pi, sqrt, exp, atan2
from mathutils import Vector

S = .359/328
TAU = 2*pi
INK = '142033'
HAIR = '0069A8'
SKIN = 'FFDCBE'
CHEEK = 'FFB9A1'

# Keep the exact v1.0.0 order: the descriptor references Blink by index.
VISEME = 'sil PP FF TH DD kk CH SS nn RR aa E ih oh ou'.split()
EXPS = 'Smile Laugh Wink_R Wink_L Surprise Worried Thinking Shy Angry Sad Cry Smug'.split()
KEYS = ['vrc.v_'+v for v in VISEME] + 'Blink Blink_L Blink_R LookUp LookDown BrowUp BrowDown Blush'.split() + [f'EXP_{i:02}_{name}' for i,name in enumerate(EXPS,1)]

def world(p):
    x,y,d=p
    return (x*S, -d*S, 1.666-(y-31)*S)

def side(s):
    return 'Right' if s<0 else 'Left'

PONY = [(-110,91,-77),(-149,78,-92),(-169,123,-105),
        (-184,171,-116),(-190,222,-129),(-187,274,-136),(-179,324,-139)]

def bones():
    out = {f'Ponytail{k+1}':tuple(map(world,PONY[k:k+2])) for k in range(6)}
    for s in [-1,1]:
        a = side(s)
        out[a+'Eye'] = (world((s*34,220,48)),world((s*34,195,48)))
        for k,(p,q) in enumerate([((s*106,200,80),(s*105,271,76)),((s*105,271,76),(s*94,345,73))]):
            out[a+'Fringe'+str(k+1)]=(world(p),world(q))
    return out

def sat(x):
    return min(1,max(0,x))

def lerp(a,b,t):
    return a+(b-a)*t

def cubic(a,b,c,d,t):
    return b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(-a+3*b-3*c+d)))

def sample(path,t):
    u=sat(t)*(len(path)-1)
    i=min(int(u),len(path)-2)
    return tuple(cubic(a,b,c,d,u-i) for a,b,c,d in zip(path[max(i-1,0)],path[i],path[i+1],path[min(i+2,len(path)-1)]))

def grid(m, rows, color, wrap=False, flip=False):
    """Connect matching profile samples. Screen y runs down."""
    for j,(a,b) in enumerate(zip(rows,rows[1:])):
        for i in range(len(a) if wrap else len(a)-1):
            k=(i+1)%len(a)
            seq=[a[i],b[i],b[k],a[k]]
            mat=color(j,i) if callable(color) else color
            m.f(seq[::-1] if flip else seq,mat)

def blendpoint(m,p,shapes,weight='Head'):
    idx=m.v(world(p),weight)
    for key,target in shapes.items():
        if target!=p:
            m.shapes[key][idx]=world(target)
    return idx

# Smooth chin to brow. Radii vary independently to preserve the cheek planes
# in three-quarter profile. The last 15% of each ring recedes under the jaw.
PROFILE=[
 (43, 2,-13, 2),(50,41,-12,46),(66,69,-10,75),(86,89,-8,96),
 (109,101,-7,111),(139,112,-6,121),(169,117,-5,126),
 (191,118,-4,127),(220,119,-3,126),(242,118,-2,124),
 (259,116,-1,123),(276,112,1,118),(294,105,5,111),
 (308,96,10,103),(322,82,18,90),(335,65,31,73),
 (346,46,48,49),(355,25,66,26),(359,2,85,2)]
def profile(y):
    for i in range(len(PROFILE)-1):
        if y<=PROFILE[i+1][0]:
            return sample(PROFILE,(i+sat((y-PROFILE[i][0])/(PROFILE[i+1][0]-PROFILE[i][0])))/(len(PROFILE)-1))[1:]
    return PROFILE[-1][1:]

def socket(x,y,r):
    return 48+sqrt(max(0,r*r-(abs(x)-34)**2-(y-220)**2))

def surface(x,y):
    w,c,d=profile(y)
    front=c+d*sqrt(max(.001,1-(x/w)**2))
    # shallow orbit below a spherical eye cap, softened at its perimeter
    off=sqrt(((abs(x)-53)/32)**2+((y-220)/34)**2)
    if off<1.48:
        t=sat((1.48-off)/.48)
        front=lerp(front,min(front,socket(x,y,69)-2.8),t*t*(3-2*t))
    front+=7.6*exp(-(x/11)**2-((y-256)/12)**2)
    front+=2.5*exp(-(x/8)**2-((y-242)/21)**2)
    return front

def skull(m):
    rows=[]
    for j in range(44):
        y=sample(PROFILE,j/43)[0]
        w,c,d=profile(y)
        row=[]
        for i in range(68):
            a=(i-34)*TAU/68
            x=w*sin(a)
            h=y-sat((y-285)/74)**1.5*max(0,(.77-cos(a)))*22
            z=c+d*cos(a)
            if cos(a)>0:
                z=surface(x,y)
            row.append(m.v(world((x,h,z)),'Head'))
        rows.append(row)
    grid(m,rows,SKIN,True)
    # Small crown/chin caps are hidden by the hair and neck in neutral.
    m.f(rows[0],SKIN)
    m.f(rows[-1][::-1],SKIN)

def ribbon(m,n,path,color,keys=(),weight='Head',rear=False):
    """Flat brush stroke following a spatial path. Width is a half-width."""
    rows=[]
    def point(t,i,key):
        x,y,z,w=path(t,key)
        u,v,*_=path(max(0,t-.001),key)
        a,b,*_=path(min(1,t+.001),key)
        d=max(.00001,((b-v)**2+(a-u)**2)**.5)
        return x-i*w*(b-v)/d, y+i*w*(a-u)/d, z
    for j in range(n+1):
        t=j/n
        rows.append([blendpoint(m,point(t,i,None),{k:point(t,i,k) for k in keys},weight) for i in [-1,1]])
    grid(m,rows,color,flip=not rear)

def disc(m,point,color,n=28,rings=4,keys=(),weight='Head',flip=False):
    rows=[]
    for j in range(1,rings+1):
        row=[]
        r=j/rings
        for i in range(n):
            a=TAU*i/n
            row.append(blendpoint(m,point(a,r,None),{k:point(a,r,k) for k in keys},weight))
        rows.append(row)
    # First loop encloses a small flat patch.
    m.f(rows[0] if flip else rows[0][::-1],color(0,0) if callable(color) else color)
    grid(m,rows,color,True,not flip)

def ears(m,s):
    rows=[]
    # Elliptical helix and concha. Tilt the rim outwards by about 40 degrees.
    segments=[(.06,4,'EFA783'),(.34,3,'EFA783'),(.52,5,'D88E72'),(.62,10,'FAC29F'),(.75,14,SKIN),(.9,13,SKIN),(1,6,'F6C09E'),(.93,-4,'EAA07C'),(.53,-12,'EAA07C'),(.08,-14,SKIN)]
    for r,z,_ in segments:
        ring=[]
        for i in range(24):
            a=TAU*i/24
            x=119.5+r*(19*cos(a)-4*sin(a))+z*.62
            y=252+30*r*sin(a)
            d=15+z-r*11*cos(a)
            ring.append(m.v(world((x*s,y,d)),'Head'))
        rows.append(ring)
    grid(m,rows,lambda j,i:segments[j][2],True,s>0)
    m.f(rows[0][::-1] if s>0 else rows[0],'EFA783')
    m.f(rows[-1] if s>0 else rows[-1][::-1],'EAA07C')

def eye(m,s):
    wink=KEYS[25 if s<0 else 26]
    close=['Blink','Blink_'+side(s)[0],wink,KEYS[24],KEYS[33]]
    moves=['LookUp','LookDown',KEYS[27],KEYS[28],KEYS[29],KEYS[30],KEYS[31],KEYS[32],KEYS[34]]
    gaze={side(s)+'Eye':.9,'Head':.1}
    def place(x,y,r,k,iris=False):
        if k=='LookUp':
            y-=4 if iris else 1.5
        if k=='LookDown':
            y+=4 if iris else 1.5
        if k==KEYS[27]:
            if iris:
                x=lerp(51,x,.82)
                y=lerp(224,y,.8)
            else:
                y=219+(y-221)*1.07
        if k in (KEYS[28],KEYS[29],KEYS[30],KEYS[31],KEYS[32],KEYS[34]):
            lean={KEYS[28]:.06,KEYS[29]:-.1*s,KEYS[30]:.03,KEYS[31]:-.22,KEYS[32]:.15,KEYS[34]:-.12*s}[k]
            y=224+(y-224)*(.80 if k==KEYS[31] else .89)+lean*(x-53)
            if iris:
                x+=4*s if k==KEYS[29] else 0
        d=socket(x,y,r)
        return (s*x,y,d)
    def aperture(a,r,k):
        x=53+r*30.5*cos(a)
        y=221+33*r*sin(a)+2*r*cos(a)
        if k in close:
            x=lerp(53,x,.83)
            return s*x,y,socket(x,y,67.8)
        return place(x,y,69,k)
    disc(m,aperture,lambda j,i:'DBDFE4' if j>=4 and 16<=i<=31 else 'FFFEFA',32,6,moves+close,flip=s<0)
    def oval(cx,cy,w,h,rad,col,rings=2,n=20,weight=gaze):
        def pos(a,r,k):
            return place(cx+w*r*cos(a),cy+h*r*sin(a),rad,k,True)
        disc(m,pos,col,n,rings,moves,weight,s<0)
    oval(51,225,15.8,25.3,70.0,'071725',4,32)
    # Concentric and angular samples produce the blue aqueous lower rim.
    iris_cols=['0C2B4B','0E3B61','104E78','075B91','006CB2','007DBF','008FD1','19A8DC','38BCE5']
    def pigment(j,i):
        q=(j+1.5)/6*sin((i+.5)*TAU/32)
        return iris_cols[round(sat((q+.9)/1.85)*8)]
    oval(51,225,14.1,23.6,70.7,pigment,6,32)
    oval(51,225,5.7,10.8,71.3,'08192B',3,20)
    oval(51,226,3.9,7.6,71.75,'133354',2,16)
    oval(51+5*s,211.8,6.4,8.7,72.4,'102638',2,18)
    oval(51+5*s,211.8,5.5,7.7,73.0,'FFFFFF',2,18)
    oval(51-6*s,239,2.4,2.8,71.65,'7DDBED',1,12)
    # Variable-width black upper lash and tapered tips.
    rows=[]
    for j in range(33):
        t=j/32
        a=pi*lerp(.97,-.19,t)
        w=.045+6.2*sin(pi*t)**.67
        def lash(i,k):
            x=53+(30.3+i*w)*cos(a)
            y=221+(32.1+i*w)*(-sin(a))+2*cos(a)
            if k in close:
                h=223+10*((x-53)/32)**2-i*w
                # If both FX and auto-blink fire, park the upper
                # lash under the cheek instead of reflecting the arc.
                limit=.5*(socket(x,y,73.6)+surface(x,2*h-y))-1.8
                return (s*lerp(53,x,.94),h,min(socket(x,h,69.3),limit))
            return place(x,y,73.6,k)
        rows.append([blendpoint(m,lash(i,None),{k:lash(i,k) for k in moves+close}) for i in (-.55,.45)])
    grid(m,rows,'1A2028',flip=s<0)
    # Upper and lower lid patches meet above the eye. The iris remains
    # attached to the same gaze pivot during partial and combined blinks.
    # Keep FX closures independent of the blink driven by the SDK.
    # Both can reach 100 percent at once, so sharing their mask vertices
    # would double the lid excursion and push the lashes off the face.
    for group in (close[:2],close[2:]):
        for direction in (-1,1):
            patch=[]
            for j in range(5):
                row=[]
                for i in range(21):
                    a=pi*(1-i/20)
                    x=53+34.5*cos(a)
                    def lid(k):
                        low=221+2*cos(a)+direction*(42*sin(a)+6)
                        high=221+2*cos(a)+direction*(34.3*sin(a))
                        if k in group:
                            high=223+10*cos(a)**2-2*direction
                        y=lerp(low,high,j/4)
                        d=socket(x,y,78 if k in group else 72.5) if j else surface(x,y)-3
                        return x*s,y,d
                    row.append(blendpoint(m,lid(None),{k:lid(k) for k in group}))
                patch.append(row)
            grid(m,patch,SKIN,flip=s*direction>0)
        # Closed lash has its own arc. Additive Blink + Wink must not fold
        # the original upper arc inside out over the cheek.
        def closed(t,k):
            x=22+63*t
            h=223+10*((x-53)/32)**2
            d=socket(x,h,79.5 if k in group else 54)
            return s*x,h,d,.06+3.1*sin(t*pi)**.72
        ribbon(m,26,closed,'1A2028',group)
    # Brow lift and tilt are independent of eye pigment motion.
    def brow(t,k):
        x=17+74*t
        y=168-12*sin(pi*t)+3*t
        y+= {'BrowUp':-11,'BrowDown':10,KEYS[23]:-2,KEYS[24]:-4,wink:-3,KEYS[27]:-13,KEYS[28]:3,KEYS[29]:s*7,KEYS[30]:3,KEYS[31]:15,KEYS[32]:5,KEYS[33]:9,KEYS[34]:s*8}.get(k,0)
        y+=(t-.5)*{KEYS[28]:18,KEYS[29]:-8*s,KEYS[30]:12,KEYS[31]:-25,KEYS[32]:27,KEYS[33]:30,KEYS[34]:-9*s}.get(k,0)
        return s*x,y,surface(x,y)+2.1,.08+3.45*sin(pi*t)**.61
    browkeys=['BrowUp','BrowDown']+KEYS[23:]
    def eyebrow(t,k):
        return brow(t if s>0 else 1-t,k)
    ribbon(m,20,eyebrow,INK,browkeys)
    def fill(t,k):
        x,y,d,w=eyebrow(t,k)
        return x,y,d+.85,w*.48
    ribbon(m,20,fill,'135B89',browkeys)
    def tear(a,r,k):
        x=s*(71+r*4*cos(a))
        y=251+r*7*sin(a)
        return x,y,surface(x,y)+(3 if k==KEYS[33] else -7)
    disc(m,tear,'8FD8EE',16,2,[KEYS[33]],flip=s<0)
    for j in range(3):
        def blush(t,k):
            x=65+6*j+5*t
            y=268-8*t
            return s*x,y,surface(x,y)+(2 if k in ('Blush',KEYS[30]) else -6),.08+1.2*sin(t*pi)
        ribbon(m,6,blush,CHEEK,['Blush',KEYS[30]])

def mouth(m):
    # width, height, vertical centre, upward curl, asymmetry, upper arc
    # Neutral is only just parted so speech keys can be added to an expression.
    base=(25,1.7,296,5,0,0)
    phonemes=[
        (24,1.25,296,4,0,0),(25,1.1,298,1,0,0),(25,6,298,1,0,0),
        (24,8,298,1,0,0),(28,10,298,1,0,0),(26,12,298,2,0,0),
        (20,10,297,0,0,0),(28,5,296,2,0,0),(27,7,297,3,0,0),
        (19,13,298,1,0,0),(27,14.7,298,2,0,.12),
        (31,11,298,5,0,.12),(29,9,297,3,0,0),
        (18,15,298,1,0,0),(15,11,298,0,0,0)]
    moods=[
        (37,25,307,13,0,.18),(42,27,304,14,0,.2),(32,10,297,8,5,.12),(32,10,297,8,-5,.12),
        (17,21,300,0,0,0),(21,2,301,-5,2,0),(16,1.3,298,0,3,0),
        (23,1.6,298,5,0,0),(25,3,300,-6,0,0),(21,2,302,-8,0,0),
        (27,14,302,-6,0,0),(29,2,297,6,-7,0)]
    controls=dict(zip(KEYS[:15],phonemes))
    controls.update(zip(KEYS[23:],moods))
    def point(t,u,k,layer):
        w,h,y,c,b,f=controls.get(k,base)
        X=t*w
        Y=y+h*u*(1+f*t*t)+b*t-c*t*t
        return X,Y,surface(X,Y)+layer*.72
    # Radial rings of the mouth.  A tapered dark outline surrounds the cavity.
    def outer(a,r,k):
        return point(cos(a)*r,sin(a)*r,k,2.1)
    disc(m,outer,'431F21',40,6,controls)
    def inside(a,r,k):
        h=controls.get(k,base)[1]
        return point(cos(a)*r*.94,sin(a)*r*max(.02,1-1.75/h),k,2.9 if h>3 else .4)
    disc(m,inside,'965653',40,6,controls)
    # Lower lip of light on the tongue.
    rows=[]
    for i in range(21):
        t=(i-10)/10*.81
        def tongue(z,k):
            h=controls.get(k,base)[1]
            top=-.28+.98*t*t
            low=sqrt(.914**2-t*t)
            return point(t,lerp(top,low,z),k,3.6 if h>6 else .2)
        rows.append([blendpoint(m,tongue(j/5,None),{k:tongue(j/5,k) for k in controls}) for j in range(6)])
    grid(m,rows,'E98074',flip=True)

SHADOW='004C80'
DEEP='00395F'
GLOSS='1889C1'

def hairstyle(m):
    # The cap retreats over the ears, with a fitted under-layer.
    def cap(a,u):
        h=abs(a)
        limit=105+66*sat(h/1.1)+28*sat((h-.9)/.5)+94*sat((h-1.52)/.50)+13*sat((h-1.9)/.8)+6*sin(13*a)*sat((h-1.9)/.65)
        phi=.012+u*atan2(sqrt(154**2-(185-limit)**2),185-limit)
        k=sin(phi)
        return (145*k*sin(a),185-154*cos(phi),-13+156*k*cos(a))
    rows=[]
    n=72
    for j in range(22):
        row=[]
        for i in range(n):
            a=TAU*(i/n-.5)
            x,y,z=cap(a,min(1,j/20))
            if j==21:
                x*=.70
                y-=8
                z*=.68
            row.append(m.v(world((x,y,z)),'Head'))
        rows.append(row)
    def tint(j,i):
        h=abs(i+.5-n/2)
        if j>=20: return DEEP
        if j>=16 and h>21: return SHADOW
        if j>17 and h>14: return '00538C'
        return HAIR
    grid(m,rows,tint,True)
    m.f(rows[0],HAIR)
    m.f(rows[-1][::-1],DEEP)

    # Glints and shadow edges follow the nape flow towards the hair tie.
    grooves=[
        ((-89,89),(-15,72),(65,79),'005B96',1.05),
        ((-110,108),(-11,88),(101,116),'00598F',1.35),
        ((-101,134),(-12,162),(126,134),'00578E',1.35),
        ((-109,123),(-18,209),(119,185),'005A90',1.45),
        ((-104,139),(-64,236),(52,245),'004978',1.22),
        ((-93,181),(-99,232),(-28,268),'003F6E',1.14),
        ((-66,64),(-60,69),(-58,77),'137AB5',2.70),
        ((-53,59),(-45,66),(-39,74),'1382B9',2.58),
        ((-37,59),(-29,64),(-26,69),'1685B8',1.90)]
    for a,b,c,col,width in grooves:
        def stroke(t,k):
            x,y=[u*(1-t)**2+2*v*t*(1-t)+w*t*t for u,v,w in zip(a,b,c)]
            d=-13-156*sqrt(max(.0001,1-(x/145)**2-((y-185)/154)**2))
            return x,y,d-1.7,.04+width*sin(pi*t)**.68
        ribbon(m,19,stroke,col,rear=True)

    def fringe(s):
        def weights(t,p):
            x,y,d=p
            b=sat((y-191)/62)
            c=sat((y-250)/72)
            return {k:v for k,v in [('Head',1-b),(side(s)+'Fringe1',b*(1-c)),(side(s)+'Fringe2',b*c)] if v>.00001}
        return weights
    def pony(t,p):
        q=sat(t)*5.86
        i=int(q)
        if i>=5:
            return {'Ponytail6':1.}
        a=q-i
        fade=sat(t/.19)
        return {k:v for k,v in [('Head',1-fade),(f'Ponytail{i+1}',fade*(1-a)),(f'Ponytail{i+2}',fade*a)] if v>.00001}

    def lock(path,color=HAIR,dark=SHADOW,weight=None,ink=0,shine=(),steps=18,sides=12):
        # Framed oval sections follow a full 3D centreline. The polished
        # coloured ribbons below are sampled directly on the section facets.
        rows=[]
        for j in range(steps+1):
            t=j/steps
            x,y,d,w,h=sample(path,t)
            w,h=max(.22,w),max(.2,h)
            center=Vector((x,y,d))
            T=(Vector(sample(path,t+.002)[:3])-Vector(sample(path,t-.002)[:3])).normalized()
            E=Vector((T.y,-T.x,0)).normalized()
            N=E.cross(T)
            wt=weight(t,center) if weight else 'Head'
            row=[]
            for i in range(sides):
                a=i*TAU/sides
                p=center+E*(w*sin(a))+N*(h*cos(a))
                if weight is not pony and abs(p.x)<112 and p.y<75:
                    p.y=lerp(p.y,max(p.y,33+.0031*p.x*p.x),sat((110-abs(p.x))/35))
                row.append(m.v(world(p),wt))
            rows.append(row)
        def paint(j,i):
            delta=abs((i+.5+sides/2)%sides-sides/2)
            if delta<sides*.245: return color
            if delta<sides*.365: return dark
            return dark if weight is not pony else '005A96'
        grid(m,rows,paint,True)
        m.f(rows[0],dark)
        m.f(rows[-1][::-1],dark)

        def accent(t0,t1,angle0,angle1,breadth,col):
            # angular width varies with the profile. Use an existing vertex
            # row so the ink and streaks deform with the same weight field.
            a=round(t0*steps)
            b=round(t1*steps)
            brush=[]
            for j in range(a,b+1):
                t=(j-a)/(b-a)
                mid=lerp(angle0,angle1,t)
                h=(.025+.975*sin(t*pi)**.6)*breadth
                strip=[]
                p=sample(path,j/steps)
                wt=weight(j/steps,p[:3]) if weight else 'Head'
                for k in (-1,0,1):
                    u=(mid+k*h)%sides
                    i=int(u)
                    p1=Vector(m.verts[rows[j][i]])
                    p2=Vector(m.verts[rows[j][(i+1)%sides]])
                    loc=p1.lerp(p2,u-i)
                    loc+=(loc-Vector(world(p[:3]))).normalized()*.00092
                    strip.append(m.v(tuple(loc),wt))
                brush.append(strip)
            grid(m,brush,col)
        if ink:
            accent(.20,.99,ink*.8,ink*1.06,.125,'003357')
        for streak in shine:
            accent(*streak,GLOSS)

    # Short nape feathers tail into the ear line.
    for s in (-1,1):
        lock([(100*s,143,-75,19,16),(121*s,200,-65,23,22),
              (123*s,255,-48,13,12),(109*s,284,-29,.4,.5)],'00588E',DEEP,steps=13)
        lock([(95*s,154,-100,24,14),(106*s,209,-94,20,13),
              (100*s,254,-78,15,12),(88*s,294,-57,.4,.5)],'00578C',DEEP,steps=13)
        # Outer swept tufts and temple locks.
        lock([(46*s,56,26,15,20),(89*s,74,35,20,17),(128*s,110,38,23,20),
              (146*s,165,36,13,15),(146*s,227,33,.3,.4)],ink=1.55*s)
        lock([(55*s,65,68,26,17),(98*s,113,82,31,23),(121*s,155,72,23,22),
              (129*s,204,60,16,13),(114*s,243,51,.28,.4)],ink=2*s)
        lock([(104*s,154,68,12,18),(113*s,199,68,13,17),(115*s,259,60,9,12),
              (111*s,315,56,8,9),(98*s,350,58,.35,.4)],'005995',DEEP,weight=fringe(s),ink=1.9*s)
        lock([(89*s,142,86,18,21),(101*s,188,89,14,18),(102*s,245,86,13,16),
              (101*s,296,76,11,13),((85 if s>0 else 87)*s,352,68,.45,.45)],
             weight=fringe(s),ink=-2*s,shine=[(.35,.52,1*s,.9*s,.23)])
    # Fan of asymmetric bangs, from the two temples into the centre part.
    lock([(-6,55,63,29,26),(-57,79,91,33,20),(-92,132,104,20,19),
          (-103,191,99,13,16),(-87,230,95,.4,.5)],ink=-1.93,
         shine=[(.33,.47,.45,.82,.25),(.33,.5,-.16,-.05,.34)],steps=22)
    lock([(30,54,57,24,20),(77,83,87,24,20),(98,137,99,19,22),
          (108,196,91,14,14),(91,244,91,.35,.6)],ink=1.79,
         shine=[(.34,.5,-.6,-.26,.26),(.36,.48,.05,.31,.3)],steps=22)
    lock([(12,56,68,26,29),(-21,78,108,25,18),(-36,119,132,17,13),
          (-46,155,132,8,10),(-62,180,123,.4,.25)],ink=-1.75,
         shine=[(.50,.65,0,.2,.36)])
    lock([(14,55,69,26,24),(-1,87,117,22,17),(-12,141,141,13,13),
          (-24,189,137,.43,.4)],ink=-1.95)
    lock([(30,55,68,16,21),(38,91,117,11,17),(34,151,138,11,14),
          (22,195,134,.5,.47)],ink=2.1)
    lock([(8,52,61,30,17),(15,81,109,24,19),(17,136,141,20,16),
          (9,176,143,12,11),(-7,207,137,.36,.43)],ink=2.1,
         shine=[(.31,.50,-.2,-.42,.23),(.37,.55,-.84,-1.02,.16)],steps=22)
    # A little countercurl at the part, visible against the sky line.
    lock([(29,77,42,8,7),(71,50,34,6,9),(111,53,23,5,7),(141,78,12,.35,.43)],steps=14,sides=8)
    # Side pony tied at the wearer's right. The six-joint envelope follows
    # the same arclength coordinate on every strand of the fan.
    lock([(-84,117,-72,16,24),(-123,108,-93,32,32),(-132,146,-105,31,26),
          (-135,196,-113,25,25),(-141,226,-103,11,17),(-165,258,-95,.4,.5)],
         '005A95',DEEP,weight=pony,ink=1.8,steps=16)
    lock([(-97,108,-79,13,21),(-135,85,-87,26,31),(-169,127,-96,33,36),
          (-178,178,-127,36,36),(-171,242,-131,31,29),(-160,290,-128,12,13),(-130,303,-124,.5,.5)],
         '005995',DEEP,weight=pony,ink=1.85,steps=23)
    lock([(-107,98,-78,23,26),(-143,83,-102,24,27),(-165,138,-122,32,36),
          (-176,194,-156,32,31),(-179,260,-169,29,25),(-188,301,-175,14,18),(-208,315,-171,.35,.5)],
         '005B9A',DEEP,weight=pony,steps=23)
    lock([(-104,105,-77,14,17),(-148,78,-94,20,26),(-185,125,-90,30,33),
          (-207,205,-114,31,25),(-211,267,-131,19,17),(-180,304,-146,.35,.5)],
         '005A97',DEEP,weight=pony,ink=-2,steps=23)
    lock([(-110,97,-76,17,21),(-149,78,-75,22,25),(-176,142,-66,26,31),
          (-182,211,-92,28,28),(-175,272,-98,23,25),(-162,315,-101,12,14),(-151,325,-104,6,7),(-134,328,-109,.35,.5)],
         '00548E',DEEP,weight=pony,ink=1.7,steps=23)
    lock([(-101,97,-69,16,22),(-147,66,-72,16,21),(-183,106,-65,20,24),
          (-213,197,-86,21,21),(-228,251,-98,12,14),(-207,297,-103,.35,.5)],
         weight=pony,ink=-1.8,shine=[(.3,.44,.4,.1,.23)],steps=23)
    lock([(-98,97,-76,12,20),(-149,68,-81,11,15),(-184,107,-75,14,22),
          (-205,166,-95,13,14),(-243,224,-104,6,9),(-238,276,-111,.35,.5)],
         weight=pony,ink=-1.3,steps=23,sides=10)
    lock([(-110,99,-75,14,18),(-144,78,-70,21,23),(-165,140,-56,23,25),
          (-186,220,-78,24,22),(-185,283,-82,17,20),(-197,315,-90,10,12),(-208,322,-93,6,8),(-230,320,-97,.35,.5)],
         '005C99',DEEP,weight=pony,ink=-1.9,steps=23)

def build(face,hair,rig):
    for key in KEYS:
        face.shapes[key]={}
    skull(face)
    for s in (-1,1):
        ears(face,s)
        eye(face,s)
    def nose(t,k):
        x=4+2.5*sin(pi*t)
        y=254+11*t
        return x,y,surface(x,y)+1.2,.03+1.25*sin(pi*t)**.65
    ribbon(face,10,nose,'A8614B')
    mouth(face)
    hairstyle(hair)
