import S
from S import *
reset();q=sys.argv[1]
sky('s',62,27,cloud='skyA',rot=float(sys.argv[2]) if len(sys.argv)>2 else 0,dustI=1.6,exp=-2.7)
terrain('near',rock_mat(True),adapt=3.);rf=rock_mat(False);terrain('mid',rf,hole=(-418,758,-558,558));terrain('far',rf,hole=(-1490,4190,-1490,1490))
dam(conc_mat(),concrete());lake();water('river',-9,40,6000,-60,60)
vol('jets','jets.vdb',900.);vol('mist','mist.vdb',9.);drops('d','drops.npy')
cam((330,-30,78),(0,5,108),24)
S.sc.cycles.volume_bounces=3
render(f'/root/dam/w/{q}.png',spp=32,scale=.5,exr=False)
