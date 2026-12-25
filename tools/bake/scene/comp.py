from fx import *
import time,json
n=sys.argv[1];out=sys.argv[2];o_=json.load(open(W+n+'.json'));t0=time.time();e=readexr(W+n+'.exr');k=[q for q in e if 'Combined' in q or q in('RGBA','RGB')];kz=[q for q in e if 'Depth' in q or q.endswith('.Z') or q=='Z']
C=e[k[0]][...,:3].astype(np.float32).copy();Z=e[kz[0]].astype(np.float32);Z=Z[...,0] if Z.ndim==3 else Z;Z=np.minimum(Z,5e4);del e
cam=Cam(W+n+'_cam.npz');sun=dir_(o_['az'],o_['el']);S,so=shadowmap(o_['az'],o_['el']);so=np.array(so,float)
g=lambda k,d:o_.get(k,d)
FAR=9000.;SC=np.array(g('sc',[1.,.80,.56]))*22;AC=np.array(g('ac',[.80,.92,1.12]))*1.7;files=g('sprays',['spray'])
E_=np.zeros((1,1,1),np.float32);Q,Qs,qo,qv=E_,E_,np.zeros(3),1.
z=[np.load(W+f+'.npz') for f in files]
if 'Q' in z[0]:Q,Qs,qo,qv=z[0]['Q']*g('mist',1.),z[0]['Qs']*g('mist',1.),z[0]['qo'],float(z[0]['qv'])
fw=cam.w//4;fh=cam.h//4;L,T=fog(cam.rays(fw,fh),cam.o,Q.astype(np.float32),Qs.astype(np.float32),qo,qv,S,so,sun,g('haze',2.6e-4),0.,g('hazeh',300.),FAR,104,.55,SC,AC,1.)
L=gf(L,(.9,.9,0,0));T=gf(T,(.9,.9,0));print('fog',time.time()-t0,flush=True);fogapply(C,Z,L,T,FAR)
R=[]
for f in z:
    P=f['P'];V=f['V'];M=f['M'];r=f['r'];kd=f['K'] if 'K' in f else np.zeros(len(P),np.int8)
    x,y,d=cam.proj(P.astype(np.float64));ok=(d>g('near',.25))&(x>-90)&(x<cam.w+90)&(y>-90)&(y<cam.h+90);P,V,M,r,x,y,d,kd=[q[ok] for q in(P,V,M,r,x,y,d,kd)]
    q=V@cam.R;sh=1/g('shutter',90.);vx=(q[:,0]*cam.f+(x-cam.w/2)*q[:,2])/d*sh;vy=-(q[:,1]*cam.f-(cam.h/2-y)*q[:,2])/d*sh
    vd=P-cam.o;vd/=np.linalg.norm(vd,axis=1,keepdims=True)
    K=light(P.astype(np.float64),S,so,f['Gs'],f['go'],float(f['gv']),sun,vd,SC,AC,.8);gm=kd==1;K[gm]*=np.array([1.45,1.28,1.08],np.float32);K[kd==2]*=np.array([.66,.59,.50],np.float32)
    rp=r*cam.f/d
    if g('foc',0):A_=cam.f/cam.w*.036/g('fs',2.8);rp=np.sqrt(rp**2+(.5*A_*np.abs(d-g('foc',0))/d*cam.f/g('foc',0))**2)
    R.append((x,y,d,vx,vy,(M*cam.f**2/d**2*g('spraygain',1.)),rp,K))
x,y,d,vx,vy,A,rp=[np.concatenate([q[i] for q in R]).astype(np.float64) for i in range(7)];K=np.concatenate([q[7] for q in R]);o=np.argsort(d).astype(np.int64);Tr=np.ones(Z.shape,np.float32);B=np.zeros_like(C)
spray(B,Tr,Z,x,y,d,vx,vy,A,rp,K,o,L,T,FAR,int(g('ks',90)))
C=C*Tr[...,None]+B;print('spray',len(x),time.time()-t0,flush=True)
np.save(W+n+'_comp.npy',C.astype(np.float16));grade(C,W+out,exp=g('exp',-2.45),warm=g('warm',[1.03,1.,.96]));print('done',time.time()-t0)
