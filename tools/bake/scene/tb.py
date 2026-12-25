import bpy,sys
import S;from S import *
reset();q=sys.argv[1]
with bpy.data.libraries.load(W+f'body_{q}.blend') as (a,b):b.objects=a.objects
for o in b.objects:
    link(o)
    g={'suit':(.10,.11,.10),'gloves':(.05,.03,.02),'boots':(.03,.03,.03),'headskin':(.4,.25,.18)}[o.name.split('.')[0]];o.data.materials.clear();o.data.materials.append(pbr(o.name,g,.8))
sky('s',60,40,cloud=None,exp=-3.);cam((1.6,3.,1.4),(0,0,1.05),45)
render(W+f'b_{q}.png',900,900,24,exr=False)
