"""Make the JPEG maps and copy the npz into assets/cliffs.  usage: python cliffs_finish.py raw work/out assets/cliffs"""
import sys, json, os, shutil
from PIL import Image
raw, work, dst = sys.argv[1:4]
os.makedirs(dst, exist_ok=True)
Image.MAX_IMAGE_PIXELS = None
for id_ in sorted(d for d in os.listdir(work) if os.path.isdir(f'{work}/{d}')):
    info = json.load(open(f'{work}/{id_}/info.json'))
    r = f'{raw}/{id_}/textures/{id_}'
    Image.open(f'{r}_diff_4k.jpg').convert('RGB').resize((2048, 2048), Image.LANCZOS).save(f'{dst}/{id_}_col.jpg', quality=90, optimize=True)
    nsrc = f'{work}/{id_}/{id_}_bake_nor.png' if info['baked'] else f'{r}_nor_gl_4k.jpg'
    Image.open(nsrc).convert('RGB').resize((2048, 2048), Image.LANCZOS).save(f'{dst}/{id_}_nor.jpg', quality=92, optimize=True)
    a = Image.open(f'{r}_arm_4k.jpg').convert('RGB').resize((1024, 1024), Image.LANCZOS)
    ao, ro, _ = a.split()
    Image.merge('RGB', (ao, ro, Image.new('L', (1024, 1024), 128))).save(f'{dst}/{id_}_arm.jpg', quality=88, optimize=True)  # B: no height available
    shutil.copy(f'{work}/{id_}/{id_}.npz', f'{dst}/{id_}.npz')
