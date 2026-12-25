import S;from S import *
reset();q=sys.argv[1];a=float(sys.argv[2])
def pilot(q):
    with bpy.data.libraries.load(W+f'pilot_{q}.blend') as (x,b):b.objects=x.objects
    for o in b.objects:link(o)
    return [o for o in b.objects if o.name.startswith('pilot_root')][0]
pilot(q);sky('s',50,24,cloud='skyA',exp=-2.9)
t=math.radians(a);cam((2.6*math.sin(t),.1+2.6*math.cos(t),1.55),(0,.1,1.12),50)
render(W+f'p_{q}_{int(a)}.png',1000,1000,40,exr=False)
