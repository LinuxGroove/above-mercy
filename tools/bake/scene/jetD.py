from wat import *
import sys,json,wave
from scipy.ndimage import gaussian_filter as gf
from fx import depthsum,dir_
gz=wave.gz;o=json.load(open('w/'+sys.argv[1]+'.json'));sun=dir_(o['az'],o['el']);rng=np.random.default_rng(16);nseed(16);L=[]
def add(p,v,a,k,m,r,per,win,jp,jv,K=0):
    rp=lambda x:np.repeat(x,per,0);n=len(p)*per;ag=np.clip(rp(a)+rng.random(n)*win-win*.5,.001,None)
    L.append((rp(p)+rng.normal(0,1,(n,3))*jp,rp(v)+rng.normal(0,1,(n,3))*jv,ag,rp(k)*np.exp(rng.normal(0,.35,n)),rp(m)*np.exp(rng.normal(0,.5,n)),np.clip(np.exp(rng.normal(np.log(r),.5,n)),.01,.3),np.full(n,K,np.int8)))
def front(ns,per,s0,s1,out,upk,life,mist,m,r,win,jp,jv,Kf=.35,yc=None):
    y=rng.uniform(-240,240,ns) if yc is None else yc(ns);s=rng.uniform(s0,s1,ns);x,z,h,nx,nz,d=wave.surf(y,s);cl=np.clip(F(fbm,y,s,0*y,(9,7,1),3,2.,.55,90)+.18,0,1)*1.9;a=rng.random(ns)**1.2*life
    v=np.stack([nx*out*cl+4+rng.normal(0,1.5,ns),rng.normal(0,2.5,ns),nz*out*cl+upk*cl+rng.normal(0,1.5,ns)],1);k=np.where(rng.random(ns)<mist,10**rng.uniform(-1.6,-.6,ns),10**rng.uniform(-3.,-2.,ns))
    p=np.stack([x-nx*.4,y,z+gz(x)-nz*.4],1);q=rng.random(ns)<Kf;
    for w,K in((q,2),(~q,0)):add(p[w],v[w],a[w],k[w],np.exp(rng.normal(-.5,.9,w.sum()))*m,r,per,win,jp,jv,K)
front(52000,70,28,60,10.,7.,1.7,.20,.0016,.028,.22,.25,.45);front(16000,60,0,14,9.,3.,.8,.3,.0015,.026,.20,.25,.6,.6)
street=lambda n:rng.normal(96,17,n);front(20000,70,20,60,13.,8.,1.8,.2,.0014,.026,.22,.2,.5,.4,street)
# where it meets the buildings: straight up
ns=9000;ys=np.concatenate([96+sg*(10.5+np.abs(rng.normal(0,7,ns//2))) for sg in(-1,1)]);ns=len(ys);xs=wave.front(ys)+rng.uniform(2,11,ns);cl=np.clip(F(fbm,xs,ys,0*xs,(5,5,1),3,2.,.5,95)+.25,0,1)*2;a=rng.random(ns)*2.6
add(np.stack([xs,ys,gz(xs)+rng.uniform(1,12,ns)],1),np.stack([rng.normal(5,3,ns),rng.normal(0,3,ns),cl*rng.uniform(5,14,ns)],1),a,10**rng.uniform(-2.6,-1.2,ns),np.exp(rng.normal(-.4,.8,ns))*.0016,.028,110,.26,.25,.6)
P,V,A,D,M,r,K=[np.concatenate([q[i] for q in L]) for i in range(7)];P=P.astype(np.float64);V=V.astype(np.float64);print(len(P),flush=True)
fly(P,V,A,D,np.array([4.,1.,.6]),3.,7.,9.81,.03,-6.,51);r=r*(1+.4*A)
lo=(975,-250,-7);hi=(1120,250,62);vx=1.;G=grid(lo,hi,vx);splat(G,P,(M/vx**3).astype(np.float64),np.array(lo,float),vx);G=gf(G,.6)
# the wave itself throws a shadow through its spray
y=np.arange(-250,250,1.);s=np.arange(0,80,.7);Y,Q_=np.meshgrid(y,s);X,Z,*_=wave.surf(Y,Q_);H=np.full((G.shape[0],G.shape[1]),-99.);ix=np.clip((X-lo[0]).astype(int),0,G.shape[0]-1);iy=np.clip((Y-lo[1]).astype(int),0,G.shape[1]-1);np.maximum.at(H,(ix.ravel(),iy.ravel()),(Z+gz(X)).ravel());xx=np.arange(G.shape[0])+lo[0]+.5
B=np.maximum(G,np.where((np.arange(G.shape[2])[None,None]+lo[2]+.5)<H[...,None]-1.5,1.2,0).astype(np.float32));Gs=depthsum(B.astype(np.float32),vx,sun,1.,16)
lo2=(920,-260,-8);hi2=(1250,260,92);v2=3.;n=700000;y=rng.uniform(-240,240,n);j=rng.random(n)<.12;y[j]=rng.normal(96,26,j.sum());s=rng.uniform(0,60,n);x,z,h,nx,nz,d=wave.surf(y,s);cl=np.clip(F(fbm,y,s,0*y,(26,20,1),3,2.,.55,91)+.25,0,1);ag=rng.random(n)*6
p=np.stack([x,y,z+gz(x)],1);v=np.stack([nx*9*cl+7,rng.normal(0,3,n),nz*8*cl+cl*13],1);fly(p,v,ag,np.full(n,.06),np.array([6.,1.,2.6]),6.,24.,1.5,.06,-6.,99);Q=grid(lo2,hi2,v2);splat(Q,p,np.full(n,.028/v2**3)*np.exp(-ag/4)*8,np.array(lo2,float),v2);Q=gf(Q,.8);Qs=depthsum(Q,v2,sun,3.,14)
print('G',np.percentile(G[G>1e-4],[50,90,99]),'Q',np.percentile(Q[Q>1e-5],[50,90,99]))
np.savez('w/sprayD.npz',P=P.astype(np.float32),V=V.astype(np.float32),M=M.astype(np.float32),r=r.astype(np.float32),K=K,Gs=Gs,go=np.array(lo,float),gv=vx,Q=Q,Qs=Qs,qo=np.array(lo2,float),qv=v2)
