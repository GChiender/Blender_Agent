"""Install the Series II Gallery into the open Touring vehicle in memory.

The LHD installation keeps the existing monitor, pillars, clock centre,
and exterior. The pattern and layered finish are a visual interpretation of
Rolls-Royce press photos P90462869/70. Dimensions below are in model mm.
"""
from math import cos, sin, pi, sqrt, tau

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

CAR = bpy.context.scene.objects
MAT = bpy.data.materials
FIELDS = ((-263.75, -154.25, -209.0), (154.25, 583.75, 369.0))
BOTTOM, TOP = 918.25, 1048.75
CLOCK_Y, CLOCK_Z = 245.0, 989.0
PIERCED = "Gallery | Hexagon relief"
BACK = "Gallery | Marquetry"
CLEAR = "Gallery | Crystal"
STEEL = "43  |  Polished stainless trim"
CHROME = "04  |  Polished chromium"
SATIN = "37  |  Satin nickel"
DARK = "08  |  Burnished titanium"
BLACK = "09  |  Piano black"
ALLOY = "06  |  Aluminium arris"
INK = "50  |  Matt dial ink"
GLASS = "45  |  Gallery glass"
BRUSH = "Gallery | Ruthenium Bloom • satin study"
SILVER = "Clock | Argent dial"
RED = "Clock | Claret enamel"


class Body:
    """Indexed profiles normal to the vehicle's X axis, CCW facing the cabin."""

    def __init__(self):
        self.xyz = []
        self.faces = []
        self.slots = []
        self.materials = []
        self.smooth = []

    def profile(self, coords):
        start = len(self.xyz)
        self.xyz.extend(coords)
        return list(range(start, len(self.xyz)))

    def ring(self, x, shape):
        return self.profile((x, y, z) for y, z in shape)

    def face(self, indices, material, smooth=False):
        self.faces.append(indices)
        if material not in self.materials:
            self.materials.append(material)
        self.slots.append(self.materials.index(material))
        self.smooth.append(smooth)

    def bridge(self, a, b, material, smooth=False):
        if len(a) != len(b):
            raise ValueError("Incompatible contours")
        for i in range(len(a)):
            self.face((a[i-1], a[i], b[i], b[i-1]), material, smooth)

    def sheet(self, outline, voids, material, reverse=False):
        """Triangulate a planar web around all openings with shared rim vertices."""
        ids = []
        loops = []
        for boundary in (outline, *voids):
            loops.append(list(range(len(ids), len(ids)+len(boundary))))
            ids.extend(boundary)
        points = [Vector(self.xyz[i][1:]) for i in ids]
        _, _, faces, sources, _, owners = delaunay_2d_cdt(points, [], loops, 1, 1e-5)
        if len(sources) != len(ids) or any(len(v) != 1 for v in sources):
            raise ValueError("Overlapping Gallery contours")
        remap = [ids[v[0]] for v in sources]
        for tri, owner in zip(faces, owners):
            if owner == [0]:
                face = tuple(remap[t] for t in tri)
                self.face(face[::-1] if reverse else face, material)

    def install(self, name):
        # The parked car shares the original marquetry and relief data.
        # Swap only the hero object's data, preserving its links and transform.
        obj = CAR[name]
        mesh = bpy.data.meshes.new(name + " / Series II")
        inverse = obj.matrix_world.inverted()
        mesh.from_pydata([inverse @ (Vector(p) * .001) for p in self.xyz], [], self.faces)
        for material in self.materials:
            mesh.materials.append(MAT[material])
        mesh.polygons.foreach_set("material_index", self.slots)
        mesh.polygons.foreach_set("use_smooth", self.smooth)
        mesh.update()
        if mesh.validate(verbose=False):
            raise ValueError("Invalid mesh " + name)
        obj.modifiers.clear()
        obj.data = mesh


def brushed_metal():
    # Reference: Rolls-Royce APAC, Phantom Series II brochure, p.7.
    # Use the existing neutral conductor as an appearance approximation.
    # No optical measurements of the commissioned Ru finish are available.
    metal = MAT[ALLOY].copy()
    metal.name = BRUSH
    nodes = metal.node_tree.nodes
    vector = next(n for n in nodes if n.type == "VECT_MATH")
    vector.inputs[1].default_value = (890, 79, 3375)
    noise = next(n for n in nodes if n.type == "TEX_NOISE")
    noise.inputs["Detail"].default_value = 2.8
    spread = next(n for n in nodes if n.type == "MATH")
    spread.inputs[1].default_value = .32
    spread.inputs[2].default_value = .253
    bsdf = next(n for n in nodes if n.type == "BSDF_METALLIC")
    relief = nodes.new("ShaderNodeBump")
    relief.label = "Drawing direction / along fascia"
    relief.location = (bsdf.location.x-245, bsdf.location.y-240)
    relief.inputs["Distance"].default_value = .000018
    relief.inputs["Strength"].default_value = .42
    metal.node_tree.links.new(noise.outputs["Fac"], relief.inputs["Height"])
    metal.node_tree.links.new(relief.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Anisotropy"].default_value = .29
    bsdf.inputs["Tangent"].default_value = (0, 1, 0)


def rounded(y, z, width, height, radius, n=8):
    points = []
    dx, dz = width/2 - radius, height/2 - radius
    for k, (u, v) in enumerate(((dx, dz), (-dx, dz), (-dx, -dz), (dx, -dz))):
        for step in range(n+1):
            a = (k + step/n)*pi/2
            points.append((y + u + radius*cos(a), z + v + radius*sin(a)))
    return points


def shrink(shape, ratio):
    y, z = (sum(c)/len(shape) for c in zip(*shape))
    return [(y + ratio*(u-y), z + ratio*(v-z)) for u, v in shape]


def clip(points, axis, bound, sign):
    result = []
    for i, b in enumerate(points):
        a = points[i-1]
        start, end = sign*(a[axis]-bound), sign*(b[axis]-bound)
        if (start > 0) != (end > 0):
            t = start/(start-end)
            result.append(tuple(p+t*(q-p) for p, q in zip(a, b)))
        if end > 0:
            result.append(b)
    return result


def cells(left, right, origin):
    # Flat tops; even columns have a solid insert every other vertical pitch.
    # End cells are guillotined at the border, including the clock reveal.
    for col in range(-12, 13):
        y = origin + col * 10 * sqrt(3)
        if y < left or y > right or abs(y-CLOCK_Y) < 40:
            continue
        a, b = left+3.4, right-3.4
        if left > 0:
            if y < CLOCK_Y:
                b = CLOCK_Y-41
            else:
                a = CLOCK_Y+41
        for row in range(-3, 4):
            z = 984 + 20*row + 10*(col % 2)
            if z > TOP:
                continue
            points = [(y + 9.88*cos(i*pi/3), z + 9.88*sin(i*pi/3)) for i in range(6)]
            for axis, stop, sign in ((0, a, 1), (0, b, -1), (1, 923, 1), (1, 1045, -1)):
                points = clip(points, axis, stop, sign)
            solid = col % 2 == 0 and (row + col//2) % 2 == 0
            yield y, z, points, solid


def pierced_sheet():
    plate = Body()
    windows = inserts = 0
    for field in FIELDS:
        left, right, mid = field
        border = rounded(mid, (TOP+BOTTOM)/2, right-left, TOP-BOTTOM, 3.4)
        front = plate.ring(-902.56, border)
        back = plate.ring(-904.0, border)
        plate.bridge(back, front, DARK)
        openings, exits = [], []
        for y, z, points, solid in cells(*field):
            lip = plate.ring(-902.56, points)
            openings.append(lip)
            mouth = plate.ring(-902.69, shrink(points, .982))
            plate.bridge(lip, mouth, STEEL)
            if solid:
                # A shallow engraved stroke around a solid tablet.
                floor = plate.ring(-902.88, shrink(points, .973))
                edge = plate.ring(-902.88, shrink(points, .937))
                land = plate.ring(-902.605, shrink(points, .923))
                plate.bridge(mouth, floor, DARK)
                plate.bridge(floor, edge, INK)
                plate.bridge(edge, land, DARK)
                plate.face(land, BRUSH)
                inserts += 1
            else:
                throat = plate.ring(-903.9, shrink(points, .982))
                outlet = plate.ring(-904.0, points)
                plate.bridge(mouth, throat, DARK)
                plate.bridge(throat, outlet, CHROME)
                exits.append(outlet)
                windows += 1
        seat = rounded(mid, (TOP+BOTTOM)/2, right-left-2.3, TOP-BOTTOM-2.3, 2.25)
        post = plate.ring(-901.8, border)
        bead = plate.ring(-901.8, seat)
        inner = plate.ring(-902.56, seat)
        plate.bridge(front, post, DARK)
        plate.bridge(post, bead, DARK)
        plate.bridge(bead, inner, DARK)
        plate.sheet(inner, openings, BRUSH)
        plate.sheet(back, exits, DARK, reverse=True)
    plate.install(PIERCED)
    print("Gallery windows", windows, "engraved inserts", inserts, flush=True)


def fold_relief():
    carrier = Body()
    count = 0
    for field in FIELDS:
        left, right, mid = field
        outer = rounded(mid, (TOP+BOTTOM)/2, right-left, TOP-BOTTOM, 3.4)
        recess = rounded(mid, (TOP+BOTTOM)/2, right-left-2, TOP-BOTTOM-2, 2.4)
        back = carrier.ring(-909.04, outer)
        lip = carrier.ring(-904, outer)
        edge = carrier.ring(-904, recess)
        bed = carrier.ring(-908.56, recess)
        carrier.face(back[::-1], DARK)
        carrier.bridge(back, lip, DARK)
        carrier.bridge(lip, edge, DARK)
        carrier.bridge(edge, bed, DARK)
        slots = []
        for y, z, _, solid in cells(*field):
            if solid:
                continue
            # Three punched rhombi leave a Y-shaped channel on the backplate.
            # A glancing ray sees the full, bent return of each facet.
            for k in range(3):
                theta = (2*k + 1) * pi/3
                ny, nz = cos(theta), sin(theta)
                shape = [(y, z)] + [
                    (y + 10.95*cos(theta + i*pi/3), z + 10.95*sin(theta + i*pi/3))
                    for i in (-1, 0, 1)
                ]
                shape = shrink(shape, .816)
                for axis, limit, sign in ((0, left+1.45, 1), (0, right-1.45, -1),
                                          (1, BOTTOM+2.55, 1), (1, TOP-2.55, -1)):
                    shape = clip(shape, axis, limit, sign)
                if len(shape) < 3:
                    continue
                foot = carrier.ring(-908.56, shape)
                slots.append(foot)
                prev = foot
                for ratio, rise, finish in ((.986, -.28, DARK), (.941, 0, CHROME)):
                    layer = carrier.profile(
                        (-904.12 + rise - .361*((u-y)*ny+(v-z)*nz), u, v)
                        for u, v in shrink(shape, ratio)
                    )
                    carrier.bridge(prev, layer, finish)
                    prev = layer
                carrier.face(prev, ALLOY)
                count += 1
        carrier.sheet(bed, slots, STEEL)
    carrier.install(BACK)
    print("Gallery reflecting facets", count, flush=True)


def crystal():
    cover = Body()
    for left, right, mid in FIELDS:
        # The neck passes cleanly through a radiused opening. The rolled
        # case shoulder covers the cut, leaving the windscreen-side face bare.
        ends = []
        previous = hole = None
        for x, inset in ((-901.8, .28), (-901.6, .08), (-900.4, .08), (-900.2, .28)):
            edge = cover.ring(x, rounded(mid, (TOP+BOTTOM)/2, right-left-2*inset,
                                         TOP-BOTTOM-2*inset, 3.4-inset))
            if previous is not None:
                cover.bridge(previous, edge, GLASS)
            previous = edge
            voids = []
            if mid > 0:
                inner = cover.ring(x, rounded(CLOCK_Y, 984, 68.9+2*inset,
                                              102.8+2*inset, 3.35+inset))
                if hole is not None:
                    cover.bridge(inner, hole, GLASS)
                hole = inner
                voids.append(inner)
            ends.append((edge, voids))
        cover.sheet(*ends[0], GLASS, reverse=True)
        cover.sheet(*ends[-1], GLASS)
    cover.install(CLEAR)


def case():
    shell = Body()
    prev = None
    for x, w, h, r, finish in (
        (-902.56, 68.5, 102.2, 3.20, DARK),
        (-900.07, 68.5, 102.2, 3.20, DARK),
        (-900.07, 78.9, 112.8, 4.95, DARK),
        (-899.65, 79.8, 113.7, 5.40, STEEL),
        (-898.72, 79.8, 113.7, 5.40, DARK),
        (-898.45, 79.2, 113.1, 5.10, CHROME),
        (-898.28, 78.5, 112.4, 4.75, DARK),
        (-896.70, 78.5, 112.4, 4.75, BLACK),
        (-896.31, 79.0, 112.9, 5.00, STEEL),
        (-895.75, 79.0, 112.9, 5.00, STEEL),
        (-895.33, 78.8, 112.7, 4.90, CHROME),
        (-895.08, 78.3, 112.2, 4.65, CHROME),
        (-894.94, 77.3, 111.2, 4.15, STEEL),
        (-894.94, 74.4, 108.3, 3.65, CHROME),
        (-895.02, 73.9, 107.8, 3.40, STEEL),
        (-895.35, 73.5, 107.4, 3.20, DARK),
        (-895.35, 73.0, 106.9, 3.00, BLACK),
    ):
        rim = shell.ring(x, rounded(CLOCK_Y, 984, w, h, r, 12))
        if prev is None:
            shell.face(rim[::-1], finish)
        else:
            shell.bridge(prev, rim, finish)
        prev = rim
    shell.face(prev, DARK)
    shell.install("Clock housing")


def enamel(name, colour, metallic, roughness):
    mat = MAT[DARK].copy()
    mat.name = name
    mat.diffuse_color = (*colour, 1)
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = .13
    if name == SILVER:
        # A diffuse backlit face for the bespoke dial. The hands, engraved
        # chapter lines and hours remain opaque; no light added to the rig.
        shader.inputs["Emission Color"].default_value = (.81, .935, 1.0, 1.0)
        shader.inputs["Emission Strength"].default_value = .145


def dial_circle(radius, steps=192):
    return [(CLOCK_Y + radius*cos(k*tau/steps), CLOCK_Z + radius*sin(k*tau/steps))
            for k in range(steps)]


def lathe(name, rows, closed=False, steps=192):
    body = Body()
    rims = [body.ring(x, dial_circle(radius, steps)) for x, radius, _ in rows]
    if closed:
        body.bridge(rims[-1], rims[0], rows[0][2])
    else:
        body.face(rims[0][::-1], rows[0][2])
        body.face(rims[-1], rows[-1][2])
    for i in range(1, len(rows)):
        body.bridge(rims[i-1], rims[i], rows[i][2], rows[i][0] != rows[i-1][0])
    body.install(name)


def unique_curve(obj):
    if obj.data.users != 1:
        obj.data = obj.data.copy()
    return obj.data


def engrave(name, paths, width, loop=False):
    obj = CAR[name]
    curve = unique_curve(obj)
    curve.splines.clear()
    curve.bevel_depth = width*.0005
    curve.bevel_resolution = 3
    inverse = obj.matrix_world.inverted()
    for path in paths:
        line = curve.splines.new("POLY")
        line.points.add(len(path)-1)
        line.use_cyclic_u = loop
        for point, xyz in zip(line.points, path):
            point.co = (*(inverse @ (Vector(xyz)*.001)), 1)


def dial():
    enamel(SILVER, (.68, .663, .624), .45, .37)
    enamel(RED, (.37, .007, .027), .25, .205)
    # Recessed surround. Its rim leaves a thin shadow gap to the housing.
    plate = Body()
    prev = None
    for x, w, h, r, material in (
        (-895.35, 72.6, 106.5, 3.3, DARK),
        (-893.83, 72.6, 106.5, 3.3, DARK),
        (-893.24, 72.0, 105.9, 3.0, CHROME),
        (-893.00, 70.9, 104.8, 2.8, ALLOY),
        (-893.00, 69.8, 103.7, 2.5, ALLOY),
        (-893.14, 69.3, 103.2, 2.3, STEEL),
        (-893.14, 68.9, 102.8, 2.2, DARK),
        (-893.05, 68.5, 102.4, 2.1, STEEL),
    ):
        rim = plate.ring(x, rounded(CLOCK_Y, 984, w, h, r, 12))
        if prev is None:
            plate.face(rim[::-1], material)
        else:
            plate.bridge(prev, rim, material)
        prev = rim
    plate.face(prev, BRUSH)
    plate.install("Clock backing")
    word = CAR["Clock wordmark"]
    word.location = (-.89299, .245, .9458)
    lettering = unique_curve(word)
    lettering.size = .0050
    lettering.extrude = .000087

    lathe("Clock | wall", [
        (-893.05, 28.40, DARK), (-893.05, 32.74, DARK),
        (-892.70, 33.14, CHROME), (-891.82, 33.14, STEEL),
        (-891.42, 32.94, STEEL), (-890.82, 32.43, CHROME),
        (-890.54, 32.02, CHROME), (-887.38, 32.02, DARK),
        (-886.74, 31.78, STEEL), (-884.36, 31.78, STEEL),
        (-883.56, 31.83, CHROME), (-882.36, 31.82, CHROME),
        (-881.52, 31.64, CHROME), (-880.71, 31.10, CHROME),
        (-880.39, 30.57, CHROME), (-880.30, 30.04, CHROME),
        (-880.30, 29.29, CHROME), (-880.51, 28.72, STEEL),
        (-880.96, 28.51, STEEL), (-882.11, 28.51, STEEL),
        (-882.11, 28.20, DARK), (-882.31, 28.12, DARK),
        (-882.84, 28.12, DARK), (-882.84, 27.6, STEEL),
        (-883.37, 27.41, CHROME), (-884.12, 27.41, CHROME),
        (-888.72, 26.9, SATIN), (-888.72, 28.4, DARK),
    ], closed=True)
    for key, x, radius, width in (("bezel", -889.49, 32.29, .94),
                                   ("inset", -888.55, 26.44, .53)):
        engrave("Clock | "+key, [[(x, y, z) for y, z in dial_circle(radius)]], width, True)

    # The entire chapter ring, central counterbore and the two fine turning
    # lines are part of the dial profile. Their highlights move with the eye.
    lathe("Clock | dial", [
        (-893.05, 28.32, DARK), (-888.72, 28.32, SATIN),
        (-888.72, 26.39, ALLOY), (-888.66, 26.22, STEEL),
        (-888.66, 25.80, SILVER), (-888.625, 25.66, STEEL),
        (-888.625, 25.54, DARK), (-888.66, 25.42, CHROME),
        (-888.66, 20.20, SILVER), (-888.715, 20.10, STEEL),
        (-888.715, 19.95, SATIN), (-888.66, 19.85, CHROME),
        (-888.66, 13.52, SILVER), (-888.74, 13.41, STEEL),
        (-888.74, 13.26, SATIN), (-888.64, 13.13, CHROME),
        (-888.64, 12.88, ALLOY), (-888.76, 12.70, STEEL),
        (-888.76, 2.56, SILVER), (-888.67, 2.39, CHROME),
        (-888.64, 2.21, STEEL), (-888.64, 1.98, DARK),
    ])
    marks = [[], []]
    for i in range(60):
        theta = i*tau/60
        major = i % 5 == 0
        stop = 20.99 if major else 23.14
        marks[major].append([(-888.615, CLOCK_Y+r*sin(theta), CLOCK_Z+r*cos(theta))
                             for r in (24.95, stop)])
    engrave("Swiss dial", marks[0], .285)
    engrave("Swiss dial.001", marks[1], .765)
    for i in range(12):
        obj = CAR["Hour" + (f".{i:03d}" if i else "")]
        theta = (i+1)*tau/12
        obj.location = (-.888613, .245+.01679*sin(theta), .989+.01679*cos(theta))
        numeral = unique_curve(obj)
        numeral.extrude = .000079
        numeral.size = .00530 if i % 3 == 2 else .00473
        numeral.resolution_u = 10


def hands():
    for name, bearing, base, length, width in (
        ("hours", 305, -887.66, 14.60, 1.32),
        ("minutes", 60, -886.44, 22.78, .92),
        ("seconds", 156, -885.21, 23.65, .21),
    ):
        angle = bearing*pi/180
        si, co = sin(angle), cos(angle)
        hand = Body()
        if name == "seconds":
            profile = [(-6.5,-.58), (-4.47,-.58), (-3.78,-width), (length-.55,-.15),
                       (length,0), (length-.55,.15), (-3.78,width), (-4.47,.58), (-6.5,.58)]
            finish, inner, thick = RED, RED, .29
        else:
            profile = [(-2,-width*.70), (2.7,-width), (length-1.3,-width*.47),
                       (length,0), (length-1.3,width*.47), (2.7,width), (-2,width*.70)]
            finish, inner, thick = STEEL, BLACK, .51

        def outline(x, scale):
            return hand.ring(x, [(CLOCK_Y+u*si-v*co, CLOCK_Z+u*co+v*si)
                                 for u, v in shrink(profile, scale)])
        back = outline(base, 1)
        edge = outline(base+thick*.63, 1)
        rim = outline(base+thick, .942 if name == "seconds" else .836)
        hand.face(back[::-1], finish)
        hand.bridge(back, edge, finish)
        hand.bridge(edge, rim, finish)
        hand.face(rim, inner)
        hand.install("Time | "+name)
    lathe("Time | axis", [
        (-888.97, 1.12, STEEL), (-884.84, 1.12, STEEL),
        (-884.84, 1.86, CHROME), (-884.67, 2.04, CHROME),
        (-884.13, 2.04, DARK), (-883.97, 2.02, CHROME),
        (-883.80, 1.87, CHROME), (-883.75, 1.57, ALLOY),
        (-883.75, 1.29, STEEL), (-883.82, 1.15, CHROME),
        (-883.82, .48, BLACK), (-883.73, .43, ALLOY),
        (-883.73, .33, SATIN),
    ], steps=72)


def preflight():
    """Refuse duplicate installation or an incomplete host before writing."""
    if PIERCED in CAR and any(s.material and s.material.name == BRUSH
                              for s in CAR[PIERCED].material_slots):
        raise ValueError("Touring Gallery already fitted")
    required = {
        "MESH": (PIERCED, BACK, CLEAR, "Clock housing", "Clock backing", "Clock | cover",
                 "Clock | wall", "Clock | dial", "Time | axis", "Time | hours",
                 "Time | minutes", "Time | seconds"),
        "CURVE": ("Swiss dial", "Swiss dial.001", "Clock | bezel", "Clock | inset",
                  "Clock | gasket"),
        "FONT": ("Clock wordmark", "Hour", *(f"Hour.{i:03d}" for i in range(1, 12))),
    }
    for kind, names in required.items():
        for name in names:
            obj = CAR.get(name)
            if obj is None or obj.type != kind or obj.library or obj.data.library:
                raise ValueError("Expected a local Touring " + kind + ": " + name)
    for name in (ALLOY, STEEL, CHROME, SATIN, DARK, BLACK, INK, GLASS):
        if name not in MAT:
            raise ValueError("Missing Touring material: " + name)
    for name in (BRUSH, SILVER, RED):
        if name in MAT:
            raise ValueError("Reserved material name already in use: " + name)
    for name, kinds in ((ALLOY, {"BSDF_METALLIC", "TEX_NOISE", "VECT_MATH", "MATH"}),
                        (DARK, {"BSDF_PRINCIPLED"})):
        material = MAT[name]
        if not material.use_nodes or not kinds.issubset({n.type for n in material.node_tree.nodes}):
            raise ValueError("Unexpected Touring shader: " + name)


def install():
    preflight()
    brushed_metal()
    pierced_sheet()
    fold_relief()
    crystal()
    case()
    dial()
    hands()
    bpy.context.view_layer.update()


if __name__ == "__main__":
    install()
