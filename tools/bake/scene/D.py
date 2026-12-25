import S;from S import *
import town,wave
from town import *
from nz import *
import damgap
out,scale,spp=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]);o=dict(az=72,el=30,sky='skyC',rot=0,c=(1176,99,21.),t=(1010,86,24.),lens=25,pl=(5.6,-1.9,.35),yaw=-6,pitch=16,roll=10,q='hover',exp=-2.6,sprays=['sprayD','sprayC'],mist=.045,spraygain=.6,haze=1.9e-4,near=1.,hazeh=200.)
o.update(json.loads(sys.argv[4]) if len(sys.argv)>4 else {});reset();json.dump(o,open(W+out+'.json','w'));S.sc.cycles.use_denoising=True
sky('s',o['az'],o['el'],cloud=o['sky'],rot=o['rot'],dustI=1.6)
rf=rock_mat(False);nr=rock_mat(True);terrain('near',nr,cut=flat);terrain('mid',rf,hole=(-418,758,-558,558),cut=flat);terrain('far',rf,hole=(-1490,4190,-1490,1490))
if o.get('dam',1):damgap.S=S;bm_=damgap.gap()
build()
# the wave
y=np.arange(-260,262,.42);s=np.r_[np.arange(0,56,.30),np.arange(56.2,120,.6),np.geomspace(121,wave.CU[-1]-1,150)];Y,Q=np.meshgrid(y,s);X,Z,hol,nx,nz,d=wave.surf(Y,Q)
foam=np.clip(.50+Q/60*.22-hol*.62+.45*F(fbm,Y,Q*.35,0*Y,(9,9,1),5,2.,.6,88),-.2,1.05)
torrent('wave',X,Y,Z+gz(X),foam,brown=(.085,.068,.050),white=(.60,.575,.53))
# what it carries
r=np.random.default_rng(31);wood=[plainw('w0',(.38,.27,.17)),plainw('w1',(.55,.52,.46)),plainw('w2',(.20,.13,.08)),town.MB[0],town.SH[0]];box_=boxm('pl',-.5,.5,-.5,.5,-.5,.5,wood[0]);D0=box_.data;PLK=[]
for m in wood:q=D0.copy();q.materials.clear();q.materials.append(m);PLK.append(q)
bpy.data.objects.remove(box_)
for i in range(750):
    y_=r.uniform(-120,215) if r.random()<.4 else r.normal(96,24);ss_=r.uniform(0,40) if r.random()<.72 else r.uniform(40,110);a,b,_,n1,n2,_=[float(np.ravel(v)[0]) for v in wave.surf(np.array([y_]),np.array([ss_]))];k=r.exponential(1.6) if r.random()<.6 else r.exponential(7);k=min(k,20)
    t=r.integers(0,5);sz=[(r.uniform(1.5,5),.22,.06),(r.uniform(1,3.5),.18,.04),(r.uniform(2,6),.16,.16),(r.uniform(.4,1.6),r.uniform(.3,.9),.32),(r.uniform(1,3),r.uniform(.4,1.3),.12)][t]
    ob=link(bpy.data.objects.new('deb',PLK[t]));e=r.uniform(0,6.3,3);ob.matrix_world=Matrix.Translation((a+n1*k,y_,b+n2*k+float(gz(a))))@Matrix.Rotation(e[0],4,'Z')@Matrix.Rotation(e[1],4,'X')@Matrix.Rotation(e[2],4,'Y')@Matrix.Diagonal((*sz,1))
for i in range(17):   # cars picked up
    y_=r.normal(96,8);ss_=r.uniform(1,30);a,b,_,n1,n2,_=[float(np.ravel(v)[0]) for v in wave.surf(np.array([y_]),np.array([ss_]))];k=r.uniform(-.3,1.8);put(town.CAR(),a+n1*k,y_,b+n2*k+float(gz(a)),r.uniform(0,6.3),(1,1,1),r.uniform(-1.4,1.4),r.uniform(-1.2,1.2))
for i in range(11):   # trees and poles torn out
    y_=r.uniform(-90,190);ss_=r.uniform(6,45);a,b,_,n1,n2,_=[float(np.ravel(v)[0]) for v in wave.surf(np.array([y_]),np.array([ss_]))];M_=town.TR_[int(r.integers(0,4))] if r.random()<.75 else K('street/power_pole.glb');put(M_,a,y_,b+float(gz(a))-1,r.uniform(0,6.3),(.8,.8,.8),r.uniform(.5,1.9),0)
C=np.array(o['c'],float);T=np.array(o['t'],float);cam(C,T,o['lens']);f=(T-C)/np.linalg.norm(T-C);rt=np.cross(f,[0,0,1]);rt/=np.linalg.norm(rt);up=np.cross(rt,f);a,b,c=o['pl']
if o['q']:pilot(o['q'],C+f*a+rt*b+up*c,-float(np.degrees(np.arctan2(f[1],-f[0])))+o['yaw'],pitch=o['pitch'],roll=o['roll'])
S.sc.cycles.adaptive_threshold=.015
renderx(W+out,spp=spp,scale=scale)
