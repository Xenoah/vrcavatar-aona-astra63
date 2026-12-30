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

def occipital(d, slope):
    """Smooth depth correction behind the auricle, in concept units.

    Hold the anterior head fixed through the ear graft. The derivative
    eases into uniform compression over 24 units so no crease appears
    at the transition or in the base layer of the gathered hair.
    """
    t=max(0.,-d-12.)
    return d+slope*(t*t/48 if t<24 else t-12)


# Swing the original hank around the centre of the scalp so every swept
# section, specular strip and joint shares the same posterior pivot.
def posterior(p):
    x,y,d=p
    a=pi/7
    x,d=x*cos(a)-(d+13)*sin(a),x*sin(a)+(d+13)*cos(a)-13
    # Move the entire fan and all six joints with the tie. Its length
    # and the segment lengths stay fixed as the occiput comes forward.
    return x,y,d+24

PONY = [posterior(p) for p in PONY]

def bones():
    out = {f'Ponytail{k+1}':tuple(map(world,PONY[k:k+2])) for k in range(6)}
    for s in [-1,1]:
        a = side(s)
        out[a+'Eye'] = (world((s*15,224,23)),world((s*15,199,23)))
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
    # Carve out the recessed white of each eye. The tapered edge is
    # covered by the continuous skin folds between orbit and aperture.
    off=sqrt(((abs(x)-53)/32.5)**2+((y-221)/36)**2)
    if off<1.79:
        t=sat((1.79-off)/.41)
        front=lerp(front,108.6-.44*(abs(x)-53),t*t*(3-2*t))
        t=sat((1.30-off)/.2)
        front=lerp(front,93.6-.44*(abs(x)-53),t*t*(3-2*t))
    front+=7.6*exp(-(x/11)**2-((y-256)/12)**2)
    front+=2.5*exp(-(x/8)**2-((y-242)/21)**2)
    return front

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

def eye(m,s):
    wink=KEYS[25 if s<0 else 26]
    close=['Blink','Blink_'+side(s)[0],wink,KEYS[24],KEYS[33]]
    moves=['LookUp','LookDown',KEYS[27],KEYS[28],KEYS[29],KEYS[30],KEYS[31],KEYS[32],KEYS[34]]
    from ocular import sculpt
    sculpt(m,s,close,moves)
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
    # Water sits on top of the lower lid as it folds over the cheek.
    # Let the tip follow the spherical rim and the bulb sit on the face.
    def drop(a,r,k,scale=1,offset=0):
        v=r*sin(a)
        x=s*(68+scale*r*6.5*cos(a)*(.86+.32*v))
        y=260+scale*12*v
        d=surface(x,y)
        if k==KEYS[33]:
            d=max(d+2,socket(x,y,79.8))+offset
        else:
            d-=6
        return x,y,d
    disc(m,drop,'359FC8',20,3,[KEYS[33]],flip=s<0)
    disc(m,lambda a,r,k:drop(a,r,k,.83,.85),'8BDDF5',20,3,[KEYS[33]],flip=s<0)
    def dew(a,r,k):
        x=s*(68+1.9*r*cos(a))+2
        y=261+3.4*r*sin(a)
        d=surface(x,y)
        return x,y,max(d+3.8,socket(x,y,79.8)+1.8) if k==KEYS[33] else d-6
    disc(m,dew,'F7FFFF',12,2,[KEYS[33]],flip=s<0)
    for j in range(3):
        def blush(t,k):
            x=65+6*j+5*t
            y=268-8*t
            return s*x,y,surface(x,y)+(2 if k in ('Blush',KEYS[30]) else -6),.08+1.2*sin(t*pi)
        ribbon(m,6,blush,CHEEK,['Blush',KEYS[30]])

SHADOW='004C80'
DEEP='00395F'
GLOSS='1889C1'

def hairstyle(m):
    # Shape all cap and crest sections in the same local chart, then
    # shorten their depth together. The face-framing locks stay put.
    def mantle(p):
        x,y,d=p
        return world((x,y,occipital(d,.266)))

    # The cap retreats over the ears, with a fitted under-layer.
    def cap(a,u):
        h=abs(a)
        limit=105+66*sat(h/1.1)+39*sat((h-.9)/.5)+88*sat((h-1.51)/.44)+7*sat((h-1.92)/.8)+6*sin(13*a)*sat((h-1.9)/.65)
        phi=.012+u*atan2(sqrt(154**2-(185-limit)**2),185-limit)
        k=sin(phi)
        return (145*k*sin(a),185-154*cos(phi),-13+156*k*cos(a))
    rows=[]
    n=52
    for j in range(14):
        row=[]
        for i in range(n):
            a=TAU*(i/n-.5)
            x,y,z=cap(a,min(1,j/12))
            if j==13:
                x*=.70
                y-=8
                z*=.68
            row.append(m.v(mantle((x,y,z)),'Head'))
        rows.append(row)
    def tint(j,i):
        h=abs(i+.5-n/2)
        if j>=12: return DEEP
        if j>=10 and h>15: return SHADOW
        if j>=10 and h>10: return '00538C'
        return HAIR
    grid(m,rows,tint,True)
    m.f(rows[0],HAIR)
    m.f(rows[-1][::-1],DEEP)

    # Raised combed sections follow an ellipsoidal scalp. Bury both edges
    # beneath the cap, then lift and tilt the ridge in the direction of flow.
    # Their projected guides start at the part or nape and run to the tie.
    centre=Vector((0,185,-13))
    def project(p):
        d=p-centre
        d/=sqrt((d.x/145)**2+(d.y/154)**2+(d.z/156)**2)
        return centre+d
    def crest(guide,breadth,lift,tone,phase=0.,steps=9,glint=None):
        rows=[]
        for j in range(steps+1):
            t=j/steps
            v=project(Vector(sample(guide,t)))
            tangent=project(Vector(sample(guide,t+.002)))-project(Vector(sample(guide,t-.002)))
            along=(v-centre).normalized()
            cross=along.cross(tangent).normalized()
            # Each buried end collapses to one vertex; only the
            # visible sections need a full six-point profile.
            if j in (0,steps):
                rows.append([m.v(mantle(v-along*1.3),'Head')])
                continue
            row=[]
            body=sin(pi*t)**.68
            w=.65+breadth*body*(1+.12*sin(phase+5*t))
            for u,h in [(-1,-.30),(-.77,.06),(-.30,.74),(.19,1),(.72,.34),(1,-.3)]:
                p=project(v+cross*(w*u))
                k=sat((p.y-30.8)/13)
                p+=(p-centre).normalized()*(k*lift*h*body-1.3*(1-body))
                row.append(m.v(mantle(p),'Head'))
            rows.append(row)
        def tone_at(j,i):
            t=(j+.5)/steps
            if i==0:return '00477B'
            if i==4:return SHADOW
            if t<.10 or t>.88:return '005B96'
            if i==1:return '00629D'
            if i==2:
                if glint is None and abs(t-.39-.07*sin(phase))<.075:return '1384BD'
                if glint is not None and j in glint:return '0C7AB3'
            return tone if i in (2,3) else HAIR
        for i in range(5):
            m.f([rows[0][0],rows[1][i+1],rows[1][i]],tone_at(0,i))
            m.f([rows[-2][i+1],rows[-1][0],rows[-2][i]],tone_at(steps-1,i))
        grid(m,rows[1:-1],lambda j,i:tone_at(j+1,i),flip=True)
    knot=(-71,93,-123)
    # Asymmetrical wind-swept crown, with a few narrower companion ridges.
    for s in (-1,1):
        crest([(18,35,18),(53*s,55,81),(101*s,92,76),(126*s,151,48)],
              24,9,HAIR,1.2*s)
        crest([(14,33,29),(64*s,47,27),(108*s,85,27),(141*s,165,18)],
              21,11,'0573AF',2*s)
        crest([(20,34,45),(59*s,49,90),(83*s,105,105),(118*s,134,68)],
              9,6,'0C76AF',3*s,11)
        crest([(116*s,137,14),(119*s,104,-23),(82*s,67,-59),knot],
              18,8,'0067A4',1.7*s)
    crest([(60,46,56),(28,36,27),(-47,51,-6),(-90,89,-57),knot],
          17,8,'0571AB',.3)
    crest([(110,92,6),(63,52,-48),(-8,54,-77),knot],
          17,9,'006FB0',2.7)
    # Gathered back. The offsets accentuate the change of direction around
    # the crown, with a tighter rhythm near the band and a soft nape.
    for i,guide in enumerate([
      [(136,150,8),(117,117,-81),(29,90,-130),knot],
      [(134,177,-51),(101,154,-112),(21,127,-155),knot],
      [(112,237,-86),(86,193,-133),(-6,160,-169),knot],
      [(60,275,-110),(39,243,-153),(-34,185,-163),knot],
      [(-9,293,-105),(-44,239,-155),(-75,175,-156),knot],
      [(-89,265,-84),(-101,218,-124),(-98,135,-129),knot],
      [(-130,216,-57),(-133,146,-76),(-111,95,-96),knot]]):
        crest(guide,[18,22,27,29,25,19,15][i],8 if i<5 else 6,
              [HAIR,'056AA3','006399'][i%3],i*.81)

    # Sweep over the temples in staggered arcs. The upper sections
    # gather back; the lower ones run tangent to the ear instead of
    # stopping in the middle of the flat band above the helix.
    for s in (-1,1):
        crest([(121*s,111,47),(137*s,146,11),(133*s,138,-58),
               (102*s,107,-99),(71*s,93,-119)],20,10,'0573AF',.42*s,glint=(3,4))
        crest([(132*s,136,54),(144*s,171,8),(130*s,153,-65),
               (105*s,122,-111),(74*s,97,-134)],15,13,HAIR,1.6*s,glint=(4,))
        crest([(129*s,158,64),(146*s,189,21),(140*s,184,-35),
               (125*s,162,-85),(92*s,125,-123)],21,10,'0571AB',2.27*s,glint=())
        crest([(140*s,180,42),(144*s,202,5),(141*s,208,-32),
               (123*s,188,-73),(88*s,145,-130)],13,9,'00629D',.7*s,9,glint=(5,))
        crest([(141*s,153,35),(144*s,180,-4),(139*s,167,-49),
               (109*s,128,-94)],6,15,'0571AB',.53*s,8,glint=(2,))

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

    def lock(path,color=HAIR,dark=SHADOW,weight=None,ink=0,shine=(),steps=15,sides=10):
        # Framed oval sections follow a full 3D centreline. The polished
        # coloured ribbons below are sampled directly on the section facets.
        rows=[]
        for j in range(steps+1):
            t=j/steps
            x,y,d,w,h=sample(path,t)
            w,h=max(.22,w),max(.2,h)
            bias=.32*sin(path[0][0]*.37+path[1][1])
            fold=bias*sin(pi*t)+.21*sin(2*pi*t)
            center=Vector((x,y,d))
            T=(Vector(sample(path,t+.002)[:3])-Vector(sample(path,t-.002)[:3])).normalized()
            E=Vector((T.y,-T.x,0)).normalized()
            N=E.cross(T)
            wt=weight(t,center) if weight else 'Head'
            row=[]
            for i in range(sides):
                a=i*TAU/sides+fold
                lift=1+.04*cos(3*a+bias)*sin(pi*t)
                p=center+E*(w*sin(a))+N*(lift*h*cos(a))
                if weight is not pony and abs(p.x)<112 and p.y<75:
                    p.y=lerp(p.y,max(p.y,33+.0031*p.x*p.x),sat((110-abs(p.x))/35))
                if weight is pony:
                    p=posterior(p)
                row.append(m.v(world(p) if weight is pony else mantle(p),wt))
            rows.append(row)
        def paint(j,i):
            # Highlights roll across the twisted lock. Offset the reflected
            # band on the back so both sides of the pony show its curvature.
            delta=abs((i+.5+sides/2)%sides-sides/2)/sides
            u=(j+.5)/steps
            crest=.36+.074*sin(path[1][0]*.13)
            facing=delta if weight is not pony else min(delta,.5-delta)
            if facing<.089 and abs(u-crest)<.071:
                return '107DB6' if delta<.25 else '0C74AF'
            if u>.9:return dark if facing>.11 else '005990'
            if facing<.12:return color if delta<.25 else '0069A8'
            if facing<.19:return '005E9A' if delta<.25 else '00538C'
            return dark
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
                axis=world(posterior(p[:3])) if weight is pony else mantle(p[:3])
                for k in (-1,0,1):
                    u=(mid+k*h)%sides
                    i=int(u)
                    p1=Vector(m.verts[rows[j][i]])
                    p2=Vector(m.verts[rows[j][(i+1)%sides]])
                    loc=p1.lerp(p2,u-i)
                    loc+=(loc-Vector(axis)).normalized()*.00092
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
              (123*s,255,-48,13,12),(109*s,284,-29,.4,.5)],'00588E',DEEP,steps=9,sides=8)
        lock([(95*s,154,-100,24,14),(106*s,209,-94,20,13),
              (100*s,254,-78,15,12),(88*s,294,-57,.4,.5)],'00578C',DEEP,steps=9,sides=8)
        # Short, free ends above and behind the ear. Anchor their
        # roots under the swept sections and leave the helix visible.
        lock([(133*s,158,28,3,4),(144*s,193,16,9,11),
              (143*s,211,-10,8,11),(138*s,236,-25,6,6),
              (132*s,257,-20,.3,.3)],'006CA7',SHADOW,steps=11,sides=7)
        lock([(125*s,193,-53,4,5),(133*s,232,-49,11,15),
              (118*s,271,-33,10,11),(98*s,293,-19,.35,.4)],
             '006399',DEEP,steps=10,sides=7)
        lock([(103*s,211,-103,4,4),(111*s,252,-84,14,15),
              (90*s,279,-57,19,19),(69*s,300,-31,.3,.4)],
             '005E9A',DEEP,steps=10,sides=7)
        # Let the lowest turn of the nape tuck into the occiput
        # just behind the neck. Keep the two tips off the neck skin.
        lock([(83*s,238,-84,9,12),(93*s,272,-71,20,20),
              (75*s,295,-55,15,20),(49*s,307,-43,.5,.4)],
             '00578C',DEEP,steps=7,sides=6)
        # Outer swept tufts and temple locks.
        lock([(46*s,56,26,15,20),(89*s,74,35,20,17),(128*s,110,38,23,20),
              (146*s,165,36,13,15),(146*s,227,33,.3,.4)],ink=1.55*s)
        lock([(55*s,65,68,26,17),(98*s,113,82,31,23),(121*s,155,72,23,22),
              (129*s,204,60,16,13),(114*s,243,51,.28,.4)],ink=2*s)
        lock([(104*s,154,68,12,18),(113*s,199,68,13,17),(115*s,259,60,9,12),
              (111*s,315,56,8,9),(98*s,350,58,.35,.4)],'005995',DEEP,weight=fringe(s),ink=1.9*s)
        lock([(107*s,142,94,16,19),(110*s,188,102,14,12),(106*s,245,99,12,11),
              (102*s,296,81,11,11),((85 if s>0 else 87)*s,352,68,.45,.45)],
             weight=fringe(s),ink=-2*s,shine=[(.35,.52,1*s,.9*s,.23)])
    # Fan of asymmetric bangs, from the two temples into the centre part.
    lock([(-6,55,63,29,26),(-57,79,91,33,20),(-92,132,104,20,19),
          (-105,191,111,13,13),(-87,230,105,.4,.5)],ink=-1.93,
         shine=[(.33,.47,.45,.82,.25),(.33,.5,-.16,-.05,.34)],steps=18)
    lock([(30,54,57,24,20),(77,83,87,24,20),(98,137,99,19,22),
          (108,196,106,14,12),(91,244,101,.35,.6)],ink=1.79,
         shine=[(.34,.5,-.6,-.26,.26),(.36,.48,.05,.31,.3)],steps=18)
    lock([(12,56,68,26,29),(-21,78,108,25,18),(-36,119,132,17,13),
          (-46,155,132,8,10),(-62,180,123,.4,.25)],ink=-1.75,
         shine=[(.50,.65,0,.2,.36)])
    lock([(14,55,69,26,24),(-1,87,117,22,17),(-12,141,141,13,13),
          (-24,189,137,.43,.4)],ink=-1.95)
    lock([(30,55,68,16,21),(38,91,117,11,17),(34,151,138,11,14),
          (22,195,134,.5,.47)],ink=2.1)
    lock([(8,52,61,30,17),(15,81,109,24,19),(17,136,141,20,16),
          (9,176,143,12,11),(-7,207,137,.36,.43)],ink=2.1,
         shine=[(.31,.50,-.2,-.42,.23),(.37,.55,-.84,-1.02,.16)],steps=18)
    # Layered tips. The two loose temple fans share the original pair of
    # fringe bones. All crown wisps stay on Head, above the movable lids.
    for s in (-1,1):
        lock([(78*s,93,87,2,2),(105*s,131,100,9,6),(114*s,168,91,9,8),
              (113*s,208,87,4,5),(123*s,231,74,.3,.4)],
             '0773AE',SHADOW,steps=12,sides=7)
        lock([(108*s,166,73,3,3),(119*s,204,75,7,6),(121*s,258,67,5,5),
              (112*s,297,73,4,4),(120*s,321,67,.25,.28)],
             '006CA7',DEEP,weight=fringe(s),steps=13,sides=7)
        lock([(100*s,180,106,4,3),(100*s,216,108,6,6),(98*s,262,102,6,5),
              (91*s,303,90,4,4),(92*s,331,77,.28,.26)],
             '0875AE',SHADOW,weight=fringe(s),steps=13,sides=7)
        lock([(107*s,81,17,4,3),(136*s,113,15,9,8),(148*s,153,14,5,5),
              (148*s,180,12,.3,.3)],'076CAA',SHADOW,steps=11,sides=7)
    # Short offset sweeps break up the long, smooth edges of the fringe.
    lock([(-3,55,74,1,1),(-42,80,113,10,9),(-67,118,126,7,8),
          (-80,153,115,5,6),(-90,171,111,.25,.25)],
         '0273AF',SHADOW,steps=12,sides=7)
    lock([(16,56,88,2,2),(-13,94,134,8,6),(-26,130,149,6,6),
          (-28,154,150,4,5),(-37,173,142,.28,.26)],
         '0677B6',SHADOW,steps=12,sides=7)
    lock([(28,57,83,2,2),(44,89,121,10,8),(50,131,137,7,6),
          (47,158,134,4,4),(53,174,126,.32,.29)],
         '006FAB',SHADOW,steps=12,sides=7)
    lock([(9,73,101,2,2),(4,109,144,7,6),(5,145,155,6,5),
          (2,178,151,3,3),(-14,198,139,.24,.25)],
         '0C78B5',SHADOW,steps=14,sides=7)
    # A little countercurl at the part, visible against the sky line.
    lock([(29,77,42,8,7),(71,50,34,6,9),(111,53,23,5,7),(141,78,12,.35,.43)],steps=12,sides=7)
    # Ponytail set to the right of the rear crown. The six-joint envelope follows
    # the same arclength coordinate on every strand of the fan.
    lock([(-84,117,-72,16,24),(-123,108,-93,32,32),(-132,146,-105,31,26),
          (-135,196,-113,25,25),(-141,226,-103,11,17),(-165,258,-95,.4,.5)],
         '005A95',DEEP,weight=pony,ink=1.8,steps=15)
    lock([(-97,108,-79,13,21),(-135,85,-87,26,31),(-169,127,-96,33,36),
          (-178,178,-127,36,36),(-171,242,-131,31,29),(-160,290,-128,12,13),(-130,303,-124,.5,.5)],
         '005995',DEEP,weight=pony,ink=1.85,steps=16)
    lock([(-107,98,-78,23,26),(-143,83,-102,24,27),(-165,138,-122,32,36),
          (-176,194,-156,32,31),(-179,260,-169,29,25),(-188,301,-175,14,18),(-208,315,-171,.35,.5)],
         '005B9A',DEEP,weight=pony,steps=16)
    lock([(-104,105,-77,14,17),(-148,78,-94,20,26),(-185,125,-90,30,33),
          (-207,205,-114,31,25),(-211,267,-131,19,17),(-180,304,-146,.35,.5)],
         '005A97',DEEP,weight=pony,ink=-2,steps=16)
    lock([(-110,97,-76,17,21),(-149,78,-75,22,25),(-176,142,-66,26,31),
          (-182,211,-92,28,28),(-175,272,-98,23,25),(-162,315,-101,12,14),(-151,325,-104,6,7),(-134,328,-109,.35,.5)],
         '00548E',DEEP,weight=pony,ink=1.7,steps=16)
    lock([(-101,97,-69,16,22),(-147,66,-72,16,21),(-183,106,-65,20,24),
          (-213,197,-86,21,21),(-228,251,-98,12,14),(-207,297,-103,.35,.5)],
         weight=pony,ink=-1.8,shine=[(.3,.44,.4,.1,.23)],steps=16)
    lock([(-98,97,-76,12,20),(-149,68,-81,11,15),(-184,107,-75,14,22),
          (-205,166,-95,13,14),(-243,224,-104,6,9),(-238,276,-111,.35,.5)],
         weight=pony,ink=-1.3,steps=16,sides=10)
    lock([(-110,99,-75,14,18),(-144,78,-70,21,23),(-165,140,-56,23,25),
          (-186,220,-78,24,22),(-185,283,-82,17,20),(-197,315,-90,10,12),(-208,322,-93,6,8),(-230,320,-97,.35,.5)],
         '005C99',DEEP,weight=pony,ink=-1.9,steps=16)
    # Satellites on the near and far surfaces of the tail. Each full
    # length spline is pinned and animated with the existing six joints.
    for i,path in enumerate([
      [(-105,97,-80),(-149,62,-70),(-182,111,-50),(-207,178,-64),
       (-221,222,-81),(-233,246,-93),(-242,273,-106)],
      [(-110,97,-72),(-156,80,-54),(-165,133,-36),(-182,184,-44),
       (-191,237,-56),(-181,298,-77),(-207,318,-83)],
      [(-110,97,-76),(-150,72,-110),(-170,118,-142),(-181,180,-181),
       (-177,240,-194),(-185,285,-195),(-201,301,-183)],
      [(-101,99,-75),(-132,83,-102),(-138,119,-137),(-146,161,-161),
       (-144,232,-158),(-151,269,-138),(-137,290,-128)],
      [(-111,97,-71),(-148,71,-91),(-185,107,-113),(-218,189,-144),
       (-227,252,-143),(-208,281,-157),(-211,304,-158)],
      [(-108,104,-78),(-138,84,-78),(-148,144,-73),(-155,210,-84),
       (-155,252,-79),(-146,300,-78),(-111,315,-92)]]):
        w=(2,7,11,12,8,4,.30)
        lock([(*p,r,r*.83) for p,r in zip(path,w)],('0673AE','006BAB','00588D')[i%3],
             SHADOW,weight=pony,steps=13,sides=7)

def build(face,hair,rig):
    for key in KEYS:
        face.shapes[key]={}
    from oral import skull
    skull(face)
    face.eye_ranges={}
    for s in (-1,1):
        eye(face,s)
    def nose(t,k):
        x=4+2.5*sin(pi*t)
        y=254+11*t
        return x,y,surface(x,y)+1.2,.03+1.25*sin(pi*t)**.65
    ribbon(face,10,nose,'A8614B')
    hairstyle(hair)
