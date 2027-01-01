"""Supplementary native cameras. Metres, 36 mm gate, manual focus."""

import bpy
from mathutils import Vector


def install(views):
    cameras = bpy.data.collections["41   •   Daylight cameras"]
    for pose in views.values():
        name = pose["name"]
        if name in bpy.data.objects:
            raise ValueError("Duplicate camera " + name)
        lens = bpy.data.cameras.new(name)
        obj = bpy.data.objects.new(name, lens)
        cameras.objects.link(obj)
        obj.location = pose["position"]
        axis = Vector(pose["aim"]) - obj.location
        obj.rotation_euler = axis.to_track_quat("-Z", "Y").to_euler()
        lens.sensor_width = 36.0
        lens.clip_start = 0.008
        lens.clip_end = 250.0
        lens.display_size = 0.07
        lens.lens = pose["lens_mm"]
        lens.dof.use_dof = True
        lens.dof.focus_distance = pose["focus_m"]
        lens.dof.aperture_fstop = pose["f_stop"]
        lens.dof.aperture_blades = 9
    bpy.context.view_layer.update()
