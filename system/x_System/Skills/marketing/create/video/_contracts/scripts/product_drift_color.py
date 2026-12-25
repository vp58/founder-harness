"""YourProduct drift check: compare sampled clip frames to Character Bible v2 colour signature.
usage: product_drift_color.py <clip.mp4> --main RRGGBB [--ban RRGGBB] [--fps 2]
exit 0 pass, 1 reject, 2 no colour given. Prints per-frame metrics.
--main is the mascot's body colour from the owner's character guide; it must be a clear colour, not grey.
--ban is a colour that must never appear inside the body (optional).
Signals per frame: body colour present, no large mass of a much darker shade of it, none of the banned colour in it."""
import sys, subprocess, tempfile, os, glob, colorsys
from PIL import Image
def opt(n):
    return sys.argv[sys.argv.index(n)+1].lstrip('#') if n in sys.argv else None
def hsv(h):
    a,b,c=colorsys.rgb_to_hsv(*[int(h[i:i+2],16)/255 for i in (0,2,4)]); return a*360,b,c
if not opt('--main'): print(__doc__); sys.exit(2)
MAIN=hsv(opt('--main')); BAN=hsv(opt('--ban')) if opt('--ban') else None
if MAIN[1]<0.35: print('The main colour is too grey for a colour check. Use the picture judge instead.'); sys.exit(2)
def near(h,k,d): return abs((h-k+180)%360-180)<=d
clip=sys.argv[1]; fps=sys.argv[sys.argv.index('--fps')+1] if '--fps' in sys.argv else '2'
td=tempfile.mkdtemp(); subprocess.run(['ffmpeg','-loglevel','error','-i',clip,'-vf',f'fps={fps},scale=320:-1',f'{td}/f%03d.png'],check=True)
def stats(p):
    im=Image.open(p).convert('RGB'); w,h=im.size; px=im.load(); lb=dk=yo=0; lbmask=set()
    for y in range(0,h,2):
        for x in range(0,w,2):
            r,g,b=px[x,y]; H,S,V=colorsys.rgb_to_hsv(r/255,g/255,b/255); H*=360
            if near(H,MAIN[0],14) and S>=0.6*MAIN[1] and V>=0.75*MAIN[2]: lb+=1; lbmask.add((x//16,y//16))
            elif near(H,MAIN[0],25) and S>=0.45 and 0.15<=V<0.6*MAIN[2]: dk+=1
    for y in range(0,h,2):
        for x in range(0,w,2):
            if (x//16,y//16) in lbmask:
                r,g,b=px[x,y]; H,S,V=colorsys.rgb_to_hsv(r/255,g/255,b/255); H*=360
                if BAN and near(H,BAN[0],13) and S>=0.55 and V>=0.6: yo+=1
    return lb,dk,yo
fr=sorted(glob.glob(f'{td}/f*.png')); bad=[]
for i,p in enumerate(fr):
    lb,dk,yo=stats(p); t=i/float(fps)
    reasons=[]
    if lb<60: reasons.append('body colour missing')
    if dk>0.6*max(lb,1) and dk>150: reasons.append('large dark mass (costume drift)')
    if yo>40: reasons.append('banned colour inside the body')
    print(f't={t:4.1f}s body={lb:5d} dark={dk:5d} banned={yo:4d} {"REJECT: "+", ".join(reasons) if reasons else "ok"}')
    if reasons: bad.append(t)
# allow brief occlusion: reject if >15% of frames fail or any 2 consecutive fails
consec=any(abs(bad[k+1]-bad[k])<=1.0/float(fps)+1e-6 for k in range(len(bad)-1))
fail = len(bad)>0.15*len(fr) or consec
print('RESULT', 'REJECT' if fail else 'PASS', f'{len(bad)}/{len(fr)} frames flagged')
sys.exit(1 if fail else 0)
