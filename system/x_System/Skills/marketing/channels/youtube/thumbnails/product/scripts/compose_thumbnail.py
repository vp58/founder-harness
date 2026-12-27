import sys, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
D="x_System/Attachments/YourProduct/yt-thumbnail-assets"
A="x_System/Attachments/YourProduct/yt-thumbs-2026-12-17"
W,H=1280,720
def product_box(im):
    a=np.asarray(im.convert('RGB')).astype(int); bg=a[5,5]
    diff=np.abs(a-bg).sum(2)>60
    ys,xs=np.where(diff); return bg, (xs.min(),ys.min(),xs.max(),ys.max())
# Canonical channel icons: official vendor files only (see icons/SOURCES.txt and the YourProduct
# brand icon rule). Order follows the channel-order rule: text, email, Slack, Teams, then meetings.
ICON_DIR=f"{D}/icons"
CHANNELS=['messages','gmail','slack','teams','meet']
ALIASES={'imessage':'messages','text':'messages','sms':'messages','email':'gmail'}
def mark(name):
    """The official mark trimmed to its own bounds (white field removed for the Messages PNG)."""
    im=Image.open(f"{ICON_DIR}/{ALIASES.get(name,name)}.png").convert("RGBA")
    a=np.asarray(im).astype(int)
    if ALIASES.get(name,name)=='messages':  # app icon shipped on a white square
        white=(a[...,:3]>245).all(2); a[white,3]=0; im=Image.fromarray(a.astype(np.uint8))
    return im.crop(im.getbbox())
def logo(name,s,tile=True):
    """Icon at size s. tile=True: the mark centred on a white rounded square, mark area balanced
    so wide and square marks read the same size (one treatment for every icon)."""
    m=mark(name); out=Image.new("RGBA",(s,s),(0,0,0,0))
    box=int(s*0.66) if tile else s
    k=min(box/m.width,box/m.height); k*=min(1.0,(m.height/m.width)**-0.15 if m.width>m.height else 1.0)
    m=m.resize((max(1,int(m.width*k)),max(1,int(m.height*k))),Image.LANCZOS)
    if tile:
        ImageDraw.Draw(out).rounded_rectangle((0,0,s-1,s-1),radius=int(s*0.24),fill=(255,255,255,255))
    out.paste(m,((s-m.width)//2,(s-m.height)//2),m); return out
def build(art,lines,out,colors=None,bubble=None,row=None,scale=0.97,accent=(255,214,10),lead=1.0):
    im=Image.open(art).convert('RGB'); bg,(x0,y0,x1,y1)=product_box(im)
    pad=10; crop=im.crop((max(0,x0-pad),max(0,y0-pad),min(im.width,x1+pad),min(im.height,y1+pad)))
    h=int(H*scale); w=int(crop.width*h/crop.height); crop=crop.resize((w,h),Image.LANCZOS)
    c=Image.new('RGB',(W,H),tuple(int(v) for v in bg)); px=W-w-30; c.paste(crop,(px,H-h)); d=ImageDraw.Draw(c)
    # headline
    avail=px-60 if not bubble else min(px-40,700)
    top=(bubble['xy'][1]+bubble['xy'][3]+40) if bubble else 0
    n=len(lines); size=int((H-top-60)/n*1.02/lead)   # lead: line height, more than 1 when a capital carries an accent
    f=ImageFont.truetype(f"{D}/Anton.ttf",size)
    while max(d.textlength(t,font=f) for t in lines)>avail: size-=4; f=ImageFont.truetype(f"{D}/Anton.ttf",size)
    lh=int(size*lead); total=lh*n; y=top+(H-top-total)//2-int(size*0.08)
    for i,t in enumerate(lines):
        col=(colors[i] if colors else (255,255,255))
        d.text((48+3,y+5),t,font=f,fill=(0,40,120)); d.text((48,y),t,font=f,fill=col); y+=lh
    if bubble:
        bx,by,bw,bh=bubble['xy']; d.rounded_rectangle((bx,by,bx+bw,by+bh),radius=bh//2,fill='white',outline=(20,20,40),width=5)
        tx=bx+bw-90; d.polygon([(tx,by+bh-4),(tx+60,by+bh-4),(tx+70,by+bh+45)],fill='white'); d.line([(tx,by+bh-2),(tx+70,by+bh+45),(tx+60,by+bh-2)],fill=(20,20,40),width=5)
        names=bubble['logos']; s=int(bh*0.72); gap=(bw-len(names)*s)//(len(names)+1)
        for i,nm in enumerate(names):
            L=logo(nm,s); c.paste(L,(bx+gap+i*(s+gap),by+(bh-s)//2),L)
    c.save(out,'JPEG',quality=90)
if __name__=="__main__":
    pass
