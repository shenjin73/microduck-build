"""Read-only comparison of the open-bridge seat and continuous-floor cup."""
from pathlib import Path
import trimesh,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HERE=Path(__file__).resolve().parent
items=[(HERE.parent/'对角压耳_M2_v13'/'20mm对角M2风扇舱_先试装_v13.stl','v13：短杆承托／开放底部'),
       (HERE/'20mm连续封闭风扇座_先试装_v14.stl','v14：连续底板／封边／仅两M2支座')]
fig=plt.figure(figsize=(12,7))
for i,(path,title)in enumerate(items):
    m=trimesh.load(path,force='mesh');az=-65.;el=48.
    view=np.array([np.cos(np.deg2rad(el))*np.cos(np.deg2rad(az)),np.cos(np.deg2rad(el))*np.sin(np.deg2rad(az)),np.sin(np.deg2rad(el))])
    light=view+[0,0,1.];light/=np.linalg.norm(light);n=m.face_normals;keep=n@view>0;shade=.5+.44*np.maximum(n[keep]@light,0)
    colors=np.column_stack([.84*shade,.87*shade,.89*shade,np.ones(sum(keep))])
    ax=fig.add_subplot(1,2,i+1,projection='3d');ax.add_collection3d(Poly3DCollection(m.triangles[keep],facecolor=colors,edgecolor='none',zsort='min'))
    ax.set_xlim(-21,21);ax.set_ylim(-21,21);ax.set_zlim(-1,17);ax.set_box_aspect([42,42,18]);ax.view_init(el,az);ax.set_proj_type('ortho');ax.set_axis_off()
    ax.set_title(title,fontfamily='Arial Unicode MS',fontsize=13)
fig.suptitle('v14简化：取消四根短连接杆，封闭非必要开口\n只适用于上面进气的风扇；CAD示意，未实际打印或测温',fontfamily='Arial Unicode MS',fontsize=14)
fig.tight_layout();fig.savefig(HERE/'v13-v14风扇座简化对比.png',dpi=160);plt.close(fig)
