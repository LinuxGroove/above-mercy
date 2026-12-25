from wat import *
import sys,json
from scipy.ndimage import gaussian_filter as gf
from S import face
from fx import depthsum,dir_
o=json.load(open('w/'+sys.argv[1]+'.json'));U0,Z0=o['U0'],o['Z0'];rng=np.random.default_rng(5);nseed(5)
m=np.load('w/patch_main.npy');m=m[m[:,0]>-.05];Ps=[];Vs=[];As=[];Ds=[];Ms=[]
w=F(fbm,m[:,0],0*m[:,0],m[:,1],1.3,3,2.,.5,8);pr=np.clip(w+.12,0.02,1)**1.5*np.clip((m[:,0]+.1)/.8,.05,1);pr/=pr.sum()
def emit(ns,per,v0,spread,life,mist,q,win):
    i=rng.choice(len(m),ns,p=pr);u=m[i,0]+rng.normal(0,.012,ns);z=m[i,1]+rng.normal(0,.012,ns);p,n=face(U0+u,Z0+z,np.full(ns,-.05));loc=np.clip(pr[i]/pr.max(),.05,1)**.35
    sp=v0*loc*np.exp(rng.normal(0,.16,ns));V=n*sp[:,None]+rng.normal(0,1,(ns,3))*sp[:,None]*spread;a0=rng.random(ns)**.9*life
    k=np.where(rng.random(ns)<mist,10**rng.uniform(-1.2,-.2,ns),10**rng.uniform(-2.6,-1.5,ns));r=lambda x:np.repeat(x,per,0);nn=ns*per;ag=np.clip(r(a0)+rng.random(nn)*win,.001,None)
    Ps.append(r(p)+rng.normal(0,.006,(nn,3)));Vs.append(r(V)+rng.normal(0,.12,(nn,3)));As.append(ag);Ds.append(r(k)*np.exp(rng.normal(0,.3,nn)));Ms.append(r(np.exp(rng.normal(-.5,1.,ns)))*q)
emit(26000,60,13.,.055,1.5,.25,1.,.05);emit(9000,80,7.,.12,.9,.5,.5,.05);emit(16000,40,3.,.35,.5,.8,.35,.08)
P=np.concatenate(Ps);V=np.concatenate(Vs);A=np.concatenate(As);D=np.concatenate(Ds);M=np.concatenate(Ms)
fly(P,V,A,D,np.array([.6,-.5,.2]),1.0,2.,9.81,.012,-9.,31)
M=M*1.35e-5*(1+2.5*np.exp(-A/.06));r=np.where(D>.05,.006+.02*A,.0022+.001*A)
# grout: from the lance to the crack, and what bounces off
tip=np.array(o['tip']);p0=np.array(o['p0']);n=np.array(o['n']);t=np.array(o['t']);d=p0-tip;ln=np.linalg.norm(d);d/=ln;ng=90000;a=rng.random(ng);e=rng.normal(0,1,(ng,3));e-=d*(e@d)[:,None]
sm=F(fbm,a*3,0*a,e[:,0]*.3,1.,3,2.,.5,4);Pg=tip+d*(a*ln*1.02)[:,None]+e*(.007+.030*a)[:,None]*(1+.8*sm)[:,None];Vg=d*9.+e*.5
nb=60000;ab=rng.random(nb)**.6*.35;eb=rng.normal(0,1,(nb,3));eb/=np.linalg.norm(eb,axis=1,keepdims=True);vb=(eb+n*.8)*np.exp(rng.normal(.3,.7,nb))[:,None];Pb=p0+vb*ab[:,None]*np.exp(-ab*1.5)[:,None]-np.array([0,0,4.9])*(ab**2)[:,None]+rng.normal(0,.03,(nb,3))
P=np.concatenate([P,Pg,Pb]);V=np.concatenate([V,Vg,vb]);r=np.concatenate([r,np.full(ng,.0035),np.full(nb,.0028)]);M=np.concatenate([M,np.full(ng,6e-5),np.exp(rng.normal(0,.9,nb))*2e-5]);K=np.concatenate([np.zeros(len(A),np.int8),np.ones(ng+nb,np.int8)])
q=(P>p0-14).all(1)&(P<p0+18).all(1);P,V,r,M,K=[x[q] for x in(P,V,r,M,K)]
vx=.10;lo=P.min(0)-.3;hi=np.minimum(P.max(0)+.3,lo+[18,22,22]);G=grid(lo,hi,vx);splat(G,P,(M/vx**3).astype(np.float64),lo,vx);G=gf(G,.7);sun=dir_(o['az'],o['el']);Gs=depthsum(G,vx,sun,.1,16)
print(len(P),G.shape,np.percentile(G[G>1e-4],[50,90,99]),np.percentile(Gs[G>1e-3],[50,90,99]))
np.savez('w/'+sys.argv[1]+'_spray.npz',P=P.astype(np.float32),V=V.astype(np.float32),M=M.astype(np.float32),r=r.astype(np.float32),K=K,Gs=Gs,go=lo,gv=vx)
