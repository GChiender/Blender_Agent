"""Run in the mechanics folder after chem/run.py. One-way charge / loss / geometry transfer."""
from solid import *
with (base.parent/'chem/results.csv').open(encoding='utf8') as stream:
    chem=list(csv.DictReader(stream))
assert len(chem)==24
metal=[]
for c in chem:
    total=float(c['Cu_aq_ug_cm2'])+float(c['Cu_solid_ug_cm2'])
    j=float(c['j_uA_cm2'])
    assert abs(total/feed(j,24)-1)<1e-7
    metal.append(dict(case_id=c['case_id'],j_uA_cm2=j,Cu_removed_ug_cm2=total,thickness_loss_nm=total*10/rho))
with (base/'transfer.csv').open('w',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=metal[0].keys(),lineterminator="\n");w.writeheader();w.writerows(metal)
# Equivalent metal recession along z. Includes all Cu removed, not just Cu in solution.
d=max(v['thickness_loss_nm'] for v in metal)*1e-6
names='case n layers elements dofs loss_um volume_mm3 min_J_mm3 load_N reaction_N free_residual top_center_um bottom_center_um max_vm_MPa v99_vm_MPa elastic_energy_Nmm thinplate_um relative_error_pct tag'.split()
runs=[(24,5,'coarse'),(48,9,'medium'),(64,12,'base'),(64,12,'day'),(64,12,'charge'),
      (48,9,'medium_charge'),(24,5,'plate1'),(48,9,'plate2'),(64,12,'plate3')]
with (base/'summary.csv').open('w',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=names,lineterminator="\n")
    w.writeheader()
    for n,L,tag in runs:
        depth=d*(365 if 'charge' in tag else 1 if tag=='day' else 0)
        result=solve(n,L,depth,tag.startswith('plate'),tag if tag in ('base','day','charge') else None)
        w.writerow(dict(**result,tag=tag));f.flush()
