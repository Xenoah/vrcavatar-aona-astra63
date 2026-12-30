"""Dress form fit, applied to every garment and its trim in bind space."""
from math import exp, copysign
from dress import smooth, weights, side

def fit(mesh):
    for i,(x,y,z) in enumerate(mesh.verts):
        a=abs(x)
        if mesh.name=='Coat' and a>.37:
            # Centre the cuff on the actual wrist and ease the inner radius.
            t=smooth(.38,.586,a)
            mesh.verts[i]=(x,y,z+t*(.0065-.045*(z-1.244)))
        if a>.365 or z<.48:
            continue
        # Gentle waist taper, iliac width and upper thigh transition.
        hip=exp(-((z-.772)/.122)**2)
        waist=exp(-((z-.991)/.082)**2)
        dx=(.0102*hip-.007*waist)*smooth(.036,.141,a)
        if mesh.name=='Coat':
            dx-=(.015*hip+.005*exp(-((z-.619)/.084)**2))*smooth(.129,.179,a)
        dy=(.0085*hip-.0038*waist)*smooth(.0,.09,abs(y))
        # Retain room for a seated hip and carry the ease into the hem.
        if y<0:
            dy*=.32
        # Carry the depth through the entire rib cage and both front panels.
        # Lateral falloff clears the sleeve underneath a lowered arm.
        chest=exp(-((z-1.139)/.080)**2)
        depth=.010+.006*exp(-((a-.061)/.044)**2)
        if y>0:
            depth=.0062
        dy+=depth*chest*smooth(.008,.085,abs(y))*(1-smooth(.09,.159,a))*(1-smooth(1.20,1.245,z))
        # Shift the glenohumeral centre and narrow the shoulder cap together.
        span=smooth(.078,.183,a)*(1-smooth(.199,.354,a))
        dx-=.0055*span*smooth(1.129,1.226,z)
        dz=-.0035*span*smooth(1.151,1.236,z)
        mesh.verts[i]=(x+copysign(1,x)*dx,y+copysign(1,y)*dy,z+dz)
