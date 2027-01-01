"""Refine the four loaded 22-inch casings on the Contour assembly in memory.

All lengths in the wheel charts below are millimetres. These are visual
estimates for the parked car, not a load model or a tyre specification.
Uses only Blender and its bundled Python modules.
"""
import bpy
import numpy as np
from mathutils import Matrix

CODES = ('FL', 'FR', 'RL', 'RR')
ROWS, BLOCKS, STEPS = 151, 84, 11
# Linear reflectance, roughness, specular level, cast grain per metre,
# nominal bump distance in micrometres. The base rubber remains dielectric.
COMPOUNDS = {
    'Moulded rubber': ((.0033, .0031, .0049), .615, .133, 1260., 106.),
    'Tread rubber':   ((.0059, .0055, .0099), .659, .210, 1040., 147.),
    'Satin relief':   ((.0047, .0041, .0066), .463, .171, 1460.,  47.),
    'Dark relief':    ((.0036, .0035, .0050), .565, .115, 1630.,  55.),
    'Recesses':       ((.0043, .0041, .0058), .706, .113, 1160.,  97.),
    'Burnished panel':((.0047, .0044, .0105), .368, .243, 1710.,  63.),
}
FIELD = 'Pressed lettering bed'


def ramp(x):
    x = np.clip(x, 0., 1.)
    return x*x*(3.-2.*x)


def compounds_for_car():
    # The visitor car uses separate material blocks. Reject a merged
    # or linked assembly rather than recolouring any unrelated geometry.
    compounds = {k:bpy.data.materials['Foundry • '+k] for k in COMPOUNDS}
    local = set()
    for code in CODES:
        group = bpy.data.collections['05   •   Wheel ' + code].objects
        stamps = [o for o in group if o.type == 'FONT']
        if len(stamps) != 51 or any(not o.name.startswith('Day • ') or o.parent or
                                    o.active_material != compounds['Satin relief'] for o in stamps):
            raise ValueError('Unsupported sidewall marks on ' + code)
        target = [o.data for o in group if o.type == 'FONT' or
                  o.name.startswith(('Tyre ', 'Day • Mould line ', 'Day • Continental relief '))]
        if len(target) != 58:
            raise ValueError('Unsupported casing assembly on ' + code)
        local.update(target)
    for mat, users in bpy.data.user_map(subset=set(compounds.values())).items():
        if not users or not users <= local or any(data.users != 1 for data in users):
            raise ValueError('Shared wheel material or geometry: ' + mat.name)
    return compounds


def read_shell(code):
    group = bpy.data.collections['05   •   Wheel ' + code].objects
    shell = group['Tyre ' + code]
    centre = group['Day • Pierced disc ' + code].matrix_world.translation
    me = shell.data
    if me.get('Loaded shoulder'):
        raise ValueError('Loaded shoulder already installed on ' + code)
    if (me.users != 1 or me.name != 'Foundry • mould and shoulder ' + code
            or len(me.vertices) != ROWS*BLOCKS*STEPS
            or len(me.polygons) != len(me.vertices)
            or not np.allclose(np.asarray(shell.matrix_world)[:3,:3], np.eye(3))):
        raise ValueError('Unsupported wheel chart on ' + code)
    local = np.empty((ROWS, BLOCKS*STEPS, 3), dtype='f')
    me.vertices.foreach_get('co', local.ravel())
    points = (local.astype(float) + np.array(shell.location-centre))*1000.
    # Sample each untouched block land. The axle, not the tyre object
    # origin, defines the centre of the loaded radius.
    land = points[:, 5]
    radius = np.hypot(land[:, 0], land[:, 2])
    if abs(radius[124]-338.) > .01 or abs(radius[103]-357.) > .01:
        raise ValueError('Unknown sidewall meridian on ' + code)
    mark = group['Day • Continental relief ' + code]
    seam = group['Day • Mould line ' + code + '.001']
    if (mark.data.users != 1 or seam.data.users != 1
            or (mark.location-centre).length > 1.e-6
            or (seam.location-centre).length > 1.e-6):
        raise ValueError('Shared or displaced mould details on ' + code)
    return me, local, points, radius[:, None], code, mark.data, seam.data


def seat_mark(mark, seam, points, radius, left):
    # Re-use the editable outline and its embossed height. Resample the
    # original meridian under each vertex instead of moving a flat logo.
    hand = -1 if left else 1
    rs = radius[103:, 0][::-1]
    ys = np.max(hand*points[103:, :, 1], axis=1)[::-1]
    for mesh in (mark, seam):
        v = np.empty((len(mesh.vertices), 3), dtype='f')
        mesh.vertices.foreach_get('co', v.ravel())
        x, y, z = v.astype(float).T*1000.
        r = np.hypot(x, z)
        if mesh == mark:
            h = hand*y - np.interp(r, rs, ys)
            new_r = r - 8.35
            v[:, 0] *= new_r/r
            v[:, 2] *= new_r/r
            v[:, 1] = hand*.001*(np.interp(new_r, rs, ys) + h*1.12)
        else:
            # Terminate the bead-side seam underneath the solid lettering.
            theta = np.arctan2(z, x)
            turn = (theta if left else np.pi-theta) % (2*np.pi)
            v[:, 1] -= hand*.00067*ramp((turn-1.82)/.04)*ramp((2.83-turn)/.05)
        mesh.vertices.foreach_set('co', v.ravel())
        mesh.update()


def index_rear(code, local, surface, ribbed):
    # The rear wheel shows an uninterrupted ribbed arc where the front
    # carries its name. A quarter turn shifts exactly 21 of 84 blocks.
    # Rotate the laterally engraved strip and its stamps independently
    # of the carcass so tread flattening and the contact patch stay put.
    group = bpy.data.collections['05   •   Wheel ' + code].objects
    centre = group['Day • Pierced disc ' + code].matrix_world.translation
    hand = -1 if code[-1] == 'L' else 1
    step = hand*BLOCKS*STEPS//4
    local[ribbed, :, 1] = np.roll(local[ribbed, :, 1], step, axis=1)
    surface[ribbed] = np.roll(surface[ribbed], step, axis=1)
    rot = Matrix.Rotation(-hand*np.pi/2, 3, 'Y')
    for obj in group:
        if obj.type == 'FONT':
            obj.location = centre + rot @ (obj.location-centre)
            obj.rotation_euler = (rot @ obj.rotation_euler.to_matrix()).to_euler()
        elif obj.name.startswith(('Day • Continental relief ', 'Day • Mould line ')):
            obj.data.transform(rot.to_4x4())
            obj.data.update()


def adjust_shell(me, local, points, radius, code, mark, seam):
    left = code[-1] == 'L'
    seat_mark(mark, seam, points, radius, left)
    x, y, z = points.transpose(2, 0, 1)
    top = y[:, 5:6]
    width = abs(top)/np.max(abs(top))
    theta = np.arctan2(z, x)
    radial = np.hypot(x, z)
    # Keep the four main water channels and the contact patch as cut.
    # A second, non-repeating spacing modulation breaks the identical
    # cadence of the shoulders without a jump at the angular seam.
    shoulder = ramp((radius-357.)/10.) * ramp((width-.53)/.17)
    movable = shoulder*ramp((z+322.)/48.)
    pitch = 2*np.pi/BLOCKS
    offset = pitch*(.089*np.sin(17*theta+.5) + .041*np.sin(11*theta-2.))
    angle = theta + movable*offset
    # Ease the ends of the sipes into the fillet. Their cross sections
    # become shallower and round off before the raised moulding seam.
    blend = ramp((radius-365.)/26.)
    fade = (1.-blend)*.565 + .185
    restore = movable*fade*(1.+.028*np.sin(9*theta))
    crest = radial + restore*(radius-radial)
    local[:, :, 0] += np.where(movable, crest*np.cos(angle)-x, 0.)*.001
    local[:, :, 2] += np.where(movable, crest*np.sin(angle)-z, 0.)*.001
    local[:, :, 1] += restore*(top-y)*.001
    # The shallow runout is continuous tread rubber. Darker material is
    # confined to the recesses in the deep channels.
    surface = np.empty(y.shape, dtype='i')
    me.polygons.foreach_get('material_index', surface.ravel())
    surface[(surface == 3) & (width > .54) & (radius >= 362.)] = 1
    # The satin pad is part of the mould between two ribbed sectors.
    # Its finish and placement are fixed to the wheel like the actual type.
    outside = top < 0 if left else top > 0
    turn = (theta if left else np.pi-theta) % (2*np.pi)
    # Round the last few millimetres of the three grooves into the
    # undisturbed casing before the horse, leaving a plain rubber margin.
    strip = outside & (radius > 320.) & (radius < 355.)
    end = strip*ramp((turn-1.747)/.042)*ramp((1.985-turn)/.05)
    land_y = np.sign(top)*np.max(abs(y), axis=1, keepdims=True)
    local[:, :, 1] += .001*end*(land_y-y)
    surface[(end > .82) & ((surface == 3) | (surface == 4))] = 0
    if code[0] == 'R':
        index_rear(code, local, surface, strip.ravel())
        turn = (turn+np.pi/2) % (2*np.pi)
    surface[(surface == 2) & (radius > 315.)] = 0
    pad = outside*ramp((radius-306.)/17.)*ramp((361.-radius)/6.)
    pad = pad*ramp((turn-1.70)/.236)*ramp((2.927-turn)/.327)
    attr = me.attributes.new(FIELD, 'FLOAT', 'POINT')
    attr.data.foreach_set('value', pad.astype('f').ravel())
    me.polygons.foreach_set('material_index', surface.ravel())
    # The loaded tread is already flat. Transfer a little of the shoulder
    # outward between the last mould line and the grounded tread blocks.
    load = ramp((-z-278.)/76.)
    belt = ramp((radius-357.)/10.)*ramp((375.-radius)/8.)
    local[:, :, 1] += np.sign(y)*.00196*load*belt
    me.vertices.foreach_set('co', local.ravel())
    me.update()
    me['Loaded shoulder'] = True


def satin_bed(mat, bs, spec, roughness, tint):
    # Pressure-polished label bed with feathered boundaries in the
    # casing's own chart. The cast satin finish follows wheel rotation.
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    pad = nodes.new('ShaderNodeAttribute')
    pad.attribute_name = FIELD
    pad.location = (-980, 710)
    pad.label = FIELD
    for dest, gain, y in [('Specular IOR Level', .285, 740), ('Roughness', -.105, 555)]:
        vary = nodes.new('ShaderNodeMath')
        vary.operation = 'MULTIPLY_ADD'
        vary.label = 'Satin bed / ' + dest
        vary.location = (-195, y)
        link(pad.outputs['Fac'], vary.inputs[0])
        vary.inputs[1].default_value = gain
        if dest == 'Roughness':
            link(roughness.outputs[0], vary.inputs[2])
        else:
            vary.inputs[2].default_value = spec
        link(vary.outputs[0], bs[dest])
    pigment = nodes.new('ShaderNodeMixRGB')
    pigment.label = 'Vulcanised bloom'
    pigment.location = (-195, 365)
    pigment.blend_type = 'MULTIPLY'
    pigment.inputs[2].default_value = (2.48, 2.41, 3.46, 1.)
    link(pad.outputs['Fac'], pigment.inputs[0])
    link(tint.outputs[0], pigment.inputs[1])
    link(pigment.outputs[0], bs['Base Color'])


def surface_details(name, mat, bs, grain, tint, bump):
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    if name in ('Moulded rubber', 'Burnished panel'):
        # A trace of dressing on the outer flank catches grazing light
        # while the open tread remains dry. Both axles use the same film.
        bs['Coat Weight'].default_value = .198 if name == 'Burnished panel' else .123
        bs['Coat IOR'].default_value = 1.245
        bs['Coat Roughness'].default_value = .29
        link(bump.outputs['Normal'], bs['Coat Normal'])
    if name == 'Dark relief':
        # The existing type is solid geometry. Ease only its transition
        # normals where the rubber is rolled over a raised stroke.
        lip = nodes.new('ShaderNodeBevel')
        lip.label = 'Pressed edge / 0.16 mm'
        lip.location = (-590, -430)
        lip.samples = 4
        lip.inputs['Radius'].default_value = .00016
        link(lip.outputs['Normal'], bump.inputs['Normal'])
    if name == 'Burnished panel':
        # Circumferential finishing direction around the horizontal shaft.
        # This is the mean axle offset for the front and rear tyre origins.
        coord = grain.inputs['Vector'].links[0].from_socket
        axis = nodes.new('ShaderNodeVectorMath')
        axis.operation = 'ADD'
        axis.inputs[1].default_value = (0., 0., .0136)
        axis.location = (-980, -600)
        link(coord, axis.inputs[0])
        tangent = nodes.new('ShaderNodeVectorMath')
        tangent.location = (-765, -600)
        tangent.operation = 'CROSS_PRODUCT'
        tangent.inputs[1].default_value = (0., 1., 0.)
        link(axis.outputs[0], tangent.inputs[0])
        world = nodes.new('ShaderNodeVectorTransform')
        world.vector_type = 'VECTOR'
        world.convert_from = 'OBJECT'
        world.convert_to = 'WORLD'
        world.location = (-535, -600)
        link(tangent.outputs[0], world.inputs[0])
        link(world.outputs[0], bs['Tangent'])
        bs['Anisotropic'].default_value = .82
        bs['Anisotropic Rotation'].default_value = .25
    if name == 'Tread rubber':
        # A small fraction of rough high spots on the tread carry dust.
        specks = nodes.new('ShaderNodeMath')
        specks.operation = 'MULTIPLY_ADD'
        specks.location = (-420, 555)
        specks.label = 'Dry scuffs'
        specks.use_clamp = True
        specks.inputs[1].default_value = 6.5
        specks.inputs[2].default_value = -4.36
        link(grain.outputs['Fac'], specks.inputs[0])
        fleck = nodes.new('ShaderNodeMixRGB')
        fleck.label = 'Tread wear'
        fleck.location = (-190, 400)
        fleck.inputs[2].default_value = (.039, .035, .034, 1.)
        link(specks.outputs[0], fleck.inputs[0])
        link(tint.outputs[0], fleck.inputs[1])
        link(fleck.outputs[0], bs['Base Color'])


def finish_compound(name, mat, rgb, rough, spec, frequency, depth):
    nodes = mat.node_tree.nodes
    bs = nodes['Principled BSDF'].inputs
    grain = next(n for n in nodes if n.label == 'Rubber grain')
    bloom = next(n for n in nodes if n.label == 'Mould release and road bloom')
    tint = next(n for n in nodes if n.label == 'Carbon black')
    mat.diffuse_color = (*rgb, 1.)
    mat.roughness = rough
    bs['Base Color'].default_value = mat.diffuse_color
    bs['Specular IOR Level'].default_value = spec
    for slot, factor in ((1, .25), (2, 1.75)):
        tint.inputs[slot].default_value = (*(v*factor for v in rgb), 1.)
    grain.inputs['Scale'].default_value = frequency
    grain.inputs['Detail'].default_value = 2.
    grain.inputs['Roughness'].default_value = .54
    bloom.inputs['Scale'].default_value = 141.
    bloom.inputs['Detail'].default_value = 3.55
    contrast = next((n for n in nodes if n.label == 'Bloom contrast'), None)
    if contrast:
        contrast.inputs[1].default_value = 2.28
        contrast.inputs[2].default_value = -.64
    roughness = bs['Roughness'].links[0].from_node
    roughness.inputs[1].default_value = .34
    roughness.inputs[2].default_value = rough - .17
    bump = bs['Normal'].links[0].from_node
    bump.inputs['Strength'].default_value = .55
    bump.inputs['Distance'].default_value = depth*1.e-6
    if name == 'Moulded rubber':
        satin_bed(mat, bs, spec, roughness, tint)
    surface_details(name, mat, bs, grain, tint, bump)
    mat.node_tree.update_tag()
    mat.update_tag()


def run():
    shells = [read_shell(c) for c in CODES]
    compounds = compounds_for_car()
    for name, mat in compounds.items():
        finish_compound(name, mat, *COMPOUNDS[name])
    for shell in shells:
        adjust_shell(*shell)
    bpy.context.view_layer.update()


run()
