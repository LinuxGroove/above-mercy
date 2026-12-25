from wat import *
import sys
from scipy.ndimage import gaussian_filter as gf
from S import face
rng=np.random.default_rng(3);nseed(3)
L=json.load(open('w/leaks.json'));C=json.load(open('w/cracks.json'))['cracks']
power=[1.15,.62,1.3,.8,.4,.75,.5,.36,.34]
Ps=[];Vs=[];As=[];Ds=[];Ms=[]
def emit(u,z,ns,per,q,life,mist,spread,v0,win=.35):
    # strands: water tears into ropes, each a run of drops that left the crack together
    i=rng.integers(0,len(u),ns);u=u[i]+rng.normal(0,.10,ns);z=z[i]+rng.normal(0,.08,ns);p,nn=face(u,z)
    sp=np.sqrt(2*9.81*np.maximum(200-z,2))*v0*np.exp(rng.normal(0,.13,ns));V=nn*sp[:,None]+rng.normal(0,1,(ns,3))*sp[:,None]*spread*np.array([.7,1.25,.8])
    a0=rng.random(ns)**.85*life;pul=F(fbm,-a0,0*a0+q*13,0*a0,(.30,1,1),3,2.,.6,9);ms=np.exp(rng.normal(-.6,1.0,ns))*np.clip(1+1.6*pul,.08,3)
    k=np.where(rng.random(ns)<mist,10**rng.uniform(-1.7,-.8,ns),10**rng.uniform(-3.1,-2.1,ns))
    r=lambda x:np.repeat(x,per,0)
    n=ns*per;ag=np.clip(r(a0)+rng.random(n)*win*rng.choice([.4,1,1.8],ns).repeat(per),0.002,None);wd=.012+.016*ag
    Ps.append(r(p)+rng.normal(0,.03,(n,3)));Vs.append(r(V)+rng.normal(0,1,(n,3))*wd[:,None]*4.);As.append(ag);Ds.append(r(k)*np.exp(rng.normal(0,.25,n)));Ms.append(r(ms)*q)
for (u,z),pw in zip(L,power):
    best=[]
    for p,w,d in C:
        p=np.array(p);dd=np.hypot(p[:,0]-u,p[:,1]-z);j=dd<7*pw+1.5
        if j.any() and d<2:best.append(p[j])
    seg=np.concatenate(best);d=np.hypot(seg[:,0]-u,seg[:,1]-z);pr=np.exp(-(d/(3.6*pw+.4))**2);seg=seg[rng.choice(len(seg),6000,p=pr/pr.sum())]
    emit(seg[:,0],seg[:,1],int(15000*pw),90,pw,7.,.22,.050,.50)
P=np.concatenate([np.array(p) for p,w,d in C if d<2]);Wd=np.concatenate([np.array(w) for p,w,d in C if d<2]);pr=Wd**1.6*(F(fbm,P[:,0],0*P[:,0],P[:,1],7,3,2.,.5,5)>.02);pr/=pr.sum()
j=rng.choice(len(P),9000,p=pr);emit(P[j,0],P[j,1],16000,50,.10,3.,.55,.16,.33,.25)
P=np.concatenate(Ps).astype(np.float64);V=np.concatenate(Vs).astype(np.float64);A=np.concatenate(As);D=np.concatenate(Ds);M=np.concatenate(Ms)
fly(P,V,A,D,np.array([1.,2.,.2]),1.6,9.,9.81,.03,-9.,77)
print(len(P),P.min(0),P.max(0))
lo=(8,-150,-12);hi=(200,150,185);vx=.8
from fx import depthsum,dir_
G=grid(lo,hi,vx);sg=(M/2000*2.6*(1+3.5*np.exp(-A/.35))).astype(np.float32)          # square metres of cover carried by each drop
splat(G,P,sg/vx**3,np.array(lo,float),vx);G=gf(G,.6)
lo2=(8,-190,-12);hi2=(420,190,205);v2=2.5
rb=np.random.default_rng(9);n=2500000;src=P[(P[:,2]<4)];w=rb.integers(0,len(src),n);s=src[w].copy()
s[:,2]=-6+rb.random(n)*3;Vv=np.stack([rb.normal(3,6,n),rb.normal(0,7,n),np.abs(rb.normal(0,13,n))],1);ag=rb.random(n)*20
fly(s,Vv,ag,np.full(n,.12),np.array([2.,1.5,3.4]),9.,34.,.35,.06,-9.,99)
Q=grid(lo2,hi2,v2);splat(Q,s,np.full(n,60./2000/v2**3,np.float32)*np.exp(-ag/9).astype(np.float32),np.array(lo2,float),v2)
hv=D>.014;splat(Q,P[hv],(M[hv]/2000*.5/v2**3).astype(np.float32),np.array(lo2,float),v2);Q=gf(Q,.8)
for ax in range(2):
    n_=Q.shape[ax];e_=np.clip(np.minimum(np.arange(n_),n_-1-np.arange(n_))/14.,0,1);Q=(Q*np.expand_dims(e_,tuple(a for a in range(3) if a!=ax)).astype(np.float32))
sun=dir_(float(sys.argv[1]),float(sys.argv[2])) if len(sys.argv)>2 else dir_(62,31);Gs=depthsum(G,vx,sun,.8,16);Qs=depthsum(Q,v2,sun,2.5,16)
print('spray',G.max(),np.percentile(G[G>1e-5],[50,90,99]),'mist',Q.max(),np.percentile(Q[Q>1e-6],[50,90,99]))
r=np.where(D>.014,.05+.05*A,.012+.012*A).astype(np.float32)
np.savez('w/'+(sys.argv[3] if len(sys.argv)>3 else 'spray')+'.npz',P=P.astype(np.float32),V=V.astype(np.float32),M=sg,r=r,G=G,Gs=Gs,go=np.array(lo,float),gv=vx,Q=Q,Qs=Qs,qo=np.array(lo2,float),qv=v2)
