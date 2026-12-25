from fx import *
import glob
for n in sys.argv[1:]:
    e=readexr(W+n+'.exr');k=[q for q in e if 'Combined' in q or q in('RGBA','RGB')];grade(e[k[0]][...,:3].astype(np.float32).copy(),W+n+'_p.png',exp=-2.4,look='AgX - Medium High Contrast')
from PIL import Image
I=[Image.open(W+n+'_p.png') for n in sys.argv[1:]];w,h=I[0].size;c=2;S_=Image.new('RGB',(w*c,h*((len(I)+1)//c)))
for i,m in enumerate(I):S_.paste(m,(i%c*w,i//c*h))
S_.save(W+'pv.png')
