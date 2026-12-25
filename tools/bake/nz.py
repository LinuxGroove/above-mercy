import numpy as np
from numba import njit,prange
@njit(inline='always')
def _h(x,y,z,s):
    h=(x*374761393+y*668265263+z*2147483647+s*1274126177)&0xffffffff
    h=((h^(h>>13))*1274126177)&0xffffffff
    h=((h^(h>>16))*2246822519)&0xffffffff
    return h^(h>>13)
@njit(inline='always')
def _g(h,x,y,z):
    k=h&15
    u=x if k<8 else y
    v=y if k<4 else (x if (k==12 or k==14) else z)
    return (u if (k&1)==0 else -u)+(v if (k&2)==0 else -v)
@njit(inline='always')
def _f(t):return t*t*t*(t*(t*6-15)+10)
@njit(cache=True)
def pn(x,y,z,s):
    xi=int(np.floor(x));yi=int(np.floor(y));zi=int(np.floor(z))
    x-=xi;y-=yi;z-=zi
    u=_f(x);v=_f(y);w=_f(z)
    a=_g(_h(xi,yi,zi,s),x,y,z);b=_g(_h(xi+1,yi,zi,s),x-1,y,z)
    c=_g(_h(xi,yi+1,zi,s),x,y-1,z);d=_g(_h(xi+1,yi+1,zi,s),x-1,y-1,z)
    e=_g(_h(xi,yi,zi+1,s),x,y,z-1);f=_g(_h(xi+1,yi,zi+1,s),x-1,y,z-1)
    g=_g(_h(xi,yi+1,zi+1,s),x,y-1,z-1);h=_g(_h(xi+1,yi+1,zi+1,s),x-1,y-1,z-1)
    p=a+u*(b-a);q=c+u*(d-c);r=e+u*(f-e);t=g+u*(h-g)
    m=p+v*(q-p);n=r+v*(t-r)
    return m+w*(n-m)
@njit(parallel=True)
def fbm(X,Y,Z,oct,lac,gain,seed):
    o=np.empty(X.size,np.float32)
    for i in prange(X.size):
        a=1.;s=0.;f=1.
        for k in range(oct):
            s+=a*pn(X[i]*f,Y[i]*f,Z[i]*f,seed+k);a*=gain;f*=lac
        o[i]=s
    return o
@njit(parallel=True)
def ridged(X,Y,Z,oct,lac,gain,seed):
    o=np.empty(X.size,np.float32)
    for i in prange(X.size):
        a=1.;s=0.;f=1.;w=1.
        for k in range(oct):
            v=1-abs(pn(X[i]*f,Y[i]*f,Z[i]*f,seed+k));v=v*v*w
            w=min(max(v*2,0.),1.);s+=a*v;a*=gain;f*=lac
        o[i]=s
    return o
@njit(parallel=True)
def worley(X,Y,Z,seed):
    # F1, F2 and cell id
    a=np.empty(X.size,np.float32);b=np.empty(X.size,np.float32);c=np.empty(X.size,np.float32)
    for i in prange(X.size):
        x=X[i];y=Y[i];z=Z[i];xi=int(np.floor(x));yi=int(np.floor(y));zi=int(np.floor(z))
        d1=9.;d2=9.;id=0
        for dx in range(-1,2):
            for dy in range(-1,2):
                for dz in range(-1,2):
                    h=_h(xi+dx,yi+dy,zi+dz,seed)
                    px=xi+dx+(h&1023)/1023.;py=yi+dy+((h>>10)&1023)/1023.;pz=zi+dz+((h>>20)&1023)/1023.
                    d=(px-x)**2+(py-y)**2+(pz-z)**2
                    if d<d1:d2=d1;d1=d;id=h
                    elif d<d2:d2=d
        a[i]=np.sqrt(d1);b[i]=np.sqrt(d2);c[i]=(id%1000)/1000.
    return a,b,c
def F(fn,X,Y,Z,sc,*a):
    X,Y,Z=np.broadcast_arrays(X,Y,Z);sh=X.shape
    if np.isscalar(sc):sc=(sc,)*3
    r=fn(X.ravel().astype(np.float64)/sc[0],Y.ravel().astype(np.float64)/sc[1],Z.ravel().astype(np.float64)/sc[2],*a)
    return tuple(q.reshape(sh) for q in r) if isinstance(r,tuple) else r.reshape(sh)
def ss(a,b,x):
    t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
