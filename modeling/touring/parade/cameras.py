"""Add native inspection cameras. Change only the T10 setup that moved with the speaker."""

import bpy
from mathutils import Vector


def install(poses):
    group = bpy.data.collections["41   •   Daylight cameras"]
    for role, v in poses.items():
        name = v["name"]
        if name.startswith("T"):
            c = bpy.context.scene.objects[name]
            if role != "speaker":
                if (Vector(v["position"]) - c.location).length > 1e-5:
                    raise ValueError("Unexpected camera location " + name)
                continue
            if not c.location.x < 0.5:
                raise ValueError("Speaker camera already moved")
        else:
            if name in bpy.data.objects:
                raise ValueError("Duplicate camera " + name)
            c = bpy.data.objects.new(name, bpy.data.cameras.new(name))
            group.objects.link(c)
        c.location = v["position"]
        c.rotation_euler = (Vector(v["aim"]) - c.location).to_track_quat("-Z", "Y").to_euler()
        d = c.data
        d.lens = v["lens_mm"]
        d.shift_x, d.shift_y = v["shift"]
        d.clip_start = 0.008
        d.clip_end = 250
        d.sensor_fit = "AUTO"
        d.sensor_width = 36
        d.display_size = 0.064
        d.dof.use_dof = True
        d.dof.focus_distance = v["focus_m"]
        d.dof.aperture_fstop = v["f_stop"]
        d.dof.aperture_blades = 9
    bpy.context.view_layer.update()
