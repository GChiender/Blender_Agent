"""Build one of the three calibrated museum studies from a factory scene."""

from pathlib import Path
import sys, json, math
import bpy, bmesh
from mathutils import Vector
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from png_clean import clean_bytes
from modeling.presentation import prepare_workspace

kind, target, resolution, samples = sys.argv[sys.argv.index("--") + 1 :]
if not bpy.app.background or bpy.data.filepath:
    raise RuntimeError("Run in a fresh background Blender without an input scene")
objects = json.loads((HERE / "objects.json").read_bytes())
if kind not in objects:
    raise ValueError("Choose vase, bowl or gu")
resolution, samples = int(resolution), int(samples)
if not 128 <= resolution <= 4096 or not 1 <= samples <= 512:
    raise ValueError("Expected 128–4096 pixels and 1–512 samples")
out = Path(target).absolute()
out.mkdir(parents=True, exist_ok=False)
catalog = objects[kind]
vase, bowl, gu = kind == "vase", kind == "bowl", kind == "gu"
height, width = catalog["height_mm"], catalog["diameter_mm"]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
mesh = bpy.data.meshes.new("Revolved profile")
main = bpy.data.objects.new(catalog["title"], mesh)
scene.collection.objects.link(main)
main["met_id"] = catalog["met_id"]
clay = bpy.data.materials.new("Body")
mesh.materials.append(clay)

# Approximate axial sections. Thin horizontal ledges and lip radii are inferred.
if vase:
    bottom = [(0, 3.8), (19, 3.8), (24, 3.6), (26.1, 2.9), (26.7, 0.4), (27, 0), (29, 0)]
    outer = [
        (29.5, 0.3),
        (29.8, 1.5),
        (30.8, 6.7),
        (31.2, 7.6),
        (34, 8.0),
        (34.6, 8.5),
        (34.65, 10.4),
        (34.4, 11.5),
        (33.2, 13),
        (30.2, 15.1),
        (28.6, 17.7),
        (27.6, 22),
        (27.1, 29),
        (27.4, 35),
        (28.2, 43),
        (30.2, 55),
        (33.4, 67),
        (36.9, 78),
        (43.4, 99),
        (47.6, 113),
        (50.5, 126),
        (52.3, 137),
        (53, 144),
        (53, 149),
        (52.6, 155),
        (50.9, 164),
        (47.6, 171),
        (42.4, 177),
        (36.6, 181),
        (32, 183.6),
        (28.2, 185),
        (22, 186.4),
        (18.2, 187),
        (17, 187.9),
        (16.6, 191),
        (16.6, 195.1),
        (16.9, 195.75),
        (17.55, 196.3),
        (17.42, 196.95),
        (16.7, 197.6),
        (16.74, 201),
        (17.4, 205),
        (18.5, 207.8),
        (20.1, 208.7),
        (20.4, 209.5),
        (20.2, 210.4),
        (19.8, 211),
    ]
    inner = [
        (18.35, 211),
        (17.9, 210.6),
        (16.45, 208),
        (14.6, 204),
        (14, 198),
        (14, 189),
        (14.3, 185.4),
        (18, 184),
        (27.5, 181.5),
        (36, 177.7),
        (44, 171),
        (48, 163),
        (49.9, 150),
        (49.7, 141),
        (47.2, 126),
        (44, 113),
        (33.4, 78),
        (26, 54),
        (23, 33),
        (23.7, 18),
        (21, 11.5),
        (17, 9.1),
        (0, 9.1),
    ]
elif bowl:
    bottom = [(0, 3.5), (14.5, 3.5), (16.4, 2.6), (16.9, 0.3), (17.4, 0), (20, 0)]
    outer = [
        (20.5, 0),
        (20.5, 4.1),
        (21, 4.8),
        (25.8, 8.7),
        (33, 14),
        (35.1, 15.5),
        (36.8, 17.7),
        (37.5, 20.4),
        (38.4, 21.6),
        (44.5, 30),
        (50.8, 39),
        (54.4, 46),
        (58.3, 55),
        (59.15, 58.3),
        (59.25, 60.1),
        (59.05, 61),
        (59.5, 62.6),
        (59.9, 67),
        (60.65, 70.9),
        (61.5, 71.2),
        (62, 72.1),
        (62, 74.35),
        (61.5, 75),
    ]
    inner = [
        (59.6, 75),
        (58.6, 74.6),
        (58.1, 72.9),
        (58.1, 71.7),
        (57.9, 71.2),
        (57.25, 66),
        (55.6, 58),
        (53.1, 51),
        (48.9, 43),
        (42.8, 34),
        (35.5, 25.8),
        (29.4, 21.4),
        (23.2, 18.9),
        (17, 17.8),
        (12, 17.55),
        (0, 17.5),
    ]
else:
    bottom = [(0, 44), (14, 44), (19, 38), (23, 26), (29, 13), (32, 9), (32, 0), (35.3, 0)]
    outer = [
        (35.5, 0),
        (35.5, 7.9),
        (34.8, 9.4),
        (35.3, 10),
        (35.1, 11.1),
        (34.15, 11.8),
        (32.1, 13),
        (30.4, 16),
        (26.3, 22),
        (23.4, 29),
        (21.7, 35),
        (20, 42),
        (19, 51),
        (18.5, 55),
        (18.45, 59),
        (19, 62),
        (19.7, 66),
        (19.8, 79),
        (19.6, 92),
        (19.25, 100),
        (18.4, 104),
        (18.35, 110),
        (18.9, 115),
        (19.7, 126),
        (21.2, 139),
        (24.3, 151),
        (28, 163),
        (34.8, 176),
        (42.2, 187),
        (51.4, 198),
        (56.2, 202),
        (61.2, 206),
        (63.5, 208.3),
        (63.5, 209.3),
        (63.1, 210),
    ]
    inner = [
        (62.3, 210),
        (60.9, 209.2),
        (54.7, 204),
        (49.8, 199.2),
        (40.3, 188),
        (32.7, 177),
        (25.8, 163),
        (21.9, 151),
        (18.9, 139),
        (17.4, 126),
        (16.45, 115),
        (16, 104),
        (17, 92),
        (17.2, 79),
        (16.6, 62),
        (15.5, 54),
        (13, 50),
        (8, 48),
        (0, 48),
    ]


def soften(points, passes):
    a = np.asarray(points, float)
    for _ in range(passes):
        b = (a[:-1] * 3 + a[1:]) / 4
        c = (a[1:] * 3 + a[:-1]) / 4
        a = np.vstack([a[0], np.stack((b, c), axis=1).reshape(-1, 2), a[-1]])
    return a


wall = soften(outer, 2)
if gu:
    zs = np.unique(np.r_[np.arange(10, 119, 0.485), np.arange(119, 194, 0.78), wall[:, 1]])
    zs = zs[np.r_[True, np.diff(zs) > 0.015]]
    wall = np.column_stack((np.interp(zs, wall[:, 1], wall[:, 0]), zs))
section = np.vstack([bottom, wall, soften(inner, 1)])
n = 296 if gu else 160
angles = np.arange(n) * (math.tau / n)
R, Z = section.T
radius = R[:, None] + np.zeros((len(R), n))
outside = (np.arange(len(R)) >= len(bottom)) & (np.arange(len(R)) < len(bottom) + len(wall))
if gu:
    z = Z[:, None]
    # Four long flanges, each separating two mirrored halves of a 90° panel.
    # x is distance on the developed surface of the 19.5 mm waist, in mm.
    quarter = math.tau / 4
    folded = np.abs((angles + quarter / 2) % quarter - quarter / 2)[None, :]
    x = 19.5 * folded

    def zone(a, b, fade=0.86):
        return np.clip((z - a) / fade, 0, 1) * np.clip((b - z) / fade, 0, 1)

    def ridge(d, width):
        return np.exp(-np.square(d / width))

    # Low, slightly rounded shoulders lead into flat-topped cast flanges.
    fin = zone(15.6, 52.4) + zone(60.8, 101.3)
    radial_distance = folded * R[:, None]
    offset = fin * (
        4.9 * np.clip((1.99 - radial_distance) / 0.76, 0, 1) + 0.44 * ridge(radial_distance, 2.45)
    )
    offset += fin * 0.40 * ridge(radial_distance - 2.32, 0.45)
    bands = [10.8, 15.7, 40.4, 52, 54, 58.8, 61.3, 101.3, 103.4, 113.8, 116.1]
    for h in bands:
        offset += 0.68 * ridge(z - h, 0.82)

    def raised_line(vertices, width):
        # Distance to a small, hand-traced polyline in each panel.
        steps = soften(vertices, 1)
        dist2 = np.full_like(radius, np.inf)
        for (a, b), (c, d) in zip(steps, steps[1:]):
            u, v = c - a, d - b
            s = np.clip(((x - a) * u + (z - b) * v) / (u * u + v * v), 0, 1)
            dist2 = np.minimum(dist2, (x - a - u * s) ** 2 + (z - b - v * s) ** 2)
        return np.exp(-dist2 / (width * width))

    # Matched hooks and eyes on the waist. The two foot bands are shallower.
    patterns = [
        [(3, 93), (4.6, 97), (10, 98), (12.3, 96), (12, 92), (9.5, 90), (6.6, 90), (5.8, 92)],
        [(3.4, 83), (4.6, 86.4), (11, 87), (12, 85), (12, 82), (8, 80), (4, 79)],
        [(4, 75), (6, 77.6), (10.5, 77), (11.5, 73), (10, 70), (7, 70), (6, 72)],
        [(3, 64), (4.8, 67), (10.8, 67), (12.8, 65.8), (13, 64)],
        [(3, 48), (5, 49.5), (10, 48), (11, 45), (9, 43), (5, 44), (4, 46)],
        [(3, 34), (6, 37), (10, 37), (12, 34), (12, 31), (8, 30), (6, 32)],
        [(3, 24), (5, 28), (10, 27.5), (12, 25), (10, 21), (7, 20), (6, 22)],
        [(2.5, 18), (3.5, 21), (5, 22.8)],
        [(1.6, 109), (4, 111), (9, 111), (11, 107), (14, 107)],
    ]
    motif = np.maximum.reduce([raised_line(p, 0.96) for p in patterns])
    offset += 1.55 * motif
    offset += 0.68 * ridge(x - 14, 0.61) * fin
    # Narrow paired lines outline eight pointed blades at the trumpet neck.
    blade = np.minimum(folded, quarter / 2 - folded)
    s = np.clip((191 - z) / 75, 0, 1)
    edge = 0.314 * s**0.78
    leaf = zone(116, 191, 1.7)
    offset += leaf * (
        1.12 * ridge(blade - edge, 0.030)
        + 0.47 * ridge(blade - 0.72 * edge, 0.025)
        + 0.30 * np.clip((edge - blade) / 0.03, 0, 1)
    )
    radius += outside[:, None] * offset

X, Y = radius * np.sin(angles), -radius * np.cos(angles)
points = np.stack([X, Y, np.broadcast_to(Z[:, None], X.shape)], axis=2) * 0.001
verts = [points[0, 0].tolist()] + points[1:-1].reshape(-1, 3).tolist() + [points[-1, 0].tolist()]


def vi(j, i):
    if j == 0:
        return 0
    return len(verts) - 1 if j == len(section) - 1 else 1 + (j - 1) * n + i % n


faces = []
uvs = []
regions = []
for j in range(len(section) - 1):
    mid = (Z[j] + Z[j + 1]) * 0.5
    zone = 0
    if bowl and mid > 71.1:
        zone = 1
    if bowl and mid < 16.4:
        zone = 2
    if vase and ((j < len(bottom) + 5 and mid < 1) or (7.7 < mid < 9 and outside[j])):
        zone = 1
    for i in range(n):
        ring = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)]
        if not j:
            ring.pop(0)
        if j == len(section) - 2:
            ring.pop()
        faces.append(tuple(vi(k, m) for k, m in ring))
        uvs.extend((m / n, 0.004 + 0.992 * Z[k] / height) for k, m in ring)
        regions.append(zone)
mesh.from_pydata(verts, [], faces)
mesh.update()
mesh.uv_layers.new(name="Museum")
mesh.uv_layers.active.data.foreach_set("uv", np.asarray(uvs, np.float32).ravel())
bm = bmesh.new()
bm.from_mesh(mesh)
assert all(e.is_manifold and e.is_contiguous for e in bm.edges) and bm.calc_volume(signed=True) > 0
bm.free()
main["section_controls_mm"] = json.dumps(bottom + outer + inner)
main["photo_reference"] = catalog["images"][0]

# Periodic value noise in developed coordinates. Generate directly into a
# packed Blender image so the colour zones also survive portable glTF export.
rng = np.random.default_rng(int(catalog["met_id"]))
W, H = (1536, 640) if bowl else (1024, 1024)
u = (np.arange(W, dtype="f") + 0.5)[None, :] / W
v = (np.arange(H, dtype="f") + 0.5)[:, None] / H


def noise(x, y, warp=0):
    grid = rng.random((y + 1, x), dtype=np.float32)
    a, b = ((u + warp) % 1) * x, v * y
    i, j = np.floor(a).astype(int) % x, np.floor(b).astype(int)
    fx, fy = a % 1, b % 1
    fx *= fx * (3 - 2 * fx)
    fy *= fy * (3 - 2 * fy)

    def row(p):
        return grid[p, i] * (1 - fx) + grid[p, (i + 1) % x] * fx

    return row(j) * (1 - fy) + row(j + 1) * fy


def blend(a, b, t):
    t = np.clip(t, 0, 1)[..., None]
    return (1 - t) * np.asarray(a, dtype="f") + t * np.asarray(b, dtype="f")


fine = rng.random((H, W), dtype="f") - 0.5
if vase:
    mottled = noise(16, 10) * 0.6 + noise(48, 42) * 0.3 + noise(170, 98) * 0.1
    blue = blend([120, 174, 209], [159, 203, 229], mottled)
    tone = np.exp(-(((v - 0.933) / 0.006) ** 2)) + np.exp(-(((v - 0.993) / 0.009) ** 2))
    rgb = blend(blue, [203, 222, 229], 0.55 * tone) + fine[:, :, None] * 5
elif bowl:
    warp = (noise(36, 8) - 0.5) * 0.0039 + (noise(148, 13) - 0.5) * 0.0012
    lines = noise(932, 12, warp) * 0.6 + noise(692, 17, warp) * 0.28 + noise(225, 6) * 0.12
    hair = np.clip((lines - 0.38) * 2.62, 0, 1) ** 1.27
    hair *= np.clip((v - 0.2) * 7, 0.14, 1)
    rgb = blend([12, 16, 12], [72, 69, 46], hair)
    rgb = blend(rgb, [97, 60, 29], np.clip((v - 0.81) * 5, 0, 0.39))
    rgb += (fine * 19 + (noise(570, 220) - 0.5) * 19)[:, :, None]
else:
    grain = (
        noise(286, 280) * 0.2
        + noise(96, 94) * 0.26
        + noise(43, 39) * 0.2
        + noise(16, 14) * 0.23
        + noise(6, 5) * 0.11
        + fine * 0.21
    )
    scale = noise(157, 188) * 0.48 + noise(34, 54) * 0.52
    copper = blend([45, 38, 29], [123, 103, 78], (scale - 0.28) * 2.1)
    mineral = blend([45, 72, 59], [110, 150, 128], (scale - 0.2) * 1.49)
    rgb = blend(copper, mineral, (grain - 0.317) * 5.6)
    rgb = blend(rgb, [132, 159, 136], (grain - 0.69) * 7)
    # Vary the oxide colour with height while keeping the shallow relief visible.
    rgb = blend(rgb, [16, 62, 49], np.clip((v - 0.56) * 2.75, 0, 0.76) * (1 - noise(24, 14) * 0.39))
    # Fine pitting breaks up the bronze, including on the raised pieces.
    rgb += (fine * 38 + (noise(377, 413) - 0.5) * 36)[:, :, None]
rgba = np.ones((H, W, 4), "f")
rgba[:, :, :3] = np.clip(rgb / 255, 0.002, 1)
tex = bpy.data.images.new(kind + " • base colour", width=W, height=H, alpha=False)
tex.colorspace_settings.name = "sRGB"
# byte image.pixels stores sRGB encoded values.
tex.pixels.foreach_set(rgba.ravel())
tex.update()
tex.pack()


def material(name, tint, rough, metal=0, depth=0, reuse=None, coat=0):
    m = reuse if reuse is not None else bpy.data.materials.new(name)
    m.name = name
    m.use_nodes = True
    tree = m.node_tree
    tree.nodes.clear()

    def node(t, x, y):
        k = tree.nodes.new("ShaderNode" + t)
        k.location = (x, y)
        return k

    link = tree.links.new
    bs = node("BsdfPrincipled", 40, 180)
    link(bs.outputs[0], node("OutputMaterial", 360, 200).inputs[0])
    bs.inputs["Metallic"].default_value = metal
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Coat Weight"].default_value = coat
    bs.inputs["Coat Roughness"].default_value = 0.19
    if tint is None:
        image = node("TexImage", -420, 330)
        image.image = tex
        link(image.outputs[0], bs.inputs["Base Color"])
    else:
        bs.inputs["Base Color"].default_value = (*tint, 1)
    if depth:
        pore = node("TexNoise", -710, -100)
        pore.inputs["Scale"].default_value = 202 if gu else 146
        pore.inputs["Detail"].default_value = 5.2
        pore.inputs["Roughness"].default_value = 0.78
        bump = node("Bump", -200, -140)
        bump.inputs["Distance"].default_value = depth * 0.001
        bump.inputs["Strength"].default_value = 0.46 if gu else 0.18
        link(pore.outputs[0], bump.inputs["Height"])
        link(bump.outputs[0], bs.inputs["Normal"])
        if gu and tint is None:
            hill = node("Bump", -430, -230)
            hill.inputs["Distance"].default_value = 0.000132
            hill.inputs["Strength"].default_value = 0.43
            link(image.outputs[0], hill.inputs["Height"])
            link(hill.outputs[0], bump.inputs["Normal"])
    return m


if vase:
    material("Powder blue glaze", None, 0.292, 0, 0.022, clay, 0.31)
    mesh.materials.append(material("Fired clay", (0.49, 0.378, 0.237), 0.64, 0, 0.07))
    ivory = material("Pale blue slip", (0.44, 0.61, 0.68), 0.31, 0, 0.03, coat=0.21)
elif bowl:
    material("Iron glaze • radial streaks", None, 0.33, 0.12, 0.021, clay, 0.17)
    mesh.materials.append(material("Worn copper rim", (0.31, 0.149, 0.076), 0.365, 0.79, 0.038))
    mesh.materials.append(material("Exposed stoneware", (0.055, 0.036, 0.018), 0.73, 0, 0.13))
else:
    material("Variegated mineral patina", None, 0.58, 0.27, 0.082, clay)
mesh.polygons.foreach_set("material_index", np.asarray(regions, dtype=np.int32))
mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
mesh.update()
works = [main]
if vase:
    # Double scroll following the curvature of the belly on opposite sides.
    left = [
        (-5.85, 132.3),
        (-5.5, 133.15),
        (-4.23, 133.4),
        (-3.6, 132),
        (-3.9, 130.4),
        (-5.1, 129.1),
        (-8, 128.7),
        (-11, 129.7),
        (-13.1, 132.3),
        (-13.1, 135.4),
        (-11.7, 138.2),
        (-8.7, 140.5),
        (-5.7, 141.7),
        (-2.8, 142.4),
    ]
    path = soften(left + [(0, 142.6)] + [(-x, z) for x, z in left[::-1]], 2)
    for side in (1, -1):
        data = bpy.data.curves.new("Applied double scroll", "CURVE")
        data.dimensions = "3D"
        data.bevel_depth = 0.00122
        data.bevel_resolution = 4
        data.use_fill_caps = True
        spline = data.splines.new("POLY")
        spline.points.add(len(path) - 1)
        for i, ((x, z), p) in enumerate(zip(path, spline.points)):
            rho = float(np.interp(z, wall[:, 1], wall[:, 0]))
            p.co = (
                x * 0.001,
                -side * (min(math.sqrt(rho * rho - x * x) - 0.22, 51.76)) * 0.001,
                z * 0.001,
                1,
            )
            p.radius = min(1.0, 0.52 + min(i, len(path) - 1 - i) * 0.052)
        ob = bpy.data.objects.new("Double scroll " + str(side), data)
        data.materials.append(ivory)
        scene.collection.objects.link(ob)
        works.append(ob)

# Build a self-contained orthographic studio scaled to the object.
camera = bpy.data.objects.new("Catalogue", bpy.data.cameras.new("Catalogue"))
scene.collection.objects.link(camera)
scene.camera = camera
lights = []
for name in ("Key", "Silk", "Rim"):
    lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
    scene.collection.objects.link(lamp)
    lights.append(lamp)
scale = max(height, width) * 0.001


def aim(o, target):
    o.rotation_euler = (Vector(target) - o.location).to_track_quat("-Z", "Y").to_euler()


for ob, (loc, power, w, h) in zip(
    lights,
    [
        ((-1.58, -1.86, 2.14), 136, 0.82, 1.05)
        if gu
        else ((-1.6, -1.7, 2.3), 82 if vase else 74, 2.45 if vase else 1.8, 1.42),
        ((1.25, -1.6, 2.45), 15 if gu else 21, 1.0, 1.28),
        ((1.6, 1.7, 1.7), 24 if gu else 18, 0.6, 2.0),
    ],
):
    ob.location = Vector(loc) * scale
    ob.data.shape = "RECTANGLE"
    ob.data.color = (1.0, 0.983, 0.955)
    ob.data.energy = power * scale**2
    ob.data.size = w * scale
    ob.data.size_y = h * scale
    aim(ob, (0, 0, height * 0.0005))
scene.unit_settings.system = "METRIC"
scene.unit_settings.length_unit = "MILLIMETERS"
scene.world = bpy.data.worlds.new("Diffused daylight")
scene.world.color = (0.083, 0.083, 0.092) if gu else (0.077, 0.079, 0.092)
bpy.ops.mesh.primitive_plane_add(size=15, location=(0, 0, 0))
floor = bpy.context.object
floor.name = "Studio"
paper = (0.79, 0.775, 0.78) if gu else (0.40, 0.39, 0.40) if vase else (0.55, 0.54, 0.52)
floor.data.materials.append(material("Studio paper", paper, 0.92))
floor.hide_set(True)
scene.render.engine = "CYCLES"
scene.cycles.samples = int(samples)
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.014
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = 0.68 if gu else 0.54
scene.render.resolution_x = scene.render.resolution_y = int(resolution)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.film_transparent = False
scene.render.use_stamp = False
scene.render.use_file_extension = True


def shot(z, elevation, span, yaw=0):
    center = Vector((0, 0, z * 0.001))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = span * 0.001
    camera.data.clip_start = 0.001
    camera.location = (
        center + Vector((math.sin(yaw), -math.cos(yaw), math.tan(math.radians(elevation)))) * scale * 4
    )
    aim(camera, center)


shot(
    *{"vase": (105, 9.0, 265, 0.018), "bowl": (37, 6.1, 157, -0.06), "gu": (105, 6.45, 264, 0.026)}[kind]
)
bpy.ops.object.select_all(action="DESELECT")
for ob in works:
    ob.select_set(True)
bpy.context.view_layer.objects.active = main
bpy.context.view_layer.update()
scene.render.filepath = "//hero.png"
# Freeze the bevel of each appliqué for identical physical bounds in both formats.
for ob in works[1:]:
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target="MESH")
    for face in bpy.context.object.data.polygons:
        face.use_smooth = True
for ob in scene.objects:
    ob.select_set(ob.type == "MESH" and ob != floor)
# A Blender height field is not a tangent-space normal map. Export only the
# patina colour and real relief, then restore the native micro-bump for Cycles.
if gu:
    tree = clay.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    normal = shader.inputs["Normal"]
    height_source = normal.links[0].from_socket
    tree.links.remove(normal.links[0])
try:
    status = bpy.ops.export_scene.gltf(
        filepath=str(out / "model.glb"), export_format="GLB", use_selection=True, export_apply=True
    )
    if status != {"FINISHED"}:
        raise RuntimeError("glTF export did not finish")
finally:
    if gu:
        tree.links.new(height_source, normal)
bpy.context.view_layer.objects.active = main
main.select_set(True)
prepare_workspace(scene, Vector((0, 0, height * 0.0005)), scale)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "model.blend"), compress=True)
scene.render.filepath = str(out / "hero.png")
bpy.ops.render.render(write_still=True)
shot(*{"vase": (135, 6, 71, 0.045), "bowl": (58, 14, 66, 0.2), "gu": (82, 6.45, 79, 0.185)}[kind])
scene.render.filepath = str(out / "detail.png")
bpy.ops.render.render(write_still=True)
for name in ("hero.png", "detail.png"):
    image = out / name
    image.write_bytes(clean_bytes(image.read_bytes(), keep_profile=True))
meta = dict(
    id=kind,
    object=catalog,
    profile_mm=section.tolist(),
    blender=bpy.app.version_string,
    approximation="Manual profiles from Met photographs. Inner volume, patina, glaze and ornament relief interpreted.",
)
(out / "section.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print("FINISHED", kind, flush=True)
