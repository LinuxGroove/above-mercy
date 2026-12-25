# The canyon: real cross-sections (USGS elevation, Shoshone Canyon, Wyoming) laid along a straight line, so the town sees the dam
import numpy as np
from scipy.ndimage import map_coordinates as mc, gaussian_filter1d as g1, gaussian_filter as gf
from scipy.interpolate import interp1d
from nz import *
d=np.load('dem/codyh.npz');DEM=d['H'];r=float(d['res'])
P=np.array([(-200,740),(0,735),(100,725),(200,705),(255,690),(290,655),(320,605),(335,580),(400,570),(470,565),(540,545),(640,535),(720,530),(800,505),(880,460),(960,500),(1100,480),(1300,470),(1600,440),(2000,430)],float)
L=np.r_[0,np.cumsum(np.hypot(*np.diff(P,axis=0).T))]
s=np.arange(0,L[-1],1.);px=g1(np.interp(s,L,P[:,0]),25);py=g1(np.interp(s,L,P[:,1]),25)
k=np.argmin(np.hypot(px-290,py-655));S=(s-s[k])*r           # metres downstream of the dam
tx=np.gradient(px);ty=np.gradient(py);m=np.hypot(tx,ty);tx/=m;ty/=m
fx,fy,ftx,fty=[interp1d(S,q,bounds_error=False,fill_value='extrapolate') for q in(px,py,tx,ty)]
BASE=1567.
def floorw(x):  # half width of the flat valley floor
    return 6+ss(420,1100,x)*250+ss(1100,2600,x)*150
def macro(x,y):
    # centre the narrows on the dam and open them to Hoover's width
    b=np.exp(-(x/330.)**2);y=(y-42*b)/(1+.2*b)
    w=floorw(x);a=np.abs(y);n=np.sign(y)*(np.maximum(a-w,0)+np.minimum(a,w)*.06)
    # beyond 420 m squeeze the walls so they stand close over the town
    sq=1+ss(500,1300,x)*.55
    n=n*np.where(np.abs(n)<700,sq,1+(sq-1)*700/np.maximum(np.abs(n),1))
    X=fx(x)-fty(x)*n/r;Y=fy(x)+ftx(x)*n/r
    h=mc(DEM,[np.clip(Y,0,DEM.shape[0]-1),np.clip(X,0,DEM.shape[1]-1)],order=3)-BASE
    fall=-x*.008*(x>0)
    base_line=mc(DEM,[np.clip(fy(x),0,1023),np.clip(fx(x),0,2047)],order=1)-BASE
    h=h-(base_line-fall)*np.exp(-(np.abs(n)/500)**2)*ss(0,260,x)
    return h
def height(x,y,fine=True):
    x,y=np.broadcast_arrays(x.astype(float),y.astype(float))
    wx=F(fbm,x,y,0*x,90,4,2.,.5,3)*16;wy=F(fbm,x,y,0*x+9,90,4,2.,.5,4)*16
    h=macro(x+wx,y+wy).astype(np.float64)
    e=9.;sl=np.hypot(macro(x+wx+e,y+wy)-h,macro(x+wx,y+wy+e)-h)/e
    steep=.22+.78*ss(.35,1.1,sl)
    fallz=np.where(x>0,-x*.008,0)
    w=floorw(x);jag=F(fbm,x,0*x+np.sign(y)*50,0*x,330,4,2.,.5,55)*95*ss(500,1000,x)
    wall=ss(w*.98+6,w*1.0+90,np.abs(y+wy*.6)+jag)
    rel=h-fallz
    # river cut: steepen the inner gorge so the rock stands up
    rel=np.where(rel>0,rel+wall*ss(0,60,rel)*(1-ss(150,420,rel))*30,rel)
    # ribs and gullies running down the walls
    rib=F(ridged,x,y,rel*.18,(75,75,75),5,2.1,.52,11)-.95
    rel=rel+wall*steep*rib*30*ss(5,90,rel)
    # beds: soft and hard bands of rock, tilted a little
    tilt=rel+x*.05+y*.035+F(fbm,x,y,0*x,210,3,2.,.5,21)*16
    for per,amt in((46,.62),(15,.55),(5.2,.5)):
        q=tilt/per;f=q-np.floor(q);st=ss(.12,.62,f)
        rel=rel+wall*(.35+.65*steep)*ss(8,50,rel)*(st-f)*per*amt
    if fine:
        rel=rel+wall*steep*(F(ridged,x,y,rel,(16,16,16),5,2.15,.55,31)-.9)*5.5*ss(3,30,rel)
    # valley floor: benches, a channel with the river
    fl=1-wall
    ch=np.abs(y-20*np.sin(x/260.)-np.where(x>700,(x-700)*.02,0))
    cw=22+ss(300,900,x)*8
    bed=-5.5*(1-ss(cw*.7,cw*1.6,ch))
    fz=F(fbm,x,y,0*x,140,5,2.,.5,41)*2.2*ss(cw,cw*3,ch)+bed+ss(cw*1.5,cw*2.4,ch)*2.5
    fz=np.where(x>40,fz,rel*0)
    rel=np.where(x>40,rel*wall+fz*fl+np.minimum(rel,0)*fl*0,rel)
    return rel+fallz,wall
if __name__=='__main__':
    from PIL import Image
    x=np.arange(-1500,4000,6.);y=np.arange(-1300,1300,6.)
    X,Y=np.meshgrid(x,y);H,w=height(X,Y);np.save('w/prev.npy',H)
    gy,gx=np.gradient(H,6.);sh=np.clip((-gx*.6-gy*.5+.8)/np.sqrt(1+gx*gx+gy*gy),0,1)
    lake=(X<0)&(H<200)
    im=np.stack([sh]*3,-1);im[lake]*=[.4,.6,1]
    Image.fromarray((im*235).astype(np.uint8)).save('w/prev.png')
    for a in(-300,-100,0,50,200,600,1200,2000):
        i=np.argmin(abs(x-a));q=H[:,i];print(a,[(int(v),int(q[np.argmin(abs(y-v))])) for v in(-600,-400,-300,-200,-150,-100,-50,0,50,100,150,200,300,400,600)])
