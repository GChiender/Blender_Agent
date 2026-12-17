"""在 Blender 后台打开原铜章，从网格原始圈序提取高度，不动原件。"""
import bpy, hashlib,json,numpy as np
from pathlib import Path
base=Path(__file__).resolve().parent
src=Path(bpy.data.filepath)
m=bpy.data.objects['日轮纹铜章 · 一体铸纹'].data
xyz=np.empty((len(m.vertices),3),dtype=np.float32)
m.vertices.foreach_get('co',xyz.ravel())
xyh=xyz[:512*2304].reshape(512,2304,3)*1000
radius=49.12*np.arange(1,513)/512
r=np.hypot(xyh[:,:,0],xyh[:,:,1])
assert np.all(np.diff(r,axis=0)>0) and np.max(abs(r[:490]-radius[:490,None]))<.0001
assert np.allclose(xyh[200,0,:2],[radius[200],0])
h=np.stack([np.interp(radius,r[:,k],xyh[:,k,2]) for k in range(2304)],axis=1).astype('f')
np.savez_compressed(base/'surface.npz',z=h,r_mm=radius)
data={'source':src.name,'sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'blender':bpy.app.version_string,
      'samples':list(h.shape),'face_z_range_mm':[float(h.min()),float(h.max())],'units':'mm'}
(base/'surface.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
print(data)
