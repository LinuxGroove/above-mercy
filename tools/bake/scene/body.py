# Pose the base body, then drape a flight suit on it with a real cloth simulation
import bpy,sys,math,numpy as np,time
from mathutils import Vector,Matrix,Euler
POSES={
 'hover':dict(thigh_l=(-14,0,4),thigh_r=(-4,0,-5),calf_l=(30,0,0),calf_r=(22,0,0),foot_l=(28,0,0),foot_r=(26,0,0),spine_01=(5,0,0),spine_02=(4,0,0),neck_01=(-4,0,0),Head=(-8,8,0)),
 'fire':dict(thigh_l=(-26,0,8),thigh_r=(6,0,-6),calf_l=(48,0,0),calf_r=(26,0,0),foot_l=(24,0,0),foot_r=(30,0,0),spine_01=(4,0,0),spine_02=(4,6,0),neck_01=(2,0,0),Head=(4,6,0)),
}
which=sys.argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath='/home/claude/burn-rate/assets/people/Superhero_Male_FullBody.gltf')
arm=[o for o in bpy.data.objects if o.type=='ARMATURE'][0]
for o in list(bpy.data.objects):
    if o.type=='MESH' and 'SuperHero' not in o.name:bpy.data.objects.remove(o)
body=[o for o in bpy.data.objects if o.type=='MESH'][0]
bpy.context.view_layer.update()
def aim(b,d,roll=0):  # point a bone along a world direction
    p=arm.pose.bones[b];bpy.context.view_layer.update();cur=(arm.matrix_world.to_3x3()@(p.tail-p.head)).normalized()
    q=cur.rotation_difference(Vector(d).normalized());M=arm.matrix_world@p.matrix;h=M.translation.copy()
    N=Matrix.Translation(h)@q.to_matrix().to_4x4()@Matrix.Rotation(math.radians(roll),4,Vector(cur))@Matrix.Translation(-h)@M
    p.matrix=arm.matrix_world.inverted()@N;bpy.context.view_layer.update()
def rot(b,e):  # turn a bone about world axes (x right, y forward-ish, z up)
    p=arm.pose.bones[b];bpy.context.view_layer.update();M=arm.matrix_world@p.matrix;h=M.translation.copy()
    p.matrix=arm.matrix_world.inverted()@(Matrix.Translation(h)@Euler([math.radians(a) for a in e]).to_matrix().to_4x4()@Matrix.Translation(-h)@M);bpy.context.view_layer.update()
print({n:tuple(round(q,2) for q in arm.matrix_world@arm.pose.bones[n].head) for n in('hand_l','hand_r','Head','foot_l','pelvis','ball_l')})
for b in('pelvis','spine_01','spine_02','neck_01','Head','thigh_l','thigh_r','calf_l','calf_r','foot_l','foot_r'):
    if b in POSES[which]:rot(b,POSES[which][b])
# faces -y in Blender after import; left is +x
if which=='hover':
    aim('upperarm_l',(.42,-.22,-.88));aim('upperarm_r',(-.42,-.22,-.88));aim('lowerarm_l',(.10,-.88,-.30));aim('lowerarm_r',(-.10,-.88,-.30));aim('hand_l',(-.02,-.95,-.1));aim('hand_r',(.02,-.95,-.1))
else:
    aim('upperarm_l',(.18,-.80,-.52));aim('upperarm_r',(-.40,-.30,-.86));aim('lowerarm_l',(-.50,-.84,.10));aim('lowerarm_r',(.12,-.98,.02));aim('hand_l',(-.4,-.9,.1));aim('hand_r',(.05,-1,.05))
for s in'lr':
    for f,a in(('index',55),('middle',62),('ring',66),('pinky',70)):
        for k in('01','02','03'):
            p=arm.pose.bones[f'{f}_{k}_{s}'];p.rotation_mode='XYZ';p.rotation_euler=(math.radians(a*.8),0,0)
bpy.context.view_layer.update()
dg=bpy.context.evaluated_depsgraph_get();ev=body.evaluated_get(dg);me=bpy.data.meshes.new_from_object(ev);me.transform(ev.matrix_world)
b=bpy.data.objects.new('skin',me);bpy.context.scene.collection.objects.link(b)
# weights -> regions
J={n:np.array(arm.matrix_world@arm.pose.bones[n].head) for n in arm.pose.bones.keys()};T={n:np.array(arm.matrix_world@arm.pose.bones[n].tail) for n in arm.pose.bones.keys()}
np.savez(f'/root/dam/w/joints_{which}.npz',**{k:v for k,v in J.items()},**{k+'_t':v for k,v in T.items()},**{k+'_m':np.array(arm.matrix_world@arm.pose.bones[k].matrix) for k in('spine_03','Head','hand_l','hand_r','foot_l','foot_r','pelvis')})
gn={g.index:g.name for g in body.vertex_groups}
def reg(names):
    w=np.zeros(len(me.vertices))
    for v in body.data.vertices:
        for g in v.groups:
            if any(gn[g.group].startswith(n) for n in names):w[v.index]+=g.weight
    return w
calves=reg(['calf']);hands=reg(['hand','index','middle','ring','pinky','thumb']);feet=reg(['foot','ball']);head=reg(['Head'])
bpy.data.objects.remove(body);bpy.data.objects.remove(arm)
def part(mask,name,grow,vox):
    import bmesh
    bm=bmesh.new();bm.from_mesh(me);bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm,geom=[v for v in bm.verts if not mask[v.index]],context='VERTS');m=bpy.data.meshes.new(name);bm.to_mesh(m);o=bpy.data.objects.new(name,m);bpy.context.scene.collection.objects.link(o);return o
def app(o):
    bpy.context.view_layer.update();e=o.evaluated_get(bpy.context.evaluated_depsgraph_get());m=bpy.data.meshes.new_from_object(e);o.modifiers.clear();o.data=m
part(hands>.35,'gloves',0,0);part(head>.3,'headskin',0,0)
_c=np.array([v.co for v in me.vertices]);lowc=np.zeros(len(_c),bool)
for q in'lr':
    a,f=J[f'calf_{q}'],J[f'foot_{q}'];ax=f-a;t=((_c-a)@ax)/(ax@ax);lowc|=(t>.50)&(np.linalg.norm(_c-f,axis=1)<.35)
bt=part((feet+calves>.6)&lowc,'boots',0,0)
# the suit: the body, thickened, evenly remeshed
import bmesh
sm_=me.copy();bm=bmesh.new();bm.from_mesh(sm_);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=.0004);bmesh.ops.holes_fill(bm,edges=[e for e in bm.edges if e.is_boundary],sides=0);bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(sm_);bm.free()
s=bpy.data.objects.new('suit',sm_);bpy.context.scene.collection.objects.link(s)
d=s.modifiers.new('d','DISPLACE');d.strength=.016;d.mid_level=0
r=s.modifiers.new('r','REMESH');r.mode='VOXEL';r.voxel_size=.0095
sm=s.modifiers.new('m','CORRECTIVE_SMOOTH') if False else s.modifiers.new('m','SMOOTH');sm.iterations=6;app(s)
import bmesh
hc=J['Head'];bm=bmesh.new();bm.from_mesh(s.data);wl=(J['hand_l'],J['lowerarm_l']);wr=(J['hand_r'],J['lowerarm_r'])
def beyond(p,j,k,m):a=(j-k)/np.linalg.norm(j-k);q=p-j;return q@a>m and np.linalg.norm(q)<.32
dl=[v for v in bm.verts if (v.co.z>hc[2]+.03 and abs(v.co.x-hc[0])<.2) or beyond(np.array(v.co),*wl,.0) or beyond(np.array(v.co),*wr,.0) or any(beyond(np.array(v.co),J[f'foot_{q}'],J[f'calf_{q}'],-.07) for q in'lr')]
bmesh.ops.delete(bm,geom=dl,context='VERTS');bmesh.ops.recalc_face_normals(bm,faces=bm.faces);bm.to_mesh(s.data);bm.free()
print('suit verts',len(s.data.vertices))
pin=s.vertex_groups.new(name='pin');bo=[e for e in s.data.edges];cnt={}
bm=bmesh.new();bm.from_mesh(s.data);bv=[v.index for v in bm.verts if v.is_boundary];bm.free();pin.add(bv,1.,'REPLACE')
co=np.array([v.co for v in s.data.vertices]);P3=J['spine_03'];hz=np.where((co[:,1]>P3[1]+.02)&(co[:,2]>J['spine_01'][2])&(co[:,2]<J['neck_01'][2])&(abs(co[:,0])<.16))[0];pin.add([int(i) for i in hz],.35,'ADD')
c=b.modifiers.new('c','COLLISION');b.collision.thickness_outer=.004;b.collision.cloth_friction=12
cl=s.modifiers.new('cloth','CLOTH');q=cl.settings;q.quality=6;q.mass=.35;q.tension_stiffness=22;q.compression_stiffness=14;q.shear_stiffness=8;q.bending_stiffness=.35;q.shrink_min=-.075;q.vertex_group_mass='pin';q.pin_stiffness=1.
q.use_pressure=True;q.uniform_pressure_force=.35
cl.collision_settings.distance_min=.004;cl.collision_settings.collision_quality=2;cl.collision_settings.use_self_collision=False
bpy.context.scene.gravity=(0,0,-9.8);bpy.context.scene.frame_end=34;cl.point_cache.frame_end=34
t=time.time()
for f in range(1,int(sys.argv[2])+1):
    bpy.context.scene.frame_set(f)
print('cloth',time.time()-t);app(s)
u=s.modifiers.new('u','SUBSURF');u.levels=1;u.render_levels=1
for o in list(bpy.data.objects):
    if o.name=='skin':bpy.data.objects.remove(o)
    else:
        for p in o.data.polygons:p.use_smooth=True
bpy.ops.wm.save_as_mainfile(filepath=f'/root/dam/w/body_{which}.blend',compress=False)
