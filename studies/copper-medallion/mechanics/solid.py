"""3-D small-strain elasticity. Distances mm, force N, stress MPa.
Standalone Hex8 formulation, full 2x2x2 Gauss integration, PARDISO sparse SPD solve.
"""
from pathlib import Path
import time, math, itertools, sys, csv, json, os
from functools import lru_cache
import numpy as np
from scipy.ndimage import gaussian_filter,map_coordinates
from scipy import sparse
from pypardiso import PyPardisoSolver
base=Path(__file__).resolve().parent
E=115000.; nu=.34; rho=8.94; radius=50.
F=96485.33212; M=63.546; Z=2
def feed(j,hours):
    return j*1e-6*3600*hours*M/(Z*F)*1e6    # µg/cm²
def loss(j,hours):
    return feed(j,hours)*1e-6/rho*10        # mm along z per projected area
mu=E/(2*(1+nu)); lam=E*nu/((1+nu)*(1-2*nu))
D=np.diag([2*mu]*3+[mu]*3);D[:3,:3]+=lam
g=1/math.sqrt(3.)
quad=np.array([[-1,-1],[1,-1],[1,1],[-1,1]])
hj=np.vstack((np.c_[quad,[-1]*4],np.c_[quad,[1]*4]))
def deriv(signs,p):
    f=(1+signs*np.array(p))*.5
    return .5*signs*np.prod(f,axis=1)[:,None]/f
gp=[deriv(hj,p) for p in itertools.product((-g,g),repeat=3)]
def planar(n):
    # mapped square core and four annular sectors. CCW nodes.
    assert n%2==0
    s=16.
    axis=np.linspace(-s,s,n+1); x,y=np.meshgrid(axis,axis)
    grid=np.arange(x.size).reshape(x.shape)
    gridxy=np.c_[x.ravel(),y.ravel()]
    a=grid[:-1,:-1].ravel()
    q=np.stack((a,a+1,a+n+2,a+n+1),axis=1)
    edge=np.r_[grid[:-1,-1],grid[-1,:0:-1],grid[:0:-1,0],grid[0,:-1]]
    angle=np.linspace(-np.pi/4,7*np.pi/4,4*n,endpoint=False)
    circle=radius*np.stack((np.cos(angle),np.sin(angle)),axis=1)
    layers=n
    rings=gridxy[edge][None,:,:]+np.arange(1,layers+1)[:,None,None]/layers*(circle-gridxy[edge])
    ring_ids=np.vstack([edge,np.arange(x.size,x.size+rings.size//2).reshape(layers,-1)])
    a,b=ring_ids[:-1],ring_ids[1:]
    rings_q=np.stack((a,b,np.roll(b,-1,axis=1),np.roll(a,-1,axis=1)),axis=2)
    return np.vstack([gridxy,rings.reshape(-1,2)]),np.vstack([q,rings_q.reshape(-1,4)]),ring_ids[-1],grid[n//2,n//2]
@lru_cache(maxsize=1)
def filtered():
    # Project measured polar-height samples onto a 0.08 mm grid, bandlimit
    # with an isotropic 0.60 mm Gaussian for a common geometry at all resolutions.
    data=np.load(base/'surface.npz'); z=data['z'].astype(float)
    x,y=np.meshgrid(np.linspace(-52,52,1301),np.linspace(-52,52,1301))
    r=np.hypot(x,y)
    zz=map_coordinates(z,[np.clip(r/data['r_mm'][0]-1,0,511),np.arctan2(y,x)*2304/(2*np.pi)],
                       mode='grid-wrap',order=1)
    zz[r>49.12]=7.07
    return gaussian_filter(zz,.6/.08)
def thickness(xy):
    return map_coordinates(filtered(),[xy[:,1]/.08+650,xy[:,0]/.08+650],order=3)
def gradB(pts,dr):
    jac=pts.transpose(0,2,1)@dr
    det=np.linalg.det(jac)
    if det.min()<=0:raise ValueError('inverted')
    d=dr@np.linalg.inv(jac)
    B=np.zeros((len(pts),6,24))
    for k in range(3):B[:,k,k::3]=d[:,:,k]
    for row,(i,j) in enumerate(((0,1),(1,2),(0,2)),3):
        B[:,row,i::3]=d[:,:,j]; B[:,row,j::3]=d[:,:,i]
    return B,det
def assemble(X,hexes):
    dofs=(3*hexes[...,None]+np.arange(3)).reshape(-1,24).astype(np.int32)
    # Only assemble symmetric part, restore K for independent reactions.
    i,j=np.triu_indices(24)
    coeff=np.empty((len(hexes),len(i)))
    minimum=np.inf;vol=np.zeros(len(hexes))
    for p in range(0,len(hexes),2500):
        k=slice(p,p+2500); points=X[hexes[k]]
        stiff=np.zeros((len(points),24,24))
        for derivs in gp:
            B,d=gradB(points,derivs)
            minimum=min(minimum,d.min())
            vol[k]+=d
            stiff+=(B.transpose(0,2,1)@(D@B))*d[:,None,None]
        coeff[k]=stiff[:,i,j]
    row=dofs[:,i].ravel(); col=dofs[:,j].ravel()
    a=sparse.coo_matrix((coeff.ravel(),(row,col)),shape=(X.size,X.size)).tocsr()
    K=(a+a.T-sparse.diags(a.diagonal())).tocsr()
    return K,dofs,vol,minimum
def solve(n,L,depth=0.,check=False,store=None):
    start=time.time()
    xy,q,rim,center=planar(n)
    N=len(xy)
    h=np.full(N,3.) if check else thickness(xy)-depth
    xyz=np.c_[np.tile(xy,(L+1,1)),(np.linspace(0,1,L+1)[:,None]*h[None,:]).ravel()]
    cells=np.vstack([np.c_[q,q+N]+k*N for k in range(L)]).astype(np.int32)
    fixed=np.zeros(len(xyz),bool)
    fixed[(rim+N*np.arange(L+1)[:,None]).ravel()]=True
    fix3=np.repeat(fixed,3)
    # Equivalent nodal forces for vertical pressure on projected top face.
    f=np.zeros_like(xyz); ff=np.zeros(N)
    for a,b in itertools.product((-g,g),repeat=2):
        d=deriv(quad,(a,b)); weights=np.prod(.5*(1+quad*[a,b]),axis=1)
        surface=xy[q]
        jac=np.linalg.det(surface.transpose(0,2,1)@d)
        assert jac.min()>0
        r2=((weights@surface)**2).sum(axis=1)
        p=.001*np.ones(len(q)) if check else np.maximum(1-r2/25.,0)**2
        np.add.at(ff,q,(-p*jac)[:,None]*weights[None,:])
    if not check:ff*=100./-ff.sum()
    f[-N:,2]=ff
    K,edof,vol,minJ=assemble(xyz,cells)
    load=f.ravel(); rhs=load[~fix3].copy()
    A=sparse.triu(K[~fix3,:][:,~fix3],format='csr')
    A.sort_indices()
    U=np.zeros(xyz.size)
    solver=PyPardisoSolver(mtype=2)
    U[~fix3]=solver.solve(A,rhs)
    solver.free_memory(everything=True)
    residual=K@U-load
    relres=np.linalg.norm(residual[~fix3])/np.linalg.norm(rhs)
    R=residual.reshape(-1,3)[fixed].sum(axis=0)
    assert abs(R[2]+ff.sum())<.0001 and relres<1e-7,(R,relres)
    # Stress at element centres, no smoothing in bulk metrics.
    vm=np.empty(len(cells))
    for i in range(0,len(cells),3500):
        k=slice(i,i+3500)
        B,_=gradB(xyz[cells[k]],deriv(hj,[0.,0.,0.]))
        e=(B@U[edof[k]][:,:,None])
        a,b,c,xy_s,yz_s,xz_s=(D@e)[:,:,0].T
        vm[k]=np.sqrt(((a-b)**2+(b-c)**2+(c-a)**2)*.5+3*(xy_s**2+yz_s**2+xz_s**2))
    u=U.reshape(-1,3)
    order=vm.argsort()
    p99=vm[order[np.searchsorted(np.cumsum(vol[order]),.99*vol.sum())]]
    downward=-u[center+L*N,2]*1.e3
    d=dict(case='plate' if check else 'medal',n=n,layers=L,elements=len(cells),dofs=len(U),loss_um=depth*1000,
        volume_mm3=float(vol.sum()),min_J_mm3=float(minJ),load_N=float(-ff.sum()),reaction_N=float(R[2]),
        free_residual=float(relres),top_center_um=float(downward),bottom_center_um=float(-u[center,2]*1e3),
        max_vm_MPa=float(vm.max()),v99_vm_MPa=float(p99),elastic_energy_Nmm=float(.5*load@U))
    if check:
        analytic=.001*radius**4/(64*(E*3**3/(12*(1-nu**2))))*1e3
        d.update(thinplate_um=analytic,relative_error_pct=100*(downward/analytic-1))
    if store:
        np.savez_compressed(base/(store+'.npz'),nodes_mm=xyz,cells=cells,disp_mm=u,vm_center_MPa=vm,
                   volumes_mm3=vol,top_xy=xy,top_quad=q,pressure_N=ff,reaction_N=residual.reshape(-1,3)[fixed],fixed=fixed)
    print('SOLVED',round(time.time()-start,1),json.dumps(d),flush=True)
    return d
