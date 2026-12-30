"""Add supplementary perspective cameras from caller-supplied poses in a metre scene."""

import math


def validate(views):
    """Check every pose before adding any camera to a Blender scene."""
    if not isinstance(views, dict) or not views:
        raise ValueError("Expected named views")
    names = set()
    for role, pose in views.items():
        if not isinstance(role, str) or not role.strip() or not isinstance(pose, dict):
            raise ValueError("Expected a named camera pose")
        name = pose.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Camera names must be distinct and nonempty")
        names.add(name)
        for key in ("position", "aim"):
            seq = pose.get(key)
            if (not isinstance(seq, (list, tuple)) or len(seq) != 3
                    or any(type(x) not in (int, float) or not math.isfinite(x) for x in seq)):
                raise ValueError("Invalid camera vector " + key)
        if not math.dist(pose["position"], pose["aim"]):
            raise ValueError("Camera and aim must differ")
        for key in ("sensor_mm", "near_m", "far_m", "lens_mm", "focus_m", "f_stop"):
            value = pose.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("Invalid camera setting " + key)
        if not pose["near_m"] < pose["focus_m"] < pose["far_m"]:
            raise ValueError("Focus must lie between clipping planes")
    return names


def install(views, collection=None):
    """Add cameras in memory. The caller owns the scene and its save policy."""
    names = validate(views)
    import bpy
    from mathutils import Vector

    scene = bpy.context.scene
    if scene.unit_settings.scale_length != 1:
        raise ValueError("Use a scene with one metre per Blender unit")
    if any(name in bpy.data.objects for name in names):
        raise ValueError("Camera name already in use")
    cameras = scene.collection if collection is None else collection
    for pose in views.values():
        name = pose["name"]
        lens = bpy.data.cameras.new(name)
        obj = bpy.data.objects.new(name, lens)
        cameras.objects.link(obj)
        obj.location = pose["position"]
        axis = Vector(pose["aim"]) - obj.location
        obj.rotation_euler = axis.to_track_quat("-Z", "Y").to_euler()
        lens.sensor_width = pose["sensor_mm"]
        lens.clip_start = pose["near_m"]
        lens.clip_end = pose["far_m"]
        lens.lens = pose["lens_mm"]
        lens.dof.use_dof = True
        lens.dof.focus_distance = pose["focus_m"]
        lens.dof.aperture_fstop = pose["f_stop"]
    bpy.context.view_layer.update()
