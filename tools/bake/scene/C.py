import S;from S import *
from breach import *
from scipy.ndimage import gaussian_filter as gf
out,scale,spp=sys.argv[1],float(sys.argv[2]),int(sys.argv[3]);o=dict(az=78,el=40,sky='skyC',rot=0,c=(300,-22,92),t=(20,10,122),lens=17,pl=(5.2,-1.75,-.35),yaw=186,pitch=38,roll=12,sprays=['sprayC'],q='hover',exp=-2.5)
o.update(json.loads(sys.argv[4]) if len(sys.argv)>4 else {});reset();json.dump(o,open(W+out+'.json','w'))
sky('s',o['az'],o['el'],cloud=o['sky'],rot=o['rot'],dustI=1.6)
terrain('near',rock_mat(True),adapt=3.5*max(scale,1)**.7);rf=rock_mat(False);terrain('mid',rf,hole=(-418,758,-558,558));terrain('far',rf,hole=(-1490,4190,-1490,1490))
plain=concrete();g0,g1=-49/215,69/215;dam(conc_mat(),plain,hole=lambda u,z:(u>-49)&(u<69)&(z>sill(u)),gap=(g0,g1),towers=(-17.5,));powerhouse(concrete('cp'))
rng=np.random.default_rng(8)
# the broken section through the wall
u=np.arange(-49.5,69.5,.43);k=np.linspace(0,1,150);U,K=np.meshgrid(u,k);sl=np.minimum(sill(U),211);th=thick(sl);rad=R-th*K;ph=U/215
nzz=F(ridged,U,rad,sl*.3,(9,9,9),5,2.1,.55,5)*5+F(fbm,U,rad,0*U,(2.2,2.2,1),5,2.,.6,6)*1.6;zz=sl-3.5+nzz*np.clip(np.minimum(K,1-K)*8+.15,0,1)
bm=N('broken');p=bm('NewGeometry');n1=bm.noise(p,.35,8,.7);n2=bm.noise(p,5.,6,.7);bm.surf(bm('BsdfPrincipled',i={'Base Color':bm.mix(.5,bm.ramp(n1,[(.3,(.20,.165,.13)),(.7,(.46,.41,.34))]),bm.ramp(n2,[(.35,(.12,.10,.09)),(.65,(.55,.50,.43))])),'Roughness':.8,'Normal':bm('Bump',i={'Height':bm.math('ADD',n1,bm.math('MULTIPLY',n2,.15)),'Distance':1.})}))
mesh('fract',dpos(ph,zz,rad).reshape(-1,3),gridfaces(len(k),len(u)),bm.m,smooth=False)
# the right hand tower going over
if o.get('tower',1):
    L=tower(math.radians(17.5),plain);a=math.radians(17.5);b=dpos(np.array(a),np.array(ZT-30.),R-13.);M_=Matrix.Translation(Vector(b)+Vector((9,-7,-9)))@Matrix.Rotation(math.radians(19),4,Vector((.75,.66,0)))@Matrix.Rotation(math.radians(9),4,'Z')@Matrix.Translation(-Vector(b))
    for q in L:q.matrix_world=M_
# lake drawn down toward the gap
a=np.linspace(-math.radians(62),math.radians(62),700);r=np.r_[np.linspace(-1,90,90),np.geomspace(92,9000,60)];A,Q=np.meshgrid(a,r);lu=A*215;out_=np.maximum(np.maximum(-46-lu,lu-64),0);d=np.hypot(out_,np.maximum(Q,0));dep=199-top(np.clip(lu,-46,64));z=200-dep*np.exp(-(d/34)**1.6)-3*np.exp(-d/60)
m=N('lakeD');p=m('NewGeometry');h=m.math('ADD',m.noise(p,.25,6,.6),m.math('MULTIPLY',m.noise(p,.05,4,.5),2.));m.surf(m('BsdfPrincipled',i={'Base Color':(.03,.06,.055),'Roughness':.06,'IOR':1.33,'Normal':m('Bump',i={'Height':h,'Distance':.5,'Strength':.6})}))
mesh('lakeD',dpos(A,z,R+Q).reshape(-1,3),gridfaces(len(r),len(a)),m.m)
# the body of the falling water
u=np.arange(-47.5,66,.45);t=np.linspace(-.1,5.6,520);U,T=np.meshgrid(u,t);tt=np.maximum(T,0);sp=V0*(1+.22*F(fbm,U,0*U,0*U,(16,1,1),3,2.,.5,12));edge=np.clip(np.minimum(U+47.5,66-U)/9,0,1)
rr=R-np.where(T<0,T*20,sp*tt*(.55+.45*edge));zt=top(U)-1.5-4.9*tt**2;ph=U/215*(1+.10*tt)+.02*tt*.0
bil=np.abs(F(fbm,U*1.,zt+tt*6,rr,(14,19,14),6,2.1,.55,14));b2=np.abs(F(fbm,U,zt,rr,(4,6,4),4,2.1,.55,15));amp=np.clip(tt/2.2,0,1)
P=dpos(ph,zt,rr);P[...,0]+=amp*(bil*13+b2*4-2);P[...,2]+=amp*(bil*5);foam=np.clip(-.25+tt*.9+(b2-.2)*1.5,-.4,1.2)
o1=torrent('fall',P[...,0],P[...,1],P[...,2],foam,brown=(.045,.075,.062),white=(.78,.77,.73))
# the canyon floor, all white water
x=np.arange(40,470,.8);y=np.arange(-130,130,.8);X,Y=np.meshgrid(x,y);bs=26*np.exp(-((X-60)/150)**2)+6-X*.008
H=bs+np.abs(F(fbm,X,Y,0*X,(34,24,1),7,2.1,.56,16))*17+F(fbm,X,Y,0*X,(5,4,1),5,2.,.55,17)*2.2;H=np.minimum(H,60)
torrent('floor',X,Y,H,np.clip(1.15-(X-60)/330+(H-bs)/22-.2,0,1.3))
# concrete in the air
V=[];Fc=[];c0=0;tr=[]
import bmesh
b=bmesh.new();bmesh.ops.create_cube(b,size=1.);bmesh.ops.subdivide_edges(b,edges=b.edges[:],cuts=11,use_grid_fill=True);b.verts.ensure_lookup_table();cv=np.array([v.co for v in b.verts]);cf=np.array([[v.index for v in f.verts] for f in b.faces])
for i in range(95):
    s=min(np.exp(rng.normal(.95,.75)),9.5);uu=rng.uniform(-44,62);zz=rng.uniform(smooth(uu),205);age=rng.uniform(.6,4.6);v=np.array([V0*rng.uniform(.75,1.45),rng.normal(0,5)-uu*.02,rng.normal(5,6)]);a=uu/215;q0=dpos(np.array(a),np.array(zz),R-8.)
    pos=q0+v*age-np.array([0,0,4.9])*age**2;vel=v-np.array([0,0,9.81])*age
    if pos[2]<18:continue
    dim=s*np.array([rng.uniform(.6,1.3),rng.uniform(.5,1.1),rng.uniform(.35,.8)]);w=cv*dim;w=w*(1-.10*(np.abs(cv).sum(1)>1.18)[:,None]);off=rng.random(3)*99;w+=np.stack([F(fbm,w[:,0]+off[j],w[:,1],w[:,2],s*.35,5,2.,.55,20+j) for j in range(3)],1)*s*.20
    R_=np.array(Matrix.Rotation(rng.uniform(0,6.3),3,Vector(rng.normal(0,1,3)).normalized()));V.append(w@R_.T+pos);Fc.append(cf+c0);c0+=len(w);tr.append([*pos,*vel,s,age])
mesh('chunks',np.concatenate(V),np.concatenate(Fc),bm.m,smooth=False);np.save(W+'chunks.npy',np.array(tr))
C=np.array(o['c'],float);T=np.array(o['t'],float);cam(C,T,o['lens']);f=(T-C)/np.linalg.norm(T-C);rt=np.cross(f,[0,0,1]);rt/=np.linalg.norm(rt);up=np.cross(rt,f);a,b,c=o['pl']
pilot(o['q'],C+f*a+rt*b+up*c,-float(np.degrees(np.arctan2(f[1],-f[0])))+o['yaw'],pitch=o['pitch'],roll=o['roll'])
S.sc.cycles.adaptive_threshold=.015
renderx(W+out,spp=spp,scale=scale)
