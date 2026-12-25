# The pilot's gear: helmet, boots, harness and the pack, all hard surface with bevels
import bpy,sys,math,numpy as np,bmesh
import S
from S import *
from mathutils import Vector,Matrix
which=sys.argv[1]
def paint(name,col,rough=.42,wear=.5,metal=0.,dirt=.6,coat=.0):
    m=N(name);p=m('TexCoord',3);g=m('NewGeometry')
    e=m('Bevel',samples=6,i={'Radius':.006});d=m('VectorMath',1,operation='DOT_PRODUCT',i={0:e,1:m('NewGeometry',1)})
    n1=m.noise(p,28,8,.7);n2=m.noise(p,7,6,.65);fine=m.noise(p,160,4,.6)
    edge=m.math('MULTIPLY',m.ramp(d,[(.86,1.),(.995,0.)]),m.ramp(n1,[(.42,0.),(.58,1.)]));scr=m.ramp(m.noise(m.map(p,(1,1,9)),60,6,.75),[(.62,0.),(.66,.9)])
    st=m.ramp(m.noise(m.map(p,(26,26,1.6)),1,7,.7),[(.50,0.),(.66,1.)]);n2=m.math('MAXIMUM',n2,m.math('MULTIPLY',st,.62))
    w=m.math('MULTIPLY',m.math('MAXIMUM',edge,m.math('MULTIPLY',scr,.5)),wear)
    dr=m.math('MULTIPLY',m.ramp(n2,[(.42,0.),(.72,1.)]),dirt)
    c=m.mix(1,col,m.ramp(n2,[(.2,.85),(.8,1.08)]),'MULTIPLY');c=m.mix(m.math('MULTIPLY',dr,.72),c,(.09,.07,.05));c=m.mix(w,c,(.42,.41,.39))
    r=m.math('ADD',rough,m.math('MULTIPLY',m.math('SUBTRACT',n1,.5),.35));r=m.math('ADD',r,m.math('MULTIPLY',dr,.25))
    h=m.math('ADD',m.math('MULTIPLY',fine,.15),m.math('MULTIPLY',w,-1.))
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Metallic':m.math('MAXIMUM',m.math('MULTIPLY',w,.9),metal),'Roughness':r,'Coat Weight':coat,'Coat Roughness':.15,'Normal':m('Bump',i={'Height':h,'Distance':.0007})}));return m.m
def helmetpaint():
    s=paint('helm',(.72,.70,.66),.3,.9,0,.8,.4);t=s.node_tree;return s
def cloth(name,col,sc_=900,rough=.85,sheen=.25,dirt=.5,pat=None):
    m=N(name);p=m('TexCoord',3);n=m.noise(p,9,8,.65);f=m.noise(p,240,3,.6)
    wv=m('TexWave',1,wave_type='BANDS',bands_direction='DIAGONAL',i={'Vector':p,'Scale':sc_/3.,'Distortion':.4})
    c=m.mix(1,col,m.ramp(n,[(.25,.62),(.75,1.22)]),'MULTIPLY');c=m.mix(m.math('MULTIPLY',m.ramp(m.noise(p,3.5,7,.7),[(.45,0.),(.7,1.)]),dirt),c,(.075,.06,.045))
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':rough,'Sheen Weight':sheen,'Sheen Roughness':.4,'Specular IOR Level':.3,'Normal':m('Bump',i={'Height':m.math('ADD',m.math('MULTIPLY',f,.8),wv),'Distance':.0006,'Strength':.6})}));return m.m
def M():
    k={}
    k['suit']=cloth('suit',(.115,.125,.125));k['web']=cloth('web',(.03,.031,.032),1500,.8,.1,.35);k['glove']=cloth('glove',(.09,.055,.03),700,.6,.1);k['boot']=cloth('boot',(.035,.027,.021),600,.5,.0,.7)
    k['shell']=paint('shell',(.72,.70,.66),.34,.8,0,.75,.3);k['org']=paint('org',(.78,.17,.018),.38,.9,0,.7,.3);k['dark']=paint('dark',(.035,.037,.04),.5,.8,0,.5);k['steel']=paint('steel',(.42,.41,.40),.32,.2,1.,.7);k['black']=pbr('rub',(.012,.012,.012),.62);k['heat']=paint('heat',(.30,.22,.17),.36,.3,1.,.8)
    k['yel']=paint('yel',(.80,.47,.02),.4,.8,0,.7);k['hi']=None
    g=N('hot');lw=g('LayerWeight',1,i={0:.3});g.surf(g('Emission',i={0:(1.,.23,.035),1:9.}));k['hot']=g.m
    g=N('ledg');g.surf(g('Emission',i={0:(.25,1.,.45),1:7.}));k['ledg']=g.m;g=N('ledr');g.surf(g('Emission',i={0:(1.,.06,.03),1:16.}));k['ledr']=g.m
    g=N('refl');g.surf(g('BsdfPrincipled',i={'Base Color':(.62,.64,.62),'Roughness':.28,'Metallic':.6}));k['refl']=g.m
    v=N('visor');v.surf(v('BsdfPrincipled',i={'Base Color':(.03,.018,.006),'Roughness':.06,'Metallic':.85,'Coat Weight':1.}));k['visor']=v.m
    return k
def bev(o,w=.006,s=3,ang=35):
    b=o.modifiers.new('b','BEVEL');b.width=w;b.segments=s;b.limit_method='ANGLE';b.angle_limit=math.radians(ang);b.harden_normals=True;return o
def fromstr(L,pr):  # list to placed object
    return pr
class K:
    def __init__(s,mats,T):s.m=mats;s.T=T;s.o=[]
    def put(s,o,mt,X=None):
        o.matrix_world=s.T@(X or Matrix());o.data.materials.clear();o.data.materials.append(s.m[mt]);s.o.append(o);return o
    def lathe(s,prof,mt,at=(0,0,0),axis='Z',n=64,b=.0,rot=None,seg=None):
        p=np.array(prof,float);a=np.linspace(0,2*np.pi,n,endpoint=False);v=np.stack([p[:,0][None]*np.cos(a)[:,None],p[:,0][None]*np.sin(a)[:,None],np.broadcast_to(p[:,1][None],(n,len(p)))],-1).reshape(-1,3);k=len(p)
        i=np.arange(n)[:,None]*k+np.arange(k-1)[None];j=((np.arange(n)+1)%n)[:,None]*k+np.arange(k-1)[None];f=np.stack([i,j,j+1,i+1],-1).reshape(-1,4)
        o=mesh('lathe',v,f);R_={'Z':Matrix(),'X':Matrix.Rotation(math.pi/2,4,'Y'),'Y':Matrix.Rotation(-math.pi/2,4,'X')}[axis]
        o.data.set_sharp_from_angle(angle=math.radians(35))
        return s.put(o,mt,Matrix.Translation(at)@(rot or Matrix())@R_)
    def box(s,at,size,mt,b=.006,rot=None,taper=None,sg=3):
        bm=bmesh.new();bmesh.ops.create_cube(bm,size=1.)
        for v in bm.verts:
            t=1.
            if taper and v.co.z<0:t=taper
            v.co=Vector((v.co.x*size[0]*t,v.co.y*size[1]*(t if taper else 1),v.co.z*size[2]))
        m=bpy.data.meshes.new('box');bm.to_mesh(m);bm.free();o=link(bpy.data.objects.new('box',m))
        for p in m.polygons:p.use_smooth=True
        s.put(o,mt,Matrix.Translation(at)@(rot or Matrix()));bev(o,b,sg);return o
    def tube(s,pts,r,mt,cyc=False,res=12,world=False,ribs=0):
        c=bpy.data.curves.new('tube','CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=6;c.resolution_u=res;sp=c.splines.new('NURBS' if len(pts)>2 else 'POLY');sp.points.add(len(pts)-1)
        for q,p in zip(sp.points,pts):q.co=(*p,1)
        if len(pts)>2:sp.order_u=4 if len(pts)>3 else 3;sp.use_endpoint_u=True
        o=link(bpy.data.objects.new('tube',c));c.use_fill_caps=True;c.materials.append(s.m[mt]);o.matrix_world=Matrix() if world else s.T;s.o.append(o);return o
    def text(s,t,at,size,mt,rot,ext=.0006):
        c=bpy.data.curves.new('txt','FONT');c.body=t;c.size=size;c.extrude=ext;c.align_x='CENTER';c.align_y='CENTER'
        import glob
        f=[x for x in glob.glob('/root/dam/fonts/*.ttf') if 'Stencil' in x or 'BarlowCondensed-Bold' in x]
        if f:c.font=bpy.data.fonts.load(sorted(f)[0],check_existing=True)
        o=link(bpy.data.objects.new('txt',c));c.materials.append(s.m[mt]);o.matrix_world=s.T@Matrix.Translation(at)@rot;s.o.append(o);return o
def turbine(k,x,y,z,r,L,main='shell'):
    a=(x,y,z);h=L/2
    k.lathe([(r*.80,h-.05),(r*.84,h+.005),(r*.92,h+.022),(r*1.02,h+.012),(r*1.06,h-.03),(r*1.05,h-.10),(r*1.0,h-.105)],'steel',a)   # intake lip
    k.lathe([(r*.80,h-.05),(r*.76,h-.16),(0.001,h-.17)],'black',a)
    k.lathe([(.001,h+.0),(r*.14,h-.02),(r*.24,h-.07),(r*.27,h-.12)],'dark',a)  # spinner
    for i in range(15):
        t=2*math.pi*i/15;k.box((x+math.cos(t)*r*.5,y+math.sin(t)*r*.5,z+h-.115),(r*.52,.0035,.05),'steel',.0005,Matrix.Rotation(t,4,'Z')@Matrix.Rotation(.7,4,'X'),sg=1)
    for q in(.36,.58,.78):k.lathe([(r*q-.0022,h+.004),(r*q+.0022,h+.004),(r*q+.0022,h+.009),(r*q-.0022,h+.009),(r*q-.0022,h+.004)],'steel',a,n=48)   # bird guard
    for i in range(6):t=math.pi*i/6;k.tube([(x-math.cos(t)*r*.86,y-math.sin(t)*r*.86,z+h+.011),(x+math.cos(t)*r*.86,y+math.sin(t)*r*.86,z+h+.011)],.0021,'steel')
    k.lathe([(r*.99,h-.105),(r*1.03,h-.112),(r*1.03,.035),(r*1.0,.03),(r*1.0,.022),(r*1.03,.017),(r*1.03,-h*.38),(r*.99,-h*.40)],main,a)     # cowl
    for i in range(8):t=2*math.pi*i/8+.2;k.lathe([(.001,.0035),(.0042,.0035),(.0052,0.)],'steel',(x+math.cos(t)*r*1.03,y+math.sin(t)*r*1.03,z+.08),n=10,rot=Matrix.Rotation(t,4,'Z')@Matrix.Rotation(math.pi/2,4,'Y'))
    k.lathe([(r*.98,-h*.40),(r*1.045,-h*.41),(r*1.045,-h*.47),(r*.98,-h*.48)],'org',a)
    k.lathe([(r*.97,-h*.48),(r*.96,-h*.62),(r*.86,-h*.82),(r*.72,-h*1.0),(r*.70,-h*1.0),(r*.70,-h*.93),(r*.80,-h*.72)],'heat',a)
    k.lathe([(r*.70,-h*.90),(r*.6,-h*.80),(.001,-h*.78)],'hot',a);k.lathe([(r*.30,-h*.78),(r*.24,-h*.90),(.001,-h*1.05)],'heat',a)
    for i in range(12):t=2*math.pi*i/12;k.box((x+math.cos(t)*r*.93,y+math.sin(t)*r*.93,z-h*.66),(.010,.012,h*.26),'steel',.002,Matrix.Rotation(t,4,'Z')@Matrix.Rotation(-.16,4,'Y'),sg=1)
def pack(k):
    # local frame: x right-left, y back (away from the body), z up; origin on the spine between the shoulder blades
    k.box((0,.035,-.10),(.30,.05,.56),'dark',.014);k.box((0,.075,-.02),(.22,.05,.36),'dark',.012)
    for s in(-1,1):
        turbine(k,s*.275,.150,-.03,.096,.60);turbine(k,s*.455,.105,-.13,.066,.42)
        k.box((s*.165,.115,.10),(.13,.045,.055),'steel',.008);k.box((s*.165,.115,-.14),(.13,.045,.055),'steel',.008);k.box((s*.372,.115,-.04),(.06,.04,.05),'steel',.006);k.box((s*.372,.115,-.20),(.06,.04,.05),'steel',.006)
        k.tube([(s*.10,.17,.23),(s*.16,.22,.26),(s*.20,.24,.22),(s*.215,.225,.12)],.0095,'black');k.tube([(s*.07,.20,-.32),(s*.14,.26,-.33),(s*.23,.255,-.26),(s*.27,.258,-.16)],.008,'org')
        k.tube([(s*.35,.21,-.16),(s*.38,.20,-.19),(s*.42,.17,-.17)],.006,'steel')
        # control arms reaching forward
        k.tube([(s*.30,.03,-.24),(s*.36,-.05,-.27),(s*.37,-.20,-.275),(s*.33,-.37,-.265)],.0135,'dark')
    # grout tank
    k.lathe([(.001,.275),(.05,.272),(.088,.250),(.104,.21),(.104,.06),(.107,.055),(.107,.035),(.104,.03),(.104,-.20),(.107,-.205),(.107,-.225),(.104,-.23),(.104,-.28),(.088,-.315),(.05,-.335),(.001,-.338)],'org',(0,.185,-.02))
    k.lathe([(.112,.012),(.112,-.012),(.104,-.014),(.104,.014),(.112,.012)],'dark',(0,.185,.12));k.lathe([(.112,.012),(.112,-.012),(.104,-.014),(.104,.014),(.112,.012)],'dark',(0,.185,-.18))
    k.lathe([(.001,.05),(.022,.05),(.024,.046),(.024,.012),(.034,.01),(.034,0)],'steel',(0,.185,.25));k.tube([(0,.185,.29),(.05,.18,.325),(.1,.12,.30),(.12,.07,.2)],.010,'black')
    # sight glass: how much grout is left
    k.box((0,.290,-.02),(.034,.012,.24),'dark',.004)
    for i in range(9):k.box((0,.2965,-.115+i*.0235),(.018,.004,.015),'ledg' if i<6 else 'black',.001,sg=1)
    k.box((0,.30,.13),(.022,.012,.016),'ledr',.003)
    B=Matrix.Rotation(math.pi,4,'Z')@Matrix.Rotation(math.pi/2,4,'X')
    for s in(-1,1):
        k.text('07',(s*.275,.150+.0992,.075),.105,'dark',B);k.text('HOT',(s*.275,.150+.0995,-.075),.024,'org',B)
    # beacon
    k.lathe([(.001,.03),(.012,.028),(.016,.018),(.016,0)],'ledr',(0,.09,.19));k.box((0,.09,.178),(.05,.05,.02),'dark',.004)
    k.box((0,.05,.23),(.16,.03,.05),'dark',.01);k.tube([(-.05,.05,.25),(-.05,.05,.30),(.05,.05,.30),(.05,.05,.25)],.008,'black')
def helmet(k):
    # origin mid-skull, facing -y
    u=np.linspace(0,2*np.pi,73)[:-1];t=np.linspace(0,.86*np.pi,40);U_,T_=np.meshgrid(u,t,indexing='ij')
    def shell(gr,keep=None):
        rx,ry,rz=.128+gr,.155+gr,.150+gr;x=rx*np.sin(T_)*np.cos(U_);y=ry*np.sin(T_)*np.sin(U_);z=rz*np.cos(T_)
        y=y+.012*np.clip(-z/.1,-1,1);x=x*(1-.10*np.clip(-z/.13,0,1));return np.stack([x,y,z],-1)
    def add(gr,mask,mt,th):
        v=shell(gr);n,m=U_.shape;i=np.arange(n*m).reshape(n,m);f=np.stack([i,np.roll(i,-1,0),np.roll(np.roll(i,-1,0),-1,1),np.roll(i,-1,1)],-1)[:,:-1];c=(v+np.roll(v,-1,0))/2;f=f[mask(c[:,:-1])]
        o=mesh('helm',v.reshape(-1,3),f.reshape(-1,4)[:,::-1]);bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-5);bmesh.ops.delete(bm,geom=[q for q in bm.verts if not q.link_faces],context='VERTS');bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(o.data);bm.free()
        for p in o.data.polygons:p.use_smooth=True
        s_=o.modifiers.new('s','SOLIDIFY');s_.thickness=th;s_.offset=1;bev(o,.003,3,50);q=o.modifiers.new('u','SUBSURF');q.levels=q.render_levels=1;return k.put(o,mt)
    front=lambda c:(c[...,1]<-.055)&(c[...,2]<.052)&(c[...,2]>-.075)
    add(0.,lambda c:~front(c),'shell',.006);add(-.004,lambda c:(c[...,1]<-.03)&(c[...,2]<.07)&(c[...,2]>-.09),'visor',.003)
    def band(cv,w,mt,g):   # a painted band following the shell
        cv=np.array(cv);sc_=np.array([.128+g,.155+g,.150+g]);c=cv/np.linalg.norm(cv,axis=1,keepdims=True)*sc_;c[:,1]+=.012*np.clip(-c[:,2]/.1,-1,1);tg=np.gradient(c,axis=0);nr=cv/np.array([.128,.155,.150])**1;nr=c/sc_**2;nr/=np.linalg.norm(nr,axis=1,keepdims=True);sd=np.cross(tg,nr);sd/=np.linalg.norm(sd,axis=1,keepdims=True);v=np.stack([c-sd*w/2-nr*.0006,c-sd*w/4,c+sd*w/4,c+sd*w/2-nr*.0006],1).reshape(-1,3);i=np.arange(len(c)-1)[:,None,None]*4+np.arange(3)[None,:,None];f=(i+np.array([0,1,5,4])).reshape(-1,4);k.put(mesh('band',v,f),mt)
    A=np.linspace(-.35,2.55,90)
    for x_,w_ in((0,.044),(.042,.008),(-.042,.008)):band(np.stack([0*A+x_/.13,-np.cos(A+.35),np.sin(A+.35)],1),w_,'org',.0072)
    for s in(-1,1):
        k.lathe([(.001,.016),(.030,.015),(.034,.010),(.036,0)],'dark',(s*.131,.0,-.01),rot=Matrix.Rotation(s*math.pi/2,4,'Y'),n=40)
    k.box((.10,-.055,.088),(.035,.06,.028),'dark',.006);k.box((0,.158,-.055),(.07,.018,.04),'dark',.006);k.box((0,.169,-.055),(.03,.006,.012),'ledr',.002)
def harness(k,J,suit):
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();t=BVHTree.FromObject(suit,dg)
    def strap(pts,w,mt='web',off=.004,cyc=False,cen=None):   # a band laid on the cloth
        P=np.array(pts,float);n=140;tt=np.linspace(0,len(P)-1,n);from scipy.interpolate import CubicSpline as CS
        q=CS(np.arange(len(P)),P,bc_type='periodic' if cyc else 'natural')(tt);out=[];nr=[]
        for p in q:
            if cen is not None:
                d_=Vector(np.array(cen)-p);h=t.ray_cast(Vector(cen),(-d_).normalized(),.30)
                if h[0] is None:h=t.find_nearest(Vector(p))
                c=h[0];N_=(-d_).normalized()
            else:
                h=t.find_nearest(Vector(p));N_=h[1];c=h[0]
                if (Vector(p)-c).dot(N_)<0 and (Vector(p)-c).length>.06:N_=-N_
            out.append(c);nr.append(N_)
        out=np.array(out);nr=np.array(nr)
        from scipy.ndimage import gaussian_filter1d as g
        md='wrap' if cyc else 'nearest';nr=g(nr,4,0,mode=md);nr/=np.linalg.norm(nr,axis=1,keepdims=True);out=g(out,2.5,0,mode=md)+nr*(off+.004);tg=np.gradient(out,axis=0);sd=np.cross(tg,nr);sd/=np.linalg.norm(sd,axis=1,keepdims=True)
        V=np.concatenate([np.stack([out-sd*w/2,out+sd*w/2],1),np.stack([out-sd*w/2,out+sd*w/2],1)+nr[:,None]*.0035],1);i=np.arange(n-1)[:,None]*4;f=np.concatenate([i+np.array([[a,b,b+4,a+4]]) for a,b in((0,1),(1,3),(3,2),(2,0))])
        o=mesh('strap',V.reshape(-1,3),f);o.data.set_sharp_from_angle(angle=.6);o.data.materials.append(k.m[mt]);k.o.append(o)
    s3,p,n_=J['spine_03'],J['pelvis'],J['neck_01']
    for s in(-1,1):
        a=J['upperarm_l' if s>0 else 'upperarm_r'];x=s*.115
        strap([(x*.9,s3[1]+.2,s3[2]-.22),(x,s3[1]+.2,s3[2]+.02),(x,s3[1]+.06,n_[2]+.10),(x,s3[1]-.10,n_[2]+.02),(x*1.05,s3[1]-.25,s3[2]),(x*1.2,s3[1]-.22,s3[2]-.22)],.052)
        l='l' if s>0 else 'r';th,ca=J['thigh_'+l],J['calf_'+l]
        for fr,w_ in((.22,.045),(.50,.04)):
            c=th+(ca-th)*fr;ax=(ca-th)/np.linalg.norm(ca-th);e1=np.cross(ax,[0,1,0]);e1/=np.linalg.norm(e1);e2=np.cross(ax,e1);A=np.linspace(0,2*np.pi,9);strap([c+.13*(np.cos(q)*e1+np.sin(q)*e2) for q in A],w_,cyc=True,cen=c)
        ca,ft=J['calf_'+l],J['foot_'+l];c=ca+(ft-ca)*.30;ax=(ft-ca)/np.linalg.norm(ft-ca);e1=np.cross(ax,[0,1,0]);e1/=np.linalg.norm(e1);e2=np.cross(ax,e1);A=np.linspace(0,2*np.pi,9);strap([c+.12*(np.cos(q)*e1+np.sin(q)*e2) for q in A],.032,'refl',.002,True,c)
        la,ha=J['lowerarm_'+l],J['hand_'+l];ua=J['upperarm_'+l];c=ua+(la-ua)*.62;ax=(la-ua)/np.linalg.norm(la-ua);e1=np.cross(ax,[0,1,.1]);e1/=np.linalg.norm(e1);e2=np.cross(ax,e1);strap([c+.11*(np.cos(q)*e1+np.sin(q)*e2) for q in A],.030,'refl',.002,True,c)
    A=np.linspace(0,2*np.pi,13);z=p[2]+.10;strap([(.21*math.cos(q),p[1]+.17*math.sin(q),z) for q in A],.062,cyc=True,cen=(0,p[1],z));z=s3[2]-.07;strap([(.24*math.cos(q),s3[1]+.20*math.sin(q),z) for q in A],.045,cyc=True,cen=(0,s3[1],z))
def boot(k,J,l,src):
    # thicken the foot into a boot, and give it a sole
    f,b=J['foot_'+l],J['ball_'+l]
def build(which):
    S.reset() if which!='keep' else None
    with bpy.data.libraries.load(W+f'body_{which}.blend') as (a,b):b.objects=a.objects
    ob={}
    for o in b.objects:link(o);ob[o.name.split('.')[0]]=o
    J=dict(np.load(W+f'joints_{which}.npz'));m=M()
    def setm(o,mt):o.data.materials.clear();o.data.materials.append(m[mt])
    setm(ob['suit'],'suit');setm(ob['gloves'],'glove');setm(ob['boots'],'boot');setm(ob['headskin'],'web')
    bpy.data.objects.remove(ob['headskin'])
    g=ob['gloves'];d=g.modifiers.new('d','DISPLACE');d.strength=.004;d.mid_level=0;u=g.modifiers.new('u','SUBSURF');u.render_levels=2
    # boots: weld, close, remesh fat, so toes disappear
    o=ob['boots'];bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=.0005);bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0);bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(o.data);bm.free()
    d=o.modifiers.new('d','DISPLACE');d.strength=.019;d.mid_level=0;r=o.modifiers.new('r','REMESH');r.mode='VOXEL';r.voxel_size=.006;r.use_smooth_shade=True;s=o.modifiers.new('s','SMOOTH');s.iterations=22;d2=o.modifiers.new('d2','DISPLACE');d2.strength=.006;d2.mid_level=0
    al=[]
    for l in'lr':
        f,b_,c=J['foot_'+l],J['ball_'+l],J['calf_'+l];fw=(b_-f);fw/=np.linalg.norm(fw);up=(c-f);up/=np.linalg.norm(up)
        M_=np.eye(3);kk=K(m,Matrix());bt=J[f'ball_{l}_t'];d_=(bt-b_);d_/=np.linalg.norm(d_);side=np.cross(d_,up);side/=np.linalg.norm(side);nn=np.cross(side,d_);R_=Matrix([[side[i],d_[i],nn[i]] for i in range(3)]).to_4x4()
        for frac in(0,1):pass
        ctr=b_+d_*(-.035)-nn*.028;kk.box(tuple(ctr),(.098,.30,.026),'black',.012,R_)
        for i in range(9):kk.box(tuple(ctr+d_*(-.13+i*.032)-nn*.016),(.092,.016,.012),'black',.003,R_)
        ax=(np.array(f)-c);ax/=np.linalg.norm(ax);e1=np.cross(ax,[0,1,0]);e1/=np.linalg.norm(e1);e2=np.cross(ax,e1)
        al+=kk.o
    X=np.array(J['spine_03_m']);s3=J['spine_03'];nk=J['neck_01'];up=nk-J['spine_02'];up/=np.linalg.norm(up);bk=np.array([0,1.,0]);bk-=up*(bk@up);bk/=np.linalg.norm(bk);rt=np.cross(bk,up)
    # find the back of the suit to seat the pack
    dg=None;co=np.array([ob['suit'].matrix_world@v.co for v in ob['suit'].data.vertices]);rel=co-s3;q=(abs(rel[:,0])<.12)&(abs(rel@up)<.12);back=(rel[q]@bk).max()
    O_=s3+up*.03+bk*(back-.012);T=Matrix([[rt[i],bk[i],up[i],O_[i]] for i in range(3)]+[[0,0,0,1]])
    k=K(m,T);pack(k)
    Hm=np.array(J['Head_m'])[:3,:3];h=J['Head'];ht=J['Head_t'];hu=(ht-h)/np.linalg.norm(ht-h);hb=np.array([0,1.,0]);hb-=hu*(hb@hu);hb/=np.linalg.norm(hb);hr=np.cross(hb,hu);yaw=Matrix.Rotation(math.radians({'hover':-14,'fire':-6}[which]),4,'Z')
    c=h+hu*.092-hb*.022;Th=Matrix([[hr[i],hb[i],hu[i],c[i]] for i in range(3)]+[[0,0,0,1]])@yaw;kh=K(m,Th);helmet(kh)
    ks=K(m,Matrix());harness(ks,J,ob['suit'])
    # neck roll
    kn=K(m,Matrix());A=np.linspace(0,2*np.pi,10)[:-1];cc=nk+hu*.055
    # grips and the lance
    kg=K(m,Matrix())
    for l in'lr':
        w=(J[f'middle_01_{l}']*.55+J[f'middle_02_{l}']*.45);hd=J['hand_'+l];kg.lathe([(.001,.075),(.014,.075),(.019,.066),(.0165,.05),(.0165,-.05),(.019,-.06),(.001,-.062)],'black',tuple(w+np.array([0,-.006,-.012])),n=24,rot=Matrix.Rotation(-.35,4,'X'))
    if which=='fire':
        a=J['hand_r'];b_=J['hand_l'];tip=(a*.35+b_*.65)+np.array([-.02,-.62,.06]);ro=np.array([a[0]+.02,a[1]+.10,a[2]+.03]);d_=tip-ro;L=np.linalg.norm(d_);d_/=L;e1=np.cross(d_,[0,0,1.]);e1/=np.linalg.norm(e1);e2=np.cross(e1,d_);Tl=Matrix([[e1[i],e2[i],d_[i],ro[i]] for i in range(3)]+[[0,0,0,1]]);kl=K(m,Tl)
        kl.lathe([(.001,-.10),(.024,-.10),(.030,-.09),(.030,.10),(.036,.105),(.036,.17),(.028,.18),(.021,.20),(.021,L*.72),(.027,L*.725),(.027,L*.80),(.018,L*.81),(.018,L*.93),(.026,L*.94),(.030,L*.985),(.022,L),(.014,L),(.013,L*.96)],'dark',n=40)
        kl.lathe([(.0365,.115),(.0385,.12),(.0385,.155),(.0365,.16)],'org',n=40);kl.lathe([(.0275,L*.735),(.029,L*.74),(.029,L*.79),(.0275,L*.795)],'yel',n=40);kl.box((0,.045,.02),(.03,.035,.12),'dark',.006);kl.box((0,.066,.02),(.014,.006,.05),'ledg',.002)
        o3=np.array(O_);kg.tube([tuple(o3+rt*(-.10)+bk*.20-up*.30),tuple(o3+rt*(-.30)+bk*.16-up*.52),tuple(o3+rt*(-.44)-bk*.02-up*.50),tuple(ro-d_*.30+np.array([0,.0,-.10])),tuple(ro-d_*.09)],.017,'black',res=24)
        S.TIP=tip;S.TD=d_;np.savez(W+'lance.npz',tip=tip,d=d_)
    np.savez(W+f'pilot_{which}.npz',O=O_,up=up,bk=bk,rt=rt)
    return
if __name__=='__main__':
    build(which)
    e=bpy.data.objects.new('pilot_root',None);link(e)
    for o in bpy.data.objects:
        if o.parent is None and o is not e:o.parent=e
    bpy.ops.wm.save_as_mainfile(filepath=W+f'pilot_{which}.blend')
