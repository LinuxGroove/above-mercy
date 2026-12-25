import math,sys,urllib.request,os
from concurrent.futures import ThreadPoolExecutor
# name lat0 lon0 lat1 lon1 z
n,a,b,c,d,z=sys.argv[1],*map(float,sys.argv[2:6]),int(sys.argv[6])
def t(lat,lon):
    k=2**z;r=math.radians(lat);return (lon+180)/360*k,(1-math.asinh(math.tan(r))/math.pi)/2*k
x0,y1=t(a,b);x1,y0=t(c,d)
xs=range(int(x0),int(x1)+1);ys=range(int(y0),int(y1)+1)
def g(p):
    f=f'dem/{n}_{z}_{p[0]}_{p[1]}.png'
    if not os.path.exists(f):urllib.request.urlretrieve(f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{p[0]}/{p[1]}.png',f)
    return p,f
import numpy as np
from PIL import Image
L=list(ThreadPoolExecutor(16).map(g,[(x,y) for x in xs for y in ys]))
H=np.zeros((len(ys)*256,len(xs)*256),np.float32)
for (x,y),f in L:
    im=np.asarray(Image.open(f).convert('RGB')).astype(np.float32)
    H[(y-ys[0])*256:(y-ys[0])*256+256,(x-xs[0])*256:(x-xs[0])*256+256]=im[...,0]*256+im[...,1]+im[...,2]/256-32768
res=156543.03392*math.cos(math.radians((a+c)/2))/2**z
np.savez(f'dem/{n}.npz',H=H,res=res,x0=xs[0],y0=ys[0],z=z);print(n,H.shape,res,H.min(),H.max())
gy,gx=np.gradient(H,res);s=np.clip((gx*0.7+gy*0.7+1)/ (np.sqrt(1+gx*gx+gy*gy)*1.8),0,1)
h=(H-H.min())/(H.max()-H.min())
Image.fromarray((np.stack([s*(.6+.4*h),s*(.7+.2*h),s*(.8)],-1)*255).clip(0,255).astype(np.uint8)).save(f'dem/{n}.png')
