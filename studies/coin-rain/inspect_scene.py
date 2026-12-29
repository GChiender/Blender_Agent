"""Background-only Blender scene inventory. Run after reopening either version."""
import bpy, json, sys, hashlib
from pathlib import Path
import numpy as np
from collections import Counter

assert bpy.app.background
if '--' not in sys.argv or len(sys.argv)-sys.argv.index('--')!=2 or not sys.argv[-1].endswith('.json'):
    raise ValueError('请传入 -- 新文件.json')
output=Path(sys.argv[-1])
if output.exists():raise FileExistsError(output)
scene=bpy.context.scene
coin=scene.objects["菊花一元 · 2001"]
mesh=coin.data
beads=scene.objects.get("币面凝珠 · 球冠")
card=scene.objects.get("边铭专用 · 单面柔光卡")
pos=np.empty((len(mesh.vertices),3),dtype=np.float32)
mesh.vertices.foreach_get("co",pos.ravel())
digest=hashlib.sha256(pos.tobytes()).hexdigest()
imgs=[n.image for mat in mesh.materials for n in mat.node_tree.nodes if n.type=='TEX_IMAGE']
dims=np.ptp(pos.astype(float)*1000,axis=0)
assert all(x.packed_file for x in imgs) and len(imgs)==6
assert np.allclose(dims,[25,25,1.85],atol=.0001,rtol=0)
assert len(mesh.vertices)-len(mesh.edges)+len(mesh.polygons)==2
def field(objects,key):
    result=np.empty(len(objects),dtype=np.int32)
    objects.foreach_get(key,result)
    return result
edges=field(mesh.loops,'edge_index')
points=field(mesh.loops,'vertex_index')
starts=field(mesh.polygons,'loop_start')
topology=hashlib.sha256(points.tobytes()+starts.tobytes()).hexdigest()
after=np.roll(points,-1)
after[np.roll(starts,-1)-1]=points[starts]
assert np.all(points!=after)
assert np.all(np.bincount(edges,minlength=len(mesh.edges))==2)
assert not np.any(np.bincount(edges,weights=np.where(points<after,1,-1)))
del edges,points,starts,after
frames=[]
for f in range(1,scene.frame_end+1):
    scene.frame_set(f)
    window=bpy.data.collections['04  旧窗 · 远景']
    assert all(o.hide_render==(f!=9) for o in window.objects)
    if beads:
        assert (not beads.hide_render)==(f in (1,3,8,9,10,11))
        assert (not card.hide_render)==(f==5)
        assert card.hide_viewport==card.hide_render and beads.hide_viewport==beads.hide_render
        assert beads.matrix_basis.is_identity and beads.matrix_parent_inverse.is_identity
        if not beads.hide_render:  # viewport-disabled objects can retain stale world matrices
            assert beads.matrix_world==coin.matrix_world
    lights={o.name:[list(r) for r in o.matrix_world] for o in scene.objects if o.type=='LIGHT'}
    frames.append(dict(frame=f,lights=lights,window_visible=f==9,camera=scene.camera.name,beads=bool(beads and not beads.hide_render),
                       card=bool(card and not card.hide_render),
                       light=[round(v*1000,5) for v in scene.objects["窗扇 · 天光"].location]))
    assert scene.camera==next(m.camera for m in scene.timeline_markers if m.frame==f)
data=dict(blender=bpy.app.version_string,mesh_hash=digest,vertices=len(pos),dimensions_mm=dims.tolist(),
          closed_and_oriented=True,topology_hash=topology,images=[hashlib.sha256(x.packed_file.data).hexdigest() for x in imgs],frames=frames[:9],macro_frames=frames[9:],
          plated_bump=all(any(n.type=='BUMP' and n.inputs['Strength'].is_linked for n in m.node_tree.nodes)
                          for m in mesh.materials),beads=0)
if beads:
    b=beads.data
    edge=Counter((e[0],e[1]) for p in b.polygons for e in p.edge_keys)
    assert set(edge.values())=={2}
    directed=Counter((i,j) for p in b.polygons for i,j in zip(p.vertices[:],p.vertices[1:]+p.vertices[:1]))
    assert all(directed[j,i]==n==1 for (i,j),n in directed.items())
    assert min(p.area for p in b.polygons)>0
    beads_count=len(b.vertices)-len(b.edges)+len(b.polygons)
    assert beads_count==2*beads['数量'] and beads.parent==coin
    seat=[]
    i=beads.vertex_groups['接触圈'].index
    clear=[]
    for v in b.vertices:
        ok,pt,normal,face=coin.ray_cast((v.co.x,v.co.y,.002),(0,0,-1))
        assert ok
        if any(g.group==i for g in v.groups):
            seat.append((pt.z-v.co.z)*1e6)
        elif v.index%834!=833:  # each body has 13 x 64 points, apex and recessed base centre
            clear.append((v.co.z-pt.z)*1e6)
    assert min(clear)>0
    xyz=np.empty((len(b.vertices),3),'f')
    b.vertices.foreach_get('co',xyz.ravel())
    xyz=xyz.astype(float)*1000
    tris=np.empty((len(b.loop_triangles),3),np.int32)
    b.loop_triangles.foreach_get('vertices',tris.ravel())
    a1,a2,a3=xyz[tris].transpose(1,0,2)
    def clearance(xyz_mm):
        x,y,z=xyz_mm
        hit,pt,_,_=coin.ray_cast((x*.001,y*.001,.002),(0,0,-1))
        assert hit
        return 1000*(z-pt.z*1000)
    ring=xyz.reshape(-1,834,3)[:,:64,:]
    mids=[clearance(q) for q in ((ring+np.roll(ring,-1,axis=1))/2).reshape(-1,3)]
    mid_all=[clearance(q) for t in np.arange(1,97)/97
             for q in (ring*(1-t)+np.roll(ring,-1,axis=1)*t).reshape(-1,3)]
    data.update(edge_samples=len(mid_all),edge_max_gap_um=max(mid_all),
                above_edge_samples=sum(1 for x in mid_all if x>0))
    exposed=np.all(tris%834!=833,axis=1)
    face_samples=[clearance(q) for q in ((a1+a2+a3)/3)[exposed]]
    interior=np.all((tris%834>=64)&(tris%834!=833),axis=1)
    inner_centres=[clearance(q) for q in ((a1+a2+a3)/3)[interior]]
    data.update(interior_centroids=len(inner_centres),min_interior_centroid_um=min(inner_centres))
    data.update(contact_midpoints=len(mids),midpoint_clearance_um=[min(mids),max(mids)],
                exposed_centroids=len(face_samples),centroids_at_or_below_surface=sum(1 for x in face_samples if x<=0),
                min_centroid_clearance_um=min(face_samples))
    volume=np.bincount(tris[:,0]//834,weights=np.einsum('ij,ij->i',a1,np.cross(a2,a3))/6)
    assert np.all(volume>0) and len(volume)==beads['数量']
    circles=[]
    for block in xyz.reshape(-1,834,3):
        xy=block[-2,:2]
        radius=max(np.linalg.norm(block[:64,:2]-xy,axis=1))
        circles.append((xy,radius))
    gap=min(np.linalg.norm(x-y)-a-bb for j,(x,a) in enumerate(circles) for y,bb in circles[j+1:])
    assert gap>0
    data.update(above_surface_samples=len(clear),minimum_clearance_um=min(clear),
                signed_volumes_mm3=volume.tolist(),nearest_envelope_gap_mm=gap,macro=[])
    for f in (10,11):
        scene.frame_set(f)
        assert scene.camera==next(m.camera for m in scene.timeline_markers if m.frame==f)
        assert not beads.hide_render and card.hide_render
        assert all(o.hide_render for o in bpy.data.collections['04  旧窗 · 远景'].objects)
        data['macro'].append(scene.camera.name)
    assert len(seat)==beads['数量']*64 and min(seat)>0
    data.update(beads=beads['数量'],contact_range_um=[min(seat),max(seat)],seat_samples=len(seat),
                droplet_vertices=len(b.vertices),droplet_faces=len(b.polygons))
payload=json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
with output.open('x',encoding='utf-8') as report:
    report.write(payload)
print('REPORT', len(pos),data['beads'])
