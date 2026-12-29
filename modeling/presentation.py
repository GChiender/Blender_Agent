"""Prepare a portable default workspace before saving a presentation copy."""

import bpy


def prepare_workspace(scene, origin, scale):
    # Overwrite the whole old path before shortening it. A trailing part
    # of Blender's fixed-length directory buffer can otherwise persist.
    for screen in bpy.data.screens:
        for area in screen.areas:
            for pane in area.spaces:
                if pane.type == "FILE_BROWSER" and pane.browse_mode == "FILES" and pane.params:
                    pane.params.directory = b"/" * max(2, len(pane.params.directory))
                    pane.params.directory = b"//"
            if area.type == "VIEW_3D":
                view = area.spaces.active
                view.clip_start = 0.00001
                view.overlay.show_floor = view.overlay.show_axis_x = view.overlay.show_axis_y = False
                view.shading.color_type = "MATERIAL"
                view.region_3d.view_distance = 1.55 * scale
                view.region_3d.view_location = origin
                view.region_3d.view_rotation = scene.camera.rotation_euler.to_quaternion()
                view.region_3d.view_perspective = "ORTHO"
