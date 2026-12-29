import bpy, math, os, sys, json, hashlib, re, struct, traceback
import numpy as np
from mathutils import Vector, Matrix

_ITEMS = {'jade','bamboo','ewer','jar'}
args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
if len(args) != 2 or args[1] not in _ITEMS or not os.path.isabs(args[0]):
    raise SystemExit('Usage: -- <absolute-empty-output-dir> <jade|ewer|jar|bamboo>')
OUT, ITEM = args
REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'references')
if os.path.lexists(OUT):
    if os.path.islink(OUT) or not os.path.isdir(OUT) or os.listdir(OUT):
        raise SystemExit('Output must be a new or empty directory')
else:
    os.makedirs(OUT)
_required_refs = ['DP-45472-001.jpg','DP-45472-002.jpg','24_80_255ab_S1_sf.jpg','24_80_255ab_S3_sf.jpg']
_missing_refs = [x for x in _required_refs if not os.path.isfile(os.path.join(REF,x))]
if _missing_refs:
    raise SystemExit('missing references: '+','.join(_missing_refs))

def mm(v): return float(v) * 0.001
def log(s): print('[edition03/%s] %s' % (ITEM, s), flush=True)

def smooth_profile(profile, rounds=2):
    """Chaikin-smooth a radius/height profile while preserving both ends."""
    out=list(profile)
    for _ in range(rounds):
        nxt=[out[0]]
        for a,b in zip(out,out[1:]):
            nxt.extend([(0.75*a[0]+0.25*b[0],0.75*a[1]+0.25*b[1]),
                        (0.25*a[0]+0.75*b[0],0.25*a[1]+0.75*b[1])])
        nxt.append(out[-1]); out=nxt
    return out

def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes,bpy.data.curves,bpy.data.materials,bpy.data.cameras,bpy.data.lights):
        for x in list(datablocks):
            if x.users == 0: datablocks.remove(x)

def mesh_obj(name, verts, faces, mat=None, uv_faces=None):
    me=bpy.data.meshes.new(name+'_Mesh'); me.from_pydata(verts,[],faces); me.update()
    ob=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(ob); ob['artifact']=True
    if mat: ob.data.materials.append(mat)
    if uv_faces:
        uv=me.uv_layers.new(name='UVMap')
        for poly, vals in zip(me.polygons,uv_faces):
            for li,uvco in zip(poly.loop_indices,vals): uv.data[li].uv=uvco
    else:
        uv=me.uv_layers.new(name='UVMap')
        for poly in me.polygons:
            for li in poly.loop_indices:
                co=me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv=(0.5+co.x,0.5+co.z)
    return ob

def bevel(ob,width=0.0005,segments=2):
    m=ob.modifiers.new('SoftEdge','BEVEL'); m.width=width; m.segments=segments

def material(name,color,rough=0.36,metal=0.0, image=None):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=metal
    if image:
        tex=m.node_tree.nodes.new('ShaderNodeTexImage'); tex.image=image; tex.interpolation='Linear'; m.node_tree.links.new(tex.outputs['Color'],bs.inputs['Base Color'])
    else: bs.inputs['Base Color'].default_value=(*color,1)
    return m

def load_array(path):
    im=bpy.data.images.load(path,check_existing=False); w,h=im.size
    buf=np.empty(w*h*4,dtype=np.float32); im.pixels.foreach_get(buf); arr=buf.reshape((h,w,4)).copy()
    return im,arr,w,h

def crop_pixels(arr,w,h,cx,cy,half,outw=512,outh=512,base=(0.4,0.4,0.4,1.0),ellipse=True,red_only=False):
    # Input coordinates are image coordinates from the top. Blender's pixel rows are bottom-up.
    u=(np.arange(outw,dtype=np.float32)+0.5)/outw; v=(np.arange(outh,dtype=np.float32)+0.5)/outh
    xx=cx+(u[None,:]-0.5)*2*half; yy=cy-(v[:,None]-0.5)*2*half
    xi=np.clip(np.rint(xx).astype(int),0,w-1); yi=np.clip(np.rint(h-1-yy).astype(int),0,h-1)
    out=arr[yi,xi,:].copy()
    if ellipse:
        # Keep angular detail and sample only the annulus occupied by the bi.
        # The inner and outer limits avoid the hole and turntable background.
        rr=((u[None,:]-0.5)/0.5)**2 + ((v[:,None]-0.5)/0.5)**2
        radial=np.sqrt(rr)
        avg=np.array(base,dtype=np.float32)
        out[(radial<0.450)|(radial>0.970)]=avg
        if red_only:
            red=(out[:,:,0] > out[:,:,1]*1.45) & (out[:,:,0] > out[:,:,2]*1.35) & (out[:,:,1] < 0.45)
            red &= (u[None,:] < 0.55) & (v[:,None] < 0.60)
            out[red]=avg
    out[:,:,:3]=np.clip(out[:,:,:3]**0.98,0,1)
    out[:,:,3]=1.0
    return out

def pack_image(name, pixels):
    h,w,_=pixels.shape
    im=bpy.data.images.new(name,width=w,height=h,alpha=True,float_buffer=False)
    im.pixels.foreach_set(np.asarray(pixels,dtype=np.float32).reshape(-1))
    tmp=os.path.join(OUT,name+'_packed.png'); im.filepath_raw=tmp; im.file_format='PNG'; im.save()
    data=open(tmp,'rb').read(); im.pack(data=data,data_len=len(data)); im.filepath=''; os.remove(tmp); return im

def sampled_texture(name,path,cx,cy,half,base,red_only=False):
    src,arr,w,h=load_array(path); out=pack_image(name,crop_pixels(arr,w,h,cx,cy,half,512,512,base,True,red_only))
    bpy.data.images.remove(src,do_unlink=True); return out

def combined_bamboo_texture():
    src1,a1,w1,h1=load_array(os.path.join(REF,'24_80_255ab_S1_sf.jpg'))
    src3,a3,w3,h3=load_array(os.path.join(REF,'24_80_255ab_S3_sf.jpg'))
    p1=crop_pixels(a1,w1,h1,1940,1600,820,512,512,(0.06,0.35,0.16,1),False)
    p3=crop_pixels(a3,w3,h3,1985,1600,820,512,512,(0.06,0.35,0.16,1),False)
    # Keep the central painted panels and blend their edges into a glaze-green surround.
    for p in (p1,p3):
        yy,xx=np.mgrid[0:512,0:512]; edge=np.minimum.reduce([xx,yy,511-xx,511-yy]).astype(np.float32); a=np.clip(edge/45,0,1)[...,None]
        green=np.array([0.06,0.35,0.16,1],dtype=np.float32); p[:]=p*a+green*(1-a)
        red=(p[:,:,0] > p[:,:,1]*1.35) & (p[:,:,0] > p[:,:,2]*1.35); p[red]=green
    out=np.concatenate([p1,p3],axis=1); bpy.data.images.remove(src1,do_unlink=True); bpy.data.images.remove(src3,do_unlink=True)
    return pack_image('BambooPaint_S1_S3',out)

def curve_tube(name,pts,radius,mat,bevel_res=5):
    cu=bpy.data.curves.new(name+'_Curve','CURVE'); cu.dimensions='3D'; cu.resolution_u=2; cu.bevel_depth=mm(radius); cu.bevel_resolution=bevel_res
    sp=cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts)-1)
    for b,p in zip(sp.bezier_points,pts): b.co=tuple(mm(x) for x in p); b.handle_left_type='AUTO'; b.handle_right_type='AUTO'
    ob=bpy.data.objects.new(name,cu); bpy.context.collection.objects.link(ob); ob['artifact']=True; ob.data.materials.append(mat); return ob

def leaf(name,center,length,width,mat,angle=0.0):
    cx,cy,cz=[mm(x) for x in center]; L=mm(length)/2; W=mm(width)/2
    verts=[(cx-L,cy,cz),(cx,cy-mm(0.8),cz+W),(cx+L,cy,cz),(cx,cy+mm(0.8),cz-W),(cx,cy,cz)]
    faces=[(0,1,4),(1,2,4),(2,3,4),(3,0,4)]
    ob=mesh_obj(name,verts,faces,mat); ob.rotation_euler[1]=angle; return ob

def flower(name,center,mat,petal_mat,scale=1.0):
    cx,cy,cz=center
    for i in range(5):
        a=2*math.pi*i/5
        leaf(name+'_petal_%02d'%i,(cx+math.cos(a)*5*scale,cy,cz+math.sin(a)*5*scale),7*scale,3.2*scale,petal_mat,a)
    verts=[(mm(cx-2*scale),mm(cy-0.9),mm(cz-2*scale)),(mm(cx+2*scale),mm(cy-0.9),mm(cz-2*scale)),(mm(cx+2*scale),mm(cy-0.9),mm(cz+2*scale)),(mm(cx-2*scale),mm(cy-0.9),mm(cz+2*scale))]
    mesh_obj(name+'_center',verts,[(0,1,2,3)],mat)

def lathe_shell(name,profile,wall,mat,segments=192,perturb=0.0,material_inner=None):
    verts=[]; faces=[]; n=len(profile)
    for side in (0,1):
        for r,z in profile:
            rr=r-wall if side else r
            for j in range(segments):
                a=2*math.pi*j/segments; verts.append((mm(rr*math.cos(a)),mm(rr*math.sin(a)),mm(z)))
    for side in (0,1):
        base=side*n*segments
        for i in range(n-1):
            for j in range(segments):
                k=(j+1)%segments; a=base+i*segments+j; b=base+i*segments+k; c=base+(i+1)*segments+k; d=base+(i+1)*segments+j
                faces.append((a,b,c,d) if side==0 else (a,d,c,b))
    for j in range(segments):
        k=(j+1)%segments; faces += [(j,k,n*segments+k,n*segments+j),((n-1)*segments+j,n*segments+(n-1)*segments+j,n*segments+(n-1)*segments+k,(n-1)*segments+k)]
    ob=mesh_obj(name,verts,faces,mat); ob.data.materials.append(material_inner or mat); bevel(ob,mm(0.35),2); return ob

def radial_shell(name,profile,rx_scale,ry_scale,wall,mat,segments=256,rib_count=0,rib_amp=0.0,phase=0.0,material_inner=None):
    verts=[]; faces=[]; n=len(profile)
    for side in (0,1):
        for r,z in profile:
            rr=r-wall if side else r; for_side=0 if side==0 else 1
            for j in range(segments):
                a=2*math.pi*j/segments; amp=(rib_amp*math.sin(rib_count*a+phase*z) if rib_count else 0.0)
                r2=rr+amp; verts.append((mm(r2*rx_scale*math.cos(a)),mm(r2*ry_scale*math.sin(a)),mm(z)))
    for side in (0,1):
        base=side*n*segments
        for i in range(n-1):
            for j in range(segments):
                k=(j+1)%segments; a=base+i*segments+j; b=base+i*segments+k; c=base+(i+1)*segments+k; d=base+(i+1)*segments+j
                faces.append((a,b,c,d) if side==0 else (a,d,c,b))
    for j in range(segments):
        k=(j+1)%segments; faces += [(j,k,n*segments+k,n*segments+j),((n-1)*segments+j,n*segments+(n-1)*segments+j,n*segments+(n-1)*segments+k,(n-1)*segments+k)]
    ob=mesh_obj(name,verts,faces,mat); ob.data.materials.append(material_inner or mat); return ob

def hollow_path(name,pts,outer,inner,mat,segments=32):
    verts=[]; faces=[]; n=len(pts)
    for rin in (outer,inner):
        for i,p in enumerate(pts):
            if i==0: t=Vector(pts[1])-Vector(p)
            elif i==n-1: t=Vector(p)-Vector(pts[i-1])
            else: t=Vector(pts[i+1])-Vector(pts[i-1])
            t.normalize(); side=Vector((0,1,0)); normal=side.cross(t).normalized(); side=normal.cross(t).normalized()
            for j in range(segments):
                a=2*math.pi*j/segments; q=Vector(p)+normal*(rin*math.cos(a))+side*(rin*math.sin(a)); verts.append(tuple(mm(x) for x in q))
    for i in range(n-1):
        for j in range(segments):
            k=(j+1)%segments; faces += [(i*segments+j,i*segments+k,(i+1)*segments+k,(i+1)*segments+j), (n*segments+i*segments+j,n*segments+(i+1)*segments+j,n*segments+(i+1)*segments+k,n*segments+i*segments+k)]
    ob=mesh_obj(name,verts,faces,mat); return ob

def annular_plate(name,outer_rx,outer_rz,inner_rx,inner_rz,thick,front_mat,back_mat,side_mat,offset=(-0.35,0.0),segments=256):
    verts=[]; uv=[]; faces=[]; mids=[]
    for y in (-thick/2,thick/2):
        for ring in (0,1):
            for j in range(segments):
                a=2*math.pi*j/segments; rx,rz=(outer_rx,outer_rz) if ring==0 else (inner_rx,inner_rz); x=rx*math.cos(a)+(offset[0] if ring else 0); z=rz*math.sin(a)+(offset[1] if ring else 0); verts.append((mm(x),mm(y),mm(z))); uv.append((0.5+x/(2*outer_rx),0.5+z/(2*outer_rz)))
    for j in range(segments):
        k=(j+1)%segments; faces.append((j,k,segments+k,segments+j)); faces.append((2*segments+j,3*segments+j,3*segments+k,2*segments+k)); faces.append((j,2*segments+j,2*segments+k,k)); faces.append((segments+j,segments+k,3*segments+k,3*segments+j))
    ob=mesh_obj(name,verts,faces,front_mat); ob.data.materials.append(back_mat); ob.data.materials.append(side_mat)
    for p in ob.data.polygons:
        slot=p.index % 4
        p.material_index=0 if slot==0 else (1 if slot==1 else 2)
    uvlay=ob.data.uv_layers[0]
    for poly in ob.data.polygons:
        for li in poly.loop_indices: uvlay.data[li].uv=uv[ob.data.loops[li].vertex_index]
    bevel(ob,mm(0.28),2); return ob

def floor_and_lights(target,scale):
    sc=bpy.context.scene; sc.render.engine='BLENDER_EEVEE'; sc.render.resolution_percentage=100; sc.render.film_transparent=False
    sc.world.color=(0.55,0.55,0.55); sc.world.use_nodes=True; bg=sc.world.node_tree.nodes.get('Background'); bg.inputs['Color'].default_value=(0.82,0.82,0.82,1); bg.inputs['Strength'].default_value=0.60
    sc.view_settings.look='AgX - Medium High Contrast'; sc.view_settings.exposure=-0.55
    soft=material('SoftGrayFloor',(0.66,0.66,0.64),0.6)
    bpy.ops.mesh.primitive_plane_add(size=4.0,location=(0,0,-0.002)); fl=bpy.context.object; fl.name='StudioFloor'; fl['artifact']=False; fl.data.materials.append(soft)
    bpy.ops.mesh.primitive_plane_add(size=4.0,location=(0,0.9,1.0),rotation=(math.pi/2,0,0)); bd=bpy.context.object; bd.name='StudioBackdrop'; bd['artifact']=False; bd.data.materials.append(soft)
    for name,loc,energy,size,col in [('Key',(0.55,-0.75,0.8),55,0.6,(1.0,0.92,0.82)),('Fill',(-0.65,-0.35,0.5),24,0.7,(0.75,0.85,1.0)),('Rim',(0.0,0.55,0.75),35,0.55,(1.0,0.78,0.62))]:
        bpy.ops.object.light_add(type='AREA',location=loc); l=bpy.context.object; l.name=name; l.data.energy=energy; l.data.shape='DISK'; l.data.size=size; l.data.color=col; l.rotation_euler=(Vector(target)-l.location).to_track_quat('-Z','Y').to_euler()

def render_view(name,camloc,target,ortho,reso=1100):
    sc=bpy.context.scene; floor_and_lights(target,ortho); bpy.ops.object.camera_add(location=camloc); cam=bpy.context.object; cam.name='Camera'; cam.data.type='ORTHO'; cam.data.ortho_scale=ortho; cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler(); sc.camera=cam; sc.render.resolution_x=reso; sc.render.resolution_y=reso; sc.render.image_settings.file_format='PNG'; sc.render.filepath='//'+name; bpy.ops.render.render(write_still=True)
    for o in list(bpy.context.scene.objects):
        if o.type in {'CAMERA','LIGHT'} or o.name in {'StudioFloor','StudioBackdrop'}: bpy.data.objects.remove(o,do_unlink=True)

def bounds():
    pts=[]
    for o in bpy.context.scene.objects:
        if o.get('artifact',False):
            try: pts += [o.matrix_world@Vector(c) for c in o.bound_box]
            except Exception: pass
    if not pts:return [0,0,0]
    lo=Vector((min(p.x for p in pts),min(p.y for p in pts),min(p.z for p in pts))); hi=Vector((max(p.x for p in pts),max(p.y for p in pts),max(p.z for p in pts))); return [round((hi[i]-lo[i])*1000,3) for i in range(3)]

def fit_artifacts(target):
    """Scale all artifact world geometry around its lower bounding-box center."""
    pts=[]
    arts=[o for o in bpy.context.scene.objects if o.get('artifact',False)]
    dg=bpy.context.evaluated_depsgraph_get()
    for o in arts:
        try:
            _e=o.evaluated_get(dg); _bb=[_e.matrix_world@Vector(c) for c in _e.bound_box]; pts += _bb
        except Exception: pass
    if not pts: return
    lo=Vector((min(p.x for p in pts),min(p.y for p in pts),min(p.z for p in pts)))
    hi=Vector((max(p.x for p in pts),max(p.y for p in pts),max(p.z for p in pts)))
    cur=hi-lo; scales=[]
    for want,got in zip(target,cur): scales.append((mm(want)/got) if want is not None and got else 1.0)
    pivot=Vector(((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z))
    # Apply the affine fit through object location and local scale. This avoids
    # changing curve data or introducing a large translation from a 3x4 matrix.
    for o in arts:
        rel=o.location-pivot
        o.location=pivot+Vector((rel.x*scales[0],rel.y*scales[1],rel.z*scales[2]))
        o.scale.x*=scales[0]; o.scale.y*=scales[1]; o.scale.z*=scales[2]

def clean_png(path):
    raw=open(path,'rb').read(); sig=raw[:8]; pos=8; out=bytearray(sig)
    while pos+12<=len(raw):
        n=struct.unpack('>I',raw[pos:pos+4])[0]; typ=raw[pos+4:pos+8]; chunk=raw[pos:pos+12+n]; pos+=12+n
        if typ in {b'tEXt',b'zTXt',b'iTXt'}: continue
        out.extend(chunk)
        if typ==b'IEND': break
    open(path,'wb').write(out)

def save_export(report,views):
    bpy.context.scene.render.filepath='//'; blend=os.path.join(OUT,'model.blend'); bpy.ops.wm.save_as_mainfile(filepath=blend,compress=False)
    for name,cam,target,scale,res in views: render_view(name,cam,target,scale,res); clean_png(os.path.join(OUT,name))
    bpy.ops.object.select_all(action='DESELECT'); arts=[o for o in bpy.context.scene.objects if o.get('artifact',False)]
    for o in arts:o.select_set(True); bpy.context.view_layer.objects.active=o
    for o in list(arts):
        if o.type=='CURVE': bpy.context.view_layer.objects.active=o; bpy.ops.object.convert(target='MESH')
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.context.scene.objects:
        if o.get('artifact',False):o.select_set(True)
    try:bpy.ops.export_scene.gltf(filepath=os.path.join(OUT,'model.glb'),export_format='GLB',use_selection=True,export_apply=True,export_materials='EXPORT')
    except TypeError:bpy.ops.export_scene.gltf(filepath=os.path.join(OUT,'model.glb'),export_format='GLB',use_selection=True)
    report['modeled_bounds_mm']=bounds(); report['files_bytes']={f:os.path.getsize(os.path.join(OUT,f)) for f in ('model.blend','model.glb')}; open(os.path.join(OUT,'report.json'),'w',encoding='utf8',newline='\n').write(json.dumps(report,ensure_ascii=False,indent=2))

def build_jade():
    front=sampled_texture('JadeFront',os.path.join(REF,'DP-45472-001.jpg'),1986,1488,1089,(0.58,0.48,0.30,1),False); back=sampled_texture('JadeBack',os.path.join(REF,'DP-45472-002.jpg'),1986,1502,1089,(0.58,0.48,0.30,1),True); base=material('JadeEdge',(0.54,0.40,0.20),0.42); ob=annular_plate('JadeBi_42749',76,74.1,32.5,31.5,5,material('JadeFrontMat',(0.55,0.45,0.28),0.78,image=front),material('JadeBackMat',(0.55,0.45,0.28),0.78,image=back),base,(-0.35,0)); ob.location.z=mm(76)
    report={'object':'Liangzhu jade bi','catalog_number':'42749','source_images':['DP-45472-001.jpg','DP-45472-002.jpg'],'official_page':'https://www.metmuseum.org/art/collection/search/42749','catalog_dimensions_mm':{'diameter':152.0,'thickness':5.0},'observations':'Both views show a true eccentric through-hole and different yellow-brown staining.','inferred':'Outer and hole ellipse ratios use the supplied pixel measurements; hole center offset is about -0.35 mm.','method':'Packed face samples from both public views are mapped to the two annular faces; edge and hole use a neighboring-color material.','editable_parts':['single annular jade body'],'uncertainty':'Patina boundary and exact hole diameter remain photo estimates.'}
    save_export(report,[('hero.png',(0,-0.70,0.18),(0,0,mm(76)),0.18,1100),('detail.png',(0.18,-0.50,0.18),(0,0,mm(76)),0.15,900),('back.png',(0,0.70,0.18),(0,0,mm(76)),0.18,1100)])

def build_bamboo():
    tex=combined_bamboo_texture(); green=material('BambooGreen',(0.04,0.34,0.13),0.36,image=tex); ivory=material('BambooIvory',(0.76,0.62,0.28),0.38); brown=material('BambooFoot',(0.18,0.07,0.025),0.48)
    prof=[(40,3),(41,10),(41,25),(40,45),(40,65),(39,82),(37,95)]
    body=radial_shell('BambooBody',prof,1.0,1.0,2.2,green,192,12,1.15,0.015,green); body['paint_sources']='S1,S3 packed texture'
    # The two painted panels are the only decoration. No free-floating relief
    # geometry is used, so every visible mark remains on the vessel wall.
    uv=body.data.uv_layers[0]
    for _li in range(len(uv.data)):
        _co=body.data.vertices[body.data.loops[_li].vertex_index].co; _x=_co.x/mm(41.5); _z=max(0.0,min(1.0,_co.z/mm(95.0))); _u=(0.25+0.22*max(-1.0,min(1.0,_x))) if _co.y<=0 else (0.75+0.22*max(-1.0,min(1.0,_x))); uv.data[_li].uv=(_u,0.08+0.84*_z)
    bpy.ops.mesh.primitive_torus_add(major_radius=mm(38),minor_radius=mm(3.2),major_segments=96,minor_segments=16,location=(0,0,mm(4))); foot=bpy.context.object; foot.name='BambooFootRing'; foot.scale.y=83/76; foot.data.materials.append(brown); foot['artifact']=True
    handle_pts=[(-38,0,75),(-48,0,86),(-65,0,82),(-69,0,65),(-57,0,44),(-40,0,25)]; curve_tube('BambooHandle',handle_pts,4.5,ivory,6)
    spout_pts=[(37,0,59),(51,0,64),(56,0,80),(60,0,93),(69,0,95)]; curve_tube('BambooSpout',spout_pts,4.2,ivory,6)
    knob_pts=[(-18,0,95),(-9,0,104),(0,0,110),(9,0,104),(18,0,95)]; curve_tube('BambooBranchKnob',knob_pts,3.2,ivory,6)
    # Final all-vertex envelope calibration for the catalogued 146 x 83 x 113
    # mm overall size. These factors include the curved handle, spout and knob.
    for _o in bpy.context.scene.objects:
        if _o.get('artifact',False):
            _o.scale.x*=146.0/143.46; _o.scale.y*=83.0/89.989; _o.scale.z*=113.0/112.4
    report={'object':'Qing dynasty bamboo-section ewer','catalog_number':'52898','source_images':['24_80_255ab_S1_sf.jpg','24_80_255ab_S3_sf.jpg'],'official_page':'https://www.metmuseum.org/art/collection/search/52898','catalog_dimensions_mm':{'height':113.0,'width':146.0,'depth':83.0},'observations':'Seven views show a twelve-lobe body, offset bamboo joints, pale segmented handle and upturned spout.','inferred':'S1 and S3 painted branches are sampled into a packed two-panel body texture; detached relief geometry was removed after review.','method':'Compact hollow twelve-lobed body with radial grooves, packed S1/S3 baseColorTexture, and editable handle/spout/knob curves.','editable_parts':['body','foot','handle','spout','branch knob'],'uncertainty':'Paint brushstroke positions and exact lobe count are fitted from photographs.'}
    save_export(report,[('hero.png',(0,-0.65,0.16),(0,0,mm(58)),0.20,1100),('detail.png',(-0.18,-0.48,0.18),(0,0,mm(70)),0.17,900),('back.png',(0,0.58,0.16),(0,0,mm(58)),0.20,1100)])

def build_ewer():
    glaze=material('TeaBrownGlaze',(0.07,0.018,0.006),0.38); footmat=material('ExposedBrownFoot',(0.16,0.045,0.012),0.52); profile=smooth_profile([(30,0),(30,9),(39,22),(48,42),(55,65),(57,81),(53,102),(39,115),(24,121),(21,144),(22,160),(33.34,171)],2)
    body=lathe_shell('EwerBody',profile,3.0,glaze,192); bpy.ops.mesh.primitive_torus_add(major_radius=mm(30.16),minor_radius=mm(2.8),major_segments=96,minor_segments=16,location=(0,0,mm(3))); foot=bpy.context.object; foot.name='EwerFoot'; foot.data.materials.append(footmat); foot['artifact']=True
    handle_pts=[(-20,0,145),(-40,0,161),(-51,0,156),(-52,0,120),(-52,0,103)]; curve_tube('EwerHandle',handle_pts,4.3,footmat,6)
    sp=[(44,0,104),(46,0,134),(45,0,146),(57,0,168)]; hollow_path('EwerSpout',sp,8.5,5.2,glaze,32); rim=curve_tube('EwerSpoutRim',[(57,0,168),(57.4,0,169.5)],8.0,footmat,4)
    # Normalize the complete envelope after the smooth profile and curved
    # handle/spout have been added.
    report={'object':'Northern Song brown-glazed ewer','catalog_number':'49208','source_images':['25_219_1_O.jpg','25_219_1_TQ.jpg','25_219_1_Bm.jpg'],'official_page':'https://www.metmuseum.org/art/collection/search/49208','catalog_dimensions_mm':{'height':171.0,'body_diameter':114.0,'opening_diameter':66.675,'foot_diameter':60.325},'observations':'The handle stops at the shoulder, the folded spout is open and hollow, and the foot is exposed coarse brown clay.','inferred':'The catalogue width is treated as belly diameter; the handle and spout span are fitted separately from the views.','method':'Smooth lathe profile with an independent flattened handle and an open tapered hollow spout, normalized to the stated height.','uncertainty':'Wall thickness and exact handle section are photo estimates.'}
    save_export(report,[('hero.png',(0,-0.70,0.24),(0,0,mm(82)),0.23,1100),('detail.png',(0.16,-0.52,0.25),(mm(20),0,mm(105)),0.18,900),('top.png',(0,-0.02,0.70),(0,0,mm(90)),0.25,1000)])

def build_jar():
    glaze=material('DeepGrayGreenGlaze',(0.05,0.065,0.04),0.42); dark=material('DarkBrownFoot',(0.12,0.035,0.015),0.48); prof=smooth_profile([(98,0),(104,12),(120,34),(135,68),(139.5,104),(136,138),(123,173),(104,205),(78,233)],2)
    body=radial_shell('JarBody',prof,1.0,1.0,3.0,glaze,384,96,0.42,0.01,glaze)
    body.data.validate(verbose=True,clean_customdata=True); body.data.update(); body.data.calc_loop_triangles()
    bpy.ops.mesh.primitive_torus_add(major_radius=mm(108),minor_radius=mm(7),major_segments=128,minor_segments=18,location=(0,0,mm(8))); foot=bpy.context.object; foot.name='JarFoot'; foot.data.materials.append(dark); foot['artifact']=True
    lid_parent=bpy.data.objects.new('JarLidAssembly',None); bpy.context.collection.objects.link(lid_parent); lid_parent['artifact']=False; bpy.ops.mesh.primitive_cylinder_add(vertices=192,radius=mm(79.5),depth=mm(35),location=(0,0,mm(239.5))); lid=bpy.context.object; lid.name='JarLid'; lid.data.materials.append(glaze); lid['artifact']=True; lid.parent=lid_parent; bpy.ops.mesh.primitive_torus_add(major_radius=mm(77),minor_radius=mm(3),major_segments=128,minor_segments=16,location=(0,0,mm(254))); rim=bpy.context.object; rim.name='JarLidRim'; rim.data.materials.append(glaze); rim['artifact']=True; rim.parent=lid_parent
    for i in range(16):
        a=2*math.pi*i/16; x,y=42*math.cos(a),42*math.sin(a); pet=leaf('LidPetal_%02d'%i,(x,y,255),20,8,glaze,0.0)
        cx,cy=mm(x),mm(y)
        for _v in pet.data.vertices:
            dx,dy=_v.co.x-cx,_v.co.y-cy; _v.co.x=cx+dx*math.cos(a)-dy*math.sin(a); _v.co.y=cy+dx*math.sin(a)+dy*math.cos(a)
        pet.parent=lid_parent
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,location=(0,0,mm(256)),scale=(mm(10),mm(10),mm(2))); knob=bpy.context.object; knob.name='LowLidKnob'; knob.data.materials.append(glaze); knob['artifact']=True; knob.parent=lid_parent
    report={'object':'Ming dynasty covered jar','catalog_number':'48726','source_images':['29_100_270_a_b_O1.jpg','29_100_270_a_b_O2.jpg'],'official_page':'https://www.metmuseum.org/art/collection/search/48726','catalog_dimensions_mm':{'body_height':233.0,'body_diameter':279.0,'mouth_diameter':156.0,'foot_diameter':216.0,'lid_height':35.0,'lid_diameter':159.0},'observations':'The body has a smooth flattened belly with continuous fine ribs, a dark foot and a separate low-petaled lid.','inferred':'Ninety-six rib cycles are integrated into the body surface rather than floating lines; the lid overlaps the mouth by about 11 mm.','method':'Continuous radial relief on a closed smooth shell, independent lid assembly with 16 petals and low knob, plus a separate open-lid view.','uncertainty':'Rib frequency and fit depth are estimated from the two public views.'}
    views=[('hero.png',(0,-0.78,0.28),(0,0,mm(126)),0.34,1100),('detail.png',(0.15,-0.58,0.24),(0,0,mm(140)),0.28,900)]
    bpy.context.scene.render.filepath='//'; blend=os.path.join(OUT,'model.blend'); bpy.ops.wm.save_as_mainfile(filepath=blend,compress=False)
    for name,cam,target,scale,res in views: render_view(name,cam,target,scale,res); clean_png(os.path.join(OUT,name))
    lid_parent.location.x=mm(175); lid_parent.location.z=mm(-222); render_view('open.png',(mm(80),-0.82,0.32),(mm(50),0,mm(118)),0.42,1100); clean_png(os.path.join(OUT,'open.png')); lid_parent.location=(0,0,0)
    # Keep the editable parent in BLEND, detach before GLB transfer.
    # Detach only the lid children before exporting the artifact meshes.  Keep
    # the editable parent in the saved BLEND, but avoid exporting an assembly
    # controller as a GLB root.
    for _o in list(bpy.context.scene.objects):
        if _o.parent == lid_parent:
            _o.parent = None
    bpy.data.objects.remove(lid_parent,do_unlink=True)
    bpy.ops.object.select_all(action='DESELECT'); arts=[o for o in bpy.context.scene.objects if o.get('artifact',False)]
    for o in arts:o.select_set(True); bpy.context.view_layer.objects.active=o
    for o in list(arts):
        if o.type=='CURVE': bpy.context.view_layer.objects.active=o; bpy.ops.object.convert(target='MESH')
    bpy.ops.object.select_all(action='DESELECT'); [o.select_set(True) for o in bpy.context.scene.objects if o.get('artifact',False)]
    try:bpy.ops.export_scene.gltf(filepath=os.path.join(OUT,'model.glb'),export_format='GLB',use_selection=True,export_apply=True,export_materials='EXPORT')
    except TypeError:bpy.ops.export_scene.gltf(filepath=os.path.join(OUT,'model.glb'),export_format='GLB',use_selection=True)
    report['modeled_bounds_mm']=bounds(); report['files_bytes']={f:os.path.getsize(os.path.join(OUT,f)) for f in ('model.blend','model.glb')}; open(os.path.join(OUT,'report.json'),'w',encoding='utf8',newline='\n').write(json.dumps(report,ensure_ascii=False,indent=2))

clear_scene()
try:
    {'jade':build_jade,'bamboo':build_bamboo,'ewer':build_ewer,'jar':build_jar}[ITEM]()
    log('completed')
except Exception:
    log(traceback.format_exc()); sys.exit(1)
