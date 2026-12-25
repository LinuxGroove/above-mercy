# Air and water, lit and laid over the Cycles picture: a fog grid in front of the camera, and spray drawn drop by drop
import numpy as np,math,sys,OpenEXR
from numba import njit,prange
from scipy.ndimage import map_coordinates as mc,gaussian_filter as gf,zoom
from nz import pn
W='/root/dam/w/'
def readexr(f):
    with OpenEXR.File(f) as e:
        out={}
        for p in e.parts:
            for k,c in p.channels.items():out[k]=np.array(c.pixels)
        return out
def ss(a,b,x):t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
class Cam:
    def __init__(s,f):
        d=np.load(f);s.M=d['M'];s.w,s.h=int(d['w']),int(d['h']);s.f=float(d['lens'])/36*s.w;s.o=s.M[:3,3];s.R=s.M[:3,:3]
    def rays(s,w,h):
        x=(np.arange(w)+.5)/w*s.w-s.w/2;y=s.h/2-(np.arange(h)+.5)/h*s.h;X,Y=np.meshgrid(x,y)
        d=np.stack([X/s.f,Y/s.f,-np.ones_like(X)],-1)@s.R.T;return d   # per metre of depth
    def proj(s,P):
        q=(P-s.o)@s.R;z=-q[:,2];return s.w/2+q[:,0]/z*s.f,s.h/2-q[:,1]/z*s.f,z
def dir_(az,el):a,e=math.radians(az),math.radians(el);return np.array([math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)])
def shadowmap(az,el,x0=-900,x1=2600,y0=-900,y1=900,s=3.,dam=True):
    # height under which each spot is in shade
    d=np.load(W+'mid.npz');X,Y=np.meshgrid(np.arange(x0,x1,s),np.arange(y0,y1,s))
    H=mc(d['H'],[(Y-d['y'][0])/6.,(X-d['x'][0])/6.],order=1,mode='nearest')
    n=np.load(W+'near.npz');i=[(Y-n['y'][0])/2.,(X-n['x'][0])/2.];ok=(i[0]>0)&(i[1]>0)&(i[0]<n['H'].shape[0]-1)&(i[1]<n['H'].shape[1]-1);H=np.where(ok,mc(n['H'],i,order=1,mode='nearest'),H)
    if dam:
        r=np.hypot(X-260,Y);t=260-r;u=np.clip((t-13.7)/128,0,1.2)**(1/1.55);z=210-u*210
        H=np.where((t>0)&(t<13.7)&(X<200),np.maximum(H,211),np.where((t>=13.7)&(X<200)&(t<150),np.maximum(H,z),H))
    S=np.full(H.shape,-1e4);c,q=math.cos(math.radians(az)),math.sin(math.radians(az));tn=math.tan(math.radians(el))
    L=6.
    while L<1500:
        S=np.maximum(S,mc(H,[(Y+q*L-y0)/s,(X+c*L-x0)/s],order=1,mode='nearest')-L*tn);L*=1.035
    return S,(x0,y0,s)
@njit(cache=True,inline='always')
def bil(A,x,y):
    h,w=A.shape;x=min(max(x,0.),w-1.001);y=min(max(y,0.),h-1.001);i=int(x);j=int(y);a=x-i;b=y-j
    return (A[j,i]*(1-a)+A[j,i+1]*a)*(1-b)+(A[j+1,i]*(1-a)+A[j+1,i+1]*a)*b
@njit(cache=True,inline='always')
def tri(G,x,y,z):
    a,b,c=G.shape
    if x<0 or y<0 or z<0 or x>=a-1 or y>=b-1 or z>=c-1:return 0.
    i=int(x);j=int(y);k=int(z);x-=i;y-=j;z-=k
    p=(G[i,j,k]*(1-x)+G[i+1,j,k]*x)*(1-y)+(G[i,j+1,k]*(1-x)+G[i+1,j+1,k]*x)*y
    q=(G[i,j,k+1]*(1-x)+G[i+1,j,k+1]*x)*(1-y)+(G[i,j+1,k+1]*(1-x)+G[i+1,j+1,k+1]*x)*y
    return p*(1-z)+q*z
@njit(parallel=True,cache=True)
def depthsum(G,vx,d,step,n):  # optical depth toward the light
    o=np.zeros_like(G);a,b,c=G.shape
    for i in prange(a):
        for j in range(b):
            for k in range(c):
                s=0.;st=step;t=st*.5
                for m in range(n):
                    s+=tri(G,i+d[0]*t/vx,j+d[1]*t/vx,k+d[2]*t/vx)*st;t+=st*.5;st*=1.25;t+=st*.5
                o[i,j,k]=s
    return o
@njit(cache=True,inline='always')
def hg(c,g):return (1-g*g)/(4*np.pi*(1+g*g-2*g*c)**1.5)
@njit(parallel=True,cache=True)
def fog(D,o,Q,Qs,qo,qv,S,so,sun,base,hz0,hzh,far,ns,g1,sc,ac,ms):
    # D: h,w,3 rays per metre of depth. Returns cumulative scatter and transmittance per slice (slices squared in depth)
    h,w,_=D.shape;L=np.zeros((h,w,ns,3),np.float32);T=np.ones((h,w,ns),np.float32)
    for j in prange(h):
        for i in range(w):
            dx,dy,dz=D[j,i];ln=np.sqrt(dx*dx+dy*dy+dz*dz);cs=(dx*sun[0]+dy*sun[1]+dz*sun[2])/ln
            ph=hg(cs,g1)*.75+hg(cs,-.15)*.25;phm=hg(cs,.80)*.45+hg(cs,.2)*.55
            t=1.;l0=l1=l2=0.;jj=((i*73856093)^(j*19349663))&255
            for k in range(ns):
                a=far*(k/ns)**2.6;b=far*((k+1)/ns)**2.6;nsub=3
                for q in range(nsub):
                    z=a+(b-a)*(q+(jj+.5)/256.)/nsub;x=o[0]+dx*z;y=o[1]+dy*z;zz=o[2]+dz*z
                    hd=base*np.exp(-max(zz-hz0,0.)/hzh)*(1.+.5*pn(x/160.,y/160.,zz/70.,5))
                    m=tri(Q,(x-qo[0])/qv-.5,(y-qo[1])/qv-.5,(zz-qo[2])/qv-.5) if Q.size>8 else 0.
                    st=hd+m
                    if st<=1e-9:continue
                    vs=(zz-bil(S,(x-so[0])/so[2],(y-so[1])/so[2]))/10.+.5;vs=min(max(vs,0.),1.)
                    od=tri(Qs,(x-qo[0])/qv-.5,(y-qo[1])/qv-.5,(zz-qo[2])/qv-.5) if Q.size>8 else 0.
                    mm=m/st;p=ph*(1-mm)+phm*mm
                    e=np.exp(-od)*p+ms*mm*np.exp(-od*.22)*.09
                    dl=(b-a)/nsub*ln;al=1-np.exp(-st*dl);v=vs*e;am=(.55+.45*vs)*(1-mm)+mm*(.75+.45*vs)
                    l0+=t*al*(sc[0]*v+ac[0]*am);l1+=t*al*(sc[1]*v+ac[1]*am);l2+=t*al*(sc[2]*v+ac[2]*am);t*=1-al
                L[j,i,k,0]=l0;L[j,i,k,1]=l1;L[j,i,k,2]=l2;T[j,i,k]=t
    return L,T
@njit(cache=True)
def foglook(L,T,far,x,y,z,w,h):
    H,W_,ns=T.shape;u=min(max(x/w*W_-.5,0.),W_-1.001);v=min(max(y/h*H-.5,0.),H-1.001);s=(min(z/far,1.))**(1/2.6)*ns-1.
    i=int(u);j=int(v);a=u-i;b=v-j
    if s<0:
        f=max(s+1,0.);k=0
        def_=1
    else:def_=0;k=min(int(s),ns-2);f=min(s-k,1.)
    r0=r1=r2=0.;t=0.
    for (jj,wj) in((j,1-b),(j+1,b)):
        for (ii,wi) in((i,1-a),(i+1,a)):
            q=wi*wj
            if def_:
                r0+=q*L[jj,ii,0,0]*f;r1+=q*L[jj,ii,0,1]*f;r2+=q*L[jj,ii,0,2]*f;t+=q*(1-f+f*T[jj,ii,0])
            else:
                r0+=q*(L[jj,ii,k,0]*(1-f)+L[jj,ii,k+1,0]*f);r1+=q*(L[jj,ii,k,1]*(1-f)+L[jj,ii,k+1,1]*f);r2+=q*(L[jj,ii,k,2]*(1-f)+L[jj,ii,k+1,2]*f);t+=q*(T[jj,ii,k]*(1-f)+T[jj,ii,k+1]*f)
    return r0,r1,r2,t
@njit(parallel=True,cache=True)
def fogapply(C,Z,L,T,far):
    h,w,_=C.shape
    for j in prange(h):
        for i in range(w):
            a,b,c,t=foglook(L,T,far,i+.5,j+.5,Z[j,i],w,h);C[j,i,0]=C[j,i,0]*t+a;C[j,i,1]=C[j,i,1]*t+b;C[j,i,2]=C[j,i,2]*t+c
@njit(parallel=True,cache=True)
def light(P,S,so,Gs,go,gv,sun,vd,sc,ac,g):   # colour of each drop
    n=len(P);o=np.empty((n,3),np.float32)
    for i in prange(n):
        x,y,z=P[i];vs=(z-bil(S,(x-so[0])/so[2],(y-so[1])/so[2]))/6.+.5;vs=min(max(vs,0.),1.)
        od=tri(Gs,(x-go[0])/gv-.5,(y-go[1])/gv-.5,(z-go[2])/gv-.5)
        c=vd[i,0]*sun[0]+vd[i,1]*sun[1]+vd[i,2]*sun[2]
        p=(hg(c,.82)*.5+hg(c,.1)*.5);e=vs*(np.exp(-od)*p*1.5+np.exp(-od*.3)*.075+np.exp(-od*.07)*.03);am=(.45+.55*np.exp(-od*.18))*(.7+.3*vs)
        for k in range(3):o[i,k]=sc[k]*e+ac[k]*am
    return o
@njit(cache=True)
def spray(C,Tr,Z,X,Y,D,VX,VY,A,Rp,K,order,L,T,far,ks):
    h,w=Z.shape
    for q in range(len(order)):
        n=order[q];z=D[n];ln=np.sqrt(VX[n]**2+VY[n]**2);m=min(max(int(ln/1.0)+1,1),ks);r=Rp[n];al=A[n]/m
        fx=min(max(X[n],0.),w-1.);fy=min(max(Y[n],0.),h-1.);a,b,c,t=foglook(L,T,far,fx,fy,z,w,h)
        c0=K[n,0]*t+a;c1=K[n,1]*t+b;c2=K[n,2]*t+c
        for s in range(m):
            f=(s+.5)/m-.5;x=X[n]+VX[n]*f-.5;y=Y[n]+VY[n]*f-.5
            if r<=.75:
                i=int(np.floor(x));j=int(np.floor(y));u=x-i;v=y-j
                for dj in range(2):
                    for di in range(2):
                        ii=i+di;jj=j+dj
                        if ii<0 or jj<0 or ii>=w or jj>=h or z>Z[jj,ii]:continue
                        g=min(al*(u if di else 1-u)*(v if dj else 1-v),.97)*Tr[jj,ii];C[jj,ii,0]+=g*c0;C[jj,ii,1]+=g*c1;C[jj,ii,2]+=g*c2;Tr[jj,ii]-=g
            else:
                R=int(np.ceil(r*1.6));i=int(round(x));j=int(round(y));nr=al/(3.14159*r*r*.8)
                for jj in range(j-R,j+R+1):
                    for ii in range(i-R,i+R+1):
                        if ii<0 or jj<0 or ii>=w or jj>=h or z>Z[jj,ii]:continue
                        d=((ii-x)**2+(jj-y)**2)/(r*r)
                        if d>2.5:continue
                        g=min(nr*np.exp(-d*1.25),.95)*Tr[jj,ii];C[jj,ii,0]+=g*c0;C[jj,ii,1]+=g*c1;C[jj,ii,2]+=g*c2;Tr[jj,ii]-=g
def grade(C,out,exp=0.,look='AgX - Medium High Contrast',bloom=.06,grain=.012,vig=.22,warm=(1,1,1),ca=0.,seed=1):
    import PyOpenColorIO as oc,glob
    from PIL import Image
    h,w,_=C.shape;C=C*np.array(warm,np.float32);k=h/1080
    if bloom:
        sm=C[::2,::2].copy();sm=np.minimum(sm,60.);b=sum(np.stack([gf(sm[...,c],s*k/2) for c in range(3)],-1)*q for s,q in((4,.35),(14,.28),(45,.22),(130,.15)))
        b=np.stack([zoom(b[...,c],(h/b.shape[0],w/b.shape[1]),order=1) for c in range(3)],-1);C=C*(1-bloom)+b*bloom
    y,x=np.mgrid[0:h,0:w];r=np.hypot((x-w/2)/(w/2),(y-h/2)/(w/2));C=C*(1-vig*ss(.45,1.2,r))[...,None]
    cfg=oc.Config.CreateFromFile(glob.glob('/root/dam/v/lib/python3.13/site-packages/bpy/*/datafiles/colormanagement/config.ocio')[0])
    t=oc.LookTransform() if False else oc.DisplayViewTransform(src='Linear Rec.709',display='sRGB',view='AgX');g=oc.GroupTransform()
    g.appendTransform(oc.ExposureContrastTransform(exposure=exp,style=oc.EXPOSURE_CONTRAST_LINEAR));g.appendTransform(oc.LookTransform(src='Linear Rec.709',dst='Linear Rec.709',looks=look)) if False else None
    vp=oc.LegacyViewingPipeline();vp.setDisplayViewTransform(t)
    if look:vp.setLooksOverrideEnabled(True);vp.setLooksOverride(look)
    p1=cfg.getProcessor(g).getDefaultCPUProcessor() if exp else None;p=vp.getProcessor(cfg).getDefaultCPUProcessor()
    I=np.ascontiguousarray(C.astype(np.float32))*np.float32(2.**exp);p.applyRGB(I)
    rng=np.random.default_rng(seed);n=gf(rng.normal(0,1,(h,w)).astype(np.float32),.55*k)*2.;I=I+(n*grain*(1-.6*I.mean(-1)))[...,None]
    Image.fromarray((np.clip(I,0,1)*255+.5).astype(np.uint8)).save(out,compress_level=3);return I
