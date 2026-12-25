# The gap in the dam, shared by the picture (C.py) and the water (jetC.py)
import numpy as np
from nz import *
GAP=[(-49,216),(-47,198),(-39,152),(-27,120),(-10,94),(8,80),(24,85),(38,104),(50,141),(60,178),(67,206),(69,216)]
def sill(u):
    u=np.asarray(u,float);b=np.floor(u/4.2);h=np.interp(b*4.2+2.1,*zip(*GAP));h=h+(np.sin(b*12.9898)*43758.5453%1-.5)*11
    return np.floor(h/1.52)*1.52
def smooth(u):return np.interp(u,*zip(*GAP))
def top(u):s=smooth(u);return s+.70*np.clip(199-s,0,None)
V0=23.
