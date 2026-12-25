# break the smooth mist of a spray file into billows: billow.py in out scale strength
from wat import *
import sys,json
from scipy.ndimage import gaussian_filter as gf,zoom
from fx import depthsum,dir_
o=json.load(open(f'w/{sys.argv[1]}.json'));sun=dir_(o['az'],o['el']);nseed(9)
z=dict(np.load(f'w/{sys.argv[2]}.npz'));Q=z['Q'];qo=z['qo'];qv=float(z['qv']);f=2 if qv>3 else 1
Q=zoom(Q,f,order=1);v=qv/f;s=Q.shape
X,Y,Zz=[a.astype(np.float64).ravel() for a in np.meshgrid(*[np.arange(n)*v for n in s],indexing='ij')]
n=F(fbm,X,Y,Zz,(34,34,30),5,2.1,.55,80).reshape(s);n2=F(fbm,X+300,Y,Zz,(11,11,11),4,2.1,.55,81).reshape(s)
b=1-np.abs(n)/max(np.percentile(np.abs(n),98),1e-6);b2=1-np.abs(n2)/max(np.percentile(np.abs(n2),98),1e-6)
t=np.clip((.72*b+.28*b2-.42)/.36,0,1);t=t*t*(3-2*t)
Q=(Q*(.10+1.9*t)).astype(np.float32);Q=gf(Q,.6)
z['Q']=Q;z['Qs']=depthsum(Q,v,sun,2.5,20);z['qv']=v
np.savez(f'w/{sys.argv[3]}.npz',**z);print(s,Q.max())
