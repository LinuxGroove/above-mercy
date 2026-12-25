import numpy as np,json
from numba import njit,prange
from nz import pn,F,fbm,ridged,ss
@njit(cache=True)
def nseed(s):np.random.seed(s)
@njit(parallel=True,cache=True)
def fly(P,V,age,drag,wind,turb,tsc,g,dt,floor,seed):
    # ballistic drops with drag against moving, turbulent air
    n=len(P)
    for i in prange(n):
        x,y,z=P[i];u,v,w=V[i];t=0.;k=drag[i]
        while t<age[i]:
            h=min(dt*(1+t*.8),age[i]-t)
            q=age[i]-t  # position in the air at this moment
            a=pn(x/tsc,y/tsc,z/tsc+q*.0,seed);b=pn(x/tsc+31,y/tsc,z/tsc,seed+1);c=pn(x/tsc,y/tsc+17,z/tsc,seed+2)
            a2=pn(x/tsc*3.1,y/tsc*3.1,z/tsc*3.1,seed+3);b2=pn(x/tsc*3.1+9,y/tsc*3.1,z/tsc*3.1,seed+4);c2=pn(x/tsc*3.1,y/tsc*3.1+5,z/tsc*3.1,seed+5)
            wx=wind[0]+turb*(a+.5*a2);wy=wind[1]+turb*(b+.5*b2);wz=wind[2]+turb*(c+.5*c2)
            du=u-wx;dv=v-wy;dw=w-wz;s=np.sqrt(du*du+dv*dv+dw*dw)
            f=min(k*(s+.6)*h,.92)
            u-=du*f;v-=dv*f;w-=dw*f+g*h*(1-f)
            x+=u*h;y+=v*h;z+=w*h;t+=h
            if z<floor:
                z=floor+abs(pn(x*.7,y*.7,t,seed+6))*6*min(1.,k*30);w=abs(w)*.10;u*=.55;v*=.55
        P[i,0]=x;P[i,1]=y;P[i,2]=z;V[i,0]=u;V[i,1]=v;V[i,2]=w
@njit(cache=True)
def splat(G,P,m,o,vx):
    a,b,c=G.shape
    for i in range(len(P)):
        x=(P[i,0]-o[0])/vx-.5;y=(P[i,1]-o[1])/vx-.5;z=(P[i,2]-o[2])/vx-.5
        X=int(np.floor(x));Y=int(np.floor(y));Z=int(np.floor(z))
        if X<0 or Y<0 or Z<0 or X>=a-1 or Y>=b-1 or Z>=c-1:continue
        x-=X;y-=Y;z-=Z;q=m[i]
        G[X,Y,Z]+=q*(1-x)*(1-y)*(1-z);G[X+1,Y,Z]+=q*x*(1-y)*(1-z);G[X,Y+1,Z]+=q*(1-x)*y*(1-z);G[X+1,Y+1,Z]+=q*x*y*(1-z)
        G[X,Y,Z+1]+=q*(1-x)*(1-y)*z;G[X+1,Y,Z+1]+=q*x*(1-y)*z;G[X,Y+1,Z+1]+=q*(1-x)*y*z;G[X+1,Y+1,Z+1]+=q*x*y*z
def vdb(path,grids):
    import bpy;bpy.utils.expose_bundled_modules();import openvdb as v
    L=[]
    for name,G,o,vx,tol in grids:
        g=v.FloatGrid();g.name=name;g.gridClass=v.GridClass.FOG_VOLUME;g.copyFromArray(G,tolerance=tol)
        t=v.createLinearTransform(voxelSize=vx);t.postTranslate(tuple(float(q)+vx/2 for q in o));g.transform=t;g.saveFloatAsHalf=True;L.append(g)
    v.write(path,grids=L)
def grid(lo,hi,vx):
    n=np.ceil((np.array(hi)-np.array(lo))/vx).astype(int);return np.zeros(n,np.float32)
