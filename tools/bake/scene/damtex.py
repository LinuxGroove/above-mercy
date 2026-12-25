# The downstream face: colour, height, roughness at ~6 cm, and the crack network the jets come from
import numpy as np,sys,json
from nz import *
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter as gf, gaussian_filter1d as g1, zoom
from skimage.graph import route_through_array
W,HH=7680,4096;PHI=62.;Z0,Z1=-14.,210.;RM=215.
U=np.linspace(-PHI,PHI,W)*np.pi/180*RM;V=np.linspace(Z1,Z0,HH)   # metres
x,z=np.meshgrid(U,V)
px=U[1]-U[0];pz=V[0]-V[1]
rng=np.random.default_rng(7)
O=0*x
def N(sx,sz,o,s,g=.5,l=2.):return F(fbm,x,O,z,(sx,1,sz),o,l,g,s)
# --- colour of old concrete
base=np.array([.43,.395,.345])
tone=N(38,30,4,1)*.10+N(6,5,5,2)*.055+N(.7,.7,4,3,.6)*.05
# each pour: columns 15.2 m, lifts 1.52 m (five feet)
c=np.floor(x/15.2).astype(int);l=np.floor(z/1.524).astype(int)
rt=rng.normal(0,1,(64,200));tone+=rt[c%64,l%200]*.013+rng.normal(0,1,64)[c%64]*.018+rng.normal(0,1,200)[(l//5)%200]*.012
jx=np.abs((x/15.2+.5)%1-.5)*15.2;jz=np.abs((z/1.524+.5)%1-.5)*1.524;jz5=np.abs((z/7.62+.5)%1-.5)*7.62
joint=np.exp(-(jx/.07)**2);lift=np.exp(-(jz/.05)**2)*(.35+.65*ss(-.1,.35,N(9,1.5,2,5)));lift5=np.exp(-(jz5/.07)**2)
# rain and mineral streaks: columns of noise dragged down the face
def streak(w,seed,ln):
    a=F(fbm,x+F(fbm,O,O,z,14,2,2.,.5,seed+90)*1.1,O,z,(w,1,ln),4,2.1,.55,seed);return a
s1=ss(.05,.65,streak(2.2,20,120));s2=ss(.12,.7,streak(.6,24,60));s3=ss(.1,.6,streak(7,28,160))
top=ss(60,210,z)
dark=np.clip(s1*.34*(.35+.65*top)+s2*.22*(.3+.7*top)+s3*.24,0,1)
wh=ss(.22,.75,streak(.9,40,38))*ss(0,.5,N(26,20,3,44))*.5       # lime
rust=ss(.35,.8,streak(.5,50,30))*ss(.15,.5,N(18,25,2,54))*.6
col=base[None,None]*(1+tone[...,None])
col*=1-dark[...,None]*np.array([.62,.60,.56])
col+=wh[...,None]*np.array([.23,.23,.215]);col=col*(1-rust[...,None]*.5)+rust[...,None]*np.array([.25,.13,.06])*.5
col*=1-(joint*.42+lift*.10+lift5*.16)[...,None]
h=N(.5,.5,4,60)*.012+N(5,5,3,61)*.03-joint*.05-lift*.012-lift5*.02
rough=.86-dark*.08+N(3,3,3,62)*.05
# --- cracks: the cheapest path through concrete whose strength is noise, which is what a crack is
S=.3;cu=np.arange(U[0],U[-1],S);cv=np.arange(Z1,Z0,-S);CX,CZ=np.meshgrid(cu,cv)
f1,f2,_=F(worley,CX,0*CX,CZ,2.6,71);g1_,g2_,_=F(worley,CX,0*CX,CZ,9.,72)
cost=.25+np.clip((f2-f1)*2.6,0,1.6)+np.clip((g2_-g1_)*1.6,0,1)+np.abs(F(fbm,CX,0*CX,CZ,30,3,2.,.5,73))*1.5
def path(a,b,jit):
    ia=(int((Z1-a[1])/S),int((a[0]-cu[0])/S));ib=(int((Z1-b[1])/S),int((b[0]-cu[0])/S))
    p,_=route_through_array(cost*jit,ia,ib,fully_connected=True,geometric=True);p=np.array(p,float)
    q=np.stack([cu[0]+p[:,1]*S,Z1-p[:,0]*S],1);q=q[::2]
    q=np.stack([g1(q[:,0],.8),g1(q[:,1],.8)],1)
    for k in range(3):   # fractal midpoints down to ~8 cm
        d=np.diff(q,axis=0);L=np.hypot(d[:,0],d[:,1]);m=(q[1:]+q[:-1])/2+np.stack([-d[:,1],d[:,0]],1)*rng.normal(0,.16,len(d))[:,None]
        n=np.empty((len(q)+len(m),2));n[0::2]=q;n[1::2]=m;q=n
    return q
cracks=[]
def grow(p,wid,depth):
    n=len(p);t=np.linspace(0,1,n);w=wid*(np.clip(1-t,0,1)**.55)*(.65+.5*np.interp(np.arange(n),np.arange(0,n+40,40),rng.random(n//40+2)))
    if depth==0:w=wid*np.clip(np.sin(np.pi*np.clip(t*.94+.03,0,1)),0,1)**.45*(.6+.55*np.interp(np.arange(n),np.arange(0,n+60,60),rng.random(n//60+2)))
    cracks.append((p,w,depth))
    if depth>=3:return
    ln=np.hypot(*np.diff(p,axis=0).T).sum();k=int(ln/(9 if depth==0 else 8))
    for i in range(k):
        j=int(rng.uniform(.05,.93)*n);d=p[min(j+25,n-1)]-p[max(j-25,0)];a=np.arctan2(d[1],d[0])+rng.choice([-1,1])*rng.uniform(.45,1.25)
        r=ln*rng.uniform(.10,.34)*(1 if depth==0 else .8);e=p[j]+r*np.array([np.cos(a),np.sin(a)])
        if not(cu[2]<e[0]<cu[-3] and Z0+1<e[1]<Z1-1.5) or r<1.5:continue
        grow(path(p[j],e,1),wid*rng.uniform(.3,.6)*(1-abs(j/n-.5)*.7),depth+1)
main=[((-96,150),(20,96),.40),((22,97),(112,168),.30),((18,95),(52,22),.26),((-40,128),(-58,48),.2),((70,132),(98,74),.15),((-118,182),(-94,151),.16),((-4,209),(-14,168),.1)]
for a,b,w in main:grow(path(a,b,1+rng.random(cost.shape)*.25),w,0)
SS=2
im=Image.new('L',(W*SS//1,HH*SS//1),0) if False else None
m=np.zeros((HH,W),np.float32)
A=Image.new('F',(W,HH),0);D=ImageDraw.Draw(A)
big=Image.new('L',(W,HH),0);B=ImageDraw.Draw(big)
for p,w,dp in cracks:
    X=(p[:,0]-U[0])/px;Y=(Z1-p[:,1])/pz
    for i in range(len(p)-1):
        ww=w[i]/px;v=int(255*min(1,ww))
        B.line((X[i],Y[i],X[i+1],Y[i+1]),fill=max(v,30 if dp<3 else 18),width=max(1,int(round(ww))))
cr=np.asarray(big).astype(np.float32)/255;cr=np.maximum(cr*.85,gf(cr,.8))
halo=gf(cr,5);halo2=gf(cr,22)
# spalled edges, old lime weeping under them
sp=ss(.12,.45,halo+N(.8,.8,4,81)*.12)*ss(.0,.25,halo)
def drag(a,L):  # carry downwards
    o=np.zeros_like(a);acc=np.zeros(a.shape[1],np.float32);k=np.exp(-pz/L)
    for i in range(a.shape[0]):acc=np.maximum(acc*k,a[i]);o[i]=acc
    return o
lime=drag(ss(.35,.9,cr)*ss(-.05,.4,N(1.2,8,3,83)),7.)*ss(-.15,.4,streak(.35,84,14))
json.dump(dict(cracks=[[p[::6].tolist(),w[::6].tolist(),d] for p,w,d in cracks]),open('w/cracks.json','w'))
# --- the leaks: where the jets leave the face, and the water sheeting down below them
leaks=[(-62,133.),(-20,113.),(19,96.),(58,125.),(88,150.),(33,62.),(-53,83.),(45,38.),(90,95.)]
pts=np.concatenate([p for p,w,d in cracks if d<2]);L=[]
for a in leaks:
    q=pts[np.argmin(np.hypot(*(pts-np.array(a)).T))];L.append(q.tolist())
json.dump(L,open('w/leaks.json','w'))
wet=np.zeros_like(z,np.float32)
for i,(a,b) in enumerate(L):
    wd=[4.5,3.5,6,4,2.5,5,3,3,2.5][i];dn=np.maximum(b-z,0);q=np.exp(-((x-a+F(fbm,O,O,z,20,3,2.,.5,300+i)*3)/(wd*(.35+dn/45.)))**2)*(z<b+.5)*np.exp(-dn/160)
    wet=np.maximum(wet,q)
wet=np.maximum(wet,drag(ss(.45,.95,cr)*.75,45.)*.8)
wet=ss(.18,.75,wet*(1+.9*streak(.8,120,40))+0)
foam=ss(.35,.95,wet*(.55+.9*F(ridged,x,O,z,(.9,1,7.),4,2.1,.55,130)-.35))*ss(.35,.9,wet)
col*=1-sp[...,None]*.18;col+=(sp*ss(0,.3,N(.4,.4,3,86)))[...,None]*.05
col+=lime[...,None]*np.array([.30,.295,.28])*.75
col*=1-ss(.02,.5,halo2)[...,None]*.16
col*=1-(cr*.96)[...,None]
col*=1-wet[...,None]*np.array([.55,.54,.50])
h+=-sp*.05-np.clip(cr,0,1)*.5+N(.25,.25,3,87)*sp*.04
rough=np.clip(rough-wet*.66,.12,1)
def sv(a,n):Image.fromarray((np.clip(a,0,1)*255+.5).astype(np.uint8)).save(f'w/{n}.png',compress_level=1)
sr=np.where(col<.0031308,col*12.92,1.055*np.clip(col,1e-6,1)**(1/2.4)-.055)
sv(sr,'dam_col');sv(rough,'dam_rough');sv(foam,'dam_foam')
Image.fromarray(((np.clip(h,-.7,.3)+.7)*65535).astype(np.uint16)).save('w/dam_h.png',compress_level=1)
Image.fromarray((np.clip(sr,0,1)*255).astype(np.uint8)).resize((1920,1024)).save('w/dam_prev.jpg',quality=88)
Image.fromarray((np.clip(sr[1500:2300,3000:4400],0,1)*255).astype(np.uint8)).save('w/dam_crop.jpg',quality=88)
