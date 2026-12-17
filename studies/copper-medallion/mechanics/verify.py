"""Numerical audits of the discrete problem. These are not physical specimen tests."""
from solid import *
with (base/'summary.csv').open() as f: rows={r['tag']:r for r in csv.DictReader(f)}
assert len(rows)==9
r=lambda k,j: float(rows[k][j])
summary={}
# Affine tension with exact tractions on a block with a perturbed internal vertex.
grid=np.mgrid[0:3,0:3,0:3]
X=np.stack(grid,axis=3).reshape(-1,3).astype(float)
X[13]+=[.12,-.08,.19]
cube=np.array([x+((hj+1)//2) for x in itertools.product([0,1],repeat=3)])
C=np.ravel_multi_index(cube.transpose(2,0,1),(3,3,3))
K,_,vol,det=assemble(X,C)
u=X*np.array([1,-nu,-nu])/E
load=np.zeros_like(X)
edge=np.isclose(X,1.)
load[:,0]=(X[:,0]-1)*.25*(1+edge[:,1]*1)*(1+edge[:,2]*1)
load[13,0]=0
err=float(np.max(abs((K@u.ravel()).reshape(-1,3)-load)))
assert err<1e-10 and abs(vol.sum()-8)<1e-9
summary['patch_error_N']=err
summary['plate_center_difference_pct']=[r(t,'relative_error_pct') for t in ['plate1','plate2','plate3']]
summary['case_geometry_difference_pct']=100*(r('base','volume_mm3')/(59.808*1000)-1)
summary['center_change_from_medium_pct']=100*(r('base','top_center_um')/r('medium','top_center_um')-1)
summary['peak_change_from_medium_pct']=100*(r('base','max_vm_MPa')/r('medium','max_vm_MPa')-1)
summary['v99_change_from_medium_pct']=100*(r('base','v99_vm_MPa')/r('medium','v99_vm_MPa')-1)
summary['max_reaction_gap_N']=max(abs(r(t,'load_N')-r(t,'reaction_N')) for t in rows)
summary['max_relative_residual']=max(r(t,'free_residual') for t in rows)
assert all(r(t,'min_J_mm3')>0 for t in rows) and summary['max_reaction_gap_N']<1e-6
v=np.load(base/'base.npz')
summary['max_element_center_xyz_mm']=v['nodes_mm'][v['cells'][np.argmax(v['vm_center_MPa'])]].mean(axis=0).tolist()
for t in ('base','day','charge'):
    data=np.load(base/(t+'.npz'))
    xyz=data['nodes_mm'];U=data['disp_mm'];fix=data['fixed']
    assert np.max(abs(U[fix]))==0 and np.isfinite(U).all() and np.isfinite(data['vm_center_MPa']).all()
    assert np.isclose(data['volumes_mm3'].sum(),r(t,'volume_mm3')) and np.isclose(np.max(data['vm_center_MPa']),r(t,'max_vm_MPa'))
    assert np.isclose(np.sum(data['reaction_N'][:,2]),100.)
    assert abs(data['pressure_N'].sum()+100)<1e-7
    delta=r(t,'loss_um')*.001
    N=len(data['top_xy'])
    assert np.allclose(v['nodes_mm'][-N:,2]-xyz[-N:,2],delta)
    assert np.isclose(v['volumes_mm3'].sum()-data['volumes_mm3'].sum(),delta*256/2*50**2*np.sin(2*np.pi/256),atol=1e-7)
    summary[t+'_w_change_pct']=100*(r(t,'top_center_um')/r('base','top_center_um')-1.)
assert np.allclose([r('day','loss_um'),r('charge','loss_um')],np.array([1,365])*loss(1.,24.)*1000)
summary['medium_charge_w_change_pct']=100*(r('medium_charge','top_center_um')/r('medium','top_center_um')-1.)
summary['passed']=True
print(json.dumps(summary,indent=2))
(base/'checks.json').write_text(json.dumps(summary,indent=2)+'\n')
