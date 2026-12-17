"""Scientific plots from the full baseline field and data for Blender."""
import os
import numpy as np
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib import font_manager
root=Path(__file__).resolve().parent
z=np.load(root/'base.npz')
xyz=z['nodes_mm']; u=z['disp_mm']; xy=z['top_xy']; q=z['top_quad'];vm=z['vm_center_MPa'];connect=z['cells']
L=len(vm)//len(q)
vtop=vm[-len(q):]
down=-1000*u[-len(xy):,2]
font=font_manager.FontProperties(fname=os.environ.get('CU_CJK_FONT','/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'))
font_manager.fontManager.addfont(font.get_file())
family=font.get_name()
ink='#142D38'; quiet='#465E68'
mpl.rcParams.update({'font.family':family,'font.size':10.5,'axes.unicode_minus':False,'text.color':ink,'axes.labelcolor':quiet,'xtick.color':quiet,'ytick.color':quiet,'axes.linewidth':.6,'axes.edgecolor':'#c1cdcc','figure.facecolor':'#F9FAF7','axes.facecolor':'#F9FAF7'})
dmap=LinearSegmentedColormap.from_list('d',['#E5F1E9','#9CCFBB','#53AC9F','#168780','#0E5767','#102E4B'],N=512)
vmap=LinearSegmentedColormap.from_list('s',['#192F52','#23627F','#449C9A','#B1C585','#F8D467','#F47E40','#A92C22'],N=512)
dlim=1.12;vlim=2.
fig=plt.figure(figsize=(12.8,9.2),facecolor='#F9FAF7')
fig.text(.058,.947,'日轮纹铜章　|　100 N 中心压载',fontsize=21,weight='bold')
fig.text(.060,.909,'外圆侧壁固定  ·  载荷半径 5 mm  ·  未减薄基准  ·  三维线弹性有限元',fontsize=11.8,color=quiet)
fig.text(.94,.949,f'{len(vm):,} 个实体单元',fontsize=11.5,ha='right',color=quiet)
fig.text(.94,.91,'几何按原尺寸显示',fontsize=11,ha='right',color=quiet)
fig.add_artist(mpl.lines.Line2D([.058,.942],[.89,.89],transform=fig.transFigure,color='#b2c6c5',lw=1))
tri=np.vstack([q[:,[0,1,2]],q[:,[0,2,3]]])
for i in [0,1]:
    x=.06+.46*i
    fig.text(x,.845,['正面向下位移  /  µm','最上层单元等效应力  /  MPa'][i],fontsize=14.7,weight='bold')
    ax=fig.add_axes([x,.403,.336,.42])
    if i==0:
        mesh=ax.tripcolor(*xy.T,tri,down,cmap=dmap,shading='gouraud',vmin=0,vmax=dlim)
    else:
        mesh=PolyCollection(xy[q],array=vtop,cmap=vmap,norm=Normalize(0,vlim),edgecolors='none',antialiased=False)
        ax.add_collection(mesh)
    ax.set(xlim=(-51,51),ylim=(-51,51),aspect='equal');ax.axis('off')
    cax=fig.add_axes([x+.345,.44,.011,.344])
    fig.colorbar(mesh,cax=cax,ticks=[[0,.2,.4,.6,.8,1,1.12],[0,.4,.8,1.2,1.6,2]][i])
    t=[f'中心下移 {down.max():.3f} µm',f'全体单元中心最大值 {vm.max():.3f} MPa'][i]
    fig.text(x+.161,.373,t,fontsize=11.3,ha='center',color=quiet)
fig.text(.058,.307,'沿 X 轴的厚度截面　|　等效应力  /  MPa',fontsize=14.1,weight='bold')
fig.text(.94,.308,'纵向放大 1.5 倍，色标同右上图',fontsize=10.4,ha='right',color=quiet)
# Section is exactly one mesh face along Y=0. Use stress from the element on the +Y side.
Y=xy[q,1];hit=(abs(Y)<1e-7)
ix=np.flatnonzero((hit.sum(axis=1)==2)&(Y.mean(axis=1)>0))
row=np.sort(q[ix][hit[ix]].reshape(-1,2),axis=1)
order=np.argsort(xy[row,0],axis=1)
row=np.take_along_axis(row,order,axis=1)
assert len(row)==3*64
quads=np.vstack([np.c_[row,row[:,::-1]+len(xy)]+k*len(xy) for k in range(L)])
svalue=vm.reshape(L,-1)[:,ix].ravel()
a=fig.add_axes([.087,.099,.834,.19])
a.add_collection(PolyCollection(xyz[quads][:,:,[0,2]],array=svalue,cmap=vmap,norm=Normalize(0,vlim),edgecolors='none',antialiased=False))
a.set(xlim=(-50,50),ylim=(0,13),xticks=range(-50,51,10),yticks=[0,4,8,12],aspect='auto')
a.set_ylabel('高度 / mm');a.set_xlabel('距中心的水平位置 / mm')
for i in ('top','right'):a.spines[i].set_visible(False)
fig.text(.058,.015,'位移取自节点。应力为单元中心 von Mises 值，未外推表面峰值。局部最大值仍受网格密度影响。',fontsize=10.2,color=quiet)
fig.savefig(root/'力学云图.png',dpi=165)
def linear(cols):
    return np.where(cols>.04045,((cols+.055)/1.055)**2.4,cols/12.92).astype('f')
np.savez_compressed(root/'colors.npz',disp=linear(dmap(down/dlim)[:,:3]),stress=linear(vmap(vtop/vlim)[:,:3]),db=linear(dmap(np.linspace(0,1,192))[:,:3]),sb=linear(vmap(np.linspace(0,1,192))[:,:3]))
