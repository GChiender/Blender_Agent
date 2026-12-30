"""Read camera optics and visible mesh signatures from caller-selected Blender objects."""

import hashlib


def array(collection, name, shape, dtype):
    import numpy as np

    buf = np.empty(shape, dtype=dtype)
    collection.foreach_get(name, buf.ravel())
    return buf


def signature(obj):
    """Report the original mesh, not the evaluated triangulation or a stored tag."""
    import numpy as np

    if obj.type != "MESH" or obj.hide_render or not obj.visible_camera:
        raise ValueError("Expected a camera-visible mesh " + obj.name)
    m = obj.data
    h = hashlib.sha256()
    for part in (
        array(m.vertices, "co", (len(m.vertices), 3), "<f4"),
        array(m.loops, "vertex_index", (len(m.loops),), "<i4"),
        array(m.polygons, "loop_total", (len(m.polygons),), "<i4"),
        np.asarray(obj.matrix_world, dtype="<f4"),
    ):
        h.update(part.tobytes())
    return h.hexdigest()


def optics(cam):
    """Bind a perspective close-up to its transform, projection and manual focus."""
    if cam.type != "CAMERA" or cam.data.type != "PERSP":
        raise ValueError("Expected a perspective camera")
    d = cam.data
    if d.dof.focus_object is not None:
        raise ValueError("A tracked target requires a separate focus measurement")
    return {
        "sensor_fit": d.sensor_fit,
        "near_m": d.clip_start,
        "far_m": d.clip_end,
        "matrix": [round(float(x), 6) for r in cam.matrix_world for x in r],
        "mm": round(d.lens, 4),
        "gate": round(d.sensor_width, 4),
        "shift": [round(d.shift_x, 6), round(d.shift_y, 6)],
        "dof": d.dof.use_dof,
        "focus": round(d.dof.focus_distance, 5),
        "aperture": round(d.dof.aperture_fstop, 4),
        "iris": d.dof.aperture_blades,
    }
