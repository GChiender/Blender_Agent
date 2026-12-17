"""Visualise the upper finite-element faces only. Numerical arrays remain in base.npz."""
import bpy, numpy as np, os
from pathlib import Path
if not bpy.app.background: raise RuntimeError('请在独立的 Blender 后台运行')
p=Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.engine='CYCLES';s.cycles.samples=4;s.cycles.use_denoising=False
s.render.resolution_x=1600;s.render.resolution_y=1000;s.render.resolution_percentage=100
s.view_settings.view_transform='Standard'
s.unit_settings.system='METRIC';s.unit_settings.length_unit='MILLIMETERS'
s.world=bpy.data.worlds.new('米白底');s.world.use_nodes=True
s.world.node_tree.nodes['Background'].inputs[0].default_value=(.945,.955,.925,1.)
s.frame_start=1;s.frame_end=3
s.name='100 N · 有限元顶面结果'
for k,l in enumerate(('原始形状','位移实值','位移放大 1500 倍'),1):s.timeline_markers.new(l,frame=k)
s.render.filepath='//视图/'
mats={}
def matter(attr):
    if attr in mats:return mats[attr]
    m=bpy.data.materials.new('结果色标' if attr else '墨色');m.use_nodes=True
    n=m.node_tree.nodes;n.clear()
    link=m.node_tree.links.new
    e=n.new('ShaderNodeEmission'); e.location=(0,0)
    if attr:
        a=n.new('ShaderNodeAttribute');a.attribute_name='display_linear';a.location=(-300,0)
        link(a.outputs[0],e.inputs[0])
    else:e.inputs[0].default_value=(.007,.026,.039,1)
    o=n.new('ShaderNodeOutputMaterial');o.location=(220,0)
    link(e.outputs[0],o.inputs[0]);mats[attr]=m
    return m
def surface(label,X,Q,rgb,domain,x):
    g=bpy.data.meshes.new(label)
    g.from_pydata((X*.001).tolist(),[],Q.tolist());g.update()
    obj=bpy.data.objects.new(label,g);s.collection.objects.link(obj);obj.location.x=x*.001
    attr=g.color_attributes.new(name='display_linear',domain=domain,type='FLOAT_COLOR')
    attr.data.foreach_set('color',np.c_[rgb,np.ones(len(rgb))].astype('f').ravel())
    g.color_attributes.active_color=attr
    g.materials.append(matter(True))
    return obj
font=bpy.data.fonts.load(os.environ.get('CU_CJK_FONT','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'))
def label(txt,x,y,size):
    data=bpy.data.curves.new(txt,'FONT');data.font=font;data.align_x='CENTER';data.align_y='CENTER'
    data.body=txt;data.size=size*.00187;data.resolution_u=4
    obj=bpy.data.objects.new(txt,data);s.collection.objects.link(obj);obj.location=(x*.001,y*.001,0)
    obj.data.materials.append(matter(False))
    bpy.context.view_layer.objects.active=obj;obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.select_all(action='DESELECT')
def bar(x,key,maxtext):
    vals=colors[key];n=len(vals)
    x0=np.linspace(-37,37,n+1)
    pts=np.c_[np.tile(x0,2),np.repeat([-57.8,-54.8],n+1),np.zeros(2*n+2)]
    i=np.arange(n);cells=np.c_[i,i+1,i+n+2,i+n+1]
    surface('色标 · '+key,pts,cells,vals,'FACE',x)
    label('0',x-41,-56.3,3.9);label(maxtext,x+44,-56.3,3.9)
data=np.load(p/'base.npz'); colors=np.load(p/'colors.npz')
q=data['top_quad'];N=len(data['top_xy'])
X=data['nodes_mm'][-N:];U=data['disp_mm'][-N:]
vm=data['vm_center_MPa'][-len(q):]
for i,(name,x,code,attr,scalar,dom) in enumerate([
        ('向下位移 / µm',-57.,'disp','down_um',-U[:,2]*1000,'POINT'),
        ('顶层等效应力 / MPa',57.,'stress','vm_center_MPa',vm,'FACE')]):
    coin=surface(name,X,q,colors[code],dom,x)
    coin.data.attributes.new(attr,'FLOAT',dom).data.foreach_set('value',scalar.astype('f'))
    coin.data.attributes.new('displacement_mm','FLOAT_VECTOR','POINT').data.foreach_set('vector',U.astype('f').ravel())
    coin.shape_key_add(name='未变形');k=coin.shape_key_add(name='位移 ×1500 · 展示倍率')
    k.data.foreach_set('co',((X+1500*U)*.001).astype('f').ravel())
    for frame,v in enumerate([0,1/1500,1],1):
        k.value=v;k.keyframe_insert(data_path='value',frame=frame)
    label(name,x,55,5.4);bar(x,'db' if i==0 else 'sb','1.12' if i==0 else '2.0')
label('日轮纹铜章   /   100 N 中心压载     ·     未减薄基准',0,66.5,6.4)
label('仅显示顶面   |   第 1 帧 原形     第 2 帧 实际位移     第 3 帧 位移放大 1500 倍    |    色标数值保持不变',0,-67,4.0)
cam=bpy.data.objects.new('正视',bpy.data.cameras.new('平行投影'));s.collection.objects.link(cam)
cam.data.type='ORTHO';cam.data.ortho_scale=.241;cam.data.clip_start=.001;cam.location.z=.30
s.camera=cam;s.frame_set(1)
# Labels have already been converted to meshes. Remove the font reference.
for unused in list(bpy.data.curves):
    if not unused.users: bpy.data.curves.remove(unused)
font.filepath='//NotoSansCJK-Regular.ttc'
bpy.data.fonts.remove(font, do_unlink=True)
for screen in bpy.data.screens:
    for a in screen.areas:
        if a.type=='VIEW_3D':
            v=a.spaces.active;v.overlay.show_overlays=False;v.clip_start=.001;v.region_3d.view_distance=.25
            v.region_3d.view_perspective='CAMERA';v.shading.light='FLAT';v.shading.color_type='VERTEX'
            v.shading.background_type='WORLD'
bpy.context.preferences.filepaths.save_version=0
if s.sequence_editor is not None: s.sequence_editor_clear()
target=Path(os.environ.get('CU_VIEW_DIR',str(p.parent)))
bpy.ops.wm.save_as_mainfile(filepath=str(target/'力学结果.blend'),compress=True,relative_remap=False)
