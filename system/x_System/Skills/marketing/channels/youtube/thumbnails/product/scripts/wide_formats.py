"""Formats outside the house template (exploratory variations not
restricted to the standard house format). Brand stays fixed: YourProduct on model (judged art
only), the canonical icon set from compose_thumbnail.logo, the YourProduct azure and yellow.
Each function: (art paths..., out) -> 1280x720 JPEG."""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, __file__.rsplit('/', 1)[0])
from compose_thumbnail import D, W, H, logo
from astra_layouts import cutout, font, fit, shadow_text

AZURE, YELLOW, NAVY = (3, 118, 247), (255, 214, 10), (9, 27, 69)
UI = "/System/Library/Fonts/HelveticaNeue.ttc"
def ui(s, bold=False): return ImageFont.truetype(UI, s, index=1 if bold else 0)

def _head(art, h):
    d = cutout(art); hd = d.crop((0, 0, d.width, int(d.height * 0.5)))
    return hd.resize((int(hd.width * h / hd.height), h), Image.LANCZOS)

def _bubble(d, x, y, text, me, f, maxw=560):
    pad = 26; tw = min(maxw, int(d.textlength(text, font=f)))
    w = tw + pad * 2; h = f.size + pad * 2 - 6
    col = (10, 132, 255) if me else (229, 229, 234); tc = 'white' if me else 'black'
    if me: x = x - w
    d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=col)
    d.text((x + pad, y + pad - 8), text, font=f, fill=tc); return y + h + 18

def phone_hero(art, out):
    """A phone screen is the hero: the real text thread from the video, YourProduct peeking in."""
    c = Image.new('RGB', (W, H), NAVY); d = ImageDraw.Draw(c)
    px, py, pw, ph = 50, 40, 700, 900
    d.rounded_rectangle((px, py, px + pw, py + ph), radius=90, fill=(20, 20, 24))
    d.rounded_rectangle((px + 18, py + 18, px + pw - 18, py + ph), radius=74, fill='white')
    d.text((px + pw // 2, py + 70), 'YourProduct', font=ui(34, True), fill='black', anchor='mm')
    d.text((px + pw // 2, py + 108), 'Saturday 7:30 AM', font=ui(24), fill=(120, 120, 128), anchor='mm')
    f = ui(40); y = py + 150
    y = _bubble(d, px + 50, y, 'Morning, Maya. Booked you a', False, f)
    y = _bubble(d, px + 50, y - 10, '9am tour while you slept.', False, f)
    y = _bubble(d, px + pw - 50, y + 10, 'At midnight?', True, f)
    y = _bubble(d, px + 50, y + 10, 'You looked busy.', False, f)
    hd = _head(art, 470); c.paste(hd, (W - hd.width + 70, H - hd.height + 110), hd)
    L = logo('messages', 110); c.paste(L, (W - 150, 30), L)
    c.save(out, 'JPEG', quality=90)

def before_after(art_sleep, art_happy, out):
    """Split frame: 11:52 PM unanswered email on the left, booked tour on the right."""
    c = Image.new('RGB', (W, H), (24, 28, 40)); d = ImageDraw.Draw(c)
    d.rectangle((W // 2, 0, W, H), fill=AZURE)
    shadow_text(d, (40, 26), '11:52 PM', font(120), (200, 205, 215))
    d.rounded_rectangle((40, 210, 600, 400), radius=24, fill=(44, 48, 62))
    L = logo('gmail', 70, tile=False); c.paste(L, (64, 236), L)
    d.text((150, 236), 'Sam R.', font=ui(32, True), fill='white')
    d.text((150, 282), 'Lease fell through. Need', font=ui(30), fill=(210, 214, 224))
    d.text((150, 322), 'a 2-bed ASAP.', font=ui(30), fill=(210, 214, 224))
    d.ellipse((560, 230, 584, 254), fill=(234, 67, 53))
    shadow_text(d, (40, 470), 'ASLEEP', font(150), (255, 255, 255))
    shadow_text(d, (W // 2 + 40, 26), '9:00 AM', font(120), (255, 255, 255))
    shadow_text(d, (W // 2 + 40, 470), 'BOOKED', font(150), YELLOW)
    product = cutout(art_happy); h = 330; product = product.resize((int(product.width * h / product.height), h), Image.LANCZOS)
    c.paste(product, (W - product.width - 20, 150), product)
    d.line((W // 2, 0, W // 2, H), fill='white', width=8)
    c.save(out, 'JPEG', quality=90)

def inbox_hero(art, out):
    """Inbox UI as the hero, one glowing moon-cheese order row, tiny caption."""
    c = Image.new('RGB', (W, H), (246, 248, 252)); d = ImageDraw.Draw(c)
    d.rectangle((0, 0, W, 96), fill='white'); L = logo('gmail', 64, tile=False); c.paste(L, (36, 16), L)
    d.rounded_rectangle((130, 22, 900, 74), radius=26, fill=(233, 238, 246))
    d.text((170, 32), 'Search mail', font=ui(28), fill=(110, 116, 128))
    rows = [('Sam R.', 'Lease fell through, need a 2-bed ASAP', '11:52 PM', False),
            ('YourProduct', 'Tour booked: Saturday 9:00 AM', '11:53 PM', True),
            ('YourProduct', 'Lease sent. Welcome to the building!', 'Mon', True),
            ('Regional', 'Who topped leasing this month?', 'Mon', False)]
    y = 120
    for who, sub, t, hi in rows:
        fill = (255, 249, 214) if hi else 'white'
        d.rounded_rectangle((40, y, 860, y + 118), radius=18, fill=fill, outline=(225, 228, 236), width=2)
        d.text((70, y + 22), who, font=ui(34, True), fill='black'); d.text((70, y + 66), sub, font=ui(30), fill=(70, 74, 84))
        d.text((830, y + 24), t, font=ui(26), fill=(110, 116, 128), anchor='ra'); y += 134
    d.rounded_rectangle((520, 610, 860, 700), radius=20, fill=AZURE)
    d.text((690, 655), 'MOON ORDER', font=font(56), fill='white', anchor='mm')
    product = cutout(art); h = 640; product = product.resize((int(product.width * h / product.height), h), Image.LANCZOS)
    c.paste(product, (W - product.width - 10, H - h), product)
    c.save(out, 'JPEG', quality=90)

def extreme_closeup(art, out):
    """Unusual crop: YourProduct's eyes and nose fill the frame, a tiny caption."""
    product = cutout(art); face = product.crop((int(product.width * 0.12), int(product.height * 0.10), int(product.width * 0.88), int(product.height * 0.36)))
    k = max(W / face.width, H / face.height); face = face.resize((int(face.width * k), int(face.height * k)), Image.LANCZOS)
    face = face.crop(((face.width - W) // 2, face.height - H, (face.width - W) // 2 + W, face.height))
    c = Image.new('RGB', (W, H), (66, 157, 255)); c.paste(face, (0, 0), face)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((40, 600, 520, 690), radius=20, fill=NAVY)
    d.text((280, 645), 'AWAKE AT 11:53 PM', font=font(54), fill=YELLOW, anchor='mm')
    c.save(out, 'JPEG', quality=90)

def cinematic(art, out, caption='11:53 PM'):
    """Full illustrated scene edge to edge, image-led, one tiny caption chip."""
    im = Image.open(art).convert('RGB'); k = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    c = im.crop(((im.width - W) // 2, (im.height - H) // 2, (im.width - W) // 2 + W, (im.height - H) // 2 + H))
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((40, 610, 330, 690), radius=18, fill=YELLOW)
    d.text((185, 650), caption, font=font(60), fill=NAVY, anchor='mm')
    c.save(out, 'JPEG', quality=90)

def call_grid(art, out):
    """A meeting grid with YourProduct's camera on, Meet mark in the corner, small question."""
    c = Image.new('RGB', (W, H), (32, 33, 36)); d = ImageDraw.Draw(c)
    im = Image.open(art).convert('RGB'); k = max(820 / im.width, 600 / im.height)
    im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    im = im.crop(((im.width - 820) // 2, (im.height - 600) // 2, (im.width - 820) // 2 + 820, (im.height - 600) // 2 + 600))
    m = Image.new('L', (820, 600), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, 819, 599), radius=28, fill=255)
    c.paste(im, (30, 60), m); d.rounded_rectangle((30, 60, 850, 660), radius=28, outline=(138, 180, 248), width=8)
    d.text((56, 612), 'YourProduct', font=ui(32, True), fill='white')
    for i, (ini, col, name) in enumerate([('M', (230, 124, 115), 'Moon Mouse'), ('R', (129, 201, 149), 'Rocket Rat'), ('J', (253, 214, 99), 'Jellybean Jet')]):
        y = 60 + i * 206
        d.rounded_rectangle((880, y, 1250, y + 188), radius=22, fill=(60, 64, 67))
        d.ellipse((1015, y + 34, 1115, y + 134), fill=col)
        d.text((1065, y + 84), ini, font=ui(52, True), fill='white', anchor='mm'); d.text((900, y + 150), name, font=ui(24), fill='white')
    L = logo('meet', 64, tile=False); c.paste(L, (30, 0), L)
    d.text((110, 30), "MAYA, WHAT'S YOUR SECRET?", font=font(44), fill='white', anchor='lm')
    c.save(out, 'JPEG', quality=90)

def employee_badge(art, out):
    """Oversized ID badge on a lanyard, yellow world (ideation round 2, concept #12)."""
    c = Image.new('RGB', (W, H), YELLOW); d = ImageDraw.Draw(c)
    d.line((330, 0, 330, 70), fill=NAVY, width=18)
    d.rounded_rectangle((60, 60, 600, 690), radius=36, fill='white', outline=NAVY, width=8)
    d.rounded_rectangle((60, 60, 600, 240), radius=36, fill=AZURE); d.rectangle((60, 150, 600, 240), fill=AZURE)
    d.text((330, 130), 'EMPLOYEE', font=font(66), fill='white', anchor='mm')
    d.text((330, 200), 'OF THE MONTH', font=font(40), fill=YELLOW, anchor='mm')
    hd = _head(art, 280); c.paste(hd, (330 - hd.width // 2, 252), hd)
    d.text((330, 575), 'YOURPRODUCT', font=font(96), fill=NAVY, anchor='mm')
    d.text((330, 645), 'ORDERS', font=ui(30, True), fill=(90, 96, 110), anchor='mm')
    shadow_text(d, (660, 170), 'CHEESE', font(fit(d, 'CHEESE', 580, 230)), NAVY, sh=(255, 255, 255), off=(0, 0))
    shadow_text(d, (664, 420), 'ON THE MOON', font(fit(d, 'ON THE MOON', 560, 130)), AZURE, sh=(255, 255, 255), off=(0, 0))
    c.save(out, 'JPEG', quality=90)
