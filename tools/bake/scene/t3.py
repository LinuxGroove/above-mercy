import S;from S import *
from mathutils import Vector
# usage: name  camx camy camz tx ty tz lens  sunaz sunel exp skyrot pct spp [pilot x y z yaw]
def scene(opts):
    pass
a=sys.argv[1:];q=a[0];f=[float(v) for v in a[1:]]
reset();sky('s',f[7],f[8],cloud='skyA',rot=f[10],dustI=1.6,exp=f[9])
terrain('near',rock_mat(True),adapt=4.);rf=rock_mat(False);terrain('mid',rf,hole=(-418,758,-558,558));terrain('far',rf,hole=(-1490,4190,-1490,1490))
dam(conc_mat(),concrete());lake();water('river',-9,40,6000,-60,60)
vol('jets','jets.vdb',260.,aniso=.25,col=(.985,.99,.995));vol('mist','mist.vdb',5.,aniso=.3,col=(.98,.985,.99))
if f[12]>20:drops('d','drops.npy')
cam(f[0:3],f[3:6],f[6])
S.sc.cycles.volume_bounces=6;S.sc.cycles.adaptive_threshold=.05
render(f'/root/dam/w/{q}.png',spp=int(f[12]),scale=f[11],exr=False)
