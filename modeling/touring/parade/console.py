"""Rebuild only the centre rear armrest in an open Touring scene.

Source: Rolls-Royce, Phantom Series II launch, P90462865 (12 May 2022).
The photograph shows one side. The opposite controls, dimensions, concealed
support and seam depths are inferred to suit the existing seat hardpoints.
Coordinates in millimetres, forward is -X. No file access or scene saves.
"""

from math import ceil, cos, hypot, pi, sin, tau

import bmesh
import bpy
from mathutils import Matrix, Vector

NAMESPACE = "Console / "


def outline(first, *segments):
    """Cubic or straight segments forming an XZ cross-section."""
    pts = [first]
    for segment in segments:
        x, z = pts[-1]
        if len(segment) == 2:
            pts.append(segment)
            continue
        a, b, c, d, e, f, count = segment
        for step in range(1, count + 1):
            u = step / count
            v = 1 - u
            pts.append(
                (
                    v**3 * x + 3 * u * v * (v * a + u * c) + u**3 * e,
                    v**3 * z + 3 * u * v * (v * b + u * d) + u**3 * f,
                )
            )
    if pts[0] == pts[-1]:
        pts.pop()
    return pts


def inward(points):
    """First-order section offset, intersect adjacent offset edges."""
    edges = list(zip(points, points[1:] + points[:1]))
    sign = 1 if sum(a * d - b * c for (a, b), (c, d) in edges) > 0 else -1
    normals = []
    for (x, z), (u, w) in edges:
        k = sign / hypot(u - x, w - z)
        normals.append(((z - w) * k, (u - x) * k))
    return [
        ((a + c) / (1 + a * c + b * d), (b + d) / (1 + a * c + b * d))
        for (a, b), (c, d) in zip(normals[-1:] + normals[:-1], normals)
    ]


def rolled(profile, low, high, radius, divisions=1, steps=6):
    """Loft an editable closed solid with bead radii along both rims."""
    if 2 * radius >= high - low:
        raise ValueError("Return radius would close the section")
    # Stop before any inset edge could reverse. At depth h the tangent
    # length along the old edge e is |e| - h * dot(n0-n1,e)/|e|.
    shifts = inward(profile)
    for i, (x, z) in enumerate(profile):
        dx, dz = x - profile[i - 1][0], z - profile[i - 1][1]
        a, b = shifts[i - 1]
        c, d = shifts[i]
        closing = (a - c) * dx + (b - d) * dz
        if closing > 0:
            radius = min(radius, 0.90 * (dx * dx + dz * dz) / closing)
    centre = [
        (low + radius + (high - low - 2 * radius) * i / divisions, 0.0) for i in range(divisions + 1)
    ]
    end = [
        (radius - radius * sin(pi * 0.5 * i / steps), radius - radius * cos(pi * 0.5 * i / steps))
        for i in range(1, steps + 1)
    ]
    end.append((0.0, radius * 1.04))
    rings = (
        [(low + depth, offset) for depth, offset in reversed(end)]
        + centre
        + [(high - depth, offset) for depth, offset in end]
    )
    verts = [
        (x + dx * offset, y, z + dz * offset)
        for y, offset in rings
        for (x, z), (dx, dz) in zip(profile, shifts)
    ]
    n = len(profile)
    faces = [tuple(range(n))]
    for i in range(len(rings) - 1):
        start = n * i
        for j in range(n):
            a, b = start + j, start + (j + 1) % n
            faces.append((a, a + n, b + n, b))
    faces.append(tuple(reversed(range(len(verts) - n, len(verts)))))
    return verts, faces


def soft_rect(width, height, r):
    a, b = 0.5 * width, 0.5 * height
    k = 0.55228475 * r
    return outline(
        (a - r, -b),
        (a - r + k, -b, a, -b + r - k, a, -b + r, 9),
        (a, b - r),
        (a, b - r + k, a - r + k, b, a - r, b, 9),
        (r - a, b),
        (r - a - k, b, -a, b - r + k, -a, b - r, 9),
        (-a, r - b),
        (-a, r - b - k, r - a - k, -b, r - a, -b, 9),
    )


def keycap(profile):
    """Convex, slightly inclined face above the polished rolled return."""
    verts, faces = rolled(profile, 150.45, 160.1, 2.7, 1, 9)
    n = len(profile)
    rim = verts[-n:]
    x0, z0 = (sum(p[index] for p in rim) / n for index in (0, 2))
    faces.pop()
    for j in range(1, 13):
        f = 1 - j / 13
        start = len(verts) - n
        for i, (x, y, z) in enumerate(rim):
            verts.append((x0 + f * (x - x0), y + 1.25 * (1 - f * f), z0 + f * (z - z0)))
            a, b = start + i, start + (i + 1) % n
            faces.append((a, a + n, b + n, b))
    faces.append(tuple(reversed(range(len(verts) - n, len(verts)))))
    tilted = [(x, y - 0.155 * (z - z0) * min(1.0, (y - 150.45) / 7.0), z) for x, y, z in verts]
    return (tilted, faces), len(faces) - 9 * n - 1


def install():
    scene = bpy.context.scene
    objects = scene.objects
    suite = objects["Rear armrest"].users_collection[0]
    if objects["Rear armrest"].get("reference") == "P90462865":
        raise ValueError("This rear console is already installed")
    if any(o.name.startswith(NAMESPACE) for o in bpy.data.objects):
        raise ValueError("Unexpected existing rear console component")
    for component in (
        "Armrest top",
        "Front of armrest",
        "Armrest | lip",
        "Storage lid",
        "Storage lid.001",
        "Storage pull",
        "Storage pull.001",
        "Armrest saddle",
        "Armrest saddle.001",
        "French piping.044",
        "French piping.045",
        "Seat adjustment bezel",
        "Seat adjustment bezel.001",
        "Seat adjustment panel",
        "Seat adjustment panel.001",
        "Rear adjustment",
        *(f"Rear adjustment.{i:03d}" for i in range(1, 6)),
        *(f"Salon / {part} {side}" for part in ("Switch bead", "Console welt") for side in ("L", "R")),
    ):
        if component not in suite.objects:
            raise ValueError("Incomplete rear suite: " + component)

    def target(name, data, material):
        obj = objects.get(name)
        if obj is None:
            if not name.startswith(NAMESPACE):
                raise KeyError(name)
            obj = bpy.data.objects.new(name, data)
            suite.objects.link(obj)
        else:
            if obj.name not in suite.objects or obj.type != data.id_type:
                raise ValueError("Unexpected console component: " + name)
            obj.modifiers.clear()
            obj.data = data
        data.materials.append(bpy.data.materials[material])
        return obj

    def solid(name, form, material, warp=None, cuts=()):
        verts, faces = form
        data = bpy.data.meshes.new(name + " • hand-built")
        data.from_pydata(verts, [], faces)
        bm = bmesh.new()
        try:
            bm.from_mesh(data)
            for station in cuts:
                bmesh.ops.bisect_plane(
                    bm,
                    geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                    plane_co=(station, 0, 0),
                    plane_no=(1, 0, 0),
                    dist=0.0001,
                )
            if warp:
                for v in bm.verts:
                    v.co = warp(*v.co)
            origin = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
            for v in bm.verts:
                v.co = (v.co - origin) * 0.001
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            if bm.calc_volume(signed=True) < 0:
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(data)
        finally:
            bm.free()
        data.update()
        for f in data.polygons:
            f.use_smooth = True
        obj = target(name, data, material)
        obj.matrix_world = Matrix.Translation(origin * 0.001)
        return obj

    def trim(name, paths, material, radius, parent=None):
        data = bpy.data.curves.new(name + " • stitch", "CURVE")
        data.dimensions = "3D"
        data.bevel_depth = radius * 0.001
        data.bevel_resolution = 4
        data.use_fill_caps = True
        origin = Vector(paths[0][0])
        for path in paths:
            sp = data.splines.new("POLY")
            sp.points.add(len(path) - 1)
            for point, world in zip(sp.points, path):
                point.co = (*((Vector(world) - origin) * 0.001), 1.0)
        obj = target(name, data, material)
        if parent:
            obj.parent = parent
            obj.matrix_parent_inverse = parent.matrix_world.inverted()
        obj.matrix_world = Matrix.Translation(origin * 0.001)
        return obj

    black = "09  |  Piano black"
    chrome = "04  |  Polished chromium"
    satin = "06  |  Aluminium arris"

    # P90462865: piano black rolls over the nose onto the top of the armrest.
    # A slight transverse crown catches the strip of window light.
    def across(x, y, z):
        arch = 1 - (y / 127) ** 2
        return x - 5.5 * arch, y, z + 2.8 * arch

    nose = outline(
        (420, 648),
        (425.6, 680, 433.5, 724, 440, 752, 24),
        (448, 787, 470, 802, 502, 803, 28),
        (549, 804, 583, 805, 616, 804, 32),
        (622, 804, 625, 800, 625, 793, 8),
        (625, 760),
        (468, 698),
        (455, 648),
        (453, 640, 450, 640, 445, 640, 8),
        (427, 640),
        (422, 640, 419, 642, 420, 648, 9),
    )
    solid("Front of armrest", rolled(nose, -127, 127, 1.6, 40), black, across)

    # Follow the actual sampled meridian, including the kick into the crown.
    def front(z):
        for (x1, z1), (x2, z2) in zip(nose, nose[1:]):
            if z1 <= z <= z2:
                return x1 + (x2 - x1) * (z - z1) / (z2 - z1)
        raise ValueError(z)

    for suffix, z0, z1, projection in (("", 648, 696, 4.1), (".001", 699, 742, 2.1)):
        mid = (z0 + z1) / 2
        form = rolled(soft_rect(projection + 2.5, z1 - z0, 1.9), -126, 126, 1.15, 42)

        def casement(x, y, z, mid=mid, projection=projection):
            z += mid
            return across(front(z) + x + (2.5 - projection) * 0.5, y, z)

        solid("Storage lid" + suffix, form, black, casement)

    # A square release with a dark central press and a polished bevel.
    def push(x, depth, z):
        z += 676
        return across(front(z) - depth, x, z)

    solid("Storage pull", rolled(soft_rect(36, 24, 5.1), 3.1, 9.5, 2.3), chrome, push)
    solid(
        "Storage pull.001",
        rolled(soft_rect(28, 16, 3.4), 8.4, 9.95, 0.68),
        "08  |  Burnished titanium",
        push,
    )

    # The band rolls aft at the ends. The top and sides retain a dark reveal.
    lip = []
    for side in (-1, 1):
        end = []
        for j in range(21):
            a = pi * 0.5 * j / 20
            end.append((418 + 24 * (1 - cos(a)), side * (112 + 23 * sin(a)), 639 + 3 * sin(a)))
        if side < 0:
            lip.extend(reversed(end))
            for i in range(-55, 56):
                w = 1 - (i / 56) ** 2
                lip.append((418 - 5 * w, 2 * i, 639 + 2.4 * w))
        else:
            lip.extend(end)
    trim("Armrest | lip", [lip], "44  |  Frosted nickel", 10.25)

    carbon = "26  |  Carbon leather"
    mulberry = "27  |  Mulberry hide"
    rolled_hide = "28  |  Piped leather"

    # A separate upholstered foot lands on the existing flat central cushion.
    # Leave room on both sides for the original buckles and raised red tongues.
    foot = outline(
        (545, 499.7),
        (915, 499.7),
        (927, 499.7, 935, 508, 935, 521, 9),
        (935, 594),
        (935, 606, 931, 615, 916, 615, 9),
        (528, 615),
        (511, 615, 491, 610, 487, 593, 14),
        (479, 562, 488, 514, 516, 503, 16),
        (523, 500, 538, 499.7, 545, 499.7, 7),
    )
    solid(NAMESPACE + "Foot", rolled(foot, -104, 104, 14), carbon)

    def ease(t):
        t = min(1.0, max(0.0, t))
        return t * t * (3 - 2 * t)

    def narrow(x):
        return 1 - 0.235 * ease((x - 695) / 174)

    stations = range(693, 877, 8)

    def case(x, y, z):
        return x, y * narrow(x), z

    # Chamfered tail tracks the sloping central seat back. The rolled bottom
    # leaves a clear channel above the belt releases without trimming the seats.
    shell = outline(
        (421, 649),
        (425, 686, 441, 731, 459, 754, 19),
        (469, 767, 488, 768, 510, 768, 13),
        (950, 768),
        (965, 768, 977, 765, 975, 753, 13),
        (950, 636),
        (947, 621, 943, 614, 921, 614, 12),
        (553, 614),
        (509, 614, 472, 617, 439, 627, 16),
        (426, 631, 419, 637, 421, 649, 13),
    )
    body = solid("Rear armrest", rolled(shell, -144, 144, 8, 2), carbon, case, stations)
    body["reference"] = "P90462865"

    # Rear cushion. The corners wrap around the lacquered upper panel.
    cap = outline(
        (617, 779),
        (617, 797, 617, 805, 641, 806, 13),
        (723, 809, 866, 804, 950, 796, 48),
        (974, 793, 982, 789, 982, 777, 13),
        (982, 764),
        (982, 758, 979, 756, 971, 756, 9),
        (630, 756),
        (619, 756, 617, 763, 617, 779, 12),
    )

    def crown(x, y, z):
        x += 53 * ease((abs(y) - 117) / 29) * ease((782 - x) / 165)
        return x, y * narrow(x), z + 4 * (1 - (y / 148) ** 2)

    pad = solid("Armrest top", rolled(cap, -148, 148, 5.6, 64), mulberry, crown, stations)
    bpy.context.view_layer.update()
    inverse_pad = pad.matrix_world.inverted()

    def on_pad(x, y, height=0):
        origin = inverse_pad @ (Vector((x, y, 850)) * 0.001)
        hit, p, _, _ = pad.ray_cast(origin, Vector((0, 0, -1)))
        if not hit:
            raise ValueError("Missed armrest crown")
        return (x, y, (pad.matrix_world @ p).z * 1000 + height)

    # Register the closed welt and the individual thread crowns to the actual
    # pad. Follow its taper while keeping the Touring 6.8 mm saddle pitch.
    rim = outline(
        (675, 110),
        (675, 130, 688, 139, 706, 136, 22),
        (941, 93),
        (958, 89.8, 966, 80, 966, 63, 22),
        (966, -63),
        (966, -80, 958, -89.8, 941, -93, 22),
        (706, -136),
        (688, -139, 675, -130, 675, -110, 22),
    )
    fitted = []
    for (x, y), (x2, y2) in zip(rim, rim[1:] + rim[:1]):
        n = ceil(hypot(x2 - x, y2 - y) / 2.0)
        for i in range(n):
            fitted.append(on_pad(x + (x2 - x) * i / n, y + (y2 - y) * i / n))
    welt = trim("French piping.045", [fitted], rolled_hide, 0.81, pad)
    welt.data.splines[0].use_cyclic_u = True
    welt.data.use_fill_caps = False
    for side, suffix in ((-1, ""), (1, ".001")):
        seams = []
        slope = 43 / 235
        spacing = 6.8 / hypot(1, slope)
        for i in range(37):
            stitch = []
            for j, height in enumerate((-0.20, 0.09, 0.21, 0.09, -0.20)):
                x = 696 + i * spacing + j * 1.10
                y = side * (129 - slope * (x - 706))
                stitch.append(on_pad(x, y, height))
            seams.append(stitch)
        trim("Armrest saddle" + suffix, seams, rolled_hide, 0.38, pad)

    # Black lower seam follows the sweep behind the metal band.
    path = outline((440, 640), (469, 628, 514, 625, 561, 625, 30), (923, 625))
    path = path[:-1] + [(x, 625) for x in range(562, 924, 2)]
    trim(
        "French piping.044",
        [[case(x, side * 144, z) for x, z in path] for side in (-1, 1)],
        carbon,
        1.24,
        body,
    )

    # The outboard edge of the lacquered roof disappears under a continuous
    # mulberry corner. Only its leading return comes down to the lower seam.
    arch = outline(
        (417, 654),
        (425, 690, 432, 723, 439, 754, 26),
        (448, 794, 467, 805, 503, 806, 32),
        (566, 809, 614, 809, 662, 807, 27),
        (667, 807, 669, 805, 670, 801, 9),
        (677, 775),
        (678, 770, 675, 766, 670, 766, 9),
        (621, 769, 562, 771, 517, 770, 27),
        (481, 769, 475, 763, 466, 732, 27),
        (459, 710, 453, 677, 447, 654, 17),
        (446, 648, 442, 646, 437, 646, 9),
        (424, 646),
        (418, 646, 416, 649, 417, 654, 9),
    )
    red = outline(
        (436, 666),
        (447, 696, 453, 742, 483, 755, 19),
        (528, 774, 623, 771, 683, 770, 28),
        (730, 770, 810, 770, 867, 764, 35),
        (874, 763, 877, 758, 868, 752, 11),
        (810, 715, 761, 682, 699, 664, 26),
        (667, 654, 622, 653, 575, 653, 28),
        (524, 653, 480, 652, 450, 652, 26),
        (442, 652, 433, 655, 436, 666, 13),
    )
    card = outline(
        (451, 715),
        (460, 752, 479, 771, 508, 772, 24),
        (552, 773, 606, 770, 668, 768, 24),
        (674, 768, 675, 765, 671, 760, 9),
        (653, 740, 639, 715, 619, 707, 20),
        (614, 705, 607, 704, 597, 704, 12),
        (551, 704, 492, 705, 457, 706, 24),
        (452, 706, 450, 709, 451, 715, 9),
    )

    # The three asymmetric rocker outlines follow the press photograph.
    # Local stations are pixels within the 875 x 400 control detail, origin
    # (5140,2485) in the 8774 x 5849 photograph. The scales fit this model.
    levers = [
        outline(
            (441, 179),
            (464, 157, 546, 135, 574, 131, 14),
            (598, 127, 591, 156, 587, 179, 12),
            (579, 218, 498, 242, 452, 248, 15),
            (424, 251, 419, 206, 441, 179, 14),
        ),
        outline(
            (277, 215),
            (291, 199, 312, 176, 332, 185, 16),
            (352, 194, 392, 227, 403, 248, 16),
            (414, 269, 387, 285, 354, 285, 13),
            (336, 286, 301, 250, 278, 235, 14),
            (272, 231, 271, 222, 277, 215, 8),
        ),
        outline(
            (181, 128),
            (198, 104, 223, 92, 240, 101, 16),
            (256, 109, 278, 126, 288, 141, 11),
            (297, 154, 259, 185, 235, 184, 16),
            (220, 183, 192, 160, 182, 147, 11),
            (177, 141, 177, 134, 181, 128, 8),
        ),
    ]

    for side, suffix, tag in ((-1, "", "L"), (1, ".001", "R")):

        def cheek(x, y, z, side=side):
            return x, side * y * narrow(x), z

        def flat(x, y, z, side=side):
            return x, side * y, z

        surround = solid(NAMESPACE + "Return " + tag, rolled(arch, 123.5, 153, 4.1, 3), mulberry, flat)
        bezel = solid(
            "Seat adjustment bezel" + suffix, rolled(red, 139, 149.4, 3.35, 2), mulberry, cheek, stations
        )
        panel = solid(
            "Seat adjustment panel" + suffix, rolled(card, 146.7, 151, 1.15), "11  |  Elastomer", flat
        )
        bpy.context.view_layer.update()

        # Almost invisible dark binding, unlike the bright surround on the
        # former rectangular plate. Curves are supported by the actual faces.
        edge = outline(
            (470, 709),
            (504, 708, 561, 707, 597, 707, 44),
            (609, 707, 618, 708, 628, 716, 18),
            (640, 725, 655, 747, 665, 759, 22),
        )
        trim(
            "Salon / Switch bead " + tag,
            [[flat(x, 151, z) for x, z in edge]],
            "10  |  Panel gaps",
            0.57,
            panel,
        )
        seam = outline(
            (449, 657), (513, 656, 635, 652, 695, 668, 92), (740, 680, 807, 716, 850, 746, 74)
        )
        trim(
            "Salon / Console welt " + tag,
            [[cheek(x, 149.4, z) for x, z in seam]],
            rolled_hide,
            0.65,
            bezel,
        )
        fell = outline(
            (423, 655),
            (429, 684, 438, 727, 445, 753, 55),
            (454, 788, 472, 799, 505, 800, 47),
            (554, 802, 612, 803, 660, 801, 64),
        )
        trim(
            NAMESPACE + "Corner thread " + tag,
            [[flat(x, 153, z) for x, z in fell]],
            rolled_hide,
            0.5,
            surround,
        )

        # Low moulded seat below the three bright rockers. A dark return
        # breaks the highlight at the inboard edge of the polished caps.
        bed = outline(
            (518, 734),
            (520, 756, 534, 748, 548, 746, 14),
            (563, 744, 572, 744, 590, 755, 18),
            (605, 764, 612, 761, 620, 751, 13),
            (625, 746, 622, 742, 614, 736, 11),
            (600, 725, 591, 711, 575, 710, 16),
            (559, 710, 539, 716, 528, 720, 12),
            (520, 723, 517, 726, 518, 734, 11),
        )
        solid(
            NAMESPACE + "Control bed " + tag, rolled(bed, 150.5, 152.65, 0.85), "10  |  Panel gaps", flat
        )
        for idx, path in enumerate(levers):
            number = idx if side < 0 else idx + 3
            name = "Rear adjustment" + (f".{number:03d}" if number else "")
            shape = [(660 - 0.235 * x, 780 - 0.233 * z) for x, z in path]
            # A polished return around a slightly softer seat-facing land.
            form, land = keycap(shape)
            rocker = solid(name, form, chrome, flat)
            rocker.data.materials.append(bpy.data.materials[satin])
            for face in rocker.data.polygons:
                if face.index >= land:
                    face.material_index = 1
        circle = [
            (567.8 + 10.25 * cos(tau * i / 72), 752.4 + 10.25 * sin(tau * i / 72)) for i in range(72)
        ]
        solid(NAMESPACE + "Dial " + tag, rolled(circle, 150.35, 154.1, 1.35), black, flat)
        centre = []
        for i in range(128):
            a = tau * i / 128
            r = 8.1 - 1.25 * sin(2 * a) ** 8
            centre.append((567.8 + r * cos(a), 752.4 + r * sin(a)))
        solid(
            NAMESPACE + "Thumb pad " + tag, rolled(centre, 153.3, 155.15, 0.72), "11  |  Elastomer", flat
        )

        def select(u, v, w, side=side):
            return 626 + u + w * 0.49, side * v, 730 + w + u * 0.075

        key = solid(
            NAMESPACE + "Selector " + tag,
            rolled(soft_rect(22.3, 12.8, 2.1), 150.55, 154.35, 0.98),
            black,
            select,
        )
        bpy.context.view_layer.update()
        # Tiny backlit symbol on the separate switch, without invented text.
        paths = [
            [
                select(u, 154.42, w)
                for u, w in [(1.4, 1.2), (1.4, -1.3), (0.8, -1.8), (-1.6, -1.8), (-1.6, -3.0)]
            ],
            [select(1.42, 154.42, 2.46), select(1.42, 154.42, 2.83)],
        ]
        trim(NAMESPACE + "Selector mark " + tag, paths, "34  |  Calibrations", 0.55, key)

    bpy.context.view_layer.update()


if __name__ == "__main__":
    install()
