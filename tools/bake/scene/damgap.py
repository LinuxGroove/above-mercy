import S;from S import *
from breach import *
o={}
def gap():
    plain=concrete();g0,g1=-49/215,69/215;dam(conc_mat(),plain,hole=lambda u,z:(u>-49)&(u<69)&(z>sill(u)),gap=(g0,g1),towers=(-17.5,));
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
    return bm
