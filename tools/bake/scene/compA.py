from fx import *
import time,json
n=sys.argv[1];out=sys.argv[2];quick=len(sys.argv)>3
t0=time.time();e=readexr(W+n+'.exr');k=[q for q in e if 'Combined' in q or q in('RGBA','RGB')];kz=[q for q in e if 'Depth' in q or q.endswith('.Z') or q=='Z'];
if quick and sys.argv[3]=='keys':print(list(e));sys.exit()
C=e[k[0]][...,:3].astype(np.float32).copy();Z=e[kz[0]].astype(np.float32);Z=Z[...,0] if Z.ndim==3 else Z;Z=np.minimum(Z,5e4)
cam=Cam(W+n+'_cam.npz');o_=json.load(open(W+n+'.json'));sun=dir_(o_['az'],o_['el']);S,so=shadowmap(o_['az'],o_['el']);so=np.array(so,float)
z=np.load(W+'spray.npz');Q,Qs,G,Gs=z['Q'],z['Qs'],z['G'],z['Gs'];qo,qv,go,gv=z['qo'],float(z['qv']),z['go'],float(z['gv'])
SC=np.array([1.,.80,.56])*22;AC=np.array([.80,.92,1.12])*1.7
fw=cam.w//4;fh=cam.h//4
L,T=fog(cam.rays(fw,fh),cam.o,Q*MIST if (MIST:=1.) else Q,Qs,qo,qv,S,so,sun,2.4e-4,0.,300.,9000.,104,.55,SC,AC,1.)
L=gf(L,(.9,.9,0,0));T=gf(T,(.9,.9,0));print('fog',time.time()-t0)
fogapply(C,Z,L,T,9000.)
P=z['P'];V=z['V'];M=z['M'];r=z['r']
x,y,d=cam.proj(P.astype(np.float64));ok=(d>1.2)&(x>-60)&(x<cam.w+60)&(y>-60)&(y<cam.h+60);P,V,M,r,x,y,d=[q[ok] for q in(P,V,M,r,x,y,d)]
q=(V@cam.R);sh=1/90.;vx=(q[:,0]*cam.f+(x-cam.w/2)*q[:,2])/d*sh;vy=-(q[:,1]*cam.f-(cam.h/2-y)*q[:,2])/d*sh
vd=(P-cam.o);vd/=np.linalg.norm(vd,axis=1,keepdims=True)
K=light(P.astype(np.float64),S,so,Gs,go,gv,sun,vd,SC,AC,.8)
A=M*cam.f**2/d**2;rp=r*cam.f/d;o=np.argsort(d).astype(np.int64);Tr=np.ones(Z.shape,np.float32);B=np.zeros_like(C)
spray(B,Tr,Z,x,y,d,vx,vy,A.astype(np.float64),rp.astype(np.float64),K,o,L,T,9000.,14)
C=C*Tr[...,None]+B;print('spray',len(P),time.time()-t0)
np.save(W+n+'_comp.npy',C.astype(np.float16));grade(C,W+out,exp=float(sys.argv[4]) if len(sys.argv)>4 else -2.6);print('done',time.time()-t0)
