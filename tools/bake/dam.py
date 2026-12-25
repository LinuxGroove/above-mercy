# The downstream face: colour, height, roughness at ~6 cm, and the crack network the jets come from
"""The dam's downstream face before anything goes wrong: colour, slope and
roughness at 6 cm, and how easily each part of it cracks."""
import numpy as np,sys
from nz import *
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter as gf, gaussian_filter1d as g1, zoom
from skimage.graph import route_through_array
OUT=sys.argv[1]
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
S=.3;cu=np.arange(U[0],U[-1],S);cv=np.arange(Z1,Z0,-S);CX,CZ=np.meshgrid(cu,cv)
f1,f2,_=F(worley,CX,0*CX,CZ,2.6,71);g1_,g2_,_=F(worley,CX,0*CX,CZ,9.,72)
cost=.25+np.clip((f2-f1)*2.6,0,1.6)+np.clip((g2_-g1_)*1.6,0,1)+np.abs(F(fbm,CX,0*CX,CZ,30,3,2.,.5,73))*1.5

# weather the wall has always had: old hairlines, a little lime, damp seams
h+=N(.25,.25,3,87)*.006
hair=np.exp(-(N(3.1,3.1,5,88)/.012)**2)*ss(.1,.5,N(14,14,3,89))
col*=1-(hair*.30)[...,None]
h-=hair*.012
def sv(a,n):Image.fromarray((np.clip(a,0,1)*255+.5).astype(np.uint8)).save(OUT+n,quality=93,subsampling=0)
# colour square rooted, with the height kept apart as a slope
sv(np.sqrt(np.clip(col,0,1)),'dam_col.jpg')
gy,gx=np.gradient(gf(h,.6),pz,px)
sv(np.stack([.5+gx*1.2,.5-gy*1.2,rough],-1),'dam_shape.jpg')
# how easily the concrete gives way, for the cracks to follow in play
q=(np.clip((cost-.25)/4,0,1)*255).astype(np.uint8)
Image.fromarray(q).save(OUT+'dam_give.png');print(q.shape,q.mean())
