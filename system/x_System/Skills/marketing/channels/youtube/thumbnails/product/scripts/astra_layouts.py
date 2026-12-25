"""Layouts from a thumbnail ideation round (night shift, good boy face crop,
night/day split, big-number email, app juggle). Uses compose_thumbnail assets."""
import sys, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, __file__.rsplit('/',1)[0])
from compose_thumbnail import D, W, H, logo, build
from compose_thumbnail import CHANNELS as ICONS5   # canonical set and order, YourProduct brand icon rule

def font(s): return ImageFont.truetype(f"{D}/Anton.ttf", s)
def cutout(art):
    """YourProduct on transparent, cut from the flat studio backdrop."""
    im = Image.open(art).convert('RGB'); a = np.asarray(im).astype(int); bg = a[5,5]
    m = (np.abs(a-bg).sum(2) > 70).astype(np.uint8)*255
    mask = Image.fromarray(m).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.2))
    rgba = im.convert('RGBA'); rgba.putalpha(mask); return rgba.crop(mask.getbbox())
def fit(d, text, maxw, start):
    s = start
    while d.textlength(text, font=font(s)) > maxw: s -= 4
    return s
def shadow_text(d, xy, t, f, fill, sh=(0,30,90), off=(4,6)):
    d.text((xy[0]+off[0], xy[1]+off[1]), t, font=f, fill=sh); d.text(xy, t, font=f, fill=fill)
def logo_bubble(c, d, x, y, w, h, names=ICONS5, tail_x=None):
    d.rounded_rectangle((x,y,x+w,y+h), radius=h//2, fill='white', outline=(20,20,40), width=5)
    tx = tail_x or x+w-90
    d.polygon([(tx,y+h-4),(tx+60,y+h-4),(tx+75,y+h+45)], fill='white')
    d.line([(tx,y+h-2),(tx+75,y+h+45),(tx+60,y+h-2)], fill=(20,20,40), width=5)
    s = int(h*0.60); gap = (w-len(names)*s)//(len(names)+1)
    for i,n in enumerate(names):
        L = logo(n, s, tile=False); c.paste(L, (x+gap+i*(s+gap), y+(h-s)//2), L)

def night_shift(art, out):
    c = Image.new('RGB',(W,H),(3,118,247)); d = ImageDraw.Draw(c)
    product = cutout(art); h = 680; product = product.resize((int(product.width*h/product.height), h), Image.LANCZOS)
    c.paste(product, (W-dash.width-25, H-h), product)
    logo_bubble(c, d, 40, 28, 760, 150, tail_x=700)
    lines = [('YOUR AI',(255,255,255)),('NIGHT',(255,214,10)),('SHIFT',(255,255,255))]
    s = min(fit(d,t,700,155) for t,_ in lines); y = 200
    for t,col in lines: shadow_text(d,(48,y),t,font(s),col); y += int(s*0.98)
    c.save(out,'JPEG',quality=90)

def good_boy(art, out):
    c = Image.new('RGB',(W,H),(6,78,200)); d = ImageDraw.Draw(c)
    d.ellipse((700,-20,1360,640), fill=(3,118,247))
    product = cutout(art); head = product.crop((0,0,product.width,int(product.height*0.52)))
    hh = 760; head = head.resize((int(head.width*hh/head.height), hh), Image.LANCZOS)
    c.paste(head, (W-head.width+40, H-hh+80), head)
    s = fit(d,'$X,XXX',590,260); shadow_text(d,(40,110),'$X,XXX',font(s),(255,214,10))
    s2 = fit(d,'GOOD BOY.',560,170); shadow_text(d,(44,110+int(s*1.02)),'GOOD BOY.',font(s2),(255,255,255))
    c.save(out,'JPEG',quality=90)

def night_day(art, out):
    c = Image.new('RGB',(W,H),(9,27,69)); d = ImageDraw.Draw(c)
    d.polygon([(720,0),(W,0),(W,H),(560,H)], fill=(255,235,160))
    d.ellipse((90,40,150,100), fill=(255,255,255)); d.ellipse((112,30,172,90), fill=(9,27,69))
    d.ellipse((1120,40,1220,140), fill=(255,150,40))
    product = cutout(art); h = 600; product = product.resize((int(product.width*h/product.height), h), Image.LANCZOS)
    c.paste(product, ((W-dash.width)//2, H-h), product)
    s = 150; shadow_text(d,(40,190),'11:52 PM',font(fit(d,'11:52 PM',360,s)),(255,255,255))
    shadow_text(d,(40,360),'LEAD',font(170),(255,214,10))
    shadow_text(d,(930,190),'9 AM',font(150),(9,27,69),sh=(255,255,255),off=(0,0))
    shadow_text(d,(930,360),'TOUR',font(170),(9,27,69),sh=(255,255,255),off=(0,0))
    c.save(out,'JPEG',quality=90)

def big_email(art, out):
    c = Image.new('RGB',(W,H),(3,118,247)); d = ImageDraw.Draw(c)
    product = cutout(art); h = 680; product = product.resize((int(product.width*h/product.height), h), Image.LANCZOS)
    c.paste(product, (W-dash.width-15, H-h), product)
    shadow_text(d,(48,30),'THE',font(170),(255,255,255))
    s = fit(d,'$X,XXX',780,330); shadow_text(d,(40,190),'$X,XXX',font(s),(255,214,10))
    shadow_text(d,(48,190+int(s*1.0)),'EMAIL',font(170),(255,255,255))
    c.save(out,'JPEG',quality=90)

def juggle(art, out):
    c = Image.new('RGB',(W,H),(3,118,247)); d = ImageDraw.Draw(c)
    product = cutout(art); h = 560; product = product.resize((int(product.width*h/product.height), h), Image.LANCZOS)
    c.paste(product, ((W-dash.width)//2, H-h+60), product)
    pts = [(150,330),(360,150),(640,70),(920,150),(1130,330)]
    for (x,y),n in zip(pts, ICONS5):
        r = 92; d.ellipse((x-r,y-r,x+r,y+r), fill='white', outline=(20,20,40), width=5)
        L = logo(n, 120); c.paste(L, (x-60, y-60), L)
    c.save(out,'JPEG',quality=90)
