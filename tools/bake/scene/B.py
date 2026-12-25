import S;from S import *
import json
out,scale,spp=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]);o=dict(az=70,el=36,U0=30.,Z0=150.,sky='skyA',rot=0,cn=2.3,ct=-3.3,cz=.9,tn=.95,tt=1.4,tz=-.45,lens=24,yaw=16,roll=6,pitch=4,fs=1.4,gap=.30,spray='sprayB')
o.update(json.loads(sys.argv[4]) if len(sys.argv)>4 else {});reset()
sky('s',o['az'],o['el'],cloud=o['sky'],rot=o['rot'],dustI=1.6)
terrain('near',rock_mat(True),adapt=4.*max(scale,1)**.7);rf=rock_mat(False);terrain('mid',rf,hole=(-418,758,-558,558));terrain('far',rf,hole=(-1490,4190,-1490,1490))
U0,Z0=o['U0'],o['Z0'];dam(conc_mat(),concrete(),hole=lambda u,z:(abs(u-U0)<6.8)&(abs(z-Z0)<4.));patchwall(U0,Z0);water('river',-7.5,157,6000,-60,60,wave=(.5,.8),rough=.12);powerhouse(concrete('cp'));lake()
M_=np.load(W+'patch_main.npy');gx=-.35;gz=float(np.interp(gx,M_[:,0],M_[:,1]));p0,n=[np.array(q).ravel() for q in face(np.array(U0+gx),np.array(Z0+gz))]
p1=np.array(face(np.array(U0+gx+.1),np.array(Z0+gz))[0]).ravel();t=p1-p0;t/=np.linalg.norm(t);nh=n*[1,1,0];nh/=np.linalg.norm(nh);z=np.array([0,0,1.])
L=np.load(W+'lance.npz');piv=np.array([0,.1,1.25]);yaw=-math.degrees((U0+gx)/215)+o['yaw'];R_=np.array(Matrix.Rotation(math.radians(yaw-90),3,'Z')@Matrix.Rotation(math.radians(o['pitch']),3,'X')@Matrix.Rotation(math.radians(o['roll']),3,'Y'))
loc=p0+n*o['gap']-R_@(L['tip']-piv);pilot('fire',loc,yaw,pitch=o['pitch'],roll=o['roll']);tip=p0+n*o['gap']
C=p0+nh*o['cn']+t*o['ct']+z*o['cz'];T=p0+nh*o['tn']+t*o['tt']+z*o['tz'];o['foc']=float(np.linalg.norm(loc-C));cam(C,T,o['lens'],dof=o['foc'],f=o['fs'])
o.update(p0=p0.tolist(),n=n.tolist(),t=t.tolist(),tip=tip.tolist(),c=C.tolist());json.dump(o,open(W+out+'.json','w'))
S.sc.cycles.adaptive_threshold=.015
renderx(W+out,spp=spp,scale=scale)
