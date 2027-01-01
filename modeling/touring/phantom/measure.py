"""Read a closed Touring derivative in Blender. Car-local data only, no environment paths."""

import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

CORNERS = ("FL", "FR", "RL", "RR")


def array(collection, name, shape, dtype):
    buf = np.empty(shape, dtype=dtype)
    collection.foreach_get(name, buf.ravel())
    return buf


def coordinates(obj):
    m = np.asarray(obj.matrix_world, dtype=float)
    if obj.type != "MESH" or obj.hide_render:
        raise ValueError("Missing visible mesh " + obj.name)
    v = array(obj.data.vertices, "co", (len(obj.data.vertices), 3), "<f4")
    return (v @ m[:3, :3].T + m[:3, 3]) * 1000.0


def signature(obj):
    """Report the original mesh, not the evaluated triangulation or a stored tag."""
    if obj.type != "MESH" or obj.hide_render or not obj.visible_camera:
        raise ValueError("Expected a camera-visible mesh " + obj.name)
    m = obj.data
    h = hashlib.sha256()
    for part in (
        array(m.vertices, "co", (len(m.vertices), 3), "<f4"),
        array(m.loops, "vertex_index", (len(m.loops),), "<i4"),
        np.asarray(obj.matrix_world, dtype="<f4"),
    ):
        h.update(part.tobytes())
    return h.hexdigest()


def wheel(objects, corner):
    tyre = objects["Tyre " + corner]
    mark = objects["Day • Continental relief " + corner]
    disc = objects["Day • Pierced disc " + corner]
    keys = objects["Day • Centre keys " + corner]
    v = coordinates(tyre)
    p = v.reshape(151, 84, 11, 3) - np.array(disc.matrix_world.translation) * 1000.0
    # Read angular pitch along the turned shoulder, at a fixed mould station.
    section = p[96, :, 5]
    a = np.arctan2(section[:, 2], section[:, 0])
    step = np.abs(np.angle(np.exp(1j * (a - np.roll(a, 1))))) * 180.0 / math.pi
    land = tyre.data.attributes.get("Pressed lettering bed")
    occupied = 0
    if land and land.domain == "POINT" and land.data_type == "FLOAT":
        occupied = int(np.count_nonzero(array(land.data, "value", (len(land.data),), "<f4") > 0.5))

    # Independent triangle intersection check on the turned inserts.
    def surface(obj):
        obj.data.calc_loop_triangles()
        tris = obj.data.loop_triangles
        faces = array(tris, "vertices", (len(tris), 3), "<i4")
        return BVHTree.FromPolygons(coordinates(obj).tolist(), faces.tolist(), all_triangles=True)

    cap = surface(keys)
    plate = surface(disc)
    attachments = [tyre, mark, keys, disc]
    if (seat := objects.get("Day • Key seats " + corner)) is not None:
        if seat.parent != disc:
            raise ValueError("Seat detached from wheel " + corner)
        attachments.append(seat)
    return dict(
        contact_z_mm=round(float(v[:, 2].min()), 5),
        vertices=len(v),
        pad_points=occupied,
        pitch_range_deg=np.round([min(step), max(step)], 4).tolist(),
        relief_vertices=len(mark.data.vertices),
        key_disc_crossings=len(cap.overlap(plate)),
        meshes={obj.name: signature(obj) for obj in attachments},
    )


def optics(cam):
    # Native cameras use a 36 mm sensor and manual focus. Preserve the
    # transforms as well as the settings so that a namesake cannot pass.
    d = cam.data
    if (
        d.type != "PERSP"
        or d.sensor_fit != "AUTO"
        or not math.isclose(d.clip_start, 0.008, abs_tol=1.0e-8)
        or not math.isclose(d.clip_end, 250.0, abs_tol=1.0e-6)
    ):
        raise ValueError("Unexpected projection or clipping planes " + cam.name)
    return {
        "matrix": [round(float(x), 6) for r in cam.matrix_world for x in r],
        "mm": round(d.lens, 4),
        "gate": round(d.sensor_width, 4),
        "shift": [round(d.shift_x, 6), round(d.shift_y, 6)],
        "dof": d.dof.use_dof,
        "focus": round(d.dof.focus_distance, 5),
        "aperture": round(d.dof.aperture_fstop, 4),
        "iris": d.dof.aperture_blades,
        "target": bool(d.dof.focus_object),
    }


def collect():
    sc = bpy.context.scene
    o = sc.objects
    hinges = {}
    for frame in (1, 96, 192):
        sc.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        hinges[str(frame)] = [
            round(math.degrees(o["Hinge " + c].evaluated_get(dg).matrix_world.to_euler().z), 4)
            for c in CORNERS
        ]
    sc.frame_set(1)
    bpy.context.view_layer.update()
    lamps = [o["SWB optics  /  " + side + "  /  Continuous shield"] for side in ("L", "R")]
    pile = {
        a.name: len(a.data.curves)
        for a in o
        if a.name.startswith("Salon / Pile ") and a.type == "CURVES" and not a.hide_render
    }
    # For a closed, connected genus-g grille, V - E + F = 2 - 2*g.
    # inspect_blend separately fires the actual through-rays and web probes.
    bores = {}
    for i in range(8):
        plate = o["Perforated metal" + (".%03d" % i if i else "")]
        m = plate.data
        chi = len(m.vertices) - len(m.edges) + len(m.polygons)
        bores[plate.name] = (2 - chi) / 2 if not plate.hide_render else None
    wipers = [o["Wiper | " + part + side] for part in ("blade", "carrier") for side in ("", ".001")]
    controls = [
        a
        for a in o
        if a.name.startswith(
            (
                "Wheel | rim",
                "Ignition plate",
                "Switch capping",
                "Dial | hub",
                "Spoke | lacquer",
                "Spoke | hide",
                "Door latch",
                "Seat adjustment panel",
                "Seat adjustment bezel",
                "Rear adjustment",
                "Tongue L",
                "Tongue R",
                "Bookmatched fascia",
            )
        )
        and a.type == "MESH"
    ]
    graph = bpy.context.evaluated_depsgraph_get()
    return dict(
        wipers={a.name: signature(a) if a.type == "MESH" else a.type for a in wipers},
        controls={a.name: signature(a.evaluated_get(graph)) for a in controls},
        wheels={code: wheel(o, code) for code in CORNERS},
        lamps={obj.name: signature(obj) for obj in lamps},
        pile=pile,
        hinge_degrees=hinges,
        plate_genus=bores,
        cameras={
            c.name: optics(c)
            for c in o
            if c.type == "CAMERA" and c.name.startswith("T") and "   /   " in c.name
        },
    )


if __name__ == "__main__":
    target = Path(sys.argv[sys.argv.index("--") + 1])
    payload = collect()
    with target.open("x", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
