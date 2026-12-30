"""Lower coat drape, in metres in the fitted Aona bind pose.

Reuse the four existing thigh-parented chains. In the absence of secondary
rotation, every vertex retains its original pelvis and left/right thigh blend.
No geometry, vertex order, rest position or material changes are made here.
"""

HEM_SHARE = .49  # Fraction of each thigh's weight at the free edge.
ROOT_Z, JOINT_Z, END_Z = .687, .615, .543
SIDES = (('Left', 1), ('Right', -1))


def bones():
    """Return {bone: (parent, head, tail)} with each parent preceding its child.

    Vertical bind axes. Positive rotation about armature X swings towards
    the back. For a Unity endpoint, continue the last 72 mm in its local frame.
    """
    result = {}
    for side, sign in SIDES:
        for panel, y in (('Front', -.105), ('Back', .117)):
            first = side + 'Coat' + panel + '1'
            second = side + 'Coat' + panel + '2'
            x = sign * .142
            joint = (x, y, JOINT_Z)
            result[first] = (side+'UpperLeg', (x, y, ROOT_Z), joint)
            result[second] = (first, joint, (x, y, END_Z))
    return result


def _smooth(a, b, value):
    t = min(1., max(0., (value-a)/(b-a)))
    return t*t*(3.-2.*t)


def _mix(x, y, z, sign):
    """Split one thigh's dynamic share among adjacent parts of the hem."""
    # The rear centre bridges both thighs. Above the last two rows there
    # are already three primary influences here (pelvis and two thighs).
    # Ease in a fourth from the nearer side, then both tips as pelvis fades.
    if abs(x) < .067:
        centre = _smooth(.590, .55, z)
        near = _smooth(0., .067, sign*x)
        return {'Back2': _smooth(.631, .590, z) * (centre+(1.-centre)*near)}

    # Let the distal row bridge the side seam. Ease proximal influence
    # to zero before crossing the seam, so the root cannot introduce a
    # fifth weight when the pelvis and femur both influence the shell.
    front = _smooth(.064, -.060, y)
    tip = _smooth(.631, .590, z)
    outer = _smooth(.067, .105, abs(x))
    return {'Front1': (1.-tip)*_smooth(-.060,-.105,y),
            'Front2': front*tip,
            'Back1': (1.-tip)*outer*_smooth(.064,.118,y),
            'Back2': (1.-front)*tip}


def apply(coat):
    """Run once after dressform.fit(coat), before writing surface metadata."""
    if coat.name != 'Coat' or not 0. < HEM_SHARE < 1.:
        raise ValueError('Expected Coat and 0 < HEM_SHARE < 1')
    chains = bones()
    for i, ((x, y, z), src) in enumerate(zip(coat.verts, coat.weights, strict=True)):
        if z >= ROOT_Z and not chains.keys() & src.keys():
            continue
        # Collapse the former panel assignments back onto their own femurs.
        # In particular, the pockets above the new roots must stay attached.
        out = {}
        for bone, w in src.items():
            parent = bone
            while parent in chains:
                parent = chains[parent][0]
            out[parent] = out.get(parent, 0.) + w
        if z < ROOT_Z:
            share = HEM_SHARE * _smooth(ROOT_Z, END_Z, z)
            thigh = out.get('LeftUpperLeg',0.) + out.get('RightUpperLeg',0.)
            for side, sign in SIDES:
                leg = side+'UpperLeg'
                if leg not in out:
                    continue
                # The old 5.5% panel assignment changed sides abruptly at
                # X=0. Smooth just the dynamic split across the fine back
                # piping, leaving its original two femur totals untouched.
                centre = _smooth(.035, 0., abs(x))
                smooth_leg = thigh * _smooth(-.065,.065,sign*x)
                leg_share = out[leg] + centre*(smooth_leg-out[leg])
                budget = min(out[leg]*.999, leg_share*share)
                for joint, factor in _mix(x,y,z,sign).items():
                    w = budget*factor
                    if w > .0001:
                        out[side+'Coat'+joint] = w
                        out[leg] -= w
        if len(out)>4 or min(out.values())<=0 or abs(sum(out.values())-1.)>1.e-7:
            raise ValueError(f'Unexpected hem weights at vertex {i}: {out}')
        coat.weights[i] = out
