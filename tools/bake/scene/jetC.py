from wat import *
import sys,json
from scipy.ndimage import gaussian_filter as gf
from S import face,dpos,R
from breach import *
from fx import depthsum,dir_
o=json.load(open('w/'+sys.argv[1]+'.json'));sun=dir_(o['az'],o['el']);rng=np.random.default_rng(6);nseed(6);Ps=[];Vs=[];As=[];Ds=[];Ms=[];Rs=[];Ks=[]
def add(p,v,a,k,m,r,per,win,jp,jv,K=0):
    rp=lambda x:np.repeat(x,per,0);n=len(p)*per;ag=np.clip(rp(a)+rng.random(n)*win-win*.5,.001,None);Ps.append(rp(p)+rng.normal(0,1,(n,3))*jp);Vs.append(rp(v)+rng.normal(0,1,(n,3))*jv);As.append(ag);Ds.append(rp(k)*np.exp(rng.normal(0,.35,n)));Ms.append(rp(m)*np.exp(rng.normal(0,.5,n)));Rs.append(np.clip(np.exp(rng.normal(np.log(r),.5,n)),.02,.5));Ks.append(np.full(n,K,np.int8))
def fall(ns,per,out,kick,life,mist,m,r,win,jp,jv,edge=0):
    u=rng.uniform(-48,66.5,ns)
    if edge:u=np.where(rng.random(ns)<.5,-48+np.abs(rng.normal(0,4,ns)),66-np.abs(rng.normal(0,4,ns)))
    a=rng.random(ns)**.85*life;ztop=top(u);f=rng.random(ns)**1.8;z=ztop-f*np.clip(ztop-smooth(u),0,60)*.8;ph=u/215;p=dpos(ph,z,R-2.)
    cl=np.stack([F(fbm,u,a*0+j*7,-a,(9,1,.35),4,2.2,.6,40+j) for j in range(3)],1)
    sp=V0*(1+.22*F(fbm,u,0*u,0*u,(16,1,1),3,2.,.5,12))*out*np.exp(rng.normal(0,.10,ns))
    v=np.stack([np.cos(ph)*sp,-np.sin(ph)*sp+u*.12,0*sp],1)+cl*kick*np.array([1.,1.2,1.])+rng.normal(0,1,(ns,3))*kick*.18
    k=np.where(rng.random(ns)<mist,10**rng.uniform(-2.,-1.2,ns),10**rng.uniform(-3.6,-2.6,ns));add(p,v,a,k,np.exp(rng.normal(-.5,.9,ns))*m,r,per,win,jp,jv)
fall(30000,60,1.06,8.,5.6,.12,.010,.09,.30,.45,.35);fall(9000,80,1.25,15.,5.,.15,.010,.07,.45,.5,.5);fall(7000,70,1.0,12.,5.,.15,.010,.07,.4,.5,.5,edge=1)
# thrown up off the canyon floor
ns=16000;a=rng.random(ns)**.8*6;x=60+rng.gamma(2.2,38,ns);y=rng.normal(5,34,ns);cl=np.clip(F(fbm,x,y,a*4,(22,22,9),3,2.,.55,60)+.28,0,1);v=np.stack([rng.normal(7,7,ns)+cl*10,rng.normal(0,6,ns),np.abs(rng.normal(4,8,ns))+cl*52*np.exp(-((x-110)/110)**2)],1)
add(np.stack([x,y,14+0*x],1),v,a,10**rng.uniform(-2.8,-1.4,ns),np.exp(rng.normal(-.4,.8,ns))*.012,.09,60,.30,.8,.6)
# trailing off the broken concrete
c=np.load('w/chunks.npy');ch=c[rng.choice(len(c),9000,p=c[:,6]**1.6/(c[:,6]**1.6).sum())];tau=rng.random(9000)**1.4*1.5;w=ch[:,6:7]*.30;
P0=ch[:,:3]-ch[:,3:6]*tau[:,None]+rng.normal(0,1,(9000,3))*w*(1+tau[:,None]);dust=rng.random(9000)<.35;kk=np.full(9000,.002)
for q,K in((~dust,0),(dust,2)):add(P0[q],ch[q,3:6]*.6+rng.normal(0,1.5,(q.sum(),3)),tau[q]*.35,kk[q]*8,np.full(q.sum(),.006 if K==0 else .004),.05,22,.05,.25,.6,K)
P,V,A,D,M,r,K=[np.concatenate(q) for q in(Ps,Vs,As,Ds,Ms,Rs,Ks)];P=P.astype(np.float64);V=V.astype(np.float64);print(len(P),flush=True)
fly(P,V,A,D,np.array([3.,1.,1.]),5.,26.,9.81,.05,2.,51)
r=r*(1+.25*A);lo=(-30,-150,-12);hi=(330,150,215);vx=1.6;G=grid(lo,hi,vx);splat(G,P,(M/vx**3).astype(np.float64),np.array(lo,float),vx);G=gf(G,.6);Gs=depthsum(G,vx,sun,1.6,14)
lo2=(-20,-190,-12);hi2=(560,190,330);v2=4.;n=1300000;x=60+rng.gamma(2.2,42,n);y=rng.normal(5,36,n);s=np.stack([x,y,8+rng.random(n)*8],1);ag=rng.random(n)*11;cl=np.clip(F(fbm,x,y,ag*3,(40,40,12),3,2.,.55,70)+.3,0,1);Vv=np.stack([rng.normal(12,8,n),rng.normal(0,8,n),np.abs(rng.normal(0,9,n))+cl*46],1)
fly(s,Vv,ag,np.full(n,.05),np.array([7.,1.5,5.]),13.,55.,.8,.08,-9.,99);Q=grid(lo2,hi2,v2);splat(Q,s,np.full(n,.085/v2**3)*np.exp(-ag/9)*30,np.array(lo2,float),v2)
hv=D>.010;splat(Q,P[hv],(M[hv]*.30/v2**3).astype(np.float64),np.array(lo2,float),v2);Q=gf(Q,.8)
for ax in range(2):n_=Q.shape[ax];e_=np.clip(np.minimum(np.arange(n_),n_-1-np.arange(n_))/12.,0,1);Q=(Q*np.expand_dims(e_,tuple(a for a in range(3) if a!=ax)).astype(np.float32))
Qs=depthsum(Q,v2,sun,4.,14);print('G',np.percentile(G[G>1e-4],[50,90,99]),'Q',np.percentile(Q[Q>1e-5],[50,90,99]))
np.savez('w/sprayC.npz',P=P.astype(np.float32),V=V.astype(np.float32),M=M.astype(np.float32),r=r.astype(np.float32),K=K,G=G,Gs=Gs,go=np.array(lo,float),gv=vx,Q=Q,Qs=Qs,qo=np.array(lo2,float),qv=v2)
