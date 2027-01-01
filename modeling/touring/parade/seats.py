"""Tailored upholstery for the four-seat Touring assembly. Run once in Blender.

Reference: the standard Phantom Series II cabin in the 2022 press photograph
P90462865, viewed from the rear door. Stations are design choices in millimetres
inside this model. They are not measurements of a production vehicle.
"""
from math import cos, exp, pi, sin, tau

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _fit():
    objects = bpy.context.scene.objects
    rear = ('RL', 'RR')
    fronts = ('FL', 'FR')
    seats = fronts + rear
    if any('Thigh support '+key not in objects for key in seats):
        raise ValueError('Expected the complete four-seat Touring cabin')
    if objects['Head pillow RL'].get('tailored'):
        raise ValueError('Upholstery already fitted')

    def numbered(name, index):
        return objects[name + ('.%03d' % index if index else '')]

    def local(obj):
        # The parked car still uses the same data as some of the stock panels.
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        return obj.data

    def material(obj, mat):
        obj.material_slots[0].link = 'OBJECT'
        obj.active_material = mat

    def section(points, t):
        """Cubic Hermite interpolation through unequally spaced stations."""
        j = next((j for j in range(len(points)-1) if t <= points[j+1][0]), len(points)-2)
        a, b = points[j:j+2]
        lo, hi = points[max(j-1, 0)], points[min(j+2, len(points)-1)]
        step = b[0]-a[0]
        v = (t-a[0])/step
        def component(k):
            slope0 = (b[k]-lo[k])*step/(b[0]-lo[0])
            slope1 = (hi[k]-a[k])*step/(hi[0]-a[0])
            return ((a[k]*(1+2*v)+slope0*v)*(1-v)**2
                    +(b[k]*(3-2*v)-slope1*(1-v))*v*v)
        return tuple(component(k) for k in range(1, len(a)))

    def oval(count, power):
        for j in range(count):
            ang = tau*j/count
            x, y = cos(ang), sin(ang)
            factor = (abs(x)**power+abs(y)**power)**(-1/power)
            yield x*factor, y*factor

    def loft(obj, rows):
        # Closed oriented sections. The two planar end fans have no collinear ears.
        count = len(rows[0])
        inverse = obj.matrix_world.inverted()
        verts = [inverse@(Vector(pt)*.001) for row in rows for pt in row]
        faces = []
        for row in range(len(rows)-1):
            for k in range(count):
                i = row*count+k
                j = row*count+(k+1)%count
                faces.append((i, j, j+count, i+count))
        cap_start = len(faces)
        for start, end in ((0, False), (len(verts)-count, True)):
            center = len(verts)
            mid = sum(verts[start:start+count], Vector())/count
            verts.append(mid)
            n = (verts[start]-mid).cross(verts[start+1]-mid)
            for k in range(count):
                a, b = start+k, start+(k+1)%count
                if (verts[a]-mid).cross(verts[b]-mid).dot(n) <= 0:
                    raise ArithmeticError('Folded end section on '+obj.name)
                faces.append((a,b,center) if end else (b,a,center))
        mesh = local(obj)
        mesh.clear_geometry()
        mesh.from_pydata(verts, [], faces)
        for f in mesh.polygons:
            f.use_smooth = f.index < cap_start
        mesh.update()

    def surface(obj):
        return BVHTree.FromPolygons([1000*(obj.matrix_world@v.co) for v in obj.data.vertices],
                                    [p.vertices[:] for p in obj.data.polygons])

    def put(line, points):
        inverse = line.matrix_world.inverted()
        stroke = local(line).splines[0]
        if len(points) > len(stroke.points):
            stroke.points.add(len(points)-len(stroke.points))
        if len(points) != len(stroke.points):
            raise ValueError('Lost upholstery samples on '+line.name)
        for pt, pos in zip(stroke.points, points):
            pt.co = (*(inverse@(pos*.001)), 1.)

    def add(owner, label, data, origin):
        obj = bpy.data.objects.new('Tailoring / '+label, data)
        owner.users_collection[0].objects.link(obj)
        obj.parent = owner
        obj.matrix_parent_inverse = owner.matrix_world.inverted()
        obj.location = origin*.001
        return obj

    def roundel(host, key, direction):
        # A pale inset with the small dark seat pictogram visible on the
        # low back. This is a decorative replica, not anchorage hardware.
        yc = host.matrix_world.translation.y*1000
        seed = Vector((713, yc+direction*2, 639))
        shell = surface(host)
        def at(dy, dz):
            return shell.ray_cast(seed+Vector((0,dy,dz)), Vector((1,0,0)))[0]
        origin = at(0,0)
        right = (at(-6,0)-at(6,0)).normalized()
        normal = right.cross(at(0,6)-at(0,-6)).normalized()
        up = normal.cross(right)
        def basis(x, y, h):
            return x*right+y*up+h*normal
        label = 'Medallion '+key+(' I' if direction < 0 else ' II')
        mesh = bpy.data.meshes.new('Tailoring / '+label)
        badge = add(host, label, mesh, origin)
        mesh.materials.append(bpy.data.materials['37  |  Satin nickel'])
        bpy.context.view_layer.update()
        rows = ((6.80,-1.0), (7.33,-.79), (7.5,-.26), (7.48,.33),
                (7.33,.59), (7.12,.76), (6.85,.85), (6.51,.87))
        loft(badge, [[origin+basis(r*x,r*y,h) for x,y in oval(64,2)] for r,h in rows])
        relief = bpy.data.meshes.new('Tailoring / Seat symbol '+key)
        add(badge, 'Emblem '+label, relief, origin)
        relief.materials.append(bpy.data.materials['11  |  Elastomer'])
        points, faces = [], []
        # Separate silhouettes for the head, reclining figure and lower cradle.
        def mark(path):
            n = len(path)
            if sum(a*d-b*c for (a,b),(c,d) in zip(path, path[1:]+path[:1])) < 0:
                path.reverse()
            start = len(points)
            for h in (.79, .938):
                for x,y in path:
                    points.append(.001*basis(x,y,h))
            for i in range(n):
                a = start+i
                b = start+(i+1)%n
                faces.append((a,b,b+n,a+n))
            faces.append(tuple(reversed(range(start,start+n))))
            faces.append(tuple(range(start+n,start+2*n)))
        mark([(-2.86+1.16*x,2.13+1.16*y) for x,y in oval(20,2)])
        mark([(-2.51,.49),(-1.87,1.27),(-1.31,1.16),(-.55,.58),(.69,1.65),
              (1.22,1.23),(.34,.03),(1.10,-.29),(2.64,.66),(4.65,.05),
              (4.29,-.92),(2.83,-.56),(1.19,-1.75),(.40,-1.79),(-2.43,-.12)])
        mark([(-5.67,1.84),(-5.05,2.10),(-3.53,.12),(-.04,-2.28),(1.64,-2.32),
              (4.83,-.87),(5.17,-1.61),(1.49,-4.11),(-.08,-4.19),(-4.12,-1.09)])
        relief.from_pydata(points, [], faces)
        relief.update()

    # Each section gives the height, forward surface, lateral reach and depth.
    # Turn the two fields into the lumbar cushion beneath the shoulder roll.
    back = ((524, 852, 128, 16), (534, 842, 143, 30), (553, 837, 150, 38),
            (581, 837, 152, 41), (627, 843, 153, 43), (681, 855, 152, 46),
            (722, 868, 150, 49), (795, 896, 148, 49), (879, 926, 146, 47),
            (941, 946, 147, 44), (978, 957, 151, 41), (994, 963, 150, 39),
            (1010, 971, 145, 31), (1024, 983, 126, 13))

    # Front-to-rear stations through the red field, nested under the black lip.
    cushion = ((543, 532, 120, 19), (556, 551, 139, 37), (575, 563, 148, 44),
               (604, 566, 152, 46), (637, 564, 152, 49), (695, 556, 149, 50),
               (766, 548, 148, 46), (822, 546, 148, 43), (861, 550, 147, 42),
               (886, 549, 139, 40), (901, 540, 129, 28), (912, 526, 107, 12))

    def knee_roll(key):
        # Loft transverse profiles. Keep the front edge round in section,
        # then gradually raise both ends where the hide meets the side wings.
        host = objects['Thigh support '+key]
        center = -386 if key.endswith('L') else 386
        front = key.startswith('F')
        dx, dz = (-1198, -9) if front else (0, 0)
        half = 221 if front else 224
        base = tuple(oval(132, 2.42))
        rows = []
        for i in range(121):
            f = sin((i-60)*1.553/60)
            taper = (1-f**8)**.34
            row = []
            for a, b in base:
                x = 525+15*f*f-a*(82+3*f*f)*taper
                z = 521+11*f*f+b*(57+17*f*f)*taper-.046*(x-525)
                if b>0:
                    z += b*b*(.27*sin(.039*half*f+.031*x)+.19*cos(.012*x-.052*half*f))
                row.append((x+dx, center+f*half, z+dz))
            rows.append(row)
        loft(host, rows)
        # Turn the black edge beneath the leading face and up the cheeks.
        bead = numbered('French piping', {'FL':1, 'RL':11, 'FR':23, 'RR':33}[key])
        mesh = surface(host)
        count = max(len(bead.data.splines[0].points), 720)
        path = []
        for i in range(count):
            t = tau*(i+.5)/count
            ray = Vector((82*cos(t), half*sin(t), 0))
            start = Vector((525+dx, center, 480+dz+61*sin(t)**8))
            p, n, _, _ = mesh.ray_cast(start+2*ray, -ray.normalized())
            if p is None:
                raise ValueError((key, i, start, ray))
            path.append(p-.08*n)
        local(bead).bevel_depth = .00105
        put(bead, path)

    # The photograph does not show the front faces. Carry the rear seam
    # pattern forward on the existing, more upright front-seat rake.
    front_back = ((512,-349,122,16), (524,-359,140,29), (544,-365,147,38),
                  (575,-365,150,40), (628,-360,151,41), (682,-352,149,44),
                  (722,-341,148,45), (795,-317,147,46), (879,-292,145,44),
                  (941,-277,147,42), (978,-267,149,41), (994,-263,148,39),
                  (1010,-253,143,28), (1022,-239,122,13))

    def paired(key, vertical=True):
        # The former raised centre flute becomes a visible, recessed leather
        # return between the two large pieces. Preserve its editable object.
        name = ('Vertical flute ' if vertical else 'Fluted hide ')+key
        front = key.startswith('F')
        table = (front_back if front else back) if vertical else cushion
        center = -386 if key[1]=='L' else 386
        channels = [[], [], []]
        field = tuple(oval(128, 4.2))
        lip = tuple(oval(28, 2.6))
        for i in range(161):
            t = table[0][0]+(table[-1][0]-table[0][0])*i/160
            face, span, depth = section(table, t)
            def space(u, relief):
                if vertical:
                    return (face+relief, center+u, t)
                return (t-1198, center+u, face-relief-9) if front else (t, center+u, face-relief)
            for index, side in ((0, -1), (2, 1)):
                row = []
                for a, b in field:
                    u = side*.5*(span+1.35) + .5*(span-1.35)*a
                    edge = (abs(u)-1.35)/(span-1.35)
                    relief = depth*.5*(1-b)
                    if b > 0:
                        # Soft tension around a folded lip and a shallow crown.
                        # Release the crease before the thin return under the cap.
                        tension = min(1., (depth/36)**2)
                        relief += b*b*tension*(4.9*exp(-edge*14)+1.3*exp(-((edge-.04)/.04)**2)
                                              +2.7*(2*edge-1)**2+.18*sin(.062*t+.05*u))
                        if vertical and not front:
                            rr = (abs(u)-110)**2+(t-639)**2
                            relief += b*b*1.48*exp(-rr/170)
                    row.append(space(u, relief))
                channels[index].append(row)
            channels[1].append([space(8.2*a, 9.1+depth*.23*(1-b)) for a,b in lip])
        for j, rows in enumerate(channels):
            obj = numbered(name, j)
            loft(obj, rows)
            if j == 1:
                material(obj, bpy.data.materials['Salon / Rolled hide'])
            elif vertical and not front:
                join = numbered('Rear upholstery | join', rear.index(key)*2+j//2)
                tree = surface(obj)
                join_data = local(join)
                join_data.bevel_depth = .00054
                join_data.use_fill_caps = True
                n = max(len(join_data.splines[0].points), 180)
                points = []
                for h in range(n):
                    t = 554+431*h/(n-1)
                    pos, normal, _, _ = tree.ray_cast(Vector((712, center+(j-1)*9.3, t)), Vector((1,0,0)))
                    points.append(pos-.06*normal)
                put(join, points)
                roundel(obj, key, j-1)

    def thread(label, tint):
        mat = bpy.data.materials.new('Tailoring / '+label)
        mat.use_nodes = True
        mat.diffuse_color = (*tint, 1)
        bsdf = mat.node_tree.nodes.get('Principled BSDF')
        bsdf.inputs['Base Color'].default_value = (*tint, 1)
        bsdf.inputs['Roughness'].default_value = .48
        bsdf.inputs['Sheen Weight'].default_value = .26
        bsdf.inputs['Sheen Roughness'].default_value = .38
        if 'Anisotropic' in bsdf.inputs:
            bsdf.inputs['Anisotropic'].default_value = .45
        return mat

    silk = thread('Pale silk', (.70, .59, .39))
    coal = thread('Graphite silk', (.009, .0095, .011))
    wine = bpy.data.materials['Salon / Rolled hide']
    hide = bpy.data.materials['Salon / Carbon hide']

    def stitches(line, route):
        data = local(line)
        radius = data.bevel_depth*1000
        inverse = line.matrix_world.inverted()
        count = len(data.splines)
        for i, spline in enumerate(data.splines):
            for j, p in enumerate(spline.points):
                t = j/(len(spline.points)-1)
                pos, normal = route((i+.13+.74*t)/count)
                height = radius*(.44-1.04*(2*t-1)**4)
                p.co = (*(inverse@((pos+normal*height)*.001)), 1.)

    def tailoring(key):
        # Run a narrow black fold around each visible cheek. Lay out the
        # raised welt and the fell stitches by distance on the finished hide,
        # with the stitch crowns outside the welt as on the rear suite.
        from bisect import bisect_left
        index = ('FL', 'RL', 'FR', 'RR').index(key)
        front = key.startswith('F')
        cy = -386 if key[1]=='L' else 386
        dx = -1198 if front else 0
        for side in (0, 1):
            hand = 2*side-1
            for backrest in (True, False):
                pad = ('Side wing ' if backrest else 'Seat bolster ')+key
                host = numbered(pad, side)
                mesh = surface(host)
                welt = numbered('Back piping' if backrest else 'Welt', 2*index+side)
                seam = numbered('Fell stitch' if backrest else 'Seat thread', 2*index+side)
                edge = numbered('French piping', (0,10,22,32)[index]+(6 if backrest else 2)+side)
                def trace(t, u):
                    y = cy+hand*u
                    if backrest:
                        ray = Vector((-450 if front else 710, y, t)), Vector((1,0,0))
                    else:
                        ray = Vector((t+dx, y, 668)), Vector((0,0,-1))
                    p,n,_,_ = mesh.ray_cast(*ray)
                    if p is None:
                        raise ArithmeticError('Missing hide on '+host.name)
                    return p,n

                lo,hi = ((596,989) if front else (604,996)) if backrest else (589,805)
                count = max(480,len(edge.data.splines[0].points))
                rim = []
                for a,b in oval(count, 4.5):
                    u = 191+39*b
                    t = (lo+hi)*.5+.5*a*(hi-lo)
                    p,n = trace(t, u)
                    rim.append(p-.21*n)
                local(edge).bevel_depth = .00078
                put(edge, rim)

                def position(f, offset):
                    t = lo+13+(hi-lo-26)*f
                    u = 194+3.2*sin(pi*f)-4*f+offset
                    return trace(t,u)
                points = []
                samples = max(256,len(welt.data.splines[0].points))
                for i in range(samples):
                    p,n = position(i/(samples-1),0)
                    points.append(p-.16*n)
                local(welt).bevel_depth = .00119
                # Keep the front cushion welt matched to the door pockets.
                material(welt, wine if front and not backrest else hide)
                put(welt, points)
                lengths = [0.]
                last = None
                for i in range(samples):
                    p = position(i/(samples-1),5.35)[0]
                    if last is not None:
                        lengths.append(lengths[-1]+(p-last).length)
                    last = p
                def needle(f):
                    target = f*lengths[-1]
                    k = bisect_left(lengths,target)
                    ratio = (target-lengths[k-1])/(lengths[k]-lengths[k-1])
                    return position((k-1+ratio)/(samples-1), 5.35)
                local(seam).bevel_depth = .00045
                material(seam, silk)
                stitches(seam, needle)

    def shoulder_welt(key):
        # The fine red lip under the black shoulder is visible all the way
        # across the two fields. Follow the real meeting of the hides,
        # including the turned black corners. Avoid dropping into the centre.
        host = objects['Shoulder bolster '+key]
        tree = surface(host)
        front = key.startswith('F')
        x0 = -445 if front else 730
        center = host.matrix_world.translation.y*1000
        others = [surface(numbered(name+key, j)) for name in ('Vertical flute ', 'Side wing ')
                  for j in (range(3) if name=='Vertical flute ' else range(2))]
        direction = Vector((1,0,0))
        def profile(y,z):
            return Vector((x0, center+y, z)), direction
        def contact(y):
            lo, hi = 958., 1021.
            for _ in range(12):
                mid = (lo+hi)*.5
                ray = profile(y, mid)
                on_shoulder = tree.ray_cast(*ray)[0]
                rest = [pt.x for support in others if (pt := support.ray_cast(*ray)[0]) is not None]
                if on_shoulder is not None and (not rest or on_shoulder.x<min(rest)):
                    hi = mid
                else:
                    lo = mid
            return hi
        knots = [(u, contact(u)) for u in (-179,-161,-144,-130,-109,-72,-31,31,72,109,130,144,161,179)]
        path = []
        for i in range(361):
            y = 358*(i/360-.5)
            z = section(knots,y)[0]+1.55
            p,n,_,_ = tree.ray_cast(*profile(y,z))
            path.append(p+.58*n)
        label = 'Yoke cord '+key
        data = bpy.data.curves.new('Tailoring / '+label, 'CURVE')
        data.dimensions = '3D'
        data.bevel_depth = .00195
        data.bevel_resolution = 3
        data.use_fill_caps = True
        stroke = data.splines.new('POLY')
        stroke.points.add(len(path)-1)
        data.materials.append(bpy.data.materials['Salon / Mulberry hide'])
        obj = add(host, label, data, path[0])
        for i, (pt, loc) in enumerate(zip(stroke.points,path)):
            pt.co = (*((loc-path[0])*.001), 1)
            pt.radius = .44+.56*min(1., i/6, (len(path)-i-1)/6)


    def headrest(key):
        # The front pad wraps towards the occupant on each side. Its seam
        # divides the symbol panel from the two softly tensioned cheeks.
        host = objects['Head pillow '+key]
        center = host.matrix_world.translation*1000
        index = ('FL', 'RL', 'FR', 'RR').index(key)
        profile = tuple(oval(124, 2.48))
        rows = []
        for j in range(237):
            q = sin(1.553*(j-118)/118)
            u = 159*q
            taper = (1-q**10)**.345
            row = []
            for a,b in profile:
                v = (102*b+22*max(0.,-b)**3)*taper+12*(1-taper)
                h = 56*a*taper
                joint = 76-.061*v+.00024*v*v
                distance = abs(u)-joint
                if a>0:
                    h += a*a*(10*q*q-3.05*exp(-(distance/2.68)**2)
                              -.83*exp(-(distance/7.1)**2)+.15*sin(.05*u+.041*v))
                x = -h+(.155 if key[0]=='R' else .112)*v-2.0*q*q
                row.append(center+Vector((x,u,v-3.5*q*q)))
            rows.append(row)
        loft(host, rows)
        tree = surface(host)
        def land(y,z):
            p,n,_,_ = tree.ray_cast(Vector((center.x-140, y, z)), Vector((1,0,0)))
            if p is None:
                raise ValueError('Missing headrest surface '+key)
            return p,n
        # Keep both stems, serifs, bowls and tails as individually editable
        # strokes. Project the actual letter forms onto the final pad.
        for obj in objects:
            if not obj.name.startswith('Silk monogram '+key+' | '):
                continue
            material(obj, silk)
            data = local(obj)
            matrix = obj.matrix_world
            inverse = matrix.inverted()
            for line in data.splines:
                for pt in line.points:
                    q = (matrix@pt.co.xyz)*1000
                    pos, normal = land(q.y, q.z)
                    radius = pt.radius*data.bevel_depth*1000
                    pt.co = (*(inverse@((pos+.22*radius*normal)*.001)), 1.)

        for side in (0,1):
            line = numbered('Headrest stitch', 2*index+side)
            local(line).bevel_depth = .00043
            material(line, coal)
            def path(f):
                v = 143*(f-.46)
                u = (2*side-1)*(79.8-.061*v+.00024*v*v)
                return land(center.y+u, center.z+v)
            stitches(line, path)

        piping = (9,19,31,41)[index]
        welt = numbered('French piping', piping)
        backing = numbered('French piping', piping-1)
        material(backing, hide)
        material(welt, bpy.data.materials['Salon / Mulberry hide'])
        local(welt).bevel_depth = .00212
        count = max(660,len(welt.data.splines[0].points))
        path = []
        for i in range(count):
            theta = tau*(i+.5)/count
            y, z = cos(theta), sin(theta)
            # Bring the lower turn clear of the separate rigid restraint.
            dx = -.2+.155*z-.085*y*y-.10*max(0.,-z)**3
            ray = Vector((dx, 1.56*y,z)).normalized()
            p,n,_,_ = tree.ray_cast(center, ray)
            if p is None:
                raise ValueError('Headrest border could not be seated on '+key)
            path.append(p+.38*n)
        put(welt, path)

    for key in seats:
        headrest(key)
        paired(key)
        paired(key, False)
        knee_roll(key)
        shoulder_welt(key)
        tailoring(key)
    objects['Head pillow RL']['tailored'] = True
    bpy.context.view_layer.update()


if __name__ == '__main__':
    _fit()
