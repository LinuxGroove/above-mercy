# The front of the flood in the valley, shared by the picture and its spray
import numpy as np
from nz import *
from town_g import gz
XF=1040.;HT=27.
def front(y):y=np.asarray(y,float);return XF+F(fbm,y,0*y,0*y,(70,1,1),4,2.,.55,81)*30-((y-96)/210)**2*46+9*np.exp(-((y-96)/9)**2)
PR=np.array([[7,-1],[5.5,1.5],[5.8,5],[6.2,9],[6.4,14],[5.6,19],[3.6,24],[.4,28],[-4.5,31],[-13,33],[-28,32.5],[-50,30],[-95,27],[-170,25],[-330,24],[-620,26]],float)
CU=np.r_[0,np.cumsum(np.hypot(*np.diff(PR,axis=0).T))]
def surf(y,s):   # s metres along the profile from the foot of the front
    a=np.interp(s,CU,PR[:,0]);b=np.interp(s,CU,PR[:,1]);h=1+.24*F(fbm,y,0*y,0*y+3,(38,1,1),4,2.,.5,82);e=.5
    da=np.interp(s+e,CU,PR[:,0])-np.interp(s-e,CU,PR[:,0]);db=np.interp(s+e,CU,PR[:,1])-np.interp(s-e,CU,PR[:,1]);l=np.hypot(da,db)+1e-6;nx,nz=db/l,-da/l
    z=b*h*.86;x=front(y)+a;amp=np.clip(s/6,0,1)*(1-.45*np.clip((s-60)/200,0,1))
    q1=np.sqrt(F(fbm,x*.8,y,z,(17,15,17),2,2.,.45,83)**2+.002);q2=np.sqrt(F(fbm,x,y,z,(6.5,5.6,6.5),2,2.1,.5,84)**2+.002);q3=np.sqrt(F(fbm,x,y,z,(2.4,2.1,2.4),3,2.1,.5,86)**2+.001)
    b1=q1*9.;b2=q2*4.2*(.5+q1*1.6)+q3*1.9*(.4+q2*2.);b3=F(fbm,x,y,z,(.8,.8,.8),3,2.1,.6,85)*.22
    d=(b1+b2+b3-2.2)*amp;hollow=np.clip(1-q2*4.5,0,1)*.6+np.clip(1-q3*5,0,1)*.4;return x+nx*d,z+nz*d,hollow,nx,nz,d
