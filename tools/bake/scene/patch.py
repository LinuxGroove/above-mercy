# One stretch of the face at 2 mm, with a crack you could put an arm in, half of it already grouted
import numpy as np,json
from nz import *
from PIL import Image
from scipy.ndimage import gaussian_filter as gf, gaussian_filter1d as g1, distance_transform_edt as edt, map_coordinates as mc
from skimage.graph import route_through_array
from PIL import ImageDraw
U0,Z0=20.,97.;WU,WZ=16.,10.;W=7168;H=int(W*WZ/WU);px=WU/W
u=(np.arange(W)+.5)*px-WU/2;v=WZ/2-(np.arange(H)+.5)*px;x,z=np.meshgrid(u.astype(np.float32),v.astype(np.float32));O=np.zeros_like(x)
rng=np.random.default_rng(4)
def N(sx,sz,o,s,g=.5,l=2.,ox=0,oz=0):return F(fbm,x+ox,O,z+oz,(sx,1,sz),o,l,g,s)
def half(fn):  # broad noises at quarter size
    xx,zz=x[::4,::4],z[::4,::4];r=fn(xx,0*xx,zz);yy=np.clip((np.arange(H)-1.5)/4,0,r.shape[0]-1);xi=np.clip((np.arange(W)-1.5)/4,0,r.shape[1]-1);A,B=np.meshgrid(yy,xi,indexing='ij');return mc(r,[A,B],order=1).astype(np.float32)
Bn=lambda sx,sz,o,s,g=.5:half(lambda a,b,c:F(fbm,a,b,c,(sx,1,sz),o,2.,g,s))
# crack path
S=.03;cu=np.arange(-WU/2,WU/2,S);cv=np.arange(WZ/2,-WZ/2,-S);CX,CZ=np.meshgrid(cu,cv)
f1,f2,_=F(worley,CX,0*CX,CZ,.42,7);a1,a2,_=F(worley,CX,0*CX,CZ,1.5,8);cost=.2+np.clip((f2-f1)*2.4,0,1.4)+np.clip((a2-a1)*1.6,0,1.1)
def path(a,b):
    p,_=route_through_array(cost,(int((WZ/2-a[1])/S),int((a[0]+WU/2)/S)),(int((WZ/2-b[1])/S),int((b[0]+WU/2)/S)),fully_connected=True,geometric=True);p=np.array(p,float);q=np.stack([-WU/2+p[:,1]*S,WZ/2-p[:,0]*S],1)[::3]
    q=np.stack([g1(q[:,0],1),g1(q[:,1],1)],1)
    for k in range(4):
        d=np.diff(q,axis=0);m=(q[1:]+q[:-1])/2+np.stack([-d[:,1],d[:,0]],1)*rng.normal(0,.17,len(d))[:,None];n=np.empty((len(q)*2-1,2));n[0::2]=q;n[1::2]=m;q=n
    return q
ends=[((-7.9,1.9),(7.9,-1.6),.075),((-3.2,.9),(-1.2,4.8),.03),((1.3,0),(3.9,-4.9),.04),((4.2,-.5),(6.4,3.6),.028),((-5.4,1.5),(-6.6,-2.6),.02),((.2,.2),(-1.9,-3.2),.022),((3.,-.4),(5.2,-3.4),.016),((-1.9,3.2),(.6,4.6),.012),((2.5,-2.4),(.7,-4.2),.013),((5.4,1.6),(7.6,2.2),.012)]
im=Image.new('L',(W,H),0);D=ImageDraw.Draw(im);cr=[]
main=None
for i,(a,b,w) in enumerate(ends):
    p=path(a,b);t=np.linspace(0,1,len(p));ww=w*(.55+.9*np.interp(t*len(p),np.arange(0,len(p)+90,90),rng.random(len(p)//90+2)))*(1 if i==0 else (1-t)**.6)
    X=(p[:,0]+WU/2)/px;Y=(WZ/2-p[:,1])/px;cr.append((p,ww));main=p if i==0 else main
    for j in range(len(p)-1):D.line((X[j],Y[j],X[j+1],Y[j+1]),fill=255,width=max(2,int(ww[j]/px)));r=ww[j]/px/2;D.ellipse((X[j]-r,Y[j]-r,X[j]+r,Y[j]+r),fill=255)
c=np.asarray(im)>127
e1=N(.05,.05,4,20,.6);din=edt(c)*px;dout=edt(~c).astype(np.float32)*px;sd=np.where(c,-din,dout)+e1*.012
np.save('w/patch_main.npy',main)
# spall: chips knocked off along the edges, showing stone
ch=Bn(.35,.35,4,30);chip=ss(.10,.02,sd-.10*np.clip(ch+.12,0,1)*2.2)*(sd>0)
chipd=np.clip(.10*np.clip(ch+.12,0,1)*2.2+.02-sd,0,.09)*(sd>0)
aa,ab,ac=F(worley,x+N(.05,.05,2,31)*.01,O,z,.030,33);stone=ss(.52,.30,aa)
# grouted run: from the left end to where the lance is
GX=-.35
g_on=ss(GX+.25,GX-.35,x+N(.5,.5,3,40)*.25)
gw=.17+.07*Bn(.5,.5,3,41);gro=ss(gw,gw*.45,np.abs(sd))*g_on*(1-0)
dr=np.zeros_like(x);acc=np.zeros(W,np.float32);k=np.exp(-px/.55);src=(gro>.6)*(half(lambda a,b,c:F(fbm,a,b,0*c,(.10,1,1),4,2.,.6,44))>.18)
for i in range(H):acc=np.maximum(acc*k,src[i]);dr[i]=acc
dr=gf(dr,(6,5));drip=ss(.25,.75,dr)
gro=np.maximum(gro,drip*.75*(x<GX+.5));lump=N(.10,.10,5,46,.55)*.5+.5
# base concrete
tone=Bn(3,2.5,5,1)*.16+Bn(.5,.5,4,2)*.10+N(.05,.05,4,3,.6)*.10
lift=np.exp(-((z-1.52*np.round(z/1.52)+Bn(1.,1.,3,5)*.03)/.012)**2);board=np.abs(((z+.003)/.19)%1-.5)*2;bd=ss(.94,1.,board)
bid=np.floor(z/.19).astype(int);tone+=rng.normal(0,.035,200)[bid%200]
q1,q2,qi=F(worley,x,O,z,.085,50);bug=ss(.20,.10,q1/(.35+.9*qi))*(qi>.62)*(Bn(1.4,1.4,3,51)>-.1)
gr=N(.02,.30,4,52,.6)
col=np.array([.44,.40,.35],np.float32)*(1+tone+gr*.05)[...,None]
st=ss(.05,.5,Bn(.22,7.,5,53)+Bn(1.6,8.,4,54)*.6);col*=1-st[...,None]*np.array([.42,.41,.37],np.float32)
lime=ss(.18,.55,Bn(.12,2.2,5,55)+Bn(1.5,2.5,3,56)*.7);col+=lime[...,None]*np.array([.16,.16,.15],np.float32)*.7
col*=1-(lift*.3+bd*.10)[...,None];col*=1-bug[...,None]*.6
raw=np.array([.37,.33,.28],np.float32)*(1+N(.012,.012,3,57)*.35)[...,None];pal=np.array([[.30,.27,.24],[.42,.36,.29],[.22,.21,.21],[.5,.46,.40],[.33,.22,.17]],np.float32)[(ac*999).astype(int)%5]
raw=raw*(1-stone[...,None])+pal*stone[...,None];col=col*(1-chip[...,None])+raw*chip[...,None]
# water running down from the open part of the crack
wet=np.zeros_like(x);acc=np.zeros(W,np.float32);opn=(c&(x>GX-.3));k=np.exp(-px/9.)
for i in range(H):acc=np.maximum(acc*k,opn[i]);wet[i]=acc
wob=Bn(.5,.9,4,60)*.22;ii=np.clip(((x+wob)+WU/2)/px,0,W-1).astype(np.int32);wet=np.take_along_axis(wet,ii,1);wet=gf(wet,(8,14));wet=np.maximum(ss(.12,.6,wet*(1+.8*Bn(.16,2.6,4,61))),ss(.55,.08,sd)*.95);wet=np.maximum(wet,ss(-.05,.3,Bn(1.6,1.3,4,63))*.5)
col*=1-wet[...,None]*np.array([.52,.51,.47],np.float32)
g_c=np.array([.56,.555,.54],np.float32)*(1+(lump-.5)*.22+N(.015,.015,3,62)*.10)[...,None];col=col*(1-gro[...,None])+g_c*gro[...,None]
dk=ss(.0,-.03,sd)*(1-gro);col*=1-.93*dk[...,None]
depth=np.clip(-sd,0,.08)/.08
h=-chipd*.8*(1-gro)+stone*chip*.012-lift*.004-bd*.002-bug*.010+N(.03,.03,4,64,.6)*.0022+gr*.0010+Bn(1.2,1.2,3,65)*.006
h=h*(1-gro)+gro*(.012+.030*ss(.2,1,gro)*(.5+lump*.9)+drip*.008)-dk*.30*np.clip(depth*2.5+.2,0,1)
rip=N(.05,.42,4,66,.55);run=wet*(1-gro);h+=run*rip*.0025
rough=np.clip(.86-wet*.74+N(.06,.06,3,67)*.08*(1-wet)-gro*.38,.05,1);rough=np.where(gro>.5,np.clip(.36+lump*.12,0,1),rough)
sr=np.where(col<.0031308,col*12.92,1.055*np.clip(col,1e-6,1)**(1/2.4)-.055)
Image.fromarray((np.clip(sr,0,1)*255+.5).astype(np.uint8)).save('w/patch_col.png',compress_level=1);Image.fromarray((rough*255).astype(np.uint8)).save('w/patch_rough.png',compress_level=1)
Image.fromarray(((np.clip(h,-.4,.1)+.4)/.5*65535).astype(np.uint16)).save('w/patch_h.png',compress_level=1)
Image.fromarray((np.clip(sr,0,1)*255).astype(np.uint8)).resize((1792,1120)).save('w/patch_prev.jpg',quality=90);json.dump(dict(U0=U0,Z0=Z0,WU=WU,WZ=WZ,GX=GX),open('w/patch.json','w'))
