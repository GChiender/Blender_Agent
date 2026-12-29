"""An offline, non-destructive Blender 4.5 study for the 2001 chrysanthemum coin."""
from pathlib import Path
from math import cos,sin,radians,tau,sqrt,hypot
import sys,os,random
import bpy
from mathutils import Matrix,Vector

assert bpy.app.background
dest=Path(sys.argv[-1]).resolve()
if dest.exists() or dest.suffix!='.blend':
    raise ValueError('请选择未占用的新 .blend 文件名')
scene=bpy.context.scene
coin=scene.objects['菊花一元 · 2001']
assert len(coin.data.vertices)==3350482 and len(coin.data.materials)==3
scene.frame_set(1)
group=bpy.data.collections.new("05  贴面雨珠与单面反射")
scene.collection.children.link(group)
def meshobj(name,verts,faces,mat):
    m=bpy.data.meshes.new(name)
    m.from_pydata(verts,[],faces)
    m.update()
    assert not m.validate(verbose=True)
    m.materials.append(mat)
    o=bpy.data.objects.new(name,m)
    group.objects.link(o)
    return o

def key_visibility(o,views):
    for i in range(1,12):
        o.hide_render=o.hide_viewport=i not in views
        o.keyframe_insert('hide_render',frame=i)
        o.keyframe_insert('hide_viewport',frame=i)

# The original maps use R=roughness, G=metallic, B=microheight.
for mat in coin.data.materials:
    tree=mat.node_tree
    bs=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
    bump=next(n for n in tree.nodes if n.type=='BUMP')
    scale=tree.nodes.new('ShaderNodeMapRange')
    scale.label='镍区减弱 · 锈层保留'
    scale.location=(-430,-160)
    scale.clamp=True
    for i,v in enumerate((.10,.88,.71,.27),1):
        scale.inputs[i].default_value=v
    tree.links.new(bs.inputs['Metallic'].links[0].from_socket,scale.inputs[0])
    tree.links.new(scale.outputs[0],bump.inputs['Strength'])

# Vary the light rig as a unit only for the reverse views.
for ob in [o for o in scene.objects if o.type=='LIGHT' and o.data.type=='AREA']:
    origin=ob.matrix_world.copy()
    for f in range(1,10):
        ob.matrix_world=Matrix.Rotation(radians(19 if f in (2,4,7) else 0),4,'Z') @ origin
        for field in ('location','rotation_euler'):
            ob.keyframe_insert(data_path=field,frame=f)
    for fc in ob.animation_data.action.fcurves:
        for p in fc.keyframe_points:p.interpolation='CONSTANT'

# A low single-sided gradient card in the reflection path of the edge.
scene.frame_set(5)
scene.camera.data.dof.focus_distance=.03396
mat=bpy.data.materials.new('字口亮带 · 背面透明')
mat.use_nodes=True
mat.cycles.emission_sampling='NONE'
nodes=mat.node_tree.nodes
nodes.clear()
def node(typ,x,y):
    n=nodes.new('ShaderNode'+typ)
    n.location=x,y
    return n
tex=node('TexCoord',-1150,100)
sep=node('SeparateXYZ',-900,100)
ramp=node('ValToRGB',-670,100)
cr=ramp.color_ramp
cr.elements[0].color=(.02,.02,.02,1)
cr.elements[1].color=(.06,.06,.06,1)
for p,intensity in [(.19,.035),(.43,.42),(.62,1),(.72,.027),(.80,.025)]:
    cr.elements.new(p).color=(intensity,.99*intensity,.94*intensity,1)
em=node('Emission',-350,25)
em.inputs[1].default_value=4
geo=node('NewGeometry',-350,455)
mix=node('MixShader',-40,80)
trans=node('BsdfTransparent',-350,-150)
out=node('OutputMaterial',190,80)
for a,i,b,j in [(tex,'Generated',sep,0),(sep,'Y',ramp,0),(ramp,0,em,0),(geo,'Backfacing',mix,0),
                (em,0,mix,1),(trans,0,mix,2),(mix,0,out,0)]:
    mat.node_tree.links.new(a.outputs[i],b.inputs[j])
panel=meshobj("边铭专用 · 单面柔光卡",[(-.005,-.0029,0),(.005,-.0029,0),(.005,.0029,0),(-.005,.0029,0)],[(0,1,2,3)],mat)
panel.location=(-.0011,-.01665,.000015)
panel.visible_camera=panel.visible_diffuse=panel.visible_shadow=panel.visible_transmission=False
key_visibility(panel,{5})

# Work in the coin's local coordinates (millimetres). Evaluate BVH only on this mesh.
scene.frame_set(1)
surface=coin.evaluated_get(bpy.context.evaluated_depsgraph_get())
def level(x,y):
    ok,pt,normal,face=surface.ray_cast((x*.001,y*.001,.002),(0,0,-1))
    if not ok or normal.z<=0: raise ValueError('未命中币面')
    return pt.z*1000
seed=200112
rand=random.Random(seed)
verts,faces,seat,spots=[],[],[],[]
N=64
rings=13
def bead(x,y,r,aspect):
    if hypot(x,y)+r*1.07>11.35:return False
    if any(hypot(x-a,y-b)<1.12*(r+c) for a,b,c in spots):return False
    phase=rand.uniform(0,tau)
    h=r*aspect
    R=(r*r+h*h)/(2*h)
    center=level(x,y)
    footprint=[]
    for j in range(N):
        t=tau*j/N
        w=1+.028*sin(t*3+phase)+.015*cos(5*t-phase)
        dx,dy=r*w*cos(t),r*w*sin(t)*.956
        footprint.append((dx,dy,level(x+dx,y+dy)))
    heights=[p[2] for p in footprint]+[center]
    if max(heights)-min(heights)>.24*h:return False
    # Also sample INSIDE the contact ring. Avoid a letter emerging through the liquid.
    sample=[]
    for i in range(rings):
        q=1-i/rings
        for dx,dy,z0 in footprint:
            z=center+(z0-center)*q**4+sqrt(R*R-(q*r)**2)-(R-h)-.002*q**6
            px,py=x+dx*q,y+dy*q
            if i and level(px,py)>=z:
                return False
            sample.append((px*.001,py*.001,z*.001))
    # The chord between seated vertices can bridge a pit. Lower both ends only
    # on chords that fail the intermediate contact samples (63 points per edge).
    adjust=[0.0]*N
    for j in range(N):
        k=(j+1)%N
        for step in range(1,64):
            u=step/64
            px,py,pz=[a*(1-u)+b*u for a,b in zip(sample[j],sample[k])]
            gap=pz-level(px*1000,py*1000)*.001
            if gap>-.00000035:
                adjust[j]=max(adjust[j],gap+.00000045)
                adjust[k]=max(adjust[k],gap+.00000045)
    for j,amount in enumerate(adjust):
        sx,sy,sz=sample[j]
        sample[j]=sx,sy,sz-amount
    base=len(verts)
    seat.extend(range(base,base+N))
    # A slight overlap prevents bright hairline gaps, the foot follows the actual rim.
    for i in range(rings):
        for j in range(N):
            verts.append(sample[i*N+j])
            u=base+i*N+j
            v=base+i*N+(j+1)%N
            if i<rings-1:faces.append((u,v,v+N,u+N))
            else:faces.append((u,v,base+rings*N))
    verts.append((x*.001,y*.001,(center+h)*.001))
    bottom=len(verts)
    verts.append((x*.001,y*.001,(min(heights)-.009)*.001))
    for j in range(N):faces.append((base+(j+1)%N,base+j,bottom))
    spots.append((x,y,r))
    return True

# Steer clear of the main denomination, date, and lettering.
for x,y,r in [(-5.65,1.84,.81),(5.34,4.05,.55),(4.15,-5.55,.52),(-7.95,-4.55,.39),
              (-3.2,5.96,.31),(8.02,1.03,.36),(2.85,-3.75,.23),(-4.09,2.55,.265)]:
    bead(x,y,r,rand.uniform(.45,.59))
for x,y,r in list(spots):
    for j in range(5):
        a=rand.uniform(0,tau)
        d=r+rand.uniform(.19,1.48)
        bead(x+cos(a)*d,y+sin(a)*d,rand.uniform(.06,.187),rand.uniform(.38,.65))
assert spots
water=bpy.data.materials['残留雨滴 · 水'].copy()
water.name='冷凝珠 · 淡水'
glass=next(n for n in water.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
glass.inputs['Roughness'].default_value=.021
beads=meshobj('币面凝珠 · 球冠',verts,faces,water)
beads.parent=coin
beads['数量']=len(spots)
beads['种子']=seed
beads['建模假设']='沿币轴方向投影的近似球冠。接触圈基础压入 2 µm，跨坑弦段局部加深，未做流体计算。'
beads.vertex_groups.new(name='接触圈').add(seat,1,'REPLACE')
for p in beads.data.polygons:p.use_smooth=p.loop_total==4 or p.normal.z>0
key_visibility(beads,{1,3,8,9,10,11})
# Additional cameras are bound to separate still frames. Restore front and hide the window.
scene.frame_end=11
scene.frame_set(8)
coin.keyframe_insert('rotation_euler',frame=10)
for item in bpy.data.collections['04  旧窗 · 远景'].objects:
    item.hide_render=item.hide_viewport=True
    item.keyframe_insert('hide_render',frame=10)
    item.keyframe_insert('hide_viewport',frame=10)
for i,label,loc,target,lens,aperture in [
        (10,'字脚 · 水珠与锈点',(4,-17,7),(4.36,-5.44,1.77),84,126),
        (11,'镍面 · 水珠与划痕',(-8.4,-11,8),(-5.02,1.78,1.86),83,124)]:
    cam=bpy.data.objects.new(label,bpy.data.cameras.new(label))
    group.objects.link(cam)
    cam.location=Vector(loc)*.001
    d=Vector(target)*.001-cam.location
    cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler()
    cam.data.lens=lens
    cam.data.clip_start=.001
    cam.data.clip_end=2
    cam.data.dof.use_dof=True
    cam.data.dof.focus_distance=d.length
    cam.data.dof.aperture_fstop=aperture
    scene.timeline_markers.new(f'{i} · {label}',frame=i).camera=cam
scene.frame_set(1)
scene.render.filepath='//输出/'
scene['版本说明']='雨后复核 · 1 面值、2 菊花、5 边铭、8 锈斑、10 与 11 凝珠。工程独立保存，首版保留。'
print('BEADS',len(spots),[tuple(round(i,3) for i in v) for v in spots if v[2]>.22],flush=True)
stage=dest.with_name('.'+dest.stem+'.partial.blend')
if stage.exists():raise FileExistsError(stage)
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(stage),compress=True,relative_remap=False)
os.link(stage,dest)
stage.unlink()
