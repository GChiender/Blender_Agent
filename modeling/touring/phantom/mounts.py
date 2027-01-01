"""Reconstruct the concealed backing of each Touring wheel insert in memory.

Fit the two bearing surfaces to the actual triangles after the rim reshaping.
The pads and 0.016 mm axial modelling seams are visual assumptions. No
fastener dimensions or load-bearing properties are inferred from the photo.
"""

from math import atan2, cos, sin

import bpy
from mathutils.bvhtree import BVHTree


def surface(mesh):
    """Work in the shared wheel frame, in mm, retaining Blender's diagonals."""
    mesh.calc_loop_triangles()
    return BVHTree.FromPolygons(
        [v.co * 1000.0 for v in mesh.vertices],
        [t.vertices[:] for t in mesh.loop_triangles],
        all_triangles=True,
    )


def backing(code, scene):
    name = "Day • Key seats " + code
    disc = scene.objects["Day • Pierced disc " + code]
    keys = scene.objects["Day • Centre keys " + code]
    group = bpy.data.collections["05   •   Wheel " + code]
    if (
        name in bpy.data.objects
        or disc.matrix_world != keys.matrix_world
        or len(keys.data.vertices) != 13 * 18 * 30
        or any(o.name not in group.objects or o.modifiers or o.hide_render for o in (keys, disc))
    ):
        raise ValueError("Unexpected or already mounted wheel " + code)
    hand = 1 if code.endswith("R") else -1
    key_skin, land = surface(keys.data), surface(disc.data)
    vertices, faces = [], []

    # Follow both meridians around the shoulder. Narrow the outer end
    # as the struck surfaces diverge, keeping the backing under the blade.
    # Each station is (radius, half arc length), in mm.
    stations = (
        (125.50, 7.15), (125.69, 7.40), (125.89, 7.40), (126.11, 7.30),
        (126.63, 6.90), (127.14, 5.85), (127.19, 5.85), (127.62, 5.60),
        (127.86, 4.60), (127.97, 4.00),
    )
    spans = 14

    def fit(radius, angle):
        x, z = radius * cos(angle), radius * sin(angle)
        # Cast out to the key's underside and inward to the turned face.
        top, n, _, _ = key_skin.ray_cast((x, 0, z), (0, hand, 0))
        foot, m, _, _ = land.ray_cast((x, hand * 200, z), (0, -hand, 0))
        if (
            top is None or foot is None
            or n.y * hand > -0.75 or m.y * hand < 0.44
            or not 0.5 < (top.y - foot.y) * hand < 2.4
        ):
            raise ValueError("Missing or incompatible backing land on " + code)
        return (x, top.y - hand * 0.016, z), (x, foot.y + hand * 0.016, z)

    for blade in range(13):
        # Use each root's centreline. Front and rear clocking differ.
        root = keys.data.vertices[blade * 540 + 2 * 30 + 22].co
        centre = atan2(root.z, root.x)
        start = len(vertices)
        stride = 2 * (spans + 1)
        for radius, half in stations:
            for j in range(spans + 1):
                phi = centre + half * (2 * j / spans - 1) / radius
                vertices.extend(fit(radius, phi))

        for i in range(len(stations) - 1):
            for j in range(spans):
                a = start + i * stride + 2 * j
                b, c, d = a + 2, a + stride + 2, a + stride
                faces.append((a, b, c, d))
                faces.append((d + 1, c + 1, b + 1, a + 1))
                if i == 0:
                    faces.append((b, a, a + 1, b + 1))
                if i == len(stations) - 2:
                    faces.append((d, c, c + 1, d + 1))
                if j == 0:
                    faces.append((a, d, d + 1, a + 1))
                if j == spans - 1:
                    faces.append((c, b, b + 1, c + 1))
    if hand < 0:
        faces = [f[::-1] for f in faces]
    pads = BVHTree.FromPolygons(vertices, faces)
    if pads.overlap(key_skin) or pads.overlap(land) or pads.overlap(pads):
        raise ValueError("Intersecting wheel seat " + code)
    return name, group, disc, keys.data.materials["Day | Wheel • Inkwell"], vertices, faces


def install():
    # Validate all four wheels before changing any collection.
    prepared = [backing(code, bpy.context.scene) for code in ("FL", "FR", "RL", "RR")]
    for name, group, disc, material, points, faces in prepared:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(x / 1000, y / 1000, z / 1000) for x, y, z in points], [], faces)
        mesh.materials.append(material)
        mesh.update()
        seat = bpy.data.objects.new(name, mesh)
        seat.parent = disc
        group.objects.link(seat)
    bpy.context.view_layer.update()


if __name__ == "__main__":
    install()
