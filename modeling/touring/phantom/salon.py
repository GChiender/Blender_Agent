"""Contour SWB interior. Run once on a loaded vehicle, with no file or render I/O.

Geometry dimensions in the construction functions are millimetres. The original
seat piping, monograms, door rig, glass, camera and lighting remain in place.
The fitted trim is a visual interpretation of a Series II cabin.
"""


def _salon():
    import math
    from math import cos, sin, pi, radians, exp

    import bpy
    from mathutils import Vector, Matrix

    objects = bpy.context.scene.objects
    fleet = ('FL', 'RL', 'FR', 'RR')
    if any('Seat '+key not in objects for key in fleet):
        raise ValueError('Expected a complete four-seat Contour SWB salon')
    if 'Salon / Seat escutcheon L' in objects:
        raise ValueError('Salon hardware has already been fitted')

    chrome = bpy.data.materials['04  |  Polished chromium']
    nickel = bpy.data.materials['06  |  Aluminium arris']
    enamel = bpy.data.materials['09  |  Piano black']
    seal = bpy.data.materials['11  |  Elastomer']

    def local_data(obj):
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        return obj.data

    def add(owner, label, data, origin):
        obj = bpy.data.objects.new('Salon / '+label, data)
        owner.users_collection[0].objects.link(obj)
        obj.parent = owner
        obj.matrix_basis = owner.matrix_world.inverted() @ Matrix.Translation(origin)
        return obj

    def solid(owner, label, material, verts, faces):
        origin = sum(map(Vector, verts), Vector()) * (.001 / len(verts))
        me = bpy.data.meshes.new('Salon / '+label)
        me.from_pydata([Vector(v)*.001-origin for v in verts], [], faces)
        me.materials.append(material)
        for p in me.polygons:
            p.use_smooth = len(p.vertices) <= 4
        me.update()
        return add(owner, label, me, origin)

    def contour(w, h, r, n=14, steps=1):
        r = min(w*.499, h*.499, r)
        for k, (a, b) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for i in range(n+1):
                t = (k+i/n)*pi*.5
                yield (a*(w*.5-r)+r*cos(t), b*(h*.5-r)+r*sin(t))

            # Subdivide straight runs when the returned seam has a bend.
            for j in range(1, steps):
                if k%2 == 0:
                    yield (a*(w*.5-r)*(1-2*j/steps), b*h*.5)
                else:
                    yield (a*w*.5, b*(h*.5-r)*(1-2*j/steps))

    def rings(rows, reverse=False):
        count = len(rows[0])
        faces = [tuple(reversed(range(count)))]
        for k in range(1, len(rows)):
            m = k*count
            for j in range(count):
                a, b = m+j, m+(j+1)%count
                faces.append((a-count, b-count, b, a))
        faces.append(tuple(range(m, m+count)))
        if reverse:
            faces = [tuple(reversed(f)) for f in faces]
        return [p for row in rows for p in row], faces

    def plaque(owner, name, mat, side, centre, size, radius, bevel, rake=0):
        x, y, z = centre
        w, d, h = size
        roll = min(bevel, d*.49, radius*.92)
        rows = []
        for edge in (-1, 1):
            for i in range(7):
                a = (i if edge > 0 else 6-i)*pi/12
                inset = roll*(1-cos(a))
                depth = side*(y+edge*(.5*d-roll+roll*sin(a)))
                row = []
                for u, v in contour(w-2*inset, h-2*inset, radius-inset):
                    row.append((x+u*cos(rake)-v*sin(rake), depth, z+u*sin(rake)+v*cos(rake)))
                rows.append(row)
        return solid(owner, name, mat, *rings(rows, side > 0))

    def front_controls():
        for side, letter in ((-1, 'L'), (1, 'R')):
            pedestal = objects['Seat pedestal'+('' if side < 0 else '.001')]
            def part(label, mat, centre, size, r, roll, rake=0):
                return plaque(pedestal, label+' '+letter, mat, side, centre, size, r, roll, rake)
            part('Seat escutcheon', seal, (-522, 630, 359), (246, 12.5, 80), 32, 5)
            part('Switch bezel', nickel, (-522, 636, 359), (238, 3.7, 72), 29, 1.5)
            part('Seat memory', enamel, (-522, 637.2, 359), (234, 3.6, 68), 27, 1.65)
            part('Rocker return', seal, (-567, 640.0, 355), (89, 4.0, 37), 17, 1.95)
            part('Backrest return', seal, (-488, 640.0, 361), (35, 4, 57), 11, 1.95, .29)
            part('Backrest lever', chrome, (-488, 645.5, 361), (29, 13.3, 51), 8, 4.2, .29)
            part('Lumbar rim', nickel, (-440, 640.0, 361), (36, 4.5, 36), 18, 1.4)
            part('Lumbar rocker', enamel, (-440, 643.5, 361), (32.9, 9.8, 32.9), 16.45, 3.1)
            part('Lumbar centre', chrome, (-440, 648.1, 361), (20, 2.6, 20), 10, 1.1)

    def reshape(obj, rows, reverse=False, check_caps=False):
        me = local_data(obj)
        for mod in tuple(obj.modifiers):
            if mod.type == 'BEVEL':
                obj.modifiers.remove(mod)
        verts, faces = rings(rows, reverse)
        points = [Vector(p)*.001 for p in verts]
        me.clear_geometry()
        me.from_pydata(points, [], faces)
        if check_caps:
            # Blender can clip collinear ears from the densely sampled straight
            # runs. Keep every rim vertex and every sound cap, including the
            # concave console return. A fan is safe only inside every edge.
            me.calc_loop_triangles()
            ends = (0, len(faces)-1)
            bad = {t.polygon_index for t in me.loop_triangles if t.polygon_index in ends
                   and (t.area == 0 or t.normal.dot(me.polygons[t.polygon_index].normal) <= 0)}
            for i in sorted(bad, reverse=True):
                rim = faces[i]
                centre = Vector(tuple(math.fsum(axis)/len(rim) for axis in zip(*(points[j] for j in rim))))
                normal = me.polygons[i].normal
                fan = [(a, b, len(points)) for a, b in zip(rim, rim[1:]+rim[:1])]
                if any((points[a]-centre).cross(points[b]-centre).dot(normal) <= 0 for a, b, _ in fan):
                    raise ValueError('Invalid cap fan on '+obj.name)
                points.append(centre)
                faces[i:i+1] = fan
            if bad:
                me.clear_geometry()
                me.from_pydata(points, [], faces)
        for poly in me.polygons:
            poly.use_smooth = len(poly.vertices) == 4
        me.update()

    def rolled(obj, r, roll, crown=0, warp=None, horizontal=False, size=None):
        # Wrapped hides have an eased edge and a lightly crowned field. The
        # crown rolls away before the original fitting plane at the centre.
        w, depth, height = size or [max(abs(v.co[k]) for v in obj.data.vertices)*2000 for k in range(3)]
        if horizontal:
            depth, height = height, depth
        roll = min(roll, depth*.482, r*.935)
        rows = []
        for edge in (-1, 1):
            for i in (range(16, -1, -1) if edge < 0 else range(17)):
                a = min(i, 12)*pi/24
                extra = max(0, (i-12)/4)
                inset = roll*(1-cos(a))+extra*min(.67*(.5*min(w, height)-roll), .80*(r-roll), 32)
                lift = depth/2-roll+roll*sin(a)-crown*(1-extra)**2
                row = []
                for u, v in contour(w-2*inset, height-2*inset, max(.85, r-inset), 20, 34 if warp else 1):
                    if warp:
                        u, v = warp(u, v)
                    row.append((u, v, edge*lift) if horizontal else (u, edge*lift, v))
                rows.append(row)
        reshape(obj, rows, not horizontal, check_caps=bool(warp))

    def doors():
        def rake(u, v):
            return u*cos(.038)-v*sin(.038), u*sin(.038)+v*cos(.038)

        for index, key in enumerate(fleet):
            suffix = '.%03d'%index if index else ''
            for prefix, radius, roll, crown in (
                ('Door card ', 61, 24, .4), ('Door rail ', 29, 20, 1),
                ('Wood panel ', 40, 6, .14), ('Elbow pad ', 43, 21, 1),
                ('Armrest insert ', 30, 12, .2), ('Map pocket ', 48, 14, .2)):
                obj = objects[prefix+key]
                rolled(obj, radius, roll, crown)
            for name, radius, roll, crown in (
                ('Handle frame', 30, 7, .45), ('Finger well', 24, 3, 0),
                ('Central pillar trim', 24, 9, .2)):
                if name == 'Central pillar trim' and index > 1:
                    continue
                rolled(objects[name+suffix], radius, roll, crown)
            rolled(objects['Door latch'+suffix], 12, 8, 1.2, rake, size=(142, 32, 28))

    def door_binding():
        # Work in panel coordinates so the assembly can be fitted with the
        # doors in any pose. Retain the original punch locations and pitch.
        from mathutils.bvhtree import BVHTree
        for index, key in enumerate(fleet):
            suffix = '.%03d'%index if index else ''
            side = -1 if key.endswith('L') else 1
            for name, pad in (('Upper foil', 'Wood panel '),
                              ('Pocket fell', 'Map pocket '),
                              ('Pocket seam', 'Map pocket '),
                              ('Armrest saddle stitching', 'Armrest insert ')):
                host, line = objects[pad+key], objects[name+suffix]
                tree = BVHTree.FromPolygons([v.co for v in host.data.vertices],
                                            [p.vertices[:] for p in host.data.polygons])
                panel = host.matrix_world.inverted() @ line.matrix_world
                inverse = panel.inverted()
                data = local_data(line)
                data.use_fill_caps = True
                if name == 'Pocket fell':
                    cover(line, wine)
                for stroke in data.splines:
                    points = stroke.points
                    a, b = [panel @ p.co.xyz for p in (points[0], points[-1])]
                    if name in ('Upper foil', 'Pocket fell'):
                        for p, q in zip(points, (a, b)):
                            if name == 'Upper foil':
                                # Return onto the veneer, inboard of its rolled ends.
                                q.x += -.028 if q.x > 0 else .028
                                q.y = -side*.0057
                                q.z = .1584
                            else:
                                hit, n, _, _ = tree.find_nearest(q)
                                q = hit+.00026*n
                            p.co = (*(inverse @ q), 1.)
                        continue
                    points.add(5)
                    for j, p in enumerate(points):
                        u = j/6
                        hit, n, _, _ = tree.find_nearest(a.lerp(b, u))
                        q = hit+n*data.bevel_depth*(.32-.93*(2*u-1)**4)
                        p.co = (*(inverse @ q), 1.)

    def plinths():
        # A tucked skirt beneath the top roll allows the rails to read through
        # the shadow under the seat rather than showing a vertical slab.
        for suffix in ('', '.001'):
            rolled(objects['Seat switch'+suffix], 14, 6, .85)
            for name in ('Seat pedestal', 'Rear bolster base'):
                obj = objects[name+suffix]
                w, d, h = [x*1000 for x in obj.dimensions]
                rows = []
                for z, tuck in ((0, 34), (.025, 27), (.06, 24), (.16, 22), (.18, 19),
                      (.19, 15), (.205, 11), (.24, 7), (.29, 4), (.35, 1.9), (.47, .35),
                      (.56, 0), (.69, .28), (.77, 1), (.84, 2.6), (.90, 5.3),
                      (.945, 9), (.976, 14), (.993, 19), (1, 25)):
                    row = []
                    for u, v in contour(w-2*tuck, d-2*tuck, 72-.48*tuck, 24):
                        row.append((u-4*(1-z), v, h*(z-.5)-.021*u*z*z))
                    rows.append(row)
                reshape(obj, rows)

    class Finish:
        """Physical swatches driven by metre-scale coordinates, with no UV or image dependency."""
        def __init__(self, name, swatch, sheen=0, coat=0, aluminium=False):
            self.mat = bpy.data.materials.new('Salon / '+name)
            self.mat.diffuse_color = (*swatch, 1)
            self.mat.use_nodes = True
            self.nodes = self.mat.node_tree.nodes
            self.link = self.mat.node_tree.links.new
            self.nodes.clear()
            self.pos = self.node('TexCoord', -1810, 0).outputs['Object']
            if aluminium:
                # Contour aluminium sample at 630/550/460 nm from the base
                # project's conductor table. No assumptions about shared nodes.
                shader = self.node('BsdfMetallic', 100, 300)
                shader.fresnel_type = 'PHYSICAL_CONDUCTOR'
                shader.distribution = 'MULTI_GGX'
                shader.inputs['IOR'].default_value = (1.25650, .96521, .65007)
                shader.inputs['Extinction'].default_value = (7.25109, 6.39946, 5.41832)
            else:
                shader = self.node('BsdfPrincipled', 100, 300)
                for k, v in (('Sheen Weight', sheen), ('Sheen Roughness', .47),
                            ('Sheen Tint', (.35, .31, .30, 1)), ('Coat Weight', coat),
                            ('Coat Roughness', .29), ('IOR', 1.47)):
                    shader.inputs[k].default_value = v
            self.bsdf = shader.inputs
            self.link(shader.outputs[0], self.node('OutputMaterial', 460, 310).inputs[0])

        def node(self, kind, x, y):
            node = self.nodes.new('ShaderNode'+kind)
            node.location = (x, y)
            return node

        def noise(self, coord, x, y, size, detail=2, warp=0, channel='Fac'):
            n = self.node('TexNoise', x, y)
            self.link(coord, n.inputs['Vector'])
            for k, v in (('Scale', size), ('Detail', detail), ('Roughness', .59), ('Distortion', warp)):
                n.inputs[k].default_value = v
            return n.outputs[channel]

        def op(self, fn, x, y, *args):
            vector = fn in ('DOT_PRODUCT', 'ADD', 'SCALE')
            n = self.node('VectorMath' if vector else 'Math', x, y)
            n.operation = fn
            for port, value in zip([p for p in n.inputs if p.enabled], args):
                if isinstance(value, (float, int, tuple)):
                    port.default_value = value
                else:
                    self.link(value, port)
            return n.outputs['Value'] if fn == 'DOT_PRODUCT' else n.outputs[0]

        def stretch(self, xyz):
            n = self.node('VectorMath', -1600, 450)
            n.operation = 'MULTIPLY'
            self.link(self.pos, n.inputs[0])
            n.inputs[1].default_value = xyz
            return n.outputs[0]

        def tones(self, fac, black, white, low=.28, high=.72):
            ramp = self.node('ValToRGB', -285, 580)
            self.link(fac, ramp.inputs[0])
            for elem, value, colour in zip(ramp.color_ramp.elements, (low, high), (black, white)):
                elem.position = value
                elem.color = (*colour, 1)
            self.link(ramp.outputs[0], self.bsdf['Base Color'])

        def grain(self, height, scale, strength, rough, spread, offset):
            bump = self.node('Bump', -180, -115)
            bump.inputs['Strength'].default_value = strength
            bump.inputs['Distance'].default_value = scale
            self.link(height, bump.inputs['Height'])
            self.link(bump.outputs[0], self.bsdf['Normal'])
            self.link(bump.outputs[0], self.bsdf['Coat Normal'])
            value = self.op('MULTIPLY_ADD', -180, 200, rough, spread, offset)
            self.link(value, self.bsdf['Roughness'])
            return self.mat

    def hide(name, tint, soft=.038):
        f = Finish(name, tint, soft, .048)
        # A low-frequency change in nap sits beneath distorted grain and pores.
        nap = f.noise(f.pos, -1590, 620, 38, 4, .24)
        ripple = f.noise(f.pos, -1660, 150, 379, 2, .05, 'Color')
        offset = f.op('SCALE', -1450, 140, ripple, .00135)
        coords = f.op('ADD', -1240, 140, f.pos, offset)
        cells = f.node('TexVoronoi', -1030, 40)
        cells.feature = 'DISTANCE_TO_EDGE'
        cells.inputs['Scale'].default_value = 583
        f.link(coords, cells.inputs['Vector'])
        edge = f.op('MULTIPLY', -813, 10, cells.outputs['Distance'], 9)
        edge.node.use_clamp = True
        grain = f.noise(f.pos, -1010, -364, 1220, 2.4)
        skin = f.op('MULTIPLY_ADD', -622, -150, edge, .24, grain)
        height = f.op('MULTIPLY_ADD', -399, -218, nap, 1.6, skin)
        dye = f.op('MULTIPLY_ADD', -606, 526, nap, .73, f.op('MULTIPLY', -805, 385, skin, .22))
        f.tones(dye, tuple(t*.72 for t in tint), tuple(t*1.32 for t in tint))
        return f.grain(height, .000235, .52, dye, .265, .276)

    def timber(axis):
        f = Finish('Open pore ash '+axis, (.029, .020, .015), 0, .135)
        coords = f.stretch((4, 45, 86) if axis == 'X' else (55, 4, 86))
        figure = f.noise(coords, -1290, 565, 1.21, 3.5, .43)
        pores = f.noise(coords, -1280, -10, 6.82, 1.8, .13)
        height = f.op('MULTIPLY_ADD', -820, -130, figure, .4, pores)
        tint = f.op('MULTIPLY_ADD', -759, 440, figure, .68, f.op('MULTIPLY', -991, 220, pores, .32))
        f.tones(tint, (.006, .004, .0035), (.072, .050, .035), .347, .707)
        return f.grain(height, .000145, .55, height, -.194, .469)

    def cloth(name, belt=False):
        f = Finish(name, (.018, .018, .019), .235 if belt else .34, 0)
        if belt:
            u = f.op('DOT_PRODUCT', -1550, 470, f.pos, (9270, 2320, 6620))
            v = f.op('DOT_PRODUCT', -1540, -80, f.pos, (-3580, 1690, 16810))
            warp = f.op('SINE', -1260, 470, u)
            weft = f.op('SINE', -1260, -80, v)
            crossing = f.op('MULTIPLY_ADD', -1025, 287, warp, .82, weft)
            height = f.op('MULTIPLY_ADD', -715, 118, crossing, .264, .5)
            f.tones(height, (.007, .007, .008), (.029, .028, .031), .03, .97)
            return f.grain(height, .000085, .56, height, .21, .391)
        tuft = f.noise(f.pos, -1310, 534, 125, 2)
        fibre = f.noise(f.pos, -1310, -28, 819, 2)
        height = f.op('MULTIPLY_ADD', -858, 88, tuft, .50, fibre)
        f.tones(height, (.004, .004, .005), (.043, .041, .045), .445, 1.0)
        return f.grain(height, .00154, .63, height, .21, .63)

    carbon = hide('Carbon hide', (.011, .0117, .0131))
    berry = hide('Mulberry hide', (.297, .007, .052), .024)
    wine = hide('Rolled hide', (.152, .004, .023), .02)
    carpet = cloth('Cut pile')
    webbing = cloth('Woven belt', True)
    long_grain, cross_grain = timber('X'), timber('Y')

    def cover(obj, material):
        # The parked car may be an instance of the same mesh.
        obj.material_slots[0].link = 'OBJECT'
        obj.active_material = material

    def upholstery():
        for obj in objects:
            if obj.name.startswith('Park ') or obj.type not in {'MESH', 'CURVE'} or not obj.active_material:
                continue
            old = obj.active_material.name
            if old == '26  |  Carbon leather':
                if obj.name.startswith('Map pocket '):
                    cover(obj, wine)
                elif obj.name.startswith('Rear bolster base'):
                    cover(obj, carpet)
                else:
                    cover(obj, carbon)
            elif old == '27  |  Mulberry hide':
                cover(obj, berry)
            elif old == '28  |  Piped leather' and not obj.name.startswith(('Time |', 'Temperature |')):
                cover(obj, wine)
            elif old == '30  |  Deep pile carpet':
                cover(obj, carpet)
            elif old == '42  |  Open pore blackwood':
                cover(obj, long_grain if obj.name.startswith(('Wood panel', 'Piano lid', 'Tunnel front', 'Cupholder')) else cross_grain)
            elif obj.name.startswith(('Front | belt ', 'Silk webbing', 'Belt woven border')):
                cover(obj, webbing)

    def piping(owner, label, points, radius, mat, closed=True):
        """Make an editable cable in the host collection using world-space stations."""
        curve = bpy.data.curves.new('Salon / '+label, 'CURVE')
        curve.dimensions = '3D'
        curve.bevel_depth = .001*radius
        curve.bevel_resolution = 2
        origin = Vector(points[0])*.001
        spline = curve.splines.new('POLY')
        spline.points.add(len(points)-1)
        for p, v in zip(spline.points, points):
            p.co = (*(Vector(v)*.001-origin), 1.)
        spline.use_cyclic_u = closed
        curve.use_fill_caps = not closed
        curve.materials.append(mat)
        return add(owner, label, curve, origin)

    def armrest():
        # P90462865. The burgundy return rises and narrows towards the seat.
        def return_shape(x, z):
            t = min(1., max(0., (x+37)/269))
            q = t*t*(3-2*t)
            return (x+62-.044*z, z+2 + (79.5-z)*.74*q)
        def tab(x, z):
            return (x + (.2+.0013*x)*z, z)
        for side, suffix, letter in ((-1, '', 'L'), (1, '.001', 'R')):
            wrap = objects['Seat adjustment bezel'+suffix]
            rolled(wrap, 40, 7.3, .7, return_shape, size=(554, 18, 159))
            plate = objects['Seat adjustment panel'+suffix]
            rolled(plate, 22, 6, .18, tab, size=(221, 16, 82))
            rim = []
            for u, v in contour(214, 75, 18.5):
                x, z = tab(u, v)
                rim.append((559+x, side*150.1, 720+z))
            piping(plate, 'Switch bead '+letter, rim, .97, nickel)
            positions = []
            for u, v in contour(539, 144, 32.5, 24, 72):
                x, z = return_shape(u, v)
                positions.append((589+x, side*141.26, 707+z))
            piping(wrap, 'Console welt '+letter, positions, 1.27, wine)
        for i in range(6):
            lever = objects['Rear adjustment'+('.%03d'%i if i else '')]
            w, h, a = ((66, 14, -.11), (26, 46, .37), (20, 19, 0))[i%3]
            def turn(u, v):
                return u*cos(a)-v*sin(a), u*sin(a)+v*cos(a)
            rolled(lever, 6, 2.75, .22, turn, size=(w, 7, h))

    def cut_pile():
        from array import array
        from random import Random
        fibre = Finish('Lambswool', (.016, .015, .016), .25, 0)
        fibres = fibre.node('HairInfo', -705, 460)
        fibre.tones(fibres.outputs['Random'], (.011, .011, .012), (.060, .057, .057), 0, 1)
        fibre.bsdf['Roughness'].default_value = .82
        fibre.bsdf['Specular IOR Level'].default_value = .22
        for i, code in enumerate(('FL', 'FR', 'RL', 'RR')):
            suffix = '.%03d'%i if i else ''
            mat = objects['Lambswool mat'+suffix]
            rolled(mat, 45, 8, horizontal=True)
            # Each tapered strand stands for a small tuft. Stay clear of the
            # bound edge, the seat rails and the plinth behind the footwell.
            rnd = Random(4401+i).random
            hw, hh = (mat.dimensions[k]*500-12 for k in (0, 1))
            root_z = .01175
            positions, widths = array('f'), array('f')
            for _ in range(102400):
                x, y = hw*(2*rnd()-1), hh*(2*rnd()-1)
                if max(0, abs(x)-hw+36)**2+max(0, abs(y)-hh+36)**2 > 36**2:
                    continue
                transverse = y if i%2 else -y
                if i < 2 and x > 116 and min(abs(transverse-118), abs(transverse+232)) < 22:
                    continue
                if i >= 2 and x > 225 and abs(transverse+62) < 155:
                    continue
                height = .0032 + .0025*rnd()
                lean = .0008*sin(.071*x+.012*y) + .0034*(rnd()-.51)
                skew = .0009*sin(.066*y-.027*x) + .0033*(rnd()-.52)
                r = .00015 + .00013*rnd()
                x, y = x*.001, y*.001
                positions.extend((x, y, root_z,
                    x+.57*lean+.0012*(rnd()-.5), y+.5*skew+.0011*(rnd()-.5), root_z+.73*height,
                    x+lean, y+skew, root_z+height))
                widths.extend((r, .94*r, .58*r))
            hair = bpy.data.hair_curves.new('Salon / Pile '+code)
            hair.add_curves([3]*(len(widths)//3))
            hair.attributes.new('radius', 'FLOAT', 'POINT')
            hair.position_data.foreach_set('vector', positions)
            hair.attributes['radius'].data.foreach_set('value', widths)
            hair.materials.append(fibre.mat)
            add(mat, 'Pile '+code, hair, mat.matrix_world.translation)

    def stations(rows, t):
        """A tangent-continuous interpolation through non-uniform sections."""
        i = next((k for k in range(len(rows)-1) if t <= rows[k+1][0]), len(rows)-2)
        a, b = rows[i], rows[i+1]
        low, high = rows[max(i-1, 0)], rows[min(i+2, len(rows)-1)]
        step = b[0]-a[0]
        u = (t-a[0])/step
        values = []
        for j in range(1, len(a)):
            da = (b[j]-low[j])*step/(b[0]-low[0])
            db = (high[j]-a[j])*step/(high[0]-a[0])
            values.append(a[j]*(1-u)**2*(1+2*u) + b[j]*u*u*(3-2*u)
                          + da*u*(1-u)**2-db*u*u*(1-u))
        return values

    def traced(host, side, path, label, material, radius, step=0):
        # Every needle entry and exit is anchored on the *final* hide mesh.
        from mathutils.bvhtree import BVHTree
        from bisect import bisect_left
        tree = BVHTree.FromPolygons([1000*(host.matrix_world@v.co) for v in host.data.vertices],
                                    [p.vertices[:] for p in host.data.polygons])
        def land(q, lift=0):
            hit, n, _, _ = tree.ray_cast(Vector((q[0], side*735, q[2])), Vector((0, -side, 0)))
            if hit is None:
                raise ValueError('Missing upholstery underneath '+label)
            return hit+lift*n
        pts = [land(q) for q in path]
        if not step:
            return piping(host, label, pts, radius, material, False)
        length = [0.]
        for a, b in zip(pts, pts[1:]):
            length.append(length[-1]+(b-a).length)
        origin = pts[0]*.001
        curve = bpy.data.curves.new('Salon / '+label, 'CURVE')
        curve.dimensions = '3D'
        curve.bevel_depth = radius*.001
        curve.bevel_resolution = 1
        curve.use_fill_caps = True
        for stitch in range(int(length[-1]/step)):
            spline = curve.splines.new('POLY')
            spline.points.add(6)
            for j, q in enumerate(spline.points):
                t = j/6
                d = (stitch+.13+.74*t)*step
                k = bisect_left(length, d)
                p = pts[k-1].lerp(pts[k], (d-length[k-1])/(length[k]-length[k-1]))
                xyz = land(p, radius*(.46-1.05*(2*t-1)**4))
                q.co = (*(xyz*.001-origin), 1)
        curve.materials.append(material)
        return add(host, label, curve, origin)

    def shoulder():
        # Fore/aft limits and the crown at successive stations along the
        # inclined seat back. The single side cover bridges the shoulder roll
        # and side cushion without interrupting the existing show-face welt.
        sections = [(27, -100, 6, 590), (47, -117, 31, 619), (80, -123, 44, 636),
                    (142, -125, 48, 644), (226, -124, 43, 647), (306, -119, 36, 645),
                    (391, -119, 37, 642), (426, -116, 38, 640), (475, -105, 43, 639),
                    (508, -99, 47, 638), (538, -97, 49, 637), (575, -100, 49, 634),
                    (604, -101, 44, 627), (619, -98, 36, 616),
                    (630, -90, 28, 600), (641, -72, 11, 565)]
        a = radians(13)
        def pt(t, d, y):
            return (-261+t*sin(a)+d*cos(a), y, 495+t*cos(a)-d*sin(a))
        for side, key in ((-1, 'FL'), (1, 'FR')):
            host = objects['Back shell '+key]
            rows, welt, needle = [], [], []
            for i in range(157):
                t = 27+614*i/156
                lo, hi, peak = stations(sections, t)
                cut = .75-.055*sin(pi*(t-24)/606)
                width = 37+6*cos(pi*min(1, max(0, (t-380)/127)))
                mid = peak-width
                row = []
                for j in range(224):
                    k = 2*pi*j/224
                    u, v = cos(k), sin(k)
                    scale = (abs(u)**3.55+abs(v)**3.55)**(-1/3.55)
                    f = (u*scale+1)*.5
                    d = lo+f*(hi-lo)
                    y = mid+width*v*scale
                    if v > 0:
                        # Tension at the turned edge and a soft lumbar crown.
                        y -= 1.85*exp(-((f-cut)*(hi-lo)/4.1)**2)
                        y += 2.9*exp(-((f-.32)/.22)**2)*exp(-((t-240)/168)**2)
                        y += .45*sin(.064*t+.019*d)*exp(-((f-cut)/.17)**2)
                    row.append(pt(t, d, side*y))
                rows.append(row)
                if 55 < t < 619:
                    welt.append(pt(t, lo+cut*(hi-lo), 0))
                    needle.append(pt(t, lo+cut*(hi-lo)-7, 0))
            cover_obj = solid(host, 'Shaped return '+key, carbon, *rings(rows, side < 0))
            bpy.context.view_layer.update()
            traced(cover_obj, side, welt, 'Back roll '+key, carbon, 1.44)
            traced(cover_obj, side, needle, 'Back seam '+key, wine, .55, 6.3)

    def restraints():
        # The original web ends above the sill. Nest it in a two-piece buckle
        # mount with a rear shoe, a moulded cover and a recessed fixing.
        rake = -.273
        satin = bpy.data.materials['37  |  Satin nickel']
        for side, letter in ((-1, 'L'), (1, 'R')):
            strap = objects['Front | belt '+letter]
            box = objects['Seat pedestal'+('' if side < 0 else '.001')]
            thickness = strap.modifiers.new('Woven tape', 'SOLIDIFY')
            thickness.thickness = .00105
            thickness.offset = 0
            edge = strap.modifiers.new('Woven selvedge', 'BEVEL')
            edge.width = .00033
            edge.segments = 3
            edge.limit_method = 'ANGLE'
            plaque(box, 'Belt shoe '+letter, seal, side, (-298, 632.6, 320), (72, 37.2, 56), 16, 6, rake)
            plaque(box, 'Anchor cap '+letter, seal, side, (-298, 656, 319), (65, 13, 49), 14, 5, rake)
            plaque(box, 'Anchor ring '+letter, satin, side, (-298, 662, 319), (21, 3, 21), 10.5, 1)
            plaque(box, 'Anchor socket '+letter, enamel, side, (-298, 663.1, 319), (17, 3, 17), 8.5, 1)
            # Keep the sliding keeper aligned to the angled web. The latch
            # plate has a true through-slot and separately rolled cut edges.
            keeper = objects['Tongue '+letter]
            cover(keeper, seal)
            def turn(u, v):
                return u*cos(rake)-v*sin(rake), u*sin(rake)+v*cos(rake)
            rolled(keeper, 10, 5, .3, turn, size=(61, 19, 41))
            plaque(keeper, 'Keeper lip '+letter, webbing, side, (-83, 669, 681), (55, 4, 26), 6, 1.75, rake)
            rows = []
            for w, h, r, y in ((47, 29, 6, 666), (48.5, 30.5, 6.75, 666.75),
                      (48.5, 30.5, 6.75, 669.25), (47, 29, 6, 670),
                      (21, 14, 4, 670), (19.5, 12.5, 3.25, 669.25),
                      (19.5, 12.5, 3.25, 666.75), (21, 14, 4, 666)):
                row = []
                for u, v in contour(w, h, r):
                    x, z = turn(u+39, v)
                    row.append((-83+x, side*y, 681+z))
                rows.append(row)
            vertices, faces = rings(rows+[rows[0]], side > 0)
            span = len(rows[0])
            faces = [tuple(i%(8*span) for i in face) for face in faces[1:-1]]
            eye = solid(keeper, 'Latch eye '+letter, nickel, vertices[:-span], faces)
            for p in eye.data.polygons:
                if p.index//span in (3, 7):
                    p.use_smooth = False

    def cushion_sides():
        # The forward ends of the rolls tuck in underneath the thigh pad.
        # Each entry gives X station, outer reach, lower and upper return in mm.
        mould = [(-742, 534, 458, 498), (-733, 571, 443, 513), (-714, 603, 430, 540),
                 (-680, 628, 421, 562), (-639, 640, 419, 568), (-565, 647, 420, 565),
                 (-502, 649, 424, 558), (-414, 646, 422, 551), (-350, 644, 417, 547),
                 (-301, 640, 415, 543), (-268, 634, 416, 539), (-240, 623, 425, 532),
                 (-223, 607, 442, 519), (-212, 572, 461, 504)]
        for code in fleet:
            side = -1 if code.endswith('L') else 1
            rear = code[0] == 'R'
            dx, dy, dz = (1198, 4, 9) if rear else (0, 0, 0)
            rows, welt, needle = [], [], []
            for i in range(127):
                x = -742+530*i/126
                peak, bottom, top = stations(mould, x)
                crest = bottom+.705*(top-bottom)+3.7*sin((x+681)*.013)
                row = []
                for j in range(172):
                    a = 2*pi*j/172
                    u, v = cos(a), sin(a)
                    radius = (abs(u)**3.1+abs(v)**3.1)**(-1/3.1)
                    z = bottom + .5*(1+v*radius)*(top-bottom)
                    y = peak-39*(1-u*radius)
                    if u > 0:
                        y -= 2.05*exp(-((z-crest)/4.9)**2)
                        y += .54*sin(.037*x-.036*z)*exp(-((z-crest)/39.)**2)
                    row.append((x+dx, side*(y+dy), z+dz))
                rows.append(row)
                if -725 < x < -228:
                    welt.append((x+dx, 0, crest+dz))
                    needle.append((x+dx, 0, crest+dz-7.2))
            host = objects['Seat '+code]
            sidewall = solid(host, 'Cushion boxing '+code, carbon, *rings(rows, side < 0))
            bpy.context.view_layer.update()
            traced(sidewall, side, welt, 'Cushion roll '+code, carbon, 1.57)
            traced(sidewall, side, needle, 'Cushion seam '+code, wine, .55, 6.3)

    def perforate(radius, side):
        # The original black hexagons only lay on top of a solid disc. Keep
        # their polar stations outside the dust cap, and cut a rolled bore
        # through the metal at each one. Coordinates here are in millimetres.
        from mathutils.geometry import delaunay_2d_cdt
        points, cuts, origins = [], [], []
        def circle(x, z, r, count):
            loop = list(range(len(points), len(points)+count))
            for k in range(count):
                a = math.tau*k/count
                points.append(Vector((x+r*cos(a), z+r*sin(a))))
            return loop
        outer = circle(0, 0, .92*radius, 128)
        for row in range(3, 13):
            distance = radius*.807*row/12
            for j in range(6*row):
                a = math.tau*j/(6*row)+row*.084
                x, z = distance*cos(a), distance*sin(a)
                origins.append((x, z))
                cuts.append(circle(x, z, .0205*radius, 10))
        _, _, faces, lookup, _, areas = delaunay_2d_cdt(points, [], cuts, 0, 1.e-5)
        if len(lookup) != len(points) or any(len(q) != 1 for q in lookup):
            raise ValueError('Intersecting speaker holes')
        front = [tuple(lookup[i][0] for i in face) for face, area in zip(faces, areas) if not area]
        def vertex(x, z, depth):
            return (.001*x, .001*side*depth, .001*side*z)
        def crown(x, z):
            return .24*(1-(x*x+z*z)/radius**2)
        n = len(points)
        vertices = [vertex(x, z, -crown(x, z)) for x, z in points]
        vertices.extend(vertex(x, z, .81) for x, z in points)
        surface = front+[tuple(i+n for i in reversed(face)) for face in front]
        for i, j in zip(outer, outer[1:]+outer[:1]):
            surface.append((j, i, i+n, j+n))
        for loop, (cx, cz) in zip(cuts, origins):
            bevel = {}
            for i in loop:
                x, z = points[i]
                bevel[i] = len(vertices)
                vertices.append(vertex(cx+.885*(x-cx), cz+.885*(z-cz), .105-crown(x, z)))
            for i, j in zip(loop, loop[1:]+loop[:1]):
                surface.append((i, j, bevel[j], bevel[i]))
                surface.append((bevel[i], bevel[j], j+n, i+n))
        return vertices, surface

    def door_audio():
        tooling = {}
        for i in range(8):
            suffix = '.%03d'%i if i else ''
            side = -1 if i < 4 else 1
            cover_plate = objects['Perforated metal'+suffix]
            backing = objects['Metal grille'+suffix]
            # Seat the rear flange in the veneer. Leave the turned rim and
            # the front face at the original mounting stations.
            housing = objects['Bespoke Audio'+suffix]
            for v in local_data(housing).vertices:
                if v.co.y*side > 0:
                    v.co.y = side*(.006 if i%2 else .007)
            housing.data.update()
            size = (39 if i%2 else 67, side)
            if size not in tooling:
                me = local_data(cover_plate)
                me.clear_geometry()
                vertices, faces = perforate(*size)
                me.from_pydata(vertices, [], faces)
                me.update()
                tooling[size] = me
            else:
                cover_plate.data = tooling[size]
            cover(cover_plate, nickel)
            cover(backing, bpy.data.materials['15  |  Acoustic lining'])
            for v in local_data(backing).vertices:
                if v.co.y*side < 0:
                    v.co.y = -side*.00044
            backing.data.update()
            for mod in backing.modifiers:
                if mod.type == 'BEVEL':
                    mod.width = .00031
                    mod.segments = 5

    def jamb_finish():
        # Local grain follows the latch throughout the door sweep.
        f = Finish('Drawn aluminium', (.913, .914, .918), aluminium=True)
        f.bsdf['Anisotropy'].default_value = .32
        coords = f.stretch((4560., 4560., 21.))
        noise = f.noise(coords, -1320, 450, 1., 1.55)
        noise.node.inputs['Roughness'].default_value = .46
        rough = f.op('MULTIPLY_ADD', -690, 480, noise, .166, .292)
        f.link(rough, f.bsdf['Roughness'])
        scratch = f.node('Bump', -690, 175)
        scratch.inputs['Distance'].default_value = .000043
        scratch.inputs['Strength'].default_value = .18
        f.link(noise, scratch.inputs['Height'])
        f.link(scratch.outputs[0], f.bsdf['Normal'])
        direction = f.node('VectorTransform', -690, -105)
        direction.vector_type = 'VECTOR'
        direction.convert_from = 'OBJECT'
        direction.convert_to = 'WORLD'
        direction.inputs[0].default_value = (0, 0, 1)
        f.link(direction.outputs[0], f.bsdf['Tangent'])
        for code in fleet:
            escutcheon = objects['Latch escutcheon '+code]
            cover(escutcheon, f.mat)
            for mod in escutcheon.modifiers:
                if mod.type == 'BEVEL':
                    mod.segments = 8

    doors()
    upholstery()
    door_binding()
    armrest()
    cut_pile()
    shoulder()
    cushion_sides()
    restraints()
    door_audio()
    jamb_finish()
    plinths()
    front_controls()
    bpy.context.view_layer.update()


_salon()
