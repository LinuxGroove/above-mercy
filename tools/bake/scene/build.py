import numpy as np
from terrain import height
from nz import *
def grid(x0,x1,y0,y1,s,name,skirt=0):
    x=np.arange(x0,x1+s/2,s);y=np.arange(y0,y1+s/2,s);X,Y=np.meshgrid(x,y);H,w=height(X,Y,s<6)
    np.savez(f'w/{name}.npz',x=x,y=y,H=H.astype(np.float32),w=w.astype(np.float32));print(name,H.shape)
grid(-420,760,-560,560,2,'near');grid(-1500,4200,-1500,1500,6,'mid');grid(-9000,12000,-6000,6000,40,'far')
