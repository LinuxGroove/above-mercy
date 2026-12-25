import S;from S import *
import json
out,scale,spp=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]);o=dict(az=62,el=31,c=(345,-75,262),t=(10,10,150),lens=19,pl=(4.1,-1.5,-.55),yaw=4,pitch=20,roll=-14,q='hover',rot=0)
o.update(json.loads(sys.argv[4]) if len(sys.argv)>4 else {});reset()
AZ,EL=o['az'],o['el'];json.dump(o,open(W+out+'.json','w'))
sky('s',AZ,EL,cloud=o.get('sky','skyA'),rot=o['rot'],dustI=1.6)
terrain('near',rock_mat(True),adapt=3.*max(scale,1)**.7);rf=rock_mat(False);terrain('mid',rf,hole=(-418,758,-558,558));terrain('far',rf,hole=(-1490,4190,-1490,1490))
dam(conc_mat(),concrete());lake();water('river',-7.5,157,6000,-60,60,wave=(.5,.8),rough=.12)
powerhouse(concrete('cp'));C=np.array(o['c'],float);T=np.array(o['t'],float);cam(C,T,o['lens'])
f=(T-C)/np.linalg.norm(T-C);rt=np.cross(f,[0,0,1]);rt/=np.linalg.norm(rt);up=np.cross(rt,f);a,b,c=o['pl']
pilot(o['q'],C+f*a+rt*b+up*c,-float(np.degrees(np.arctan2(f[1],-f[0])))+o['yaw'],pitch=o['pitch'],roll=o['roll'])
S.sc.cycles.adaptive_threshold=.015
renderx(W+out,spp=spp,scale=scale)
