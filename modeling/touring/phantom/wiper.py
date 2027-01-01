"""Park the two Contour wipers on the actual screen and lower frame.

The parked shape is a visual reconstruction. The car has no separate scuttle
well, so the shallow spindle shoes seat on the existing lower moulding.
Cross sections are in mm. All scene coordinates are in metres.
"""
from bisect import bisect_right
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import bpy


def ease(x, start, end):
    t = min(1., max(0., (x - start) / (end - start)))
    return t * t * (3. - 2. * t)


def surface(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return BVHTree.FromPolygons(
            [evaluated.matrix_world @ v.co for v in mesh.vertices],
            [tuple(face.vertices) for face in mesh.loop_triangles], all_triangles=True)
    finally:
        evaluated.to_mesh_clear()


def frame_sampler(edge, glass, trim):
    line = [edge.matrix_world @ p.co.xyz for p in edge.data.splines[0].points]
    spans = [p.y for p in line]
    if not (spans[0] < -.75 and spans[-1] > .75 and spans == sorted(spans)):
        raise ValueError("Expected Contour's lower screen rail")

    def section(y):
        y *= .001
        k = bisect_right(spans, y)
        foot = line[k-1].lerp(line[k], (y-spans[k-1]) / (spans[k]-spans[k-1]))
        # Measure slope and height from the actual pane, independently per side.
        hit, normal, _, _ = glass.ray_cast(foot + Vector((.010, 0, .030)), (0, 0, -1), .05)
        if hit is None or normal.z < .7:
            raise ValueError("Screen missing at the wiper station")
        tangent = Vector((normal.z, 0, -normal.x)).normalized()
        outward = Vector((-tangent.z, 0, tangent.x))
        base = hit - tangent * (hit-foot).dot(tangent)

        def point(s, n):
            return base + (.001*s)*tangent + (.001*n)*outward

        def seat(s):
            d = trim.ray_cast(point(s, 24), -outward, .025)[3]
            if d is None:
                raise ValueError("Lower moulding missing at the wiper spindle")
            return 24. - 1000.*d

        return point, seat
    return section


def track(y):
    return 12.1 + .5*(y-300.)/728.


def blade_section(y, point, seat):
    x = track(y)
    taper = ease(y, 9.42, 20.) * (1.-ease(y, 727., 737.71))
    width = .72 + .28*taper
    top = 3.5 + .9*taper
    # A thin wiping edge, flexible neck and wider spring housing.
    profile = [(-.21,.031), (.21,.031), (.62,1.35), (1.12,1.75),
               (2.65,1.94), (2.80,2.20), (2.38,top-.33), (1.93,top),
               (-1.76,top), (-2.03,top-.29), (-2.03,2.04),
               (-1.02,1.70), (-.58,1.31)]
    return [point(x + s*width, n) for s, n in profile]


def arm_section(y, point, seat):
    # The central clip rests on the housing. The arm rolls down to the lower
    # rail only after clearing its rounded section, with a flared pivot shoe.
    bend = ease(y, 354., 435.)
    root = ease(y, 612., 629.)
    clip = 1. - ease(y, 331., 343.)
    centre = track(y)*(1.-bend) + 2.25*bend
    bottom = 4.43 + 6.24*ease(y, 355., 402.)
    if root:
        bottom += (seat(1.12) + .068 - bottom)*root
    half = (1.56 + 1.35*bend + 2.45*root)
    end = ease(y, 300., 304.)*(1. - ease(y, 641., 645.))
    half *= .66+.34*ease(y, 300., 304.)
    rise = (2.22 + 1.88*clip + 1.45*root) * (.70+.30*end)
    # The pivot's underside follows the two flanks of the faceted seal.
    # Retain flat lands at both edges instead of cutting into the seal.
    under = []
    for s, contact in [(-.90,-1.30), (-.66,-1.28), (-.21,1.12),
                       (.33,4.0), (.90,5.95)]:
        n = bottom + root*(seat(contact)-seat(1.12)) if root else bottom
        under.append(point(centre + s*half, n))
    crown = [(1.,.14), (.98,.72), (.84,.95), (.70,1.),
             (-.69,1.), (-.86,.95), (-1.,.73), (-1.,.18)]
    return under + [point(centre + s*half, bottom + n*rise) for s, n in crown]


def sweep(old, side, sections, material, hardware=None):
    inv = old.matrix_world.inverted()
    points = [inv @ p for row in sections for p in row]
    cols = len(sections[0])
    faces = [tuple(range(cols))]
    accents = []
    for k in range(len(sections)-1):
        for j in range(cols):
            a = k*cols+j
            b = k*cols+(j+1)%cols
            if hardware and j in (6, 10):
                accents.append(len(faces))
            faces.append((a, a+cols, b+cols, b))
    faces.append(tuple(reversed(range(len(points)-cols, len(points)))))
    if side < 0:
        faces = [f[::-1] for f in faces]
    mesh = bpy.data.meshes.new(old.name + " / parked section")
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(material)
    if hardware:
        mesh.materials.append(hardware)
        for i in accents:
            mesh.polygons[i].material_index = 1
    for f in mesh.polygons[1:-1]:
        f.use_smooth = True
    mesh.update()
    return mesh


def install():
    objects = bpy.context.scene.objects
    parts = [(objects["Wiper | blade"+s], objects["Wiper | carrier"+s])
             for s in ("", ".001")]
    sources = [obj for pair in parts for obj in pair]
    if all(o.get("parked_section") == 1 for o in sources):
        return
    edge = objects["Laminated edge | Windscreen"]
    collection = edge.users_collection[0]
    if not collection.name.startswith("04") or any(
            o.type != "CURVE" or o.users_collection != (collection,) or
            o.parent or o.animation_data or o.constraints or o.modifiers or
            o.children or o.library or len(o.data.materials) != 1
            for o in sources):
        raise ValueError("Expected the four static Contour wiper curves")
    frame = frame_sampler(edge, surface(objects["Windscreen"]),
                          surface(objects["Gasket | Windscreen"]))
    pending = []
    for side, (blade, arm) in zip((-1, 1), parts):
        rubber = blade.data.materials[0]
        metal = arm.data.materials[0]
        ys = [9.42, *range(10, 738, 2), 737.71]
        strip = [blade_section(y, *frame(side*y)) for y in ys]
        beam = [arm_section(y, *frame(side*y)) for y in range(300, 646)]
        pending.append((blade, sweep(blade, side, strip, rubber)))
        pending.append((arm, sweep(arm, side, beam, rubber, metal)))

    # Preserve the existing names, transforms and collection across all car
    # scenes. Leave the parked background car's shared curve data intact.
    for original, mesh in pending:
        name = original.name
        new = bpy.data.objects.new(name + " / fitted", mesh)
        new.matrix_world = original.matrix_world.copy()
        new["parked_section"] = 1
        collection.objects.link(new)
        bpy.data.objects.remove(original, do_unlink=True)
        new.name = name
    bpy.context.view_layer.update()


if __name__ == "__main__":
    install()
