"""Runs in Blender only. The source scene is never saved."""
import hashlib
import json
import os
import sys
from pathlib import Path

import bpy

action = sys.argv[sys.argv.index("--")+1]
work = Path(os.environ["TMPDIR"])
bpy.context.preferences.filepaths.save_version = 0
bpy.context.preferences.filepaths.temporary_directory = str(work)
result = {"blender":bpy.app.version_string}

if action == "render":
    scene = bpy.context.scene
    if not scene.camera:
        raise RuntimeError("输入场景缺少活动相机")
    r = scene.render
    scale = min(768/r.resolution_x, 768/r.resolution_y)
    r.resolution_x, r.resolution_y = [max(4, 2*round(n*scale/2)) for n in (r.resolution_x, r.resolution_y)]
    r.resolution_percentage = 100
    r.use_border = r.use_compositing = r.use_sequencer = r.use_stamp = False
    r.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.cycles.max_bounces = 4
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.seed = 42
    scene.cycles.use_animated_seed = False
    for layer in scene.view_layers:
        layer.cycles.use_denoising = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.filepath = str(work/"source.png")
    bpy.ops.render.render(write_still=True)
    result.update(scene=scene.name,frame=scene.frame_current,camera=scene.camera.name,
        engine=r.engine,device=scene.cycles.device,samples=scene.cycles.samples,
        denoising=scene.cycles.use_denoising,size=[r.resolution_x,r.resolution_y])
elif action == "pack":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    image = bpy.data.images.load("returned.png",check_existing=False)
    image.name="ComfyUI · 本地回传"
    image.use_fake_user=True
    image.pack()
    image.filepath="//returned.png"
    area=max(bpy.data.screens["Layout"].areas,key=lambda a:a.width*a.height)
    area.type="IMAGE_EDITOR"
    area.spaces.active.image=image
    bpy.context.scene.name="独立预览 · ComfyUI"
    bpy.ops.wm.save_as_mainfile(filepath=str(work/"preview.blend"),compress=True,relative_remap=False)
elif action == "readback":
    if (work/"returned.png").exists():
        raise RuntimeError("回读前须移走外部 PNG")
    image=bpy.data.images["ComfyUI · 本地回传"]
    if not image.packed_file:
        raise RuntimeError("图像未打包")
    displayed=any(a.type=="IMAGE_EDITOR" and a.spaces.active.image==image for a in bpy.data.screens["Layout"].areas)
    result.update(packed_sha256=hashlib.sha256(image.packed_file.data).hexdigest(),
        size=list(image.size),reopened_without_png=True,image_editor=displayed,
        scene_objects=len(bpy.context.scene.objects),image=image.name)
else:
    raise ValueError(action)
print("BLENDER_CHECK "+json.dumps(result,ensure_ascii=False),flush=True)
