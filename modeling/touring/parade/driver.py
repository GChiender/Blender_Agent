"""Fit the front controls of the left-hand-drive Touring car in memory.

Apply once after the Touring cockpit pass. Millimetres below describe this
mesh, not OEM tolerances. The cabin and every shared source stay independent.
No file, asset lookup, camera, render setting or background vehicle is edited.
"""


def driver():
    import bpy
    from math import cos, pi, radians, sin, sqrt, tau
    from mathutils import Matrix, Vector

    objects = bpy.context.scene.objects
    if 'Driver / Knob flutes' in objects or 'Gauge hand.003' in objects:
        raise ValueError('Touring driver controls already fitted')
    if not all(name in objects for name in ('Cockpit / Roller socket.001', 'Cluster | cover',
                                             'Gauge hand.002', 'Temperature | range.003')):
        raise ValueError('Expected the complete left-hand-drive Touring cockpit')

    def part(name, index=0):
        return objects[name + ('.%03d' % index if index else '')]

    def mm(x, y, z):
        return Vector((x, y, z)) * .001

    def assign(obj, material):
        slot = obj.material_slots[0]
        slot.link = 'OBJECT'
        slot.material = material

    def own(obj):
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        return obj.data

    def make(owner, label, material, kind='MESH'):
        name = 'Driver / ' + label
        if kind == 'MESH':
            data = bpy.data.meshes.new(name)
        else:
            data = bpy.data.curves.new(name, kind)
        obj = bpy.data.objects.new(name, data)
        owner.users_collection[0].objects.link(obj)
        obj.matrix_world = owner.matrix_world
        data.materials.append(material)
        return obj

    def line(obj, paths, radius, ring=False, detail=1):
        data = own(obj)
        data.dimensions = '3D'
        data.splines.clear()
        data.bevel_depth = radius * .001
        data.bevel_resolution = detail
        data.use_fill_caps = True
        data.resolution_u = 1
        local = obj.matrix_world.inverted()
        for path in paths:
            spline = data.splines.new('POLY')
            spline.points.add(len(path)-1)
            spline.use_cyclic_u = ring
            for handle, point in zip(spline.points, path):
                handle.co = (*(local @ point), 1.)

    def mesh(obj, rows, tube=False, smooth=True):
        """Wind rings around a positive axis. Close either an annulus or two caps."""
        local = obj.matrix_world.inverted()
        n = len(rows[0])
        pts = [local @ p for row in rows for p in row]
        end = len(pts) - n
        faces = []
        for start in range(0, len(pts) if tube else end, n):
            follow = (start+n) % len(pts)
            for k in range(n):
                j = (k+1) % n
                faces.append((start+k, start+j, follow+j, follow+k))
        if not tube:
            faces += [tuple(reversed(range(n))), tuple(range(end, end+n))]
        data = own(obj)
        obj.modifiers.clear()
        data.clear_geometry()
        data.from_pydata(pts, [], faces)
        data.update()
        if smooth:
            for p in data.polygons if tube else data.polygons[:-2]:
                p.use_smooth = True

    def turn(obj, point, sections, tube=False, n=96):
        mesh(obj, [[point(r*cos(tau*i/n), r*sin(tau*i/n), d)
                    for i in range(n)] for r, d in sections], tube)

    def bead(obj, point, radius, depth, wire):
        line(obj, [[point(radius*cos(tau*i/128), radius*sin(tau*i/128), depth)
                    for i in range(128)]], wire, True, 2)

    def shade(source, label, **settings):
        mat = source.copy()
        mat.name = 'Driver / ' + label
        node = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        for key, value in settings.items():
            node.inputs[key.replace('_', ' ')].default_value = value
        return mat

    chrome = part('Vent | chrome').active_material
    satin = part('Thumb wheel').active_material
    ink = part('Dial | FUEL').active_material
    piano = part('Steering switch').active_material
    shadow = part('Vent | deep shutter').active_material

    def front_vents():
        # Local zero is the evaluated host, +d points back into the cabin.
        # The metal sleeve is open, even behind the rear blade edges. The
        # dark shutter ends at the fascia, clear of both moving blades.
        for i, (y, z, angle) in enumerate(((-647, 982, 32.), (-122, 798, 31.),
                                            (647, 982, -13.), (122, 798, -1.25))):
            x = -896.5 if i % 2 else -905.
            radius = 50. if i % 2 else 42.
            bore = radius - 8.5

            def point(u, v, d):
                return mm(x+d, y+u, z+v)

            wall = part('Bullseye', i)
            contour = [(-.55, -1.17), (.12, .16), (.27, 1.6), (.01, 3.1),
                       (-.64, 4.45), (-1.73, 6.12), (-3.1, 8.82), (-4.04, 11.5),
                       (-4.72, 13.35), (-5.55, 13.84), (-6.46, 13.87),
                       (-7.36, 13.68), (-8.04, 12.83), (-8.41, 11.6),
                       (-8.5, 10.3), (-8.5, -.78), (-8.0, -1.17)]
            turn(wall, point, [(radius+dr, d) for dr, d in contour], True, 128)
            bead(part('Vent | chrome', i), point, radius-5.4, 13.84, 1.12)
            bead(part('Vent | inner', i), point, radius-8.0, 12.94, .66)
            bead(part('Vent | lip', i), point, radius-.47, 4.27, .72)
            assign(part('Vent | lip', i), satin)
            back = part('Vent | deep shutter', i)
            turn(back, point, [(bore+.5, -.64), (bore+.6, 1.0),
                               (bore+.26, 1.68), (bore-.55, 1.86)], n=128)

            # Slightly cambered vanes run through the full chord. Trim the
            # end station for each radius rather than cutting square tips.
            c, s = cos(radians(angle)), sin(radians(angle))
            for j in range(2):
                rows = []
                for k in range(13):
                    f = k/6-1
                    row = []
                    for h in range(24):
                        a = tau*h/24
                        v = (2*j-1)*bore*.357 + 1.46*cos(a)
                        u = f*sqrt((bore+.74)**2 - v*v)
                        d = 8.47 + 4.21*sin(a) + .23*(1-f*f) + .18*cos(a)
                        row.append(point(c*u-s*v, s*u+c*v, d))
                    rows.append(row)
                mesh(part('Vent | moving blade', 2*i+j), rows)

    front_vents()

    def organ_stops():
        # The four pulls and their ferrules are smaller than the rotary
        # control in the middle. Keep the original pickup centres.
        for k, (y, z) in enumerate(((-179, 748), (-695, 935), (179, 748),
                                    (695, 935), (0, 801))):
            x = -905. if k % 2 else -896.5
            scale = .84 if k % 2 else 1.

            def point(u, v, d):
                return mm(x+d*scale, y+u*scale, z+v*scale)

            base, inset, stem, bezel, cap = (part('Organ stop', k*5+j) for j in range(5))
            if k < 4:
                turn(base, point, [(10.2, -1.), (11.5, .4), (11.55, 1.25),
                                   (11.24, 2.6), (10.47, 3.67), (9.77, 4.12),
                                   (9.1, 4.25), (8.08, 3.75), (7.39, 2.64)])
                turn(inset, point, [(7.48, 2.22), (8.21, 3.52), (7.94, 4.43),
                                    (7.67, 4.84), (6.75, 5.13), (4.89, 5.15)])
                turn(stem, point, [(4.13, 4.41), (4.32, 5.82), (4.12, 6.75),
                                   (3.62, 7.35), (3.25, 9.12), (3.25, 15.77),
                                   (3.6, 17.44), (4.52, 18.71), (5.07, 19.24)])
                turn(bezel, point, [(4.6, 18.23), (6.49, 18.76), (7.14, 19.45),
                                    (7.53, 20.88), (7.59, 22.85), (7.22, 23.74),
                                    (6.73, 24.11), (6.34, 24.08), (5.82, 23.49)])
                turn(cap, point, [(5.85, 22.96), (6.03, 23.65), (5.85, 23.92),
                                  (5.52, 24.05), (3.8, 24.26), (2.12, 24.33)])
                assign(cap, satin)
            else:
                turn(base, point, [(20, -1.2), (22.9, .22), (23.21, 1.1),
                                   (23., 2.63), (22.1, 4.18), (21.1, 4.69),
                                   (20.1, 4.51), (19.6, 4.)])
                turn(inset, point, [(19.5, 3.6), (19.94, 4.45), (19.73, 6.53),
                                    (19.48, 7.06), (18.2, 7.23)])
                turn(stem, point, [(16., 6.55), (17.68, 7.11), (17.72, 10.9),
                                   (17.41, 11.75), (16.5, 12.1)])
                turn(bezel, point, [(17., 11.67), (18.11, 12.56), (18.32, 13.43),
                                    (18.32, 24.15), (18.6, 24.88), (18.74, 26.33),
                                    (18.32, 27.12), (17.63, 27.69), (16.72, 27.96),
                                    (15.8, 27.55), (15.42, 26.9)])
                turn(cap, point, [(15.6, 26.42), (15.77, 27.56), (15.5, 28.42),
                                  (14.53, 28.97), (12.01, 29.19), (7.24, 29.48)])
                assign(cap, piano)
                ridges = make(bezel, 'Knob flutes', satin, 'CURVE')
                line(ridges, [[point(18.33*cos(t+d*.013), 18.33*sin(t+d*.013), d)
                               for d in (13.89, 16.62, 20., 23.76)]
                              for t in (tau*n/84 for n in range(84))], .25)

    organ_stops()

    def label(obj, body, position, size, material, width=1., depth=.11):
        data = own(obj)
        data.body = body
        data.size = .001*size
        data.extrude = .001*depth
        data.resolution_u = 8
        data.align_x = data.align_y = 'CENTER'
        obj.location = position
        obj.rotation_euler = Matrix(((0,0,1),(1,0,0),(0,1,0))).to_euler()
        obj.scale = (width, 1., 1.)
        assign(obj, material)
        return obj

    def rect(width, height, radius):
        for k, (sx, sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for j in range(7):
                a = (k+j/6)*pi/2
                yield (sx*(width*.5-radius)+radius*cos(a),
                       sy*(height*.5-radius)+radius*sin(a))

    def glyph(owner, name, material, route, paths, wire):
        obj = make(owner, name, material, 'CURVE')
        line(obj, [[route(u, v) for u,v in path] for path in paths], wire)
        return obj

    def cipher():
        """Two staggered serif Rs in a unit-height inscription."""
        for u, v in ((-.21, .49), (-.067, .372)):
            bowl = [(-.066, 0), (.116, 0)]
            bowl += [(.116+.188*cos(k*pi/24), -.203+.203*sin(k*pi/24))
                     for k in range(12,-13,-1)]
            bowl += [(0,-.406)]
            for path in ([(0,0), (0,-.862)], bowl,
                         [(.119,-.406),(.174,-.456),(.239,-.572),
                          (.293,-.729),(.329,-.821),(.369,-.862),(.409,-.862)],
                         [(-.067,-.862),(.067,-.862)]):
                yield [(u+x,v+y) for x,y in path]

    def luminous(name, color, gain):
        return shade(part('Gauge scale').active_material, name,
                     Base_Color=(*color, 1.), Emission_Color=(*color, 1.),
                     Emission_Strength=gain, Metallic=.07, Roughness=.43)

    marks = luminous('Instrument print', (.79, .825, .87), .33)
    tick = luminous('Minute marks', (.55, .62, .69), .21)
    ivory = luminous('Porcelain hand', (.97, .984, 1.), .63)
    green = luminous('Park lamp', (.08, .75, .22), .42)
    pearl = luminous('Instrument ring', (.5, .65, .75), .125)

    def cluster():
        # The reference is a parked US-market car. Retain km/h, km and the
        # current model's trip convention. The readings are illustrative.
        for i, (name, y, r) in enumerate((('POWER', -522, 36.5),
                                         ('km/h', -427, 56.),
                                         ('FUEL', -333, 35.))):
            face = part('Dial | '+name)
            hub = part('Dial | hub', i)

            def point(u, v, d):
                return mm(d, y+u, 981+v)

            def paint(u, v):
                return point(u, v, -893.955)

            def polar(angle, radius):
                a = radians(angle)
                return paint(radius*cos(a), radius*sin(a))

            def fresh(text, title, u, v, size, material=marks):
                return label(make(face, title, material, 'FONT'), text,
                             paint(u,v), size, material, .94)

            face.matrix_world.translation = point(0,0,-897)
            turn(face, point, [(r-.6,-900.65), (r+.4,-899.2), (r+.44,-895.2),
                               (r+.05,-894.3), (r-1.,-894.)], n=128)
            bead(part('Dial | silver rim', i), point, r-.8, -894.11, 1.61)
            inner = part('Dial | blue rim', i)
            bead(inner, point, r-2.92, -893.96, .44)
            assign(inner, pearl)

            def graduations(spans, width):
                groups = [[],[]]
                for start, stop, count, major in spans:
                    for k in range(count+1):
                        a = start+(stop-start)*k/count
                        heavy = int(k%major == 0)
                        outer = r-4.55
                        inner = outer-(4.63 if heavy else 2.39)*width
                        groups[heavy].append([polar(a, outer), polar(a, inner)])
                for k, paths in enumerate(groups):
                    stripe = part('Gauge ticks', 2*i+k)
                    line(stripe, paths, (.31 if k else .19)*width)
                    assign(stripe, marks if k else tick)

            def needle(hand, angle, length, depth, width):
                a = radians(angle)
                c,s = cos(a),sin(a)
                outline = [(-.2,-.84), (.8,-1.), (length*.62,-.68),
                           (length,-.23), (length+.27,0.), (length,.23),
                           (length*.62,.68),(.8,1.),(-.2,.84)]
                mesh(hand, [[point(c*u-s*v*width, s*u+c*v*width, d)
                             for u,v in outline] for d in (depth-.26, depth+.26)],
                     smooth=False)
                assign(hand, ivory)

            title = part('Dial name', i)
            if i == 0:
                graduations([(225, 0, 50, 10)], .84)
                for j in range(6):
                    label(part('Gauge scale', j), str(j*20), polar(225-j*45, 22.4),
                          5.55, marks, .9)
                label(title, 'POWER RESERVE\n%', paint(0,-11.1), 3.85, marks, .90)
                needle(part('Gauge hand'), 0., 16.1, -891.24, .89)
            elif i == 1:
                graduations([(222, -42, 70, 5)], 1.16)
                for j in range(15):
                    label(part('Gauge scale', 6+j), str(j*20), polar(222-264*j/14, 38.7),
                          7.33, marks, .83)
                label(title, 'km/h', paint(0,18.5), 6.32, marks)
                label(part('Odometer'), '000021   km', paint(0,-23.4), 6.1, marks, .94)
                fresh('0.0   km', 'Trip reading', 0,-31.25, 5.6, tick)
                needle(part('Gauge hand', 1), 222., 32.73, -891.24, 1.04)
            else:
                graduations([(134, 226, 16, 4), (46, -46, 16, 4)], .82)
                for j, (caption, a) in enumerate((('E',226),('H',46),('F',134),('C',-46))):
                    scale = part('Gauge scale', 21+j) if j < 3 else make(face, 'Cool', marks, 'FONT')
                    if j == 3:
                        scale.name = 'Gauge scale.024'
                    label(scale, caption, polar(a, 20.76), 5.74, marks)
                label(title, 'R  N  D', paint(0,22.75), 5.65, marks)
                label(part('Drive state'), 'P', paint(0,12.26), 7.18, green)
                box = make(face, 'Park frame', green, 'CURVE')
                line(box, [[paint(u,12.26+v) for u,v in rect(9.8,9.8,1.4)]], .36, True)
                fresh('10:10   +21°C', 'Time and temperature', 0, -22.8, 4.41)
                glyph(face, 'Fuel pump', marks, lambda u,v:paint(u-18.9,v+7.1),
                      [[(-2,-2),(-1.85,2.),(.9,2.),(.94,-2.),(-2,-2.)],
                       [(-2,.17),(.9,.17)],[(.9,.12),(1.6,-.08),(1.7,-1.4),
                        (2.35,-1.38),(2.3,1.05),(1.69,1.68)]], .22)
                glyph(face, 'Thermometer', marks, lambda u,v:paint(u+19.2,v+6.9),
                      [[(-.21,2.15),(-.21,-.54),(-.88,-1.03),(-.76,-1.78),
                        (-.04,-2.17),(.63,-1.96),(.94,-1.2),(.35,-.51),(.33,2.15),
                        (-.21,2.15)],[(.35,1.59),(1.53,1.59)],[(.35,.54),(1.21,.54)],
                       [(-2.21,-2.4),(-1.43,-2.04)],[(1.41,-2.04),(2.34,-2.4)]], .22)
                needle(part('Gauge hand', 2), 180., 23.66, -891.92, .78)
                temp = make(face, 'Temperature pointer', ivory)
                temp.name = 'Gauge hand.003'
                needle(temp, -31., 18.47, -891., .78)

            # The two indicators on the right share one axis, with axial
            # clearance. The face of every pinion is black enamel under glass.
            radius = (4.93, 6.46, 4.85)[i]
            hub.matrix_world.translation = point(0,0,-891.)
            turn(hub, point, [(1.7, -895.), (1.78, -890.6), (radius-.64,-890.22),
                              (radius,-889.67), (radius, -889.), (radius-.41,-888.65),
                              (radius-.93,-888.67), (radius-1.44,-888.87)], n=64)
            cap = make(hub, 'Dial enamel', piano)
            turn(cap, point, [(radius-1.01,-889.24),(radius-1.03,-888.7),
                              (radius-1.25,-888.5),(radius-1.6,-888.46)], n=64)
            size = radius*.83
            glyph(cap, 'Dial cipher', marks, lambda u,v:point(u*size,v*size,-888.43),
                  cipher(), size*.029)

    cluster()

    def steering():
        # Keep the proven spoke-shell topology, bushing, axles and stitches.
        # The controls are indexed on the original tilted wheel plane.
        from mathutils.bvhtree import BVHTree
        center = mm(-712, -412, 937)
        right = Vector((0., 1., 0.))
        front = Vector((cos(.339), 0., sin(.339)))
        up = front.cross(right)

        def wheel(u, v, d):
            return center + .001*(u*right+v*up+d*front)

        def surface(owner):
            inst = owner.evaluated_get(bpy.context.evaluated_depsgraph_get())
            data = inst.data
            return BVHTree.FromPolygons([inst.matrix_world @ v.co for v in data.vertices],
                                        [t.vertices[:] for t in data.loop_triangles], all_triangles=True)

        def emboss(owner, name, paths, size, material):
            skin = surface(owner)

            def seat(u,v):
                hit, normal, _, _ = skin.ray_cast(wheel(u, v, 65), -front)
                if hit is None:
                    raise ValueError('Missing relief bed: '+owner.name)
                return hit + normal*.000044

            glyph(owner, name, material, seat, paths, size)

        # The RR occupies about a third of the enamel button's height.
        for i, path in enumerate(cipher()):
            j = i % 4
            mark = part('Steering badge | '+('R', 'bowl', 'stem', 'serif')[j], i//4)
            line(mark, [[wheel(19.6*u, 2.+19.6*v, 46.92-.06*(i//4)) for u,v in path]],
                 (.74, .41, .61, .31)[j], detail=3)
            assign(mark, satin)
        bead(part('Steering badge | bezel'), lambda u,v,d: wheel(u, v+2., d),
             31.57, 46.76, .62)
        assign(part('Airbag | hub',1), satin)
        horn = [[(-5.,-42.4),(-2.36,-42.4),(2.53,-40.65),(2.53,-46.12),
                 (-2.36,-44.29),(-5.,-44.29),(-5.,-42.4)]]
        for radius in (1.92, 3.57):
            horn.append([(3.1+radius*cos(a*.099), -43.36+radius*sin(a*.099))
                         for a in range(-7,8)])
        emboss(part('Airbag | hub',3), 'Horn', horn, .31, part('Safety legend').active_material)
        emboss(part('Wheel | lower insert'), 'Rocker reveal',
               [[(-15.7,-114.),(0,-114.),(15.7,-114.)]], .52, satin)

        # Each thin engraved icon enters its key. The left roller has the
        # cruise markings, the right retains the existing phone/audio roles.
        def arc(r, begin, end):
            return [(r*cos(radians(begin+(end-begin)*i/26)),
                     r*sin(radians(begin+(end-begin)*i/26))) for i in range(27)]

        for index, side in enumerate((1, -1)):
            c, s = cos(.18*side), sin(.18*side)

            def control(u, v, d=20.956):
                u += 120*side
                return wheel(u*c-v*s, u*s+v*c, d)

            def pictogram(idx, paths, x, y):
                obj = part('Steering symbol', idx)
                data = bpy.data.curves.new('Driver / Control graphic', 'CURVE')
                data.materials.append(marks)
                obj.data = data
                obj.matrix_world = Matrix.Identity(4)
                line(obj, [[control(x+u,y+v) for u,v in path] for path in paths], .35)

            split = part('Steering switch', 2*index+1)
            glyph(split, 'Switch separator', shadow, lambda u,v:control(21.9*side+u, v),
                  [[(-7.77,0.),(7.77,0.)]], .24)
            if side == 1:
                handset = [[(-4.9,2.99),(-3.18,4.36),(-1.51,2.21),(-2.53,1.06),
                            (-1.1,-.91),(.87,-2.21),(2.06,-1.38),(4.5,-2.92),
                            (3.05,-4.55),(1.17,-4.19),(-1.47,-2.71),
                            (-3.68,-.47),(-4.9,2.99)]]
                voice = [[(-4.9,-1.83),(-3.16,-1.83),(-.62,-3.94),(-.62,3.94),
                          (-3.16,1.83),(-4.9,1.83),(-4.9,-1.83)]]
                voice.extend(arc(r,-48,48) for r in (2.02,3.92,5.61))
                pictogram(0, handset, -21.9, -8.01)
                pictogram(1, voice, -21.9, 8.01)
            else:
                cruise = [arc(5.24,-26,206), [(0.,-.6),(3.66,2.46)]]
                for deg in range(0,181,45):
                    cruise.append([(r*cos(radians(deg)), r*sin(radians(deg))) for r in (3.97,5.03)])
                pictogram(7, cruise, -21.9, 6.71)
                pictogram(6, [[(-4.2,.74),(-1.,-1.15),(.87,-1.15),(4.17,.74)],
                              [(-4.2,-1.83),(-1.,-3.72),(.87,-3.72),(4.17,-1.83)],
                              [(-2.87,1.76),(-1.83,3.06),(1.83,3.06),(2.87,1.76)]],
                          -21.9,-7.75)
                for j in range(2):
                    key = part('Steering symbol', 4+j)
                    key.location = control(21.9, (-10.25,10.25)[j])
                    own(key).size = .0059
                    assign(key, marks)
                glyph(part('Steering switch',2), 'Cruise toggle', marks,
                      lambda u,v:control(21.9+u, v), [arc(3.3,0,360), [(-1.41,0.),(1.41,0.)]], .33)

    steering()

    def welcome():
        # One welcome view. The original menu and 3-D outlines were at
        # several depths, so the oblique camera could see them drift apart.
        lcd = part('Infotainment')
        night = luminous('LCD navy', (.026,.052,.105), .36)
        steel = luminous('LCD steel', (.33,.40,.54), .39)
        silver = luminous('LCD silver', (.69,.78,.87), .46)
        ice = luminous('LCD highlights', (.90,.96,1.), .59)
        black = luminous('LCD shadow', (.007,.011,.022), .16)
        red = luminous('LCD tail lamp', (.72,.064,.079), .475)

        def pixel(u, v, d=.048):
            return mm(-894.5+d, u, v)

        def plate(name, pts, mat, top, bottom=-.033, obj=None):
            if obj is None:
                obj = make(lcd, 'LCD '+name, mat)
            else:
                assign(obj, mat)
            if sum(u*w-v*t for (u,v),(t,w) in zip(pts,pts[1:]+pts[:1])) < 0:
                pts = pts[::-1]
            mesh(obj, [[pixel(u,v,d) for u,v in pts] for d in (bottom,top)], smooth=False)
            return obj

        label(part('Welcome'), 'Welcome to Phantom', pixel(-52.9,1023.5), 13., ice, .96)
        label(part('Time'), '10:10', pixel(110.2,1030.3), 6.1, silver)
        # Reuse the three original label objects for the clock suffix and
        # two wheel monograms, preserving object references in the scene.
        label(part('Menu'), 'AM', pixel(122.,1030.3), 5.44, silver)
        plate('Return', [(-131,982),(-125,985.4),(-125,978.6)], silver, .11, obj=part('Select'))
        horizon = part('Monitor | horizon')
        line(horizon, [[pixel(u,1027.1) for u in (87.,129.4)],
                       [pixel(u,1036.64) for u in (-136.,23.)]], .24)
        assign(horizon, steel)
        for i, material in enumerate((night, ice, steel)):
            arc = part('LCD | arc', i)
            path = [pixel(24.7+1.19*i+7.81*(1-(k/48)**2), 983+k*1.11)
                    for k in range(-48,49)]
            line(arc, [path], (.63,.59,.45)[i])
            assign(arc, material)

        # Miniature vector art, drawn in perspective on the screen. Each
        # colour is seated in its substrate. All front faces are within
        # a fraction of one millimetre of the display plane.
        body = [(37.,969.),(37.,982.8),(39.,985.6),(46.,987.1),(68.,990.),
                (82.,999.4),(86.,1000.6),(103.,1000.45),(108.,999.3),
                (119.,991.6),(130.6,989.3),(133.6,986.9),(133.,976.2),
                (127.5,973.9),(57.8,967.7),(39.,968.1)]
        plate('coachwork', body, steel, .086)
        plate('glazing', [(69.,988.9),(83.,998.47),(101.5,998.5),(107.4,997.55),
                          (116.6,990.9),(97.9,989.85),(75.,987.9)], black, .143, .056)
        plate('hood', [(38.,984.1),(45.,986.6),(69.,989.94),(77.,987.81),
                       (60.,984.72),(49.,983.84)], silver,.131,.042)
        plate('rocker', [(52.,972.1),(130.,979.3),(130.,976.6),(55.,969.1)], night, .167,.062)
        plate('grille', [(38.7,982.05),(50.28,981.53),(50.33,969.83),(38.65,970.4)],
              silver,.178,.054)
        plate('flank', [(50.45,982.95),(77.28,987.67),(119.55,990.91),(131.2,988.5),
                        (131.,985.9),(77.1,982.9),(57.6,980.8)], silver, .155, .065)
        plate('quarter', [(105.,998.),(110.5,994.9),(112.5,990.64),(117.73,990.87),
                          (107.3,998.)], silver, .191, .071)
        plate('tail', [(129.88,987.44),(133.24,987.53),(132.85,982.75),(130.04,982.76)],
              red, .227, .082)
        plate('mirror', [(77.47,988.23),(78.65,991.39),(82.6,991.38),
                         (82.35,988.5)], silver, .212, .115)
        line(part('Motorcar | silhouette'), [[pixel(u,v,.114) for u,v in body]], .28, True)
        assign(part('Motorcar | silhouette'), silver)
        glass = part('Motorcar | glass')
        line(glass, [[pixel(u,v,.171) for u,v in path] for path in (
            [(76.,988.55),(87.3,998.66)], [(96.,989.15),(95.15,998.87)],
            [(70.,988.43),(119.1,990.74)], [(84.,999.36),(105.,999.13)])], .33)
        assign(glass, silver)
        lamps = part('Motorcar | DRL')
        line(lamps, [[pixel(u,v,.23) for u,v in path]
                     for path in ([(51.6,981.65),(58.23,982.73)],
                                  [(39.,983.15),(49.45,982.74)])], .42)
        assign(lamps, ice)
        glyph(lcd, 'LCD grille vanes', night, lambda u,v:pixel(u,v,.19),
              [[(39.7+1.2*j,971.38),(39.7+1.2*j,981.02)] for j in range(9)], .249)
        glyph(lcd, 'LCD coachline', ice, lambda u,v:pixel(u,v,.207),
              [[(56.,983.53),(72.,985.87),(121.6,989.1)]], .23)
        glyph(lcd, 'LCD apertures', night, lambda u,v:pixel(u,v,.183),
              [[(v,984.64),(v-.17,973.32+(v-73.)*.086)] for v in (75.,95.,111.)], .2)

        for i,(y,z,r) in enumerate(((63.85,970.05,8.81),(118.45,974.4,7.79))):
            def hub(u,v,d):
                return pixel(y+u*.814, z+v, d)

            tyre = part('Motorcar | tyre',i)
            turn(tyre, hub, [(r-.14,.02),(r,.239),(r-.14,.298)], n=48)
            assign(tyre, black)
            wheel = part('Motorcar | wheel',i)
            bead(wheel, hub, r*.756, .305, .36)
            assign(wheel, ice)
            centre = make(tyre, 'LCD hubs', steel)
            turn(centre, hub, [(r*.38,.27),(r*.35,.413)], n=32)
            glyph(tyre, 'LCD spokes', silver, lambda u,v:hub(u,v,.348),
                  [[(q*r*cos(a), q*r*sin(a)) for q in (.35,.74)]
                   for a in (tau*k/14 for k in range(14))], .24)
            label(part('Menu', i+1), 'RR', hub(0,0,.433), 2.73, ice, .73, .052)

    welcome()

    def knee_controls():
        # Lighting, ignition and brake switches share the existing knee
        # roll, leaving room for the stitched return and the steering tube.
        anchor = part('Ignition plate')

        def rounded(obj, y, z, w, h, r, depths):
            mesh(obj, [[mm(x,y+u,z+v) for u,v in rect(w-b,h-b,r-.4*b)] for x,b in depths])

        lamp = make(anchor, 'Lamp plate', piano)
        rounded(lamp, -606.5, 765.2, 109,63.5,13,
                [(-923.,3),(-918.4,0),(-910.6,0),(-908.8,1.5),(-908.14,4),(-908.,6)])

        def pos(u,v,d):
            return mm(d, -606.5+u, 757.8+v)

        def print_on_lamp(u,v):
            return pos(u,v,-907.95)

        rotary = make(anchor, 'Lamp selector', satin)
        turn(rotary, pos, [(18.82,-909.8),(19.46,-907.5),(19.44,-905.32),
                           (18.41,-904.4),(16.44,-903.94),(15.78,-903.17),
                           (15.72,-895.85),(15.61,-894.44),(15.09,-893.67),
                           (14.13,-893.3),(13.41,-893.5),(12.55,-894.23)])
        axle = make(anchor, 'Lamp grip', piano)
        turn(axle, pos, [(12.52,-894.63),(13.15,-893.2),
                         (13.1,-891.5),(12.72,-891.08),(12.,-890.95)])
        rounded(make(anchor, 'Lamp blade', chrome), -606.5,757.8,6.7,24.9,2.5,
                [(-892.,0.),(-888.,.3),(-887.3,1.),(-886.97,2.5)])
        label(make(anchor, 'Lamp caption', marks, 'FONT'), 'AUTO',
              print_on_lamp(0, 29.58), 6., marks, .93)
        glyph(anchor, 'Lamp detents', marks, print_on_lamp,
              [[(r*cos(a), r*sin(a)) for r in (21.25,24.86)]
               for a in (radians(t) for t in (0,45,90,135,180))], .41)
        icons = []
        for t in (0,45,135,180):
            u,v = 32.96*cos(radians(t)),29.93*sin(radians(t))
            if t == 135:
                icons.append([(u+2.1*cos(a*pi/14),v+2.93*sin(a*pi/14)) for a in range(29)])
            else:
                icons += [[(u+q,v+p) for q,p in ((-.63,2.61),(1.47,2.61),
                          (3.29,1.49),(3.51,-.67),(2.61,-2.37),(-.43,-2.37),(-.63,2.61))]]
                icons += [[(u-4.66,v+k-.75),(u-1.62,v+k)] for k in (-1.77,0,1.77)]
        glyph(anchor, 'Lamp symbols', marks, print_on_lamp, icons, .33)

        brakes = make(anchor, 'Brake plate', piano)
        rounded(brakes, -606.5,637.,98,43,10,
                [(-926.,4),(-918.34,0),(-911.5,0),(-910.33,.6),(-909.21,2.8),(-909.,5)])
        for i, y in enumerate((-629.,-584.)):
            switch = make(anchor, 'Parking switch', ink)
            rounded(switch,y,637.,42,34.6,6.47,
                    [(-910.7,1.),(-907.22,0.),(-905.31,.3),(-904.23,1.36),(-904.,2.2)])
            def face(u,v):
                return mm(-903.96,y+u,637.+v)
            label(make(anchor,'Parking legend', marks, 'FONT'), ('HOLD','P')[i],
                  face(0,0), 6.1+2.8*i, marks)
            glyph(anchor,'Brake pull', chrome, face, [[(-16.,-12.),(16.,-12.)]], .77)
            if i:
                glyph(anchor,'Parking arcs',marks,face,
                      [[(r*cos(radians(a+k*span/40)),r*sin(radians(a+k*span/40)))
                        for k in range(41)] for r,a,span in ((6.88,0,360),(9.1,-52,104),
                                                              (9.1,128,104))], .44)

        label(part('Legends'), 'START\nSTOP', mm(-893.074,-630,696), 5.54, marks)
        # Circular status lamp in the second bezel.
        status = part('Legends',1)
        data = bpy.data.curves.new('Driver / Status ring', 'CURVE')
        data.materials.append(green)
        status.data = data
        status.matrix_world = Matrix.Identity(4)
        bead(status, lambda u,v,d:mm(d,-583+u,696+v), 8.34, -893.078, .68)
        glyph(anchor, 'Indicator', marks, lambda u,v:mm(-893.078,-583+u,696+v),
              [[(-3.24,-4.51), (-3.24,3.08), (-1.68,4.42), (1.68,4.42),
                (3.24,3.08),(3.24,-4.51),(-3.24,-4.51)], [(-3.24,1.16),(3.24,1.16)],
               [(-3.24,-2.7),(3.24,-2.7)]], .43)

    knee_controls()

    def veneer():
        # Both panels follow one folded sheet of veneer. Folding the cross-
        # car coordinate, instead of the local origin of each mesh, keeps
        # the bookmatch across the change in rake. The topcoat stays flat.
        grain = shade(part('Bookmatched fascia').active_material, 'Matched ash',
                      Coat_Weight=.76, Coat_Roughness=.126)
        nodes, links = grain.node_tree.nodes, grain.node_tree.links
        mapping = next(n for n in nodes if n.type=='VECT_MATH' and n.operation=='MULTIPLY')
        paint = next(n for n in nodes if n.type=='VALTORGB').color_ramp
        mapping.inputs[1].default_value = (26., 3.1, 73.)

        def add(kind, x, y, title):
            node = nodes.new('ShaderNode'+kind)
            node.location = mapping.location + Vector((x,y))
            node.label = title
            return node

        position = add('NewGeometry',-1080,0,'Fixed cabin')
        xyz = add('SeparateXYZ',-865,0,'Car axes')
        mirror = add('Math',-660,0,'Fold at tunnel')
        mirror.operation = 'ABSOLUTE'
        sheet = add('CombineXYZ',-450,0,'Paired leaves')
        links.new(position.outputs['Position'],xyz.inputs[0])
        links.new(xyz.outputs['Y'],mirror.inputs[0])
        links.new(mirror.outputs[0],sheet.inputs['Y'])
        for axis in ('X','Z'):
            links.new(xyz.outputs[axis],sheet.inputs[axis])
        broad = add('TexNoise',-425,-290,'Slow rise and fall')
        broad.inputs['Scale'].default_value = 5.4
        broad.inputs['Detail'].default_value = 2.3
        broad.inputs['Roughness'].default_value = .48
        links.new(sheet.outputs[0], broad.inputs[0])
        warp = add('VectorMath',-195,-275,'Fibre curvature')
        warp.operation = 'MULTIPLY'
        warp.inputs[1].default_value = (.002,.007,.02)
        links.new(broad.outputs['Color'],warp.inputs[0])
        fold = add('VectorMath',-195,-38,'Bend along the grain')
        fold.operation = 'ADD'
        links.new(sheet.outputs[0],fold.inputs[0])
        links.new(warp.outputs[0],fold.inputs[1])
        links.new(fold.outputs[0],mapping.inputs[0])
        for node in nodes:
            if node.type == 'BUMP':
                node.inputs['Distance'].default_value = .000047
        paint.interpolation = 'EASE'
        paint.elements[0].position = .314
        paint.elements[0].color = (.012,.0059,.0038,1.)
        paint.elements[-1].position = .69
        paint.elements[-1].color = (.177,.108,.064,1.)
        paint.elements.new(.46).color = (.044,.021,.011,1.)
        paint.elements.new(.56).color = (.097,.056,.0305,1.)
        for name in ('Bookmatched fascia', 'Centre stack | veneer'):
            assign(part(name),grain)

    veneer()

    def climate():
        c,s = cos(.284), sin(.284)
        normal = Vector((c,0,s))
        red = luminous('Heat', (.53,.018,.024), .24)
        blue = luminous('Cool', (.021,.129,.52), .21)

        for i, side in enumerate((-1,1)):
            def panel(u, h, d):
                return mm(-876.-s*h+c*d, 92*side+u, 616.+c*h+s*d)

            def track(obj, u0, u1, v, h, back, front, radius):
                # Sweep the chrome track, translucent bars and their carrier
                # along the same bowed rail. Every section lies normal to y.
                rows = []
                shape = tuple(rect(h,front-back,radius))
                for k in range(33):
                    u = u0 + (u1-u0)*k/32
                    z = -53.4 + .00919*u*u + v
                    rows.append([panel(u,z+a,.5*(front+back)+b) for a,b in shape])
                mesh(obj,rows)

            track(part('Temperature | control',i),-30.3,30.3,0,20.4,29.34,36.34,2.1)
            for j, (start, end, material) in enumerate(((-27.,-8.42,red),(-7.56,27.,blue))):
                band = part('Temperature | range', 2*i+j)
                track(band,start,end,0,15.46,35.79,38.82,1.16)
                assign(band,material)
                for k in range(3):
                    stripe = part('Blue & red band', 6*i+3*j+k)
                    track(stripe,start+1.14,end-1.14, (k-1)*4.37,.73,38.54,39.09,.24)
                    assign(stripe,satin)
            track(part('Temperature | finger tab', i),-10.08,-5.9,0.,17.,35.33,43.17,1.8)
            part('HVAC | legend',i).location -= normal*.000454
            part('Control',i).location -= normal*.000953

            # The two small keys below the rotary stop have a shared depth
            # datum on the veneer, independent of the sloping climate bank.
            def key(u,v,d):
                return mm(d,37.*side+u,746.+v)

            turn(part('Reading',i), key, [(12.,-898.1),(13.45,-895.55),
                 (13.66,-893.22),(13.02,-889.32),(12.21,-887.4),(11.62,-886.8),
                 (10.86,-886.54),(10.41,-886.78),(9.57,-888.32)], n=64)
            turn(part('Switch cover',i), key, [(9.58,-888.72),(10.11,-887.13),
                 (10.09,-885.59),(9.72,-884.5),(8.9,-883.73),(7.76,-883.47)], n=64)
            if i==0:
                line(part('Hazard'), [[key(u,v,-883.42) for u,v in
                                      ((0.,5.87),(5.64,-3.69),(-5.64,-3.69))]], .88, True, 2)
            else:
                lock = part('Lock button')
                data = bpy.data.curves.new('Driver / Door locking', 'CURVE')
                data.materials.append(marks)
                lock.data = data
                lock.matrix_world = Matrix.Identity(4)
                line(lock, [[key(u,-1.7+v,-883.424) for u,v in rect(7.12,5.64,.68)],
                            [key(2.43*cos(pi*j/22),1.09+3.64*sin(pi*j/22),-883.424)
                             for j in range(23)], [key(0,v,-883.424) for v in (-.45,-2.59)]], .44)

        for j in range(9):
            part('Air flow label', j).location -= normal*.000954
        for j in range(8):
            part('Station',j).location -= normal*.000552

    climate()

    bpy.context.view_layer.update()


if __name__ == '__main__':
    driver()
