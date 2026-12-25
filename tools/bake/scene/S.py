import bpy,numpy as np,math,json,sys,os
from mathutils import Vector,Matrix
W='/root/dam/w/'
sc=None
def reset():
    global sc
    bpy.ops.wm.read_factory_settings(use_empty=True);sc=bpy.context.scene
    sc.render.engine='CYCLES';c=sc.cycles;c.device='CPU';c.use_adaptive_sampling=True;c.adaptive_threshold=.02
    c.use_denoising=True;c.denoiser='OPENIMAGEDENOISE';c.max_bounces=8;c.diffuse_bounces=3;c.glossy_bounces=3;c.transmission_bounces=6;c.volume_bounces=2
    c.sample_clamp_indirect=6;c.caustics_reflective=False;c.caustics_refractive=False
    sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
    sc.render.use_persistent_data=False
    return sc
def link(o,col=None):(col or sc.collection).objects.link(o);return o
def mesh(name,v,f,mat=None,smooth=True,uv=None,attrs=None):
    m=bpy.data.meshes.new(name);v=np.asarray(v,np.float32);f=np.asarray(f,np.int32);k=f.shape[1]
    m.vertices.add(len(v));m.vertices.foreach_set('co',v.ravel());m.loops.add(f.size);m.loops.foreach_set('vertex_index',f.ravel())
    m.polygons.add(len(f));m.polygons.foreach_set('loop_start',np.arange(0,f.size,k,dtype=np.int32))
    m.update(calc_edges=True)
    if smooth:m.polygons.foreach_set('use_smooth',np.ones(len(f),bool))
    if uv is not None:
        u=m.uv_layers.new(name='UV');u.data.foreach_set('uv',np.asarray(uv,np.float32)[f.ravel()].ravel())
    for n,a in(attrs or {}).items():
        t=m.attributes.new(n,'FLOAT','POINT');t.data.foreach_set('value',np.asarray(a,np.float32).ravel())
    m.validate();o=link(bpy.data.objects.new(name,m))
    if mat:m.materials.append(mat)
    return o
def gridfaces(ny,nx,keep=None):
    i=np.arange(ny*nx).reshape(ny,nx);f=np.stack([i[:-1,:-1],i[:-1,1:],i[1:,1:],i[1:,:-1]],-1).reshape(-1,4)
    return f if keep is None else f[keep.ravel()]
# ---- node helper
class N:
    def __init__(s,name,world=False):
        if world:s.m=bpy.data.worlds.new(name);sc.world=s.m
        else:s.m=bpy.data.materials.new(name)
        s.m.use_nodes=True;s.t=s.m.node_tree;s.t.nodes.clear()
        s.out=s.t.nodes.new('ShaderNodeOutputWorld' if world else 'ShaderNodeOutputMaterial')
    def __call__(s,typ,_out=0,**k):
        n=s.t.nodes.new('ShaderNode'+typ);ins=k.pop('i',{})
        for a,b in k.items():setattr(n,a,b)
        for a,b in ins.items():s.set(n,a,b)
        return n.outputs[_out] if _out is not None else n
    def set(s,n,a,b):
        so=n.inputs[a]
        if isinstance(b,bpy.types.NodeSocket):s.t.links.new(b,so)
        else:
            if so.type=='RGBA' and len(b)==3:b=(*b,1)
            so.default_value=b
    def math(s,op,a,b=0,c=0,clamp=False):return s('Math',operation=op,use_clamp=clamp,i={0:a,1:b,2:c})
    def ramp(s,v,pts,interp='LINEAR'):
        n=s('ValToRGB',None);r=n.color_ramp;r.interpolation=interp
        while len(r.elements)<len(pts):r.elements.new(.5)
        for e,(p,c) in zip(r.elements,pts):e.position=p;e.color=(*c,1) if hasattr(c,'__len__') else (c,c,c,1)
        s.set(n,0,v);return n.outputs[0]
    def mix(s,f,a,b,blend='MIX'):
        n=s('Mix',None,data_type='RGBA',blend_type=blend);s.set(n,0,f);s.set(n,6,a);s.set(n,7,b);return n.outputs[2]
    def noise(s,v,scale,detail=5,rough=.5,typ='FBM',dist=0):
        return s('TexNoise',noise_type=typ,i={'Vector':v,'Scale':scale,'Detail':detail,'Roughness':rough,'Distortion':dist})
    def map(s,v,scale):return s('Mapping',i={'Vector':v,'Scale':scale})
    def link(s,a,b):s.t.links.new(a,b)
    def surf(s,x):s.link(x,s.out.inputs['Surface'])
    def vol(s,x):s.link(x,s.out.inputs['Volume'])
    def disp(s,x):s.link(x,s.out.inputs['Displacement']);s.m.displacement_method='BOTH'
def img(n,data=False):
    i=bpy.data.images.load(W+n if '/' not in n else n,check_existing=True)
    if data:i.colorspace_settings.name='Non-Color'
    return i
def pbr(name,col,rough=.5,metal=0,**k):
    m=N(name);b=m('BsdfPrincipled',i={'Base Color':col,'Roughness':rough,'Metallic':metal,**k});m.surf(b);return m.m
# ---- materials
def rock_mat(near=True):
    m=N('rock' if near else 'rockfar');p=m('NewGeometry');n=m('NewGeometry',1)
    sx=m('SeparateXYZ',None,i={0:p});nz=m('SeparateXYZ',2,i={0:n})
    warp=m.noise(p,.012,4,.55);w2=m.noise(p,.06,6,.6)
    z=m.math('ADD',sx.outputs[2],m.math('ADD',m.math('MULTIPLY',warp,46),m.math('MULTIPLY',sx.outputs[0],.05)))
    bed=m('CombineXYZ',i={0:0.,1:0.,2:m.math('MULTIPLY',z,.045)})
    b1=m.noise(bed,1.,6,.72)
    c=m.ramp(b1,[(.28,(.115,.075,.052)),(.40,(.30,.195,.125)),(.47,(.22,.145,.10)),(.54,(.40,.285,.19)),(.62,(.27,.185,.13)),(.75,(.46,.35,.25))])
    c=m.mix(m.ramp(w2,[(.35,.0),(.7,.55)]),c,(.33,.24,.17))
    fine=m.noise(p,.55,8,.68);c=m.mix(.75,c,m.ramp(fine,[(.3,.42),(.7,1.5)]),'MULTIPLY')
    # desert varnish running down
    st=m.noise(m.map(p,(.11,.11,.012)),1,7,.62);c=m.mix(m.ramp(st,[(.52,0.),(.68,.72)]),c,(.055,.043,.038))
    crv=m.ramp(m.noise(p,.17,9,.7,'RIDGED_MULTIFRACTAL') if False else m.noise(p,.17,9,.7),[(.36,.25),(.5,1.)]);c=m.mix(.65,c,crv,'MULTIPLY')
    # soil, scree and dry grass where it lies flatter
    fl=m.math('ADD',nz,m.math('MULTIPLY',m.math('SUBTRACT',m.noise(p,.09,6,.65),.5),.75))
    soil=m.mix(m.ramp(m.noise(p,.035,6,.6),[(.4,0.),(.62,1.)]),(.27,.205,.135),(.145,.135,.07))
    soil=m.mix(m.ramp(m.noise(p,.8,6,.7),[(.45,0.),(.6,.75)]),soil,(.07,.075,.038))
    c=m.mix(m.ramp(fl,[(.70,0.),(.86,1.)]),c,soil)
    r=m.ramp(fine,[(0,.75),(1,.95)])
    h=m.math('ADD',m.math('MULTIPLY',m.noise(p,.16,10,.62),6. if near else 9.),m.math('MULTIPLY',m('TexVoronoi',feature='F1',i={'Vector':m.map(p,(.09,.09,.045)),'Scale':1.,'Detail':3.,'Roughness':.55}),4.))
    h=m.math('MULTIPLY',h,m.ramp(nz,[(.45,1.),(.9,.12)]))
    b=m('BsdfPrincipled',i={'Base Color':c,'Roughness':r,'Specular IOR Level':.25})
    if near:m.disp(m('Displacement',i={'Height':h,'Midlevel':5.,'Scale':1.}))
    else:m.link(m('Bump',i={'Height':h,'Distance':1.,'Strength':.9}),b.node.inputs['Normal'])
    m.surf(b);return m.m
def terrain(name,mat,hole=None,adapt=None,cut=None):
    d=np.load(W+name+'.npz');x,y,H=d['x'],d['y'],d['H'];X,Y=np.meshgrid(x,y)
    keep=None
    if hole:
        cx=(X[:-1,:-1]+X[1:,1:])/2;cy=(Y[:-1,:-1]+Y[1:,1:])/2;keep=~((cx>hole[0])&(cx<hole[1])&(cy>hole[2])&(cy<hole[3]))
        inside=(X>hole[0])&(X<hole[1])&(Y>hole[2])&(Y<hole[3]);H=H-inside*0
    if cut is not None:H=cut(X,Y,H)
    o=mesh(name,np.stack([X,Y,H],-1).reshape(-1,3),gridfaces(len(y),len(x),keep),mat)
    if adapt:sub(o,adapt)
    return o
def sub(o,px):
    s=o.modifiers.new('s','SUBSURF');s.subdivision_type='SIMPLE';s.use_adaptive_subdivision=True;s.adaptive_space='PIXEL';s.adaptive_pixel_size=px
# ---- the dam
R=260.;ZT=210.;ZB=-14.
def thick(z):
    u=np.clip((ZT-z)/(ZT-0),0,1.1);return 13.7+128*u**1.55
def dpos(phi,z,rad):return np.stack([R-rad*np.cos(phi),rad*np.sin(phi),z],-1)
def face(u,z,off=0.):   # u metres along the texture, z up; off metres out from the face
    phi=np.asarray(u)/215.;z=np.asarray(z,float)*np.ones_like(phi);e=.5
    r=R-thick(z);dr=(thick(z+e)-thick(z-e))/(2*e)   # slope of the face
    n=np.stack([np.cos(phi),-np.sin(phi),-dr*1.],-1);n/=np.linalg.norm(n,axis=-1,keepdims=True)
    return dpos(phi,z,r)+n*np.asarray(off)[...,None]*np.ones(3),n
def conc_mat(texset='dam',disp=1.):
    m=N('concrete_'+texset);uv=m('TexCoord',2);p=m('NewGeometry')
    c=m('TexImage',image=img(texset+'_col.png'),extension='EXTEND',i={0:uv});r=m('TexImage',image=img(texset+'_rough.png',1),extension='EXTEND',i={0:uv})
    f=m('TexImage',image=img(texset+'_foam.png',1),extension='EXTEND',i={0:uv});h=m('TexImage',image=img(texset+'_h.png',1),extension='EXTEND',i={0:uv})
    mic=m.noise(p,3.,8,.7);c=m.mix(.35,c,m.ramp(mic,[(.3,.6),(.7,1.35)]),'MULTIPLY');c=m.mix(m.math('MULTIPLY',f,.5),c,(.8,.83,.85))
    bh=m.math('ADD',h,m.math('MULTIPLY',mic,.03))
    b=m('BsdfPrincipled',i={'Base Color':c,'Roughness':r,'Specular IOR Level':.45,'Normal':m('Bump',i={'Height':bh,'Distance':disp,'Strength':1.})})
    m.surf(b);return m.m
def concrete(name='conc_plain',tone=(.42,.385,.335)):
    m=N(name);p=m('NewGeometry');a=m.noise(p,.12,6,.6);s=m.noise(m.map(p,(.7,.7,.03)),1,6,.65);g=m.noise(p,4,8,.7)
    c=m.mix(1,tone,m.ramp(a,[(.3,.75),(.7,1.15)]),'MULTIPLY');c=m.mix(m.ramp(s,[(.5,0.),(.75,.6)]),c,(.12,.11,.10));c=m.mix(.3,c,m.ramp(g,[(.3,.6),(.7,1.3)]),'MULTIPLY')
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':.85,'Normal':m('Bump',i={'Height':g,'Distance':.03})}));return m.m
def dam(mat,plain,hole=None,gap=None,towers=(-17.5,17.5)):  # hole: faces to leave out, a test on (u, z)
    PH=math.radians(62);nu,nv=621,225
    ph=np.linspace(-PH,PH,nu);z=np.linspace(ZB,ZT,nv);P,Z=np.meshgrid(ph,z)
    keep=None
    v=dpos(P,Z,R-thick(Z));uv=np.stack([(P+PH)/(2*PH),(Z-ZB)/(ZT-ZB)],-1)
    if hole:cu=(P[:-1,:-1]+P[1:,1:])/2*215;cz=(Z[:-1,:-1]+Z[1:,1:])/2;keep=~hole(cu,cz)
    f=gridfaces(nv,nu,keep)[:,::-1]
    o=mesh('dam_face',v.reshape(-1,3),f,mat,uv=uv.reshape(-1,2))
    v2=dpos(P,Z,R+0*Z);mesh('dam_up',v2.reshape(-1,3),gridfaces(nv,nu,keep if gap else None),plain)
    # crest: road, kerbs, parapets
    def ring(r0,r1,z0,z1,m,name):
        for a0,a1 in([(-PH,PH)] if not gap else [(-PH,gap[0]),(gap[1],PH)]):ring1(r0,r1,z0,z1,m,name,a0,a1)
    def ring1(r0,r1,z0,z1,m,name,a0=-PH,a1=PH,n=400):
        a=np.linspace(a0,a1,n);q=np.stack([dpos(a,np.full(n,z0),r0),dpos(a,np.full(n,z1),r0),dpos(a,np.full(n,z1),r1),dpos(a,np.full(n,z0),r1)],1)
        i=np.arange(n-1)[:,None]*4;f=np.concatenate([i+np.array([[k,(k+1)%4,4+(k+1)%4,4+k]]) for k in range(4)])
        return mesh(name,q.reshape(-1,3),f,m,smooth=False)
    asph=pbr('asphalt',(.045,.045,.047),.8)
    ring(R-13.6,R-.1,ZT-1,ZT+.02,asph,'road')
    ring(R-15.4,R-13.0,ZT-2.6,ZT+.25,plain,'kerbD');ring(R-15.4,R-14.7,ZT,ZT+1.35,plain,'parD');ring(R-15.6,R-14.5,ZT+1.3,ZT+1.5,plain,'capD')
    ring(R-1.2,R+1.4,ZT-2.6,ZT+.25,plain,'kerbU');ring(R+.6,R+1.3,ZT,ZT+1.35,plain,'parU')
    # dentils under the crest, each pour
    bm=[]
    for a in np.arange(-58,58,1.35):bm.append((math.radians(a),R-14.6,ZT-3.6,1.1,1.0,2.2))
    off=lambda L:[q for q in L if not(gap and gap[0]<q[0]<gap[1])]
    boxes('dentil',off(bm),plain)
    # elevator towers and lamp standards
    for a in towers:tower(math.radians(a),plain)
    lm=pbr('iron',(.05,.05,.05),.45,.8);gl=N('lampglow');gl.surf(gl('Emission',i={0:(1,.72,.38),1:14.}))
    pst=[];hd=[]
    for a in np.arange(-57,57,5.):
        for rr in(R-14.4,R+.9):pst.append((math.radians(a),rr,ZT+1.2,.16,.16,5.6));hd.append((math.radians(a),rr,ZT+6.7,.5,.5,.6))
    boxes('posts',off(pst),lm);boxes('heads',off(hd),gl.m)
def boxes(name,L,mat):  # (phi,radius,z,w along,d radial,h)
    V=[];Fc=[];cube=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0],[-.5,-.5,1],[.5,-.5,1],[.5,.5,1],[-.5,.5,1]]);fc=np.array([[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]])
    for i,(a,r,z,w,d,h) in enumerate(L):
        q=cube*np.array([d,w,h]);c,s=math.cos(a),-math.sin(a);q=np.stack([q[:,0]*c-q[:,1]*s,q[:,0]*s+q[:,1]*c,q[:,2]],-1);V.append(q+dpos(np.array(a),np.array(float(z)),r));Fc.append(fc+8*i)
    return mesh(name,np.concatenate(V),np.concatenate(Fc),mat,smooth=False)
def tower(a,plain):
    L=[(a,R-13.2,ZT-26,9.5,9.5,40),(a,R-13.2,ZT+14,8.3,8.3,3.2),(a,R-13.2,ZT+17.2,6.6,6.6,2.6),(a,R-13.2,ZT+19.8,1.,1.,3)]
    for k in(-3.4,-1.15,1.15,3.4):
        L.append((a+k/(R-18.2),R-18.05,ZT-24,.9,.9,40.5))
    o1=boxes('tower',L,plain)
    dk=pbr('glassdark',(.02,.025,.03),.12);boxes('win',[(a+k/(R-18.2),R-17.96,ZT+1.5,.95,.1,10.5) for k in(-2.27,0,2.27)],dk);return o1,bpy.data.objects[-1] if False else [o for o in bpy.data.objects if o.name.startswith('win')][-1]
# ---- sky
def sky(name,az,el,sunI=1.,dustI=1.,cloud='skyA',rot=0.,csun=(1,.70,.42),camb=(.20,.27,.40),cg=1.,exp=0.,ssize=.53):
    m=N('sky',True);d=m('TexCoord',0)
    s=m('TexSky',sky_type='MULTIPLE_SCATTERING',sun_disc=False,sun_elevation=math.radians(el),sun_rotation=math.radians(90-az),altitude=1700,air_density=1.,aerosol_density=dustI,ozone_density=1.4,i={})
    col=s
    if cloud:
        f=W+cloud+'.exr'
        z=np.load(W+cloud+'.npz')['o'].astype(np.float32);hh,ww,_=z.shape
        px=np.ones((hh,ww,4),np.float32);px[...,:3]=z[...,[0,1,2]];im=bpy.data.images.new('cl',ww,hh,alpha=False,float_buffer=True);im.colorspace_settings.name='Non-Color';im.pixels.foreach_set(px[::-1].ravel());im.pack()
        # direction -> uv
        xyz=m('SeparateXYZ',None,i={0:d});aaz=m.math('ARCTAN2',xyz.outputs[1],xyz.outputs[0]);u=m.math('FRACT',m.math('ADD',m.math('DIVIDE',aaz,2*math.pi),rot/360+1.))
        v=m.math('DIVIDE',m.math('ARCSINE',xyz.outputs[2]),math.pi/2)
        t=m('TexImage',None,image=im,extension='EXTEND',interpolation='Cubic',i={0:m('CombineXYZ',i={0:u,1:v,2:0.})});rgb=m('SeparateColor',None,i={0:t.outputs[0]})
        up=m.math('GREATER_THAN',xyz.outputs[2],0.)
        sun=m.mix(1,csun,m('CombineColor',i={0:rgb.outputs[0],1:rgb.outputs[0],2:rgb.outputs[0]}),'MULTIPLY')
        amb=m.mix(1,camb,m('CombineColor',i={0:rgb.outputs[1],1:rgb.outputs[1],2:rgb.outputs[1]}),'MULTIPLY')
        k=m('VectorMath',operation='SCALE',i={0:sun,'Scale':26.*cg});k2=m('VectorMath',operation='SCALE',i={0:amb,'Scale':2.2*cg})
        cl=m('VectorMath',operation='ADD',i={0:k,1:k2});a=m.math('MULTIPLY',rgb.outputs[2],up)
        sk=m('VectorMath',operation='SCALE',i={0:s,'Scale':m.math('SUBTRACT',1.,a)});cc=m('VectorMath',operation='SCALE',i={0:cl,'Scale':up})
        col=m('VectorMath',operation='ADD',i={0:sk,1:cc})
    m.surf(m('Background',i={0:col,1:1.}))
    L=bpy.data.lights.new('sun','SUN');L.energy=22*sunI;L.angle=math.radians(ssize);o=link(bpy.data.objects.new('sun',L))
    a,e=math.radians(az),math.radians(el);v=Vector((math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)));o.rotation_euler=v.to_track_quat('Z','Y').to_euler()
    t=math.exp(-.22/max(math.sin(e),.05)*.55);L.color=(1,.84*t**.35+.0,.62*t**.8+.08);sc.view_settings.exposure=exp;return o
def water(name,z,x0,x1,y0,y1,col=(.012,.035,.04),rough=.04,wave=(.25,.5),n=2):
    m=N(name);p=m('NewGeometry');h=m.math('ADD',m.noise(p,wave[0],6,.6),m.math('MULTIPLY',m.noise(p,wave[0]*.17,4,.5),2.))
    m.surf(m('BsdfPrincipled',i={'Base Color':col,'Roughness':rough,'IOR':1.33,'Specular IOR Level':.5,'Normal':m('Bump',i={'Height':h,'Distance':wave[1],'Strength':.6})}))
    x=np.linspace(x0,x1,n);y=np.linspace(y0,y1,n);X,Y=np.meshgrid(x,y);return mesh(name,np.stack([X,Y,0*X+z],-1).reshape(-1,3),gridfaces(n,n),m.m)
def haze(d,col=(.75,.83,.95),aniso=.35,z1=900,x0=-6000,x1=9000,y=5000):
    m=N('haze');p=m('NewGeometry')
    m.vol(m('VolumeScatter',i={'Color':col,'Density':d,'Anisotropy':aniso}))
    v=np.array([[a,b,c] for a in(x0,x1) for b in(-y,y) for c in(-60,z1)]);f=np.array([[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]])
    return mesh('haze',v,f,m.m,smooth=False)
def cam(loc,tgt,lens=28,roll=0,dof=None,f=4):
    c=bpy.data.cameras.new('c');c.lens=lens;c.clip_end=60000;c.clip_start=.05;o=link(bpy.data.objects.new('c',c));o.location=loc
    q=(Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y');o.rotation_euler=(q@Matrix.Rotation(math.radians(roll),3,'Z').to_quaternion()).to_euler()
    if dof:c.dof.use_dof=True;c.dof.focus_distance=dof;c.dof.aperture_fstop=f
    sc.camera=o;return o
def render(out,w=1920,h=1080,spp=128,scale=1.,exr=True):
    import time;r=sc.render;r.resolution_x=w;r.resolution_y=h;r.resolution_percentage=int(scale*100);sc.cycles.samples=spp
    r.image_settings.file_format='PNG';r.filepath=out;t=time.time();bpy.ops.render.render(write_still=True)
    if exr:
        r.image_settings.file_format='OPEN_EXR';r.image_settings.color_depth='16';bpy.data.images['Render Result'].save_render(out.replace('.png','.exr'))
    print('RENDER',out,round(time.time()-t),'s',flush=True)

def vol(name,f,dens,col=(.93,.96,.98),aniso=.45,step=0):
    m=N('v_'+name);a=m('VolumeInfo',1);m.vol(m('VolumePrincipled',i={'Color':col,'Density Attribute':'','Density':m.math('MULTIPLY',a,dens),'Anisotropy':aniso}))
    v=bpy.data.volumes.new(name);v.filepath=W+f;v.materials.append(m.m);o=link(bpy.data.objects.new(name,v))
    return o
def drops(name,f,scale=1.,lim=None):
    d=np.load(W+f) if isinstance(f,str) else f
    m=bpy.data.meshes.new(name);m.vertices.add(len(d));m.vertices.foreach_set('co',d[:,:3].astype(np.float32).ravel());t=m.attributes.new('rad','FLOAT','POINT');t.data.foreach_set('value',(d[:,3]*scale).astype(np.float32))
    o=link(bpy.data.objects.new(name,m));g=bpy.data.node_groups.new('pts','GeometryNodeTree');g.interface.new_socket('G',in_out='INPUT',socket_type='NodeSocketGeometry');g.interface.new_socket('G',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    a=g.nodes.new('NodeGroupInput');b=g.nodes.new('NodeGroupOutput');c=g.nodes.new('GeometryNodeMeshToPoints');r=g.nodes.new('GeometryNodeInputNamedAttribute');r.data_type='FLOAT';r.inputs[0].default_value='rad'
    sm=g.nodes.new('GeometryNodeSetMaterial');wm=N('drop');wm.surf(wm('BsdfPrincipled',i={'Base Color':(.9,.93,.95),'Roughness':.25,'Subsurface Weight':0.}));sm.inputs['Material'].default_value=wm.m
    g.links.new(a.outputs[0],c.inputs[0]);g.links.new(r.outputs[0],c.inputs['Radius']);g.links.new(c.outputs[0],sm.inputs[0]);g.links.new(sm.outputs[0],b.inputs[0])
    o.modifiers.new('g','NODES').node_group=g;return o
def lake(z=200.,mat=None):
    o=water('lake_tmp',z,0,1,0,1);m=o.data.materials[0];bpy.data.objects.remove(o)
    a=np.linspace(-math.radians(62),math.radians(62),200);ri=dpos(a,np.full(200,z),R-1.);ro=dpos(a,np.full(200,z),R+9000.);v=np.concatenate([ri,ro]);i=np.arange(199)[:,None];return mesh('lake',v,i+np.array([[0,1,201,200]]),m)
def renderx(out,w=1920,h=1080,spp=128,scale=1.):   # linear picture, depth and the camera, for fx.py
    import time;t=time.time();r=sc.render;w=int(w*scale);h=int(h*scale);r.resolution_x=w;r.resolution_y=h;r.resolution_percentage=100;sc.cycles.samples=spp
    bpy.context.view_layer.use_pass_z=True;i=r.image_settings
    try:i.media_type='MULTI_LAYER_IMAGE'
    except Exception:pass
    i.file_format='OPEN_EXR_MULTILAYER';i.color_depth='32';r.filepath=out+'.exr';bpy.context.view_layer.update()
    c=sc.camera;np.savez(out+'_cam.npz',M=np.array(c.matrix_world),w=w,h=h,lens=c.data.lens)
    bpy.ops.render.render(write_still=True);print('RENDER',out,round(time.time()-t),'s',flush=True)
def pilot(q,loc,yaw,pitch=0,roll=0,s=1.):
    with bpy.data.libraries.load(W+f'pilot_{q}.blend') as (x,b):b.objects=x.objects
    for o in b.objects:link(o)
    r=[o for o in b.objects if o.name.startswith('pilot_root')][0]
    # stands at the origin facing -y; turn so yaw 0 faces -x (the dam), about the spine
    piv=Vector((0,.1,1.25));e=Matrix.Translation(Vector(loc))@Matrix.Rotation(math.radians(yaw-90),4,'Z')@Matrix.Rotation(math.radians(pitch),4,'X')@Matrix.Rotation(math.radians(roll),4,'Y')@Matrix.Translation(-piv);r.matrix_world=e;bpy.context.view_layer.update()
    np.savez(W+f'pose_{q}.npz',E=np.array(e));flames(q,e);return e
def powerhouse(plain):
    # two wings along the river under the dam, windows lit
    wall=concrete('conc_ph',(.47,.43,.37));g=N('winlit');p=g('NewGeometry');n=g.ramp(g.noise(p,.35,2,.5),[(.4,.25),(.62,1.)]);g.surf(g('MixShader',i={0:.35,1:g('BsdfPrincipled',i={'Base Color':(.02,.025,.03),'Roughness':.1}),2:g('Emission',i={0:(1,.66,.33),1:g.math('MULTIPLY',n,5.)})}))
    roof=pbr('roofph',(.20,.19,.18),.9)
    def B(L,mt,nm):
        V=[];Fc=[];cube=np.array([[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0],[-.5,-.5,1],[.5,-.5,1],[.5,.5,1],[-.5,.5,1]]);fc=np.array([[0,3,2,1],[4,5,6,7],[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]])
        for i,(x,y,z,a,b,c) in enumerate(L):V.append(cube*np.array([a,b,c])+np.array([x,y,z]));Fc.append(fc+8*i)
        return mesh(nm,np.concatenate(V),np.concatenate(Fc),mt,smooth=False)
    a=[];w=[];rf=[]
    for s in(-1,1):
        y=s*47;a+=[(238,y,-14,170,20,36),(238,y,22,172.5,22.5,1.6),(238,y+s*3,23,150,10,5),(160,y-s*6,-14,26,34,42),(160,y-s*6,28,28,36,1.6)]
        for i in range(27):a.append((157+i*6.2,y-s*10.4,-10,1.5,1.4,30))
        for i in range(26):w.append((160.1+i*6.2,y-s*10.03,-1,3.4,.2,18))
        rf+=[(238,y,23.6,168,18,.15)]
    a+=[(150,0,-14,14,74,30),(150,0,16,16,76,1.4)]
    for i in range(12):a.append((157.6,-33+i*6,-10,1.3,1.5,26))
    for i in range(11):w.append((157.05,-30+i*6,-1,.2,3.4,14))
    B(a,wall,'ph');B(w,g.m,'phw');B(rf,roof,'phr')

def flames(q,e,k=1.):
    d=np.load(W+f'pilot_{q}.npz');T=Matrix([[float(d['rt'][i]),float(d['bk'][i]),float(d['up'][i]),float(d['O'][i])] for i in range(3)]+[[0,0,0,1]])
    for j,(x,y,z,r,L) in enumerate([(s*a,b,c,r,l) for s in(-1,1) for a,b,c,r,l in((.275,.150,-.322,.067,1.05),(.455,.105,-.332,.046,.72))]):
        m=N(f'flame{j}');p=m('SeparateXYZ',None,i={0:m('TexCoord',3)});X,Y,Z=[p.outputs[i] for i in range(3)]
        t=m.math('DIVIDE',Z,-L);rh=m.math('DIVIDE',m.math('SQRT',m.math('ADD',m.math('MULTIPLY',X,X),m.math('MULTIPLY',Y,Y))),r)
        cs=m.math('ABSOLUTE',m.math('COSINE',m.math('MULTIPLY',t,math.pi*6.5)));fd=m.math('POWER',m.math('SUBTRACT',1.,t,clamp=True),1.6)
        w=m.math('ADD',.30,m.math('MULTIPLY',cs,.30));g1=m.math('EXPONENT',m.math('MULTIPLY',m.math('POWER',m.math('DIVIDE',rh,w),2.),-1.6))
        w2=m.math('ADD',.85,m.math('MULTIPLY',t,.7));g2=m.math('EXPONENT',m.math('MULTIPLY',m.math('POWER',m.math('DIVIDE',rh,w2),2.),-2.2))
        dm=m.math('MULTIPLY',m.math('POWER',cs,5.),m.math('MULTIPLY',g1,m.math('POWER',fd,1.3)))
        a=m('VectorMath',operation='SCALE',i={0:(1.,.62,.34),'Scale':m.math('MULTIPLY',dm,420.*k)});b=m('VectorMath',operation='SCALE',i={0:(.20,.42,1.),'Scale':m.math('MULTIPLY',m.math('MULTIPLY',g1,fd),150.*k)});c=m('VectorMath',operation='SCALE',i={0:(.30,.40,1.),'Scale':m.math('MULTIPLY',m.math('MULTIPLY',g2,fd),16.*k)})
        m.vol(m('Emission',i={0:m('VectorMath',operation='ADD',i={0:m('VectorMath',operation='ADD',i={0:a,1:b}),1:c}),1:1.}))
        n=20;an=np.linspace(0,2*np.pi,n,endpoint=False);v=np.concatenate([np.stack([np.cos(an)*r*1.0,np.sin(an)*r*1.0,0*an-.001],-1),np.stack([np.cos(an)*r*2.2,np.sin(an)*r*2.2,0*an-L],-1)]);i=np.arange(n);f=np.stack([i,i+n,(i+1)%n+n,(i+1)%n],-1)
        me=bpy.data.meshes.new('fl');me.from_pydata(v.tolist(),[],f.tolist()+[list(range(n)),list(range(n,2*n))[::-1]]);me.materials.append(m.m);o=link(bpy.data.objects.new('flame',me));o.matrix_world=e@T@Matrix.Translation((x,y,z))

def patchwall(U0,Z0,st=.008):   # the close stretch of the face from patch.py, really displaced
    from scipy.ndimage import map_coordinates as mc,gaussian_filter as gf
    from PIL import Image as I_
    I_.MAX_IMAGE_PIXELS=None;h=np.asarray(I_.open(W+'patch_h.png')).astype(np.float32)/65535*.5-.4;H_,W_=h.shape;WU,WZ=16.,10.
    nu,nv=int(WU/st),int(WZ/st);u=np.linspace(-WU/2,WU/2,nu);v=np.linspace(-WZ/2,WZ/2,nv);X,Z=np.meshgrid(u,v)
    hh=mc(gf(h,1.2),[(WZ/2-Z)/WZ*H_-.5,(X+WU/2)/WU*W_-.5],order=1,mode='nearest');e=np.minimum(WU/2-np.abs(X),WZ/2-np.abs(Z));hh=hh*np.clip(e/.5,0,1)+.02
    p,_=face(U0+X,Z0+Z,hh);uv=np.stack([(X+WU/2)/WU,(Z+WZ/2)/WZ],-1)
    m=N('patch');q=m('TexCoord',2);g=m('NewGeometry');c=m('TexImage',image=img('patch_col.png'),extension='EXTEND',i={0:q});r=m('TexImage',image=img('patch_rough.png',1),extension='EXTEND',i={0:q});t=m('TexImage',image=img('patch_h.png',1),extension='EXTEND',i={0:q})
    mic=m.noise(g,60.,6,.7);c=m.mix(.30,c,m.ramp(mic,[(.3,.6),(.7,1.35)]),'MULTIPLY')
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':r,'Specular IOR Level':.5,'Normal':m('Bump',i={'Height':m.math('ADD',t,m.math('MULTIPLY',mic,.004)),'Distance':.5,'Strength':1.})}))
    return mesh('patchwall',p.reshape(-1,3),gridfaces(nv,nu)[:,::-1],m.m,uv=uv.reshape(-1,2))

def torrent(name,X,Y,H,foam,brown=(.15,.105,.068),white=(.74,.71,.65)):   # rough water as a height field, foam 0..1 per point
    ny,nx=H.shape;m=N(name);p=m('NewGeometry');f=m('Attribute',2,attribute_name='foam')
    a=m.noise(p,.55,9,.68,dist=.6);b=m.noise(p,2.6,6,.7);k=m.math('ADD',f,m.math('ADD',m.math('MULTIPLY',m.math('SUBTRACT',a,.5),1.5),m.math('MULTIPLY',m.math('SUBTRACT',b,.5),.7)))
    q=m.ramp(k,[(.32,0.),(.62,1.)]);c=m.mix(q,brown,white)
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':m.math('ADD',.10,m.math('MULTIPLY',q,.6)),'IOR':1.33,'Subsurface Weight':0.,'Normal':m('Bump',i={'Height':m.math('ADD',a,m.math('MULTIPLY',b,.35)),'Distance':1.6,'Strength':.8})}))
    return mesh(name,np.stack([X,Y,H],-1).reshape(-1,3),gridfaces(ny,nx),m.m,attrs={'foam':foam})
def outline(L):  # a stepped break along the blocks and lifts, u -> lowest standing height
    return lambda u:np.interp(np.floor(u/3.8)*3.8+1.9,*zip(*L))
