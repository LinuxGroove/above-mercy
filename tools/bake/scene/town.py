# Mercy: Main Street in brick (modules made for All City), houses, trees, poles and cars. Main Street runs along x at y=YM
import S;from S import *
import bmesh
AC='/root/dam/ac/assets/models/';YM=96.
def gz(x):return -.008*np.asarray(x,float)+3.1
rng=np.random.default_rng(12);KIT={}
def brick(name,col,col2,mort=(.42,.39,.35),paint=None):
    m=N(name);g=m('NewGeometry');p=m('SeparateXYZ',None,i={0:g});n=m('SeparateXYZ',None,i={0:m('NewGeometry',1)});ax=m.math('GREATER_THAN',m.math('ABSOLUTE',n.outputs[0]),.6)
    u=m.math('ADD',m.math('MULTIPLY',p.outputs[0],m.math('SUBTRACT',1.,ax)),m.math('MULTIPLY',p.outputs[1],ax));v=m('CombineXYZ',i={0:u,1:p.outputs[2],2:0.})
    b=m('TexBrick',None,i={'Vector':v,'Color1':col,'Color2':col2,'Mortar':mort,'Scale':1.,'Mortar Size':.006,'Mortar Smooth':.3,'Bias':-.1,'Brick Width':.215,'Row Height':.073})
    a=m.noise(g,.6,8,.62);s=m.noise(m.map(g,(1.6,1.6,.12)),1.,6,.6);f=m.noise(g,14.,6,.7)
    c=m.mix(1,b.outputs[0],m.ramp(a,[(.3,.62),(.7,1.25)]),'MULTIPLY');c=m.mix(m.ramp(s,[(.5,0.),(.78,.55)]),c,(.055,.05,.045));c=m.mix(.4,c,m.ramp(f,[(.3,.55),(.7,1.4)]),'MULTIPLY')
    if paint:c=m.mix(m.ramp(m.noise(g,1.7,9,.7),[(.40,.0),(.47,.9)]),c,paint)
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':.88,'Normal':m('Bump',i={'Height':m.math('ADD',m.math('MULTIPLY',b.outputs[1],-1.),m.math('MULTIPLY',f,.35)),'Distance':.012,'Strength':1.})}));return m.m
def plainw(name,col,rough=.85,scale=1.):
    m=N(name);g=m('NewGeometry');a=m.noise(g,.9*scale,8,.65);s=m.noise(m.map(g,(1.5,1.5,.1)),1.,6,.6);f=m.noise(g,18.,5,.7);c=m.mix(1,col,m.ramp(a,[(.3,.72),(.7,1.18)]),'MULTIPLY');c=m.mix(m.ramp(s,[(.5,0.),(.8,.5)]),c,(.08,.07,.06))
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':rough,'Normal':m('Bump',i={'Height':f,'Distance':.008})}));return m.m
def lap(name,col):   # painted boards
    m=N(name);g=m('NewGeometry');z=m('SeparateXYZ',None,i={0:g}).outputs[2];w=m.math('FRACT',m.math('DIVIDE',z,.16));a=m.noise(m.map(g,(1,1,6)),1.2,7,.65);c=m.mix(1,col,m.ramp(a,[(.3,.8),(.7,1.1)]),'MULTIPLY');c=m.mix(m.ramp(m.noise(g,6.,8,.72),[(.60,0.),(.66,.7)]),c,(.24,.20,.16));c=m.mix(m.ramp(w,[(.0,.55),(.08,0.)]),c,(.03,.03,.03))
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':.6,'Normal':m('Bump',i={'Height':w,'Distance':.02})}));return m.m
def shingle(name,col):
    m=N(name);q=m('TexCoord',2);b=m('TexBrick',None,i={'Vector':q,'Color1':col,'Color2':tuple(c*1.5 for c in col),'Mortar':(.01,.01,.01),'Scale':1.,'Mortar Size':.008,'Brick Width':.32,'Row Height':.15});g=m('NewGeometry');c=m.mix(1,b.outputs[0],m.ramp(m.noise(g,.8,8,.65),[(.3,.6),(.7,1.4)]),'MULTIPLY')
    m.surf(m('BsdfPrincipled',i={'Base Color':c,'Roughness':.9,'Normal':m('Bump',i={'Height':m.math('MULTIPLY',b.outputs[1],-1.),'Distance':.02})}));return m.m
def glass(lit=False):
    m=N('glass'+str(lit));oi=m('ObjectInfo',None);r=oi.outputs['Random'];b=m('BsdfPrincipled',i={'Base Color':(.018,.022,.026),'Roughness':.05,'Specular IOR Level':.9,'Normal':m('Bump',i={'Height':m.noise(m('NewGeometry'),.8,2,.5),'Distance':.02})})
    e=m('Emission',i={0:(1,.62,.30),1:2.6});m.surf(m('MixShader',i={0:m.math('MULTIPLY',m.math('GREATER_THAN',r,.80),.75),1:b,2:e}));return m.m
def mats():
    global MB,MC,MG,MP,SID,SH,TRIM,DARK,WARM
    w_=N('warm');w_.surf(w_('MixShader',i={0:w_.math('MULTIPLY',w_.math('GREATER_THAN',w_('ObjectInfo',None).outputs['Random'],.45),1.),1:w_('BsdfPrincipled',i={'Base Color':(.05,.04,.03),'Roughness':.4}),2:w_('Emission',i={0:(1,.60,.27),1:3.2})}));WARM=w_.m
    MB=[brick('b0',(.25,.085,.05),(.17,.055,.035)),brick('b1',(.33,.15,.085),(.24,.10,.06)),brick('b2',(.19,.075,.055),(.12,.05,.04)),brick('b3',(.40,.28,.18),(.32,.21,.14)),brick('b4',(.25,.085,.05),(.17,.055,.035),paint=(.62,.58,.50)),brick('b5',(.28,.11,.07),(.2,.08,.05),paint=(.20,.30,.30)),plainw('st',(.52,.47,.39))]
    MG=glass();MC=pbr('carglass',(.012,.014,.016),.06);SID=[lap('s0',(.66,.64,.58)),lap('s1',(.42,.50,.50)),lap('s2',(.62,.52,.33)),lap('s3',(.36,.20,.16)),lap('s4',(.70,.70,.70))];SH=[shingle('h0',(.05,.045,.045)),shingle('h1',(.10,.06,.045)),shingle('h2',(.055,.065,.06))];TRIM=plainw('trim',(.72,.70,.66),.55);DARK=pbr('dk',(.02,.02,.022),.5)
def glb(path):
    n=set(bpy.data.objects);bpy.ops.import_scene.gltf(filepath=AC+path);o=[q for q in bpy.data.objects if q not in n];me=[q for q in o if q.type=='MESH']
    bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get();b=bmesh.new();ms=[]
    for q in me:
        t=q.data.copy();t.transform(q.matrix_world);k=len(ms);ms+=list(t.materials);[setattr(f,'material_index',f.material_index+k) for f in t.polygons];b.from_mesh(t)
    M=bpy.data.meshes.new(path);b.to_mesh(M);[M.materials.append(x) for x in ms]
    for q in o:bpy.data.objects.remove(q)
    for x in ms:
        if x and x.node_tree:
            for nd in x.node_tree.nodes:
                if nd.type=='BSDF_PRINCIPLED' and 'Glow' not in x.name:nd.inputs['Roughness'].default_value=.55 if 'street' in path or 'facade' in path else .22
    return M
def K(path,wall=None,gl=True):
    k=(path,wall.name if wall else None)
    if k not in KIT:
        if (path,None) not in KIT:KIT[(path,None)]=glb(path)
        M=KIT[(path,None)]
        if wall or gl:
            M=M.copy()
            for i,x in enumerate(M.materials):
                if x and x.name.startswith('Wall') and wall:M.materials[i]=wall
                if x and x.name.startswith('Glass'):M.materials[i]=MC if 'vehicles' in path else MG
                if x and x.name.startswith('Glow') and 'shop' in path:M.materials[i]=WARM
        KIT[k]=M
    return KIT[k]
def put(M,x,y,z,rz=0,s=(1,1,1),rx=0,ry=0):
    o=link(bpy.data.objects.new('i',M));o.matrix_world=Matrix.Translation((x,y,z))@Matrix.Rotation(rz,4,'Z')@Matrix.Rotation(rx,4,'X')@Matrix.Rotation(ry,4,'Y')@Matrix.Diagonal((*s,1));return o
def boxm(name,x0,x1,y0,y1,z0,z1,mt):
    v=np.array([[a,b,c] for a in(x0,x1) for b in(y0,y1) for c in(z0,z1)]);f=np.array([[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[1,5,7,3],[0,2,6,4]]);return mesh(name,v,f,mt,smooth=False)
def sign(t,x,y,z,size,face,mt,ext=.03,font='BarlowCondensed'):
    import glob
    c=bpy.data.curves.new('t','FONT');c.body=t;c.size=size;c.extrude=ext;c.align_x='CENTER';c.align_y='CENTER';fs=[q for q in glob.glob('/root/dam/fonts/**/*.ttf',recursive=True) if font.lower() in q.lower()];c.font=bpy.data.fonts.load(sorted(fs)[0]);c.materials.append(mt)
    o=link(bpy.data.objects.new('t',c));o.matrix_world=Matrix.Translation((x,y,z))@Matrix.Rotation(face,4,'Z')@Matrix.Rotation(math.pi/2,4,'X');return o
NAMES=['HARDWARE','MERCY DINER','DRUGS','BARBER','FEED & SEED','HOTEL MERCY','BOOKS','RADIO & TV','SHOES','BAKERY','SAVINGS BANK','OUTFITTERS','FLORIST','MUSIC','FIVE & DIME','LUNCH','CAMERA','TAILOR']
def shop(x,side,n,fl,wall,nm,depth=20):   # n modules of 2 m, fl floors; side +1 is the +y side, facing -y
    zb=float(gz(x))+.12;y=YM+side*10.5;rz=0 if side>0 else math.pi;H0=1.38;H1=1.20;w=n*2.
    style=rng.choice(['window_sash','window_twin','window_sash'])+'.glb';dr=rng.integers(1,n-1)
    X=lambda i:x+(i-(n-1)/2)*2*(1 if side>0 else -1)
    for i in range(n):
        put(K('facade/'+('door' if i==dr else 'shop_front')+'.glb',wall),X(i),y,zb,rz,(1,1,H0))
        for f in range(1,fl):put(K('facade/'+style,wall),X(i),y,zb+3*H0+(f-1)*3*H1,rz,(1,1,H1))
        zt=zb+3*H0+(fl-1)*3*H1;put(K('facade/cornice.glb',wall),X(i),y,zt,rz);put(K('facade/parapet.glb',wall),X(i),y,zt+.55,rz)
        if rng.random()<.8 and nm:put(K('facade/awning.glb'),X(i),y,zb+.55,rz,(1,1.25,1.1)) if hash(nm)%3 else None
    d=depth;e=.02;ya,yb=sorted((y+side*.28,y+side*d));boxm('body',x-w/2,x+w/2,ya,yb,zb-.3,zt+.05,wall)
    for a in(-1,1):boxm('par',x+a*(w/2)-.3*(a>0),x+a*(w/2)+.3*(a<0),ya,yb,zt,zt+1.1,wall)
    boxm('parb',x-w/2,x+w/2,*(sorted((y+side*(d-.3),y+side*d))),zt,zt+1.1,wall);boxm('roof',x-w/2+.3,x+w/2-.3,ya,yb,zt,zt+.12,DARK)
    if nm:
        boxm('sb',x-w*.42,x+w*.42,*sorted((y-side*.02,y-side*.34)),zb+3*H0-.95,zb+3*H0-.12,SIGNB[hash(nm)%len(SIGNB)]);sign(nm,x,y-side*.36,zb+3*H0-.54,.74,0 if side>0 else math.pi,CREAM)
    r=rng.random()
    put(K('facade/roof_hut.glb'),x+rng.uniform(-w/4,w/4),y+side*d*.6,zt+.1,rng.integers(0,4)*math.pi/2);put(K('facade/ac_unit.glb'),x+w*.2,y+side*d*.35,zt+.1,0,(2,2,2));put(K('facade/roof_vent.glb'),x-w*.25,y+side*d*.45,zt+.1)
    if fl>=4:put(K('facade/roof_tank.glb'),x-w*.12,y+side*d*.7,zt+.1)
    for f in range(1,fl):
        if n>=6 and f==1 and r<.5:put(K('facade/fire_escape.glb'),X(n-2),y-side*.05,zb+3*H0+(f)*3*H1,rz)
    return zt
def house(i,wall,roof):   # a mesh with materials: 0 wall 1 roof 2 trim 3 glass 4 dark
    w,d,h=[(9,11,5.8),(8,9,3.4),(11,8,5.8),(7.5,12,3.4)][i%4];V=[];F_=[];mi=[];UV=[]
    def quad(a,b,c,e,m):
        k=len(V);V.extend([a,b,c,e]);F_.append([k,k+1,k+2,k+3]);mi.append(m);A,B,C=[np.array(q,float) for q in(a,b,e)];UV.extend([(0,0),(np.linalg.norm(B-A),0),(np.linalg.norm(B-A),np.linalg.norm(C-A)),(0,np.linalg.norm(C-A))])
    def bx(x0,x1,y0,y1,z0,z1,m):
        P=lambda a,b,c:(a,b,c)
        quad(P(x0,y0,z0),P(x1,y0,z0),P(x1,y0,z1),P(x0,y0,z1),m);quad(P(x1,y1,z0),P(x0,y1,z0),P(x0,y1,z1),P(x1,y1,z1),m);quad(P(x0,y1,z0),P(x0,y0,z0),P(x0,y0,z1),P(x0,y1,z1),m);quad(P(x1,y0,z0),P(x1,y1,z0),P(x1,y1,z1),P(x1,y0,z1),m);quad(P(x0,y0,z1),P(x1,y0,z1),P(x1,y1,z1),P(x0,y1,z1),m)
    def gable(x0,x1,y0,y1,z,rise,ov=.45):
        c=(x0+x1)/2;t=.18
        quad((x0,y0,z),(x1,y0,z),(c,y0,z+rise),(c,y0,z+rise),0);quad((x1,y1,z),(x0,y1,z),(c,y1,z+rise),(c,y1,z+rise),0)
        k=rise/(c-x0);o=ov
        for s in(-1,1):
            e=c+s*(c-x0+o);ze=z-o*k
            a,b,cc,dd=(e,y0-o,ze+t),(e,y1+o,ze+t),(c,y1+o,z+rise+t),(c,y0-o,z+rise+t)
            quad(*((b,a,dd,cc) if s<0 else (a,b,cc,dd)),1);quad(*((a,b,(e,y1+o,ze),(e,y0-o,ze)) ),2);quad((e,y0-o,ze),(c,y0-o,z+rise),(c,y0-o,z+rise+t),(e,y0-o,ze+t),2)
    bx(-w/2,w/2,-d/2,d/2,-.6,h,0);gable(-w/2,w/2,-d/2,d/2,h,w*.36);bx(w*.2,w*.2+.8,d*.1,d*.1+.8,h,h+w*.36+1.2,4)
    def win(cx,cz,face,ww=.95,hh=1.5):
        for m,q,dp in((2,.14,.06),(3,0,.09)):
            a,b=ww/2+q,hh/2+q
            if face=='f':bx(cx-a,cx+a,-d/2-dp,-d/2,cz-b,cz+b,m)
            if face=='b':bx(cx-a,cx+a,d/2,d/2+dp,cz-b,cz+b,m)
            if face=='l':bx(-w/2-dp,-w/2,cx-a,cx+a,cz-b,cz+b,m)
            if face=='r':bx(w/2,w/2+dp,cx-a,cx+a,cz-b,cz+b,m)
        if face=='f':bx(cx-.03,cx+.03,-d/2-.11,-d/2,cz-hh/2,cz+hh/2,2);bx(cx-ww/2,cx+ww/2,-d/2-.11,-d/2,cz-.03,cz+.03,2)
    for fz in([1.6] if h<4 else [1.6,4.4]):
        for f_,L in(('f',w),('b',w),('l',d),('r',d)):
            for c in np.linspace(-L/2+1.5,L/2-1.5,int(L/2.7)):
                if not(f_=='f' and fz<2 and abs(c)<1.1):win(c,fz,f_)
    bx(-.5,.5,-d/2-.08,-d/2,0,2.1,4)   # door, porch
    bx(-w/2,w/2,-d/2-2.4,-d/2,-.6,-.05,2);quad((-w/2-.2,-d/2-2.7,2.55),(w/2+.2,-d/2-2.7,2.55),(w/2+.2,-d/2,3.1),(-w/2-.2,-d/2,3.1),1)
    for c in np.linspace(-w/2+.15,w/2-.15,4):bx(c-.08,c+.08,-d/2-2.4,-d/2-2.24,-.05,2.6,2)
    m=bpy.data.meshes.new('house');m.from_pydata(V,[],F_);[m.materials.append(q) for q in(wall,roof,TRIM,MG,DARK)];m.polygons.foreach_set('material_index',mi);u=m.uv_layers.new(name='UV');u.data.foreach_set('uv',np.array(UV,np.float32).ravel());m.update();return m
def tree(seed,H=11.,spread=1.,nl=42000,tint=(.055,.095,.022),upright=.0):
    r=np.random.default_rng(seed);seg=[];tips=[]
    def grow(p,d,L,rad,lev):
        n=max(3,int(L/.35));pts=[p.copy()]
        for i in range(n):
            d=d+r.normal(0,.10+.03*lev,3);d[2]+=.02+upright*.05 if lev else 0;d/=np.linalg.norm(d);p=p+d*L/n;pts.append(p.copy())
        rr=np.linspace(rad,rad*(.55 if lev<4 else .25),n+1);seg.append((np.array(pts),rr))
        if lev>=4 or L<.45:tips.append(np.array(pts));return
        if lev>=3:tips.append(np.array(pts[n//2:]))
        k=[0,5,4,4,3,3][lev+1] if lev<4 else 0
        for i in range(k):
            t=r.uniform(.42 if lev==0 else .3,1.) if i else 1.;j=int(t*n);b=r.normal(0,1,3);b-=d*(b@d);b/=np.linalg.norm(b);a=r.uniform(.45,1.0)*spread if i else .25;nd=d*math.cos(a)+b*math.sin(a);nd[2]+=.10;nd/=np.linalg.norm(nd);grow(pts[j],nd,L*r.uniform(.55,.78),rr[j]*r.uniform(.5,.7) if i else rr[-1],lev+1)
    grow(np.zeros(3),np.array([0,0,1.]),H*.36,H*.022,0)
    V=[];Fc=[];c=0
    for P,rr in seg:
        k=8 if rr[0]>.05 else 4;a=np.linspace(0,2*np.pi,k,endpoint=False);T=np.gradient(P,axis=0);T/=np.linalg.norm(T,axis=1,keepdims=True);e=np.cross(T,[.3,.9,.1]);e/=np.linalg.norm(e,axis=1,keepdims=True);g=np.cross(T,e)
        V.append((P[:,None]+rr[:,None,None]*(np.cos(a)[None,:,None]*e[:,None]+np.sin(a)[None,:,None]*g[:,None])).reshape(-1,3));i=np.arange(len(P)-1)[:,None]*k+np.arange(k)[None];j=np.arange(len(P)-1)[:,None]*k+(np.arange(k)[None]+1)%k;Fc.append(np.stack([i,j,j+k,i+k],-1).reshape(-1,4)+c);c+=len(P)*k
    nb=c;Tp=np.concatenate(tips);q=Tp[r.integers(0,len(Tp),nl)]+r.normal(0,.20,(nl,3));a=r.normal(0,1,(nl,3));a/=np.linalg.norm(a,axis=1,keepdims=True);b=np.cross(a,r.normal(0,1,(nl,3)));b/=np.linalg.norm(b,axis=1,keepdims=True);nn=np.cross(a,b);s=r.uniform(.055,.11,(nl,1))*(H/11)**.3
    L=np.stack([q-a*s*1.3,q+b*s*.75+nn*s*.2,q+a*s*1.5,q-b*s*.75+nn*s*.2],1).reshape(-1,3);V.append(L);Fc.append(np.arange(nl*4).reshape(-1,4)+c)
    m=N('leaf');oi=m('ObjectInfo',None).outputs['Random'];g=m('NewGeometry',None);v=m('TexWhiteNoise',None,noise_dimensions='1D');rr_=g.outputs['Random Per Island'];col=m.mix(rr_,tint,tuple(min(1,c*2.1) for c in tint));col=m.mix(m.math('MULTIPLY',oi,.35),col,(.16,.13,.03));m.surf(m('MixShader',i={0:.42,1:m('BsdfPrincipled',i={'Base Color':col,'Roughness':.5}),2:m('BsdfTranslucent',i={0:m.mix(.5,col,(.20,.26,.03))})}))
    bk=N('bark');gg=bk('NewGeometry');h=bk.noise(bk.map(gg,(14,14,2.5)),1.,6,.7);bk.surf(bk('BsdfPrincipled',i={'Base Color':bk.ramp(h,[(.3,(.035,.028,.022)),(.7,(.17,.14,.11))]),'Roughness':.95,'Normal':bk('Bump',i={'Height':h,'Distance':.03})}))
    o=mesh('tree',np.concatenate(V),np.concatenate(Fc),bk.m,smooth=False);M=o.data;M.materials.append(m.m);mi=np.zeros(len(M.polygons),np.int32);mi[-nl:]=1;M.polygons.foreach_set('material_index',mi);bpy.data.objects.remove(o);return M
def flat(X,Y,H):   # level the ground under the town, and open the canyon mouth so the dam shows
    b=np.clip((X-150)/200,0,1)*np.clip((930-X)/110,0,1);b=b*b*(3-2*b);f=1-.52*b;y=Y[:,0];i=(Y*f-y[0])/(y[1]-y[0]);i=np.clip(i,0,len(y)-1.001);j=i.astype(int);q=i-j;c=np.arange(X.shape[1])[None];H=H[j,c]*(1-q)+H[j+1,c]*q
    k=np.clip((X-860)/70,0,1)*np.clip((1500-X)/80,0,1)*np.clip((Y-44)/18,0,1)*np.clip((238-Y)/25,0,1);k2=np.clip((X-900)/60,0,1)*np.clip((1500-X)/80,0,1)*np.clip((-46-Y)/18,0,1)*np.clip((Y+240)/25,0,1);k=np.maximum(k,k2);k=k*k*(3-2*k);return H*(1-k)+(gz(X)-.35)*k
def wire(p,q,sag=.9,n=14):
    t=np.linspace(0,1,n)[:,None];P=p*(1-t)+q*t;P[:,2]-=sag*4*(t*(1-t))[:,0];return P
def wires(L,mt,r=.014):
    c=bpy.data.curves.new('w','CURVE');c.dimensions='3D';c.bevel_depth=r;c.bevel_resolution=0
    for P in L:
        s=c.splines.new('POLY');s.points.add(len(P)-1);s.points.foreach_set('co',np.c_[P,np.ones(len(P))].astype(np.float32).ravel())
    c.materials.append(mt);link(bpy.data.objects.new('w',c))
def build(x0=905,x1=1330):
    global SIGNB,CREAM
    mats();SIGNB=[pbr('sg0',(.03,.09,.08),.45),pbr('sg1',(.17,.025,.02),.45),pbr('sg2',(.02,.03,.07),.45),pbr('sg3',(.05,.035,.02),.5)];CREAM=pbr('cream',(.75,.66,.46),.5)
    ms=N('road');g=ms('NewGeometry');p=ms('SeparateXYZ',None,i={0:g});a=ms.noise(g,.25,8,.65);f=ms.noise(g,40.,5,.75);wet=ms.ramp(ms.noise(g,.16,6,.6),[(.42,0.),(.56,1.)]);cr=ms('TexVoronoi',feature='DISTANCE_TO_EDGE',i={'Vector':ms('VectorMath',operation='ADD',i={0:g,1:ms('VectorMath',operation='SCALE',i={0:ms('TexNoise',1,i={'Vector':g,'Scale':1.5}),'Scale':.9})}),'Scale':.28});cc=ms.ramp(cr,[(.004,.25),(.012,1.)])
    c=ms.mix(1,ms.ramp(a,[(.3,(.030,.030,.031)),(.7,(.075,.073,.070))]),cc,'MULTIPLY');c=ms.mix(.5,c,ms.ramp(f,[(.3,.4),(.7,1.7)]),'MULTIPLY');yy=ms.math('ABSOLUTE',ms.math('SUBTRACT',p.outputs[1],YM));ln=ms.math('MULTIPLY',ms.math('GREATER_THAN',yy,.09),ms.math('LESS_THAN',yy,.20));wn=ms.ramp(ms.noise(g,5.,8,.75),[(.40,0.),(.52,.85)]);c=ms.mix(ms.math('MULTIPLY',ln,wn),c,(.60,.40,.05))
    c=ms.mix(ms.math('MULTIPLY',wet,.55),c,(.01,.01,.01));ms.surf(ms('BsdfPrincipled',i={'Base Color':c,'Roughness':ms.math('SUBTRACT',.75,ms.math('MULTIPLY',wet,.69)),'Normal':ms('Bump',i={'Height':f,'Distance':.006,'Strength':ms.math('SUBTRACT',1.,ms.math('MULTIPLY',wet,.95))})}))
    def strip(name,xa,xb,ya,yb,dz,mt,n=60):
        x=np.linspace(xa,xb,n);X,Y=np.meshgrid(x,[ya,yb]);top=mesh(name,np.stack([X,Y,gz(X)+dz],-1).reshape(-1,3),gridfaces(2,n),mt,smooth=False);return top
    walk=plainw('walk',(.42,.40,.36));gr=N('grass');gg=gr('NewGeometry');gn=gr.noise(gg,.5,8,.7);gr.surf(gr('BsdfPrincipled',i={'Base Color':gr.ramp(gn,[(.3,(.03,.045,.012)),(.7,(.12,.12,.045))]),'Roughness':.95,'Normal':gr('Bump',i={'Height':gr.noise(gg,9.,6,.8),'Distance':.12})}))
    strip('ground',860,1500,50,236,-.10,gr.m);strip('groundS',900,1500,-238,-52,-.10,gr.m);strip('road',x0-30,x1+80,YM-6.2,YM+6.2,.0,ms.m)
    for s in(-1,1):strip('walk',x0,x1,*sorted((YM+s*6.2,YM+s*10.6)),.14,walk);boxm_=[boxm('curb',x,x+3,*sorted((YM+s*6.05,YM+s*6.35)),float(gz(x))-.2,float(gz(x))+.145,walk) for x in np.arange(x0,x1,3.03)]
    CX=[1096.,1212.,985.]     # cross streets
    for c in CX:
        for a,b in((60,YM-6.2),(YM+6.2,232)):
            v=np.array([[c-4.5,a,gz(c)+.004],[c+4.5,a,gz(c)+.004],[c+4.5,b,gz(c)+.004],[c-4.5,b,gz(c)+.004]]);v[:,2]+=.16;mesh('cross',v,np.array([[0,1,2,3]]),ms.m,smooth=False)
    k=0
    for side in(-1,1):
        x=x0+rng.uniform(0,4)
        while x<x1:
            n=int(rng.integers(4,8));w=n*2.;c=[c for c in CX if x-6<c<x+w+6]
            if c:x=c[0]+6.5;
            fl=int(rng.choice([2,2,3,3,3,4]));shop(x+w/2,side,n,fl,MB[int(rng.integers(0,len(MB)))],NAMES[k%len(NAMES)],depth=float(rng.uniform(16,24)));k+=1;x+=w+(0.02 if rng.random()<.8 else 3.)
    H=[house(i,SID[i%5],SH[i%3]) for i in range(8)];TR=[tree(1),tree(2,13.,1.05),tree(3,9.,.9),tree(4,15.,.5,46000,(.04,.075,.02),1.)]
    globals()["TR_"]=TR
    for y,face in((YM+44,0),(YM+66,math.pi),(YM+94,0),(YM+120,math.pi),(-70,0),(-95,math.pi),(-120,0),(-146,math.pi),(-172,0),(-198,math.pi)):
        for x in np.arange(925,1480,17.):
            if any(abs(x-c)<9 for c in CX) or rng.random()<.10:continue
            xx=x+rng.uniform(-1.5,1.5);put(H[int(rng.integers(0,8))],xx,y+rng.uniform(-1,1),float(gz(xx))+.4,face+rng.normal(0,.02))
            for j in range(2):
                if rng.random()<.62:put(TR[int(rng.integers(0,4))],xx+rng.uniform(-8,8),y+rng.choice([-1,1])*rng.uniform(8,12),float(gz(xx))-.1,rng.uniform(0,6.3),(1,)*3 if 0 else tuple([rng.uniform(.75,1.2)]*3))
    iron=pbr('iron2',(.03,.03,.03),.5);PP=[]
    for x in np.arange(x0+6,x1,29.):
        if min(abs(x-c) for c in CX)<6:x+=8
        z=float(gz(x))+.12;put(K('street/power_pole.glb'),x,YM+7.2,z,math.pi/2,(1.1,1.1,1.25));PP.append([np.array([x,YM+7.2+q,z+10.6]) for q in(-.95,-.4,.4,.95)])
        put(K('street/street_lamp.glb'),x+14,YM-7.0,z,math.pi);put(TR[2],x+5,YM-7.6,z-.1,rng.uniform(0,6),(.62,)*3);put(TR[0],x+19,YM+7.9,z-.1,rng.uniform(0,6),(.52,)*3)
        for q,dx in(('bench',9),('litter_bin',11),('hydrant',3),('planter',17)):
            if rng.random()<.6:s=rng.choice([-1,1]);put(K(f'street/{q}.glb'),x+dx,YM+s*8.9,z,0 if s>0 else math.pi)
    wires([wire(a[i],b[i],.7) for a,b in zip(PP[:-1],PP[1:]) for i in range(4)],iron)
    for c in CX:
        for sx,sy,r in((-6,-7,math.pi/2),(6,7,-math.pi/2)):put(K('street/traffic_light.glb'),c+sx,YM+sy,float(gz(c))+.12,r,(1.5,)*3)
    cars=['vehicles/hatchback.glb','vehicles/civic_car.glb','vehicles/buff_van.glb'];pc=[(.10,.02,.015),(.02,.04,.09),(.45,.44,.42),(.03,.03,.03),(.30,.30,.31),(.03,.07,.045),(.42,.30,.10)]
    PM=[]
    for i,c in enumerate(pc):
        m=N(f'paint{i}');gg=m('NewGeometry');d=m.noise(gg,1.2,8,.7);m.surf(m('BsdfPrincipled',i={'Base Color':m.mix(m.ramp(d,[(.45,0.),(.75,.4)]),c,(.20,.16,.11)),'Roughness':.32,'Coat Weight':.7,'Coat Roughness':.08}));PM.append(m.m)
    global CAR
    CAR=lambda:K('vehicles/hatchback.glb',PM[int(rng.integers(0,7))]) if rng.random()<.72 else K(cars[int(rng.integers(1,3))])
    for s in(-1,1):
        for x in np.arange(x0,x1,6.4):
            if min(abs(x-c) for c in CX)<9 or rng.random()<.52:continue
            put(CAR(),x,YM+s*5.0,float(gz(x))+.0,math.pi/2*s+rng.normal(0,.03))
    # the banner over the street
    xb=1112.;zb=float(gz(xb));v=np.array([[xb,YM-9+18*q,zb+9.6-1.0*4*q*(1-q)*.5+e] for e in(-1.9,0) for q in np.linspace(0,1,40)]);cl=pbr('ban',(.62,.57,.46),.8);mesh('banner',v,gridfaces(2,40),cl)
    sign('MERCY DAM DAYS',xb+.004,YM,zb+8.2,1.75,math.pi/2,pbr('banr',(.30,.03,.02),.7),0.);wires([np.array([[xb,YM-10.4,zb+10],[xb,YM-8,zb+9.6]]),np.array([[xb,YM+8,zb+9.6],[xb,YM+10.4,zb+10]])],iron)
    # water tower
    o=put(K('landmark/water_tower.glb'),1118,YM-62,float(gz(1118)),0,(.85,)*3)
if __name__=='__main__':
    reset();a=sys.argv
    sky('s',118,30,cloud='skyA',dustI=1.6);rf=rock_mat(False);terrain('mid',rf,cut=flat);build()
    C=np.array([float(q) for q in a[2].split(',')]);T=np.array([float(q) for q in a[3].split(',')]);cam(C,T,float(a[4]));S.sc.cycles.adaptive_threshold=.03;renderx(W+a[1],spp=int(a[6]),scale=float(a[5]))
