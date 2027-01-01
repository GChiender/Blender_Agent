"""Refine fitted instruments and controls of the Phantom VIII cabin in place.

Runs after the salon pass. Dimensions below are modelling choices in mm.
The input scene uses metres. No files, context operators, or external assets.
"""


def cockpit():
    from math import cos, exp, pi, sin, tau
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    scene = bpy.context.scene
    objects = scene.objects
    graph = bpy.context.evaluated_depsgraph_get()

    def part(name, index):
        return objects[name + ('.%03d' % index if index else '')]

    def surface(obj):
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            return BVHTree.FromPolygons(
                [evaluated.matrix_world @ v.co for v in mesh.vertices],
                [face.vertices[:] for face in mesh.polygons])
        finally:
            evaluated.to_mesh_clear()

    def line(obj, paths, diameter, loop=False, bevel=1):
        # Write into the driver's copy, never the parked car's shared data.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        curve = obj.data
        curve.splines.clear()
        curve.bevel_depth = diameter * .0005
        curve.bevel_resolution = bevel
        local = obj.matrix_world.inverted()
        for path in paths:
            spline = curve.splines.new('POLY')
            spline.points.add(len(path) - 1)
            spline.use_cyclic_u = loop
            for pt, world in zip(spline.points, path):
                pt.co = (*(local @ world), 1.)

    def thread(obj, count, sample, diameter):
        # Real entry and exit through the leather at each needle hole.
        paths = []
        for i in range(count):
            points = []
            for k in range(5):
                t = k / 4.
                height = diameter * (.155 - .48 * (2*t - 1)**4)
                points.append(sample((i + .085 + .83*t)/count, height))
            paths.append(points)
        line(obj, paths, diameter, bevel=0)

    # Interpolate the rolled corners without changing panel intersections.
    # The bevel modifier hardens the flat end normals. Smooth all source
    # polygons so the bevels inherit continuous shading from both sides.
    for obj in objects:
        if not obj.name.startswith(('Dashboard foundation', 'Gallery frame',
                                    'Vented end panel', 'Spoke | hide', 'Spoke | lacquer')):
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        if obj.name.startswith('Spoke | '):
            # The original closed outline repeats its first point on both
            # caps. Welding it before bevelling avoids a collapsed return.
            bm = bmesh.new()
            try:
                bm.from_mesh(obj.data)
                bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1.e-7)
                bm.to_mesh(obj.data)
            finally:
                bm.free()
        for face in obj.data.polygons:
            face.use_smooth = True
        for modifier in obj.modifiers:
            if modifier.type == 'BEVEL':
                modifier.segments = 8
                if obj.name.startswith('Spoke | '):
                    # Round the two 90-degree shoulders only. Bevels on
                    # the close-spaced contour segments collapse at the root.
                    modifier.angle_limit = 80*pi / 180
                    # The automatic clamp folds the last strip over the cap.
                    # Stay just below its effective 1.28 / 1.19 mm radii.
                    modifier.width = .00125 if obj.name.startswith('Spoke | hide') else .00115
    bpy.context.view_layer.update()

    def facing(host, path):
        tree = surface(host)
        def sample(t, stand):
            y, z = path(t)
            hit, normal, _, _ = tree.ray_cast((-.790, y*.001, z*.001), (-1., 0., 0.))
            if hit is None:
                raise ValueError('No seating surface on ' + host.name)
            return hit + normal * (stand * .001)
        return sample

    def dashboard(host, cord, seam, count, path):
        edge = facing(host, lambda t: path(t, 0.))
        line(cord, [[edge(i / count, .20) for i in range(count + 1)]], 2.35, bevel=2)
        if seam:
            thread(seam, count, facing(host, lambda t: path(t, -5.1)), .87)

    def brow(t, offset):
        y = 1384*t - 692
        return y, 1086 - 6*(y/692)**8 + offset

    dashboard(objects['Upper shadow roll'], objects['Brow welt'],
              objects['Brow seams'], 214, brow)
    for i, sign in enumerate((-1, 1)):
        def lower(t, offset):
            return sign*(275 + 373*t), 806 + 14*t*t*(3 - 2*t) + offset
        dashboard(part('Padded lower fascia', i), part('Lower fascia rail', i),
                  part('Lower fascia seam', i), 60, lower)
    dashboard(objects['Bookmatched fascia'], objects['Veneer capping'], None, 190,
              lambda t, offset: (1392*t - 696, 905 - 8*(2*t - 1)**2))

    # The three wheel coordinates are right, up and towards the driver.
    center = Vector((-.712, -.412, .937))
    right = Vector((0., 1., 0.))
    front = Vector((cos(.339), 0., sin(.339)))
    up = front.cross(right)

    def wheel(u, v, w):
        return center + .001*(right*u + up*v + front*w)

    def polar(t, radius, depth):
        return wheel(radius*cos(t), radius*sin(t), depth)

    def shape(obj, rings):
        """Closed, smoothly turned volume, from its back to its front."""
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        local = obj.matrix_world.inverted()
        n = len(rings[0])
        end = n*(len(rings)-1)
        positions = [local @ point for row in rings for point in row]
        faces = []
        for i in range(end):
            j = i + 1 if (i+1)%n else i + 1 - n
            faces.append((i, j, j+n, i+n))
        faces += [tuple(reversed(range(n))), tuple(range(end, end+n))]
        mesh = obj.data
        obj.modifiers.clear()
        mesh.clear_geometry()
        mesh.from_pydata(positions, [], faces)
        mesh.update()
        for face in mesh.polygons[:-2]:
            face.use_smooth = True

    def turned(obj, profile, point=polar, segments=96):
        shape(obj, [[point(i*tau/segments, radius, depth)
                     for i in range(segments)] for radius, depth in profile])

    # Tensioned leather curves into a shallow recess around the enamel.
    boss = objects['Airbag | hub.003']
    turned(boss, [(70, 14), (76, 16), (78, 22), (78.8, 26), (78.6, 30),
                  (77.9, 33.4), (76.6, 36.2), (74.7, 38), (73, 38.8),
                  (72, 39.1), (71.4, 38.8), (70.7, 38.7), (70, 39.6),
                  (69, 40.15), (67, 40.9), (64, 41.7), (60, 42.6),
                  (55, 43.45), (51, 43.79), (44, 44.15), (38, 44.28),
                  (36.4, 44.23), (35.5, 43.97), (34.2, 43.6), (31, 43.57),
                  (27, 43.57)], segments=128)

    # A continuous crescent rounds under the bottom spoke. Keep its upper
    # edge behind the leather and restore the dark reveal along the sides.
    def crescent(t, radius, depth):
        return polar(t, radius*(1. - .125*sin(t)), depth)
    turned(objects['Airbag | hub.001'],
           [(76, -10), (86, -9.6), (91, -7.5), (93, -4), (93.5, -1),
            (93.35, 1.5), (92.5, 4), (91.1, 6), (88.5, 8.2), (85, 10),
            (82, 10.9), (72, 11.2)], crescent, 128)
    turned(objects['Airbag | hub.002'],
           [(79, -6), (85, 3), (86.7, 8), (87, 12), (86.85, 15),
            (86, 18.2), (84.5, 21.5), (82.6, 24.1), (80.4, 25.3),
            (79.9, 25.5), (79.2, 25.4), (78.6, 24.8), (76, 23)])
    bpy.context.view_layer.update()
    dome = surface(boss)

    def on_boss(t, height, radius=66.8):
        hit, normal, _, _ = dome.ray_cast(polar(tau*t, radius, 62), -front)
        return hit + .001*height*normal
    line(objects['Airbag | welt'],
         [[on_boss(i / 128, .05, 71.) for i in range(128)]], 1.56, True, 2)
    thread(objects['Airbag | stitch'], 84, on_boss, .77)
    for stroke in ('R', 'bowl', 'stem', 'serif'):
        for j, reduction in enumerate((1.62, .23)):
            part('Steering badge | ' + stroke, j).location -= front*(.001*reduction)


    def new_mesh(name, owner, material):
        mesh = bpy.data.meshes.new('Cockpit / ' + name)
        obj = bpy.data.objects.new(mesh.name, mesh)
        owner.users_collection[0].objects.link(obj)
        obj.matrix_world = owner.matrix_world
        mesh.materials.append(material)
        return obj

    def assign(obj, material):
        slot = obj.material_slots[0]
        slot.link = 'OBJECT'
        slot.material = material

    def shade(source, name, **settings):
        material = source.active_material.copy()
        material.name = 'Cockpit / ' + name
        bsdf = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        for key, value in settings.items():
            bsdf.inputs[key.replace('_', ' ')].default_value = value
        return material

    def rectangle(width, height, radius):
        # Positive winding in the wheel plane for both handed parts.
        for index, (u, v) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for k in range(6):
                t = pi*(index + k/5)/2
                yield (u*(width/2 - radius) + cos(t)*radius,
                       v*(height/2 - radius) + sin(t)*radius)

    satin = objects['Thumb wheel'].active_material.copy()
    satin.name = 'Cockpit / Milled aluminium'
    nodes = satin.node_tree.nodes
    rough = next(n for n in nodes if n.type == 'BSDF_METALLIC').inputs['Roughness']
    if rough.is_linked:
        blend = nodes.new('ShaderNodeMath')
        blend.operation = 'ADD'
        blend.location = rough.node.location + Vector((-200., -330.))
        blend.inputs[1].default_value = .091
        satin.node_tree.links.new(rough.links[0].from_socket, blend.inputs[0])
        satin.node_tree.links.new(blend.outputs[0], rough)
    else:
        rough.default_value = .245
    graphite = shade(objects['Steering switch'], 'Graphite recess', Roughness=.287,
                     Metallic=.39, Coat_Weight=.35, Coat_Roughness=.17,
                     Base_Color=(.013, .015, .019, 1.))
    for index, side in enumerate((1, -1)):
        angle = side * .18

        def switch(u, v, w):
            u += side * 120
            return wheel(u*cos(angle) - v*sin(angle), u*sin(angle) + v*cos(angle), w)

        def body(obj, center_u, sections):
            shape(obj, [[switch(center_u + u, v, w)
                         for u, v in rectangle(width, height, radius)]
                        for width, height, radius, w in sections])

        # An inset socket catches the two short axle ends. The narrow
        # ledge around the aperture reflects light onto the rocker.
        roller = part('Thumb wheel', index)
        socket = new_mesh('Roller socket', roller, graphite)
        body(socket, 0, [(70, 41, 6, 11), (71, 42, 6.5, 14.5),
                         (70, 41, 6, 16.7), (68, 39, 5.6, 17.5),
                         (65, 37, 4.7, 17.6), (30, 33, 4, 17.6),
                         (28, 30, 3, 19), (26.6, 25, 2.5, 21.2),
                         (25, 21, 2.4, 21.6), (23, 17.3, 2, 21.3),
                         (22.8, 16, 2, 20.5), (22.5, 16, 2, 14.4),
                         (20, 14, 2, 13.5)])

        def drum(t, radius, distance):
            return switch(distance, cos(t)*radius, 20.9 + sin(t)*radius)

        turned(roller, [(2.5, -13), (2.5, -10.7), (5.8, -10.6),
                        (6.5, -10.2), (6.8, -9.7), (6.8, 9.7),
                        (6.5, 10.2), (5.8, 10.6), (2.5, 10.7), (2.5, 13)], drum, 64)
        assign(roller, satin)
        for i in range(11):
            ridge = part('Knurl', index*11 + i)
            ring = [drum(k*tau/52, 6.82, (i-5)*1.72) for k in range(52)]
            line(ridge, [ring], .37, True, 1)
        for j in range(2):
            position = (-21.9 if not j else 21.9)*side
            body(part('Steering switch', 2*index + j), position,
                 [(16.8, 33, 2.4, 16.9), (17.9, 34, 2.7, 18.6),
                  (17.9, 34, 2.7, 19.8), (17.4, 33.8, 2.5, 20.5),
                  (16.8, 33.2, 2.2, 20.8), (15.9, 32.3, 2, 20.92)])
            for k in range(2):
                letter = part('Steering symbol', 4*index + 2*j + k)
                letter.location = switch(position, (-8.2, 8.2)[k], 20.96)
                letter.rotation_euler.rotate_axis('Z', angle)
                letter.scale.x *= .87
                letter.scale.y *= .92
        body(part('Switch capping', index), side*32.9,
             [(3, 36, 1.2, 15), (3.2, 36, 1.32, 18.5),
              (2.9, 35.8, 1.15, 19.4), (2, 34.5, .8, 19.85)])

    # Lay the silver inlay onto the actual rounded returns.
    def route(trim):
        return [trim.matrix_world @ pt.co.xyz for pt in trim.data.splines[0].points]

    def mirrored(path):
        return [p - 2*right*(p-center).dot(right) for p in path]

    def inlay(trim, host, diameter, routes):
        support = surface(host)
        paths = []
        for path in routes:
            points = []
            for a, b in zip(path, path[1:]):
                count = int((a-b).length/.002) + 1
                for i in range(count):
                    hit, normal, _, _ = support.find_nearest(a.lerp(b, i/count))
                    points.append(hit + normal*.00021)
            paths.append(points)
        line(trim, paths, diameter)

    # Both horizontal spokes carry a lower edge. The bottom spoke has two
    # narrow side returns. Fit the design on each individual lacquer shell.
    trim = [part('Spoke | bright lower edge', i) for i in range(3)]
    edge, foot = route(trim[0]), route(trim[2])
    for index, paths in enumerate(([edge], [mirrored(edge)], [foot, mirrored(foot)])):
        inlay(trim[index], part('Spoke | lacquer', index), 1.52, paths)
    pinlay = objects['Fascia | pinlay']
    inlay(pinlay, objects['Centre stack | veneer'], 3.52, [route(pinlay)])
    line(objects['Wheel | lower brightwork'],
         [[wheel(u, -132, 22.2) for u in (-13.5, 13.5)]], 2.51, bevel=2)

    # Turn the two keys into short barrels. The pilot is a separate
    # warm inlaid ring surrounded by polished chrome.
    objects['Ignition plate'].location.x -= .0015
    pilot = shade(objects['Legends'], 'Start pilot', Emission_Strength=.146,
                  Base_Color=(.25, .21, .145, 1.), Roughness=.265)
    chrome = objects['Push button'].active_material
    for index, y in enumerate((-630, -583)):
        def key(t, r, x):
            return Vector((x, y + r*cos(t), 696 + r*sin(t))) * .001

        barrel = part('Push button', index)
        cap = part('Key cap', index)
        turned(barrel, [(14.6, -908), (16, -906), (16.7, -904.2),
                        (16.8, -903), (16.4, -902), (15.62, -901.8),
                        (15.42, -897), (15.38, -896.4), (15.13, -895.9),
                        (14.6, -895.45), (14, -895.32), (13.6, -895.4),
                        (13.25, -895.8), (12.9, -896.9), (12.5, -898)], key, 64)
        turned(cap, [(11.6, -900), (12.45, -898), (12.63, -896.25),
                     (12.58, -894.68), (12.34, -893.8), (11.63, -893.25),
                     (10.47, -893.12)], key, 64)
        assign(barrel, chrome)
        part('Legends', index).location.x = -.89307
        if index == 1:
            data = bpy.data.curves.new('Cockpit / Ignition guide', 'CURVE')
            data.dimensions = '3D'
            guide = bpy.data.objects.new(data.name, data)
            barrel.users_collection[0].objects.link(guide)
            guide.matrix_world = barrel.matrix_world
            data.materials.append(pilot)
            line(guide, [[key(k*tau/72, 13.78, -895.26) for k in range(72)]],
                 1.04, True, 2)

    # Fit annotations directly onto each dial under the original cover.
    # Preserve the speed, power and fuel calibrations, with individually
    # driven luminance for scales, pointers, trim and secondary captions.
    scales = shade(objects['Gauge scale'], 'Scale', Emission_Strength=.281,
                   Base_Color=(.47, .50, .535, 1.), Roughness=.43)
    captions = shade(objects['Gauge scale'], 'Caption', Emission_Strength=.114,
                     Base_Color=(.32, .35, .38, 1.), Roughness=.46)
    blue = shade(objects['Dial | blue rim'], 'Perimeter', Emission_Strength=.20)
    pointer = shade(objects['Gauge hand'], 'Pointer', Emission_Strength=.57)
    matte = shade(objects['Dial | POWER'], 'Dial ink', Roughness=.39, Metallic=.23,
                  Base_Color=(.005, .008, .014, 1.), Coat_Weight=.14, Coat_Roughness=.23)
    for mark in objects:
        if mark.name.startswith(('Gauge ticks', 'Gauge scale', 'Drive state')):
            assign(mark, scales)
            mark.location.x = -.89395
            if mark.name.startswith('Gauge scale'):
                mark.scale.x *= .8
                mark.scale.y *= .95
        elif mark.name.startswith(('Dial name', 'Odometer')):
            assign(mark, captions)
            mark.location.x = -.89395
        elif mark.name.startswith('Dial | blue rim'):
            assign(mark, blue)
            mark.location.x = -.89378
        elif mark.name.startswith('Gauge hand'):
            assign(mark, pointer)

    for j, dial in enumerate(('POWER', 'km/h', 'FUEL')):
        face = objects['Dial | ' + dial]
        assign(face, matte)
        axle = part('Dial | hub', j)
        radius = (4.4, 6.4, 3.95)[j]

        def spindle(t, size, x):
            return Vector((x*.001, face.location.y + size*.001*cos(t),
                           face.location.z + size*.001*sin(t)))

        turned(axle, [(2, -895.4), (2, -891.2), (radius-.6, -890.22),
                      (radius, -889.66), (radius, -888.98),
                      (radius-.46, -888.53), (radius-1, -888.42),
                      (radius-1.49, -888.66)], spindle, 40)
        assign(axle, satin)

    # Keep the ash grain under a level, partially polished top coat.
    varnish = shade(objects['Bookmatched fascia'], 'Hand polished ash',
                    Coat_Weight=.59, Coat_Roughness=.159)
    clear = next(n for n in varnish.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    for link in list(clear.inputs['Coat Normal'].links):
        varnish.node_tree.links.remove(link)
    for node in varnish.node_tree.nodes:
        if node.type == 'BUMP':
            node.inputs['Distance'].default_value = .000074
    for name in ('Bookmatched fascia', 'Centre stack | veneer'):
        assign(objects[name], varnish)

    # Two modest thumb swells, blended back to the existing leather joints.
    rim = objects['Wheel | rim']
    if rim.data.users > 1:
        rim.data = rim.data.copy()
    for p in rim.data.splines[0].points:
        h = (rim.matrix_world @ p.co.xyz - center).dot(up) / .179
        p.radius = 1 + .132*exp(-((h-.235)/.146)**2) + .049*exp(-((h+.216)/.245)**2)
    bpy.context.view_layer.update()
    grip = surface(rim)
    for j, sign in enumerate((1, -1)):
        def inside(t, height):
            angle = tau*t
            radial = cos(angle)*right + sin(angle)*up
            hit, normal, _, _ = grip.ray_cast(polar(angle, 140, sign*4.25), radial)
            return hit + normal*(height*.001)
        thread(part('Cross-stitch', j), 203, inside, 1.05)

    # Set each stalk legend on the cylinder tangent. Their axes are mirrored.
    for index, side in enumerate((-1, 1)):
        direction = (65*right + side*(12*up + 11*front)).normalized()
        normal = (front - direction*front.dot(direction)).normalized()
        text = part('Stalk legend', index)
        text.location = wheel(side*157, 22+12*27/65, -75+11*27/65) + normal*.013475
        text.rotation_euler = Matrix((direction, normal.cross(direction), normal)).transposed().to_euler()
        if text.data.users > 1:
            text.data = text.data.copy()
        text.data.extrude = .000235


if __name__ == '__main__':
    cockpit()
