# A cloud dome: ray marched cumulus and a high sheet, lit by a low sun, written as a panorama
import numpy as np,sys
from numba import njit,prange
from nz import pn
@njit(inline='always')
def rm(v,a,b,c,d):
    t=(v-a)/(b-a);t=0. if t<0 else(1. if t>1 else t);return c+t*(d-c)
@njit(cache=True)
def dens(x,y,z,lo,hi,cov,sd,det):
    h=(z-lo)/(hi-lo)
    if h<=0 or h>=1:return 0.
    big=pn(x/9000,y/9000,0.,sd)*.9+pn(x/3600,y/3600,z/3600,sd+1)*.55
    m=pn(x/1500,y/1500,z/1300,sd+2)*.5+pn(x/640,y/640,z/560,sd+3)*.27
    prof=rm(h,0,.12,0,1)*rm(h,.25,1.,1,0)
    d=(big+m+cov)*prof-(1-prof)*.25
    if d<=0:return 0.
    if det:
        e=abs(pn(x/260,y/260,z/230,sd+4))*.5+abs(pn(x/110,y/110,z/100,sd+5))*.28+abs(pn(x/48,y/48,z/44,sd+6))*.16
        d=d-e*.42*(1-min(d*1.4,1.))
        if d<=0:return 0.
    return min(d*2.2,1.)
@njit(inline='always')
def hg(c,g):return (1-g*g)/(4*np.pi*(1+g*g-2*g*c)**1.5)
@njit(parallel=True,fastmath=True)
def march(W,H,sx,sy,sz,lo,hi,cov,sig,sd,elmax):
    out=np.zeros((H,W,3),np.float32) # sun part, sky part, alpha
    for j in prange(H):
        el=(1-(j+.5)/H)*elmax+.004
        ce=np.cos(el);se=np.sin(el);R=6371e3
        for i in range(W):
            az=(i+.5)/W*2*np.pi;dx=ce*np.cos(az);dy=ce*np.sin(az);dz=se
            t0=-R*se+np.sqrt((R*se)**2+2*R*lo+lo*lo);t1=-R*se+np.sqrt((R*se)**2+2*R*hi+hi*hi)
            if t0>70000:continue
            n=96;dt=min((t1-t0),16000.)/n;T=1.;S=0.;A=0.
            cs=dx*sx+dy*sy+dz*sz;ph=hg(cs,.72)*.62+hg(cs,-.18)*.38;ph2=hg(cs,.3)
            jj=(((i*73856093)^(j*19349663))&1023)/1023.
            dist=0.
            for k in range(n):
                t=t0+(k+jj)*dt;x=dx*t;y=dy*t;z=dz*t+(x*x+y*y)/(2*R)
                d=dens(x,y,z,lo,hi,cov,sd,True)
                if d<=0:continue
                od=0.;st=60.;q=0.
                for m in range(7):
                    q+=st;od+=dens(x+sx*q,y+sy*q,z+sz*q,lo,hi,cov,sd,m<3)*st;st*=1.7
                od*=sig
                e=ph*np.exp(-od)+ph2*.55*np.exp(-od*.25)+.3/(4*np.pi)*1.3*np.exp(-od*.07)
                pw=1-np.exp(-d*sig*260)*.6
                a=1-np.exp(-d*sig*dt)
                S+=T*a*e*pw;h=(z-lo)/(hi-lo);A+=T*a*(.35+.65*h);dist+=T*a*t;T*=1-a
                if T<.01:break
            al=1-T;f=np.exp(-(dist/max(al,1e-4))/42000.) if al>0 else 0.
            out[j,i,0]=S*f;out[j,i,1]=A*f;out[j,i,2]=al*f
    return out
def make(name,az,el,cov,sig,seed,lo=1500.,hi=4200.,W=6144):
    a,e=np.radians(az),np.radians(el);s=(np.cos(e)*np.cos(a),np.cos(e)*np.sin(a),np.sin(e))
    H=W//4;o=march(W,H,*s,lo,hi,cov,sig,seed,np.pi/2)
    np.savez(f'w/{name}.npz',o=o.astype(np.float16))
    from PIL import Image
    k=np.clip(1-np.exp(-(o[...,0:1]*np.array([1,.72,.45])*7+o[...,1:2]*np.array([.2,.27,.4])*.55+(1-o[...,2:])*np.array([.12,.25,.5])*.8)),0,1)**(1/2.2)
    Image.fromarray((k*255).astype(np.uint8)).resize((1800,450)).save(f'w/{name}.jpg')
if __name__=='__main__':
    make(sys.argv[1],*map(float,sys.argv[2:6]),int(sys.argv[6]),W=int(sys.argv[7]))
