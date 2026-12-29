"""Render the same shots from the original and the new coin in Cycles."""
import bpy,sys
from pathlib import Path
assert bpy.app.background
out=Path(sys.argv[sys.argv.index('--')+1])
out.mkdir(exist_ok=False)
s=bpy.context.scene
s.render.use_persistent_data=True
s.render.resolution_percentage=int(sys.argv[-2])
s.cycles.samples=int(sys.argv[-1])
s.cycles.device='CPU'
for f in ((10,11,1,8,5,2) if s.frame_end==11 else (1,8,5,2)):
    s.frame_set(f)
    s.render.filepath=str(out/f'{f:02}.png')
    bpy.ops.render.render(write_still=True)
