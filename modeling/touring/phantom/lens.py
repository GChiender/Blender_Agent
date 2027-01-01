"""Reprofile the two SWB lamp covers and their silver inlays, in memory.

The covers remain single sheets with the original two-interface optical
shader. The mould is expressed in car coordinates (mm). The seals, projectors,
apertures, mounting tabs and parked car keep their original positions.
The two signatures per stage identify the mesh coordinates, loop indices
and placement, so a repeated invocation cannot double the sag.
"""
import hashlib

import bpy
import numpy as np


STOCK = (
    '1a54caee325c460738ab3b3b1364fa7a9803d9a8612db0e514399c6506f87daf',
    'c9e3e3b6fa40a2707dd0ea03d0624847c80bd756859ed7601dc197d8cc055612',
)
REFINED = (
    'f43c303de1ec7f30309d9674ae1e6a80926e42a965dffb75ba963d116f372a85',
    '63c2dc0819f88ecb3ba7c2b22c798ced4c2e295eb49c8c3628888356b24ac9cd',
)
ORIGINAL_SILVER = ((.544, .529, .514, 1.), (.318, .319, .343, 1.))
SILVER = ((.819, .804, .781, 1.), (.533, .532, .558, 1.))


def blend(t):
    """Quintic transitions with zero slope and curvature at the seats."""
    t = np.clip(t, 0., 1.)
    return t*t*t * (t*(6.*t - 15.) + 10.)


def falloff(t, exponent):
    """Integral of the declining pitch (1-t)^p (1+pt) from t to 1."""
    t = np.clip(t, 0., 1.)
    return (1. - t)**(exponent + 1.) * (2. + exponent*t) / (exponent + 2.)


def crown(y, z):
    # Integrate two slope curves at their common peak. The shorter
    # ramp lands above the rolled guide while the longer one meets the brow.
    low, centre, top = 843., 865., 916.
    below = (centre - low) * (.5 - falloff((centre - z)/(centre - low), 2.))
    above = (top - centre) * falloff((z - centre)/(top - centre), 2.6)
    lateral = blend((y - 545.) / 57.) * blend((782. - y) / 95.)
    return .035 * lateral * (above + below) * blend((z - 815.) / 24.)


def signature(obj, vertices):
    loop = np.empty(len(obj.data.loops), dtype='<i4')
    obj.data.loops.foreach_get('vertex_index', loop)
    code = hashlib.sha256()
    for array in (vertices, loop, np.asarray(obj.matrix_world, dtype='<f4')):
        code.update(array.tobytes())
    return code.hexdigest()


def apply():
    objects = bpy.context.scene.objects
    prefixes = ('SWB optics  /  L  /  ', 'SWB optics  /  R  /  ')
    covers = [objects[name + 'Continuous shield'] for name in prefixes]
    plaques = [objects[name + 'Matrix monogram'] for name in prefixes]
    before = []
    for ob in covers:
        me = ob.data
        if ob.mode != 'OBJECT' or me.users != 1 or me.shape_keys or me.has_custom_normals:
            raise ValueError('Expected independent SWB optical covers in object mode.')
        points = np.empty((len(me.vertices), 3), dtype='<f4')
        me.vertices.foreach_get('co', points.ravel())
        before.append(points)
    state = tuple(signature(ob, v) for ob, v in zip(covers, before))
    if state not in (STOCK, REFINED):
        raise ValueError('Unexpected SWB lens profiles or mounting transforms.')

    # The two silver deposits are exclusive to the main car. Leave the
    # vitreous backing and all parked-car materials intact.
    coatings = []
    for slot, colour in enumerate(SILVER, 1):
        left, right = (ob.data.materials[slot] for ob in plaques)
        if (left != right or left.users != 2 or any(ob.data.users != 1 for ob in plaques)
                or not left.name.endswith('Deposited silver ' + str(slot))):
            raise ValueError('Expected the two isolated SWB inlays.')
        node = next(n for n in left.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        socket = node.inputs['Base Color']
        target = colour if state == REFINED else ORIGINAL_SILVER[slot - 1]
        values = (socket.default_value, left.diffuse_color)
        if socket.is_linked or any(not np.array_equal(v, np.float32(target)) for v in values):
            raise ValueError('Unexpected silver reflectance.')
        coatings.append((left, socket, colour))

    if state == REFINED:
        return
    # Only -X depth changes. Check both meshes before touching either.
    for ob, points, expected in zip(covers, before, REFINED):
        xyz = 1000. * (points.astype(float) + np.asarray(ob.matrix_world.translation))
        travel = crown(np.abs(xyz[:, 1]), xyz[:, 2])
        if np.any(travel[:260]) or travel.min() < 0. or travel.max() > 1.2:
            raise ValueError('Mould changed the keyed rim or exceeded its travel.')
        points[:, 0] -= .001 * travel
        if signature(ob, points) != expected:
            raise ValueError('Unexpected cover deformation.')
    for ob, points in zip(covers, before):
        ob.data.vertices.foreach_set('co', points.ravel())
        ob.data.update()

    # Both are passive coatings. Preserve metalness, roughness and clearcoat.
    for material, socket, colour in coatings:
        socket.default_value = material.diffuse_color = colour
    bpy.context.view_layer.update()


if __name__ in ('__main__', '<run_path>'):
    apply()
