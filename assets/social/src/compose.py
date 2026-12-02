import math, random, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1280, 640
AV = '/System/Library/Fonts/Avenir Next.ttc'
def font(size, idx):  # Avenir Next.ttc: 0 Bold, 2 Demi Bold, 5 Medium, 7 Regular, 8 Heavy
    return ImageFont.truetype(AV, size, index=idx)

RED = (232, 35, 52)
CREAM = (244, 238, 226)
INK = (12, 12, 15)

def background(seed, accent=RED):
    random.seed(seed)
    bg = Image.new('RGB', (W, H), INK)
    # soft red glow behind mark (right side)
    glow = Image.new('L', (W, H), 0)
    gd = ImageDraw.Draw(glow)
    cx, cy = 960, 320
    for r in range(420, 0, -6):
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=int(70 * (1 - r / 420) ** 1.6))
    glow = glow.filter(ImageFilter.GaussianBlur(40))
    bg = Image.composite(Image.new('RGB', (W, H), accent), bg, glow)
    # graph-like constellation: nodes + edges, faint
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = [(random.randint(0, W), random.randint(0, H)) for _ in range(70)]
    for i, p in enumerate(pts):
        near = sorted(pts, key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)[1:3]
        for q in near:
            d.line([p, q], fill=(255, 255, 255, 18), width=1)
    for p in pts:
        r = random.choice([1.5, 2, 2.5, 3])
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(255, 255, 255, 40))
    # fade constellation under the text column
    mask = Image.new('L', (W, H), 0)
    md = ImageDraw.Draw(mask)
    for x in range(W):
        md.line([(x, 0), (x, H)], fill=int(255 * min(1, max(0.25, (x - 300) / 500))))
    layer.putalpha(Image.composite(layer.getchannel('A'), Image.new('L', (W, H), 0), mask))
    bg = bg.convert('RGBA')
    bg.alpha_composite(layer)
    # thin red rule at bottom
    ImageDraw.Draw(bg).rectangle([0, H - 6, W, H], fill=accent)
    return bg

def place_mark(bg, path, box=380, cx=960, cy=320, shadow=True):
    m = Image.open(path).convert('RGBA')
    if path.endswith('icon-512.png'):
        m = m.crop((30, 30, 482, 482))
    m.thumbnail((box, box), Image.LANCZOS)
    x, y = cx - m.width // 2, cy - m.height // 2
    if shadow:
        sh = Image.new('RGBA', bg.size, (0, 0, 0, 0))
        a = m.getchannel('A').point(lambda v: int(v * 0.6))
        sh.paste((0, 0, 0, 255), (x + 10, y + 18), a)
        sh = sh.filter(ImageFilter.GaussianBlur(18))
        bg.alpha_composite(sh)
    bg.alpha_composite(m, (x, y))

def place_photo(bg, path, cx=960, cy=310, w=360, h=470):
    from PIL import ImageOps
    p = ImageOps.fit(Image.open(path).convert('RGBA'), (w, h), Image.LANCZOS, centering=(0.5, 0.3))
    m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, w, h], radius=28, fill=255)
    x, y = cx - w // 2, cy - h // 2
    sh = Image.new('RGBA', bg.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 200), (x + 8, y + 16), m)
    bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(20)))
    p.putalpha(m); bg.alpha_composite(p, (x, y))
    ImageDraw.Draw(bg).rounded_rectangle([x, y, x + w, y + h], radius=28, outline=RED, width=3)

def scene_bg(path):
    from PIL import ImageOps
    im = ImageOps.fit(Image.open(path).convert('RGB'), (W, H), Image.LANCZOS, centering=(0.75, 0.5)).convert('RGBA')
    ov = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(ov)
    for x in range(W):
        a = int(250 * max(0, min(1, 1 - (x - 380) / 600)))
        d.line([(x, 0), (x, H)], fill=(12, 12, 15, max(a, 70)))
    im.alpha_composite(ov)
    ImageDraw.Draw(im).rectangle([0, H - 6, W, H], fill=RED)
    return im

def wrap(d, text, f, maxw):
    words, lines, cur = text.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=f) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    return lines

def text_block(bg, title, prop, url, kicker=None, pill=None, wordmark=None):
    d = ImageDraw.Draw(bg)
    x = 80
    y = 120
    if kicker:
        d.text((x, y), kicker.upper(), font=font(22, 2), fill=RED)
        y += 44
    if wordmark:
        wm = Image.open(wordmark).convert('RGBA')
        wm.thumbnail((440, 130), Image.LANCZOS)
        bg.alpha_composite(wm, (x - 4, y))
        y += wm.height + 30
    else:
        tf = font(92 if len(title) <= 10 else (74 if len(title) <= 14 else 64), 0)
        d.text((x, y - 12), title, font=tf, fill=(255, 255, 255))
        y += tf.size + 22
    pf = font(34, 5)
    for line in wrap(d, prop, pf, 580):
        d.text((x, y), line, font=pf, fill=(225, 222, 216))
        y += 46
    if pill:
        y += 18
        ff = ImageFont.truetype('/System/Library/Fonts/Menlo.ttc', 22)
        tw = d.textlength(pill, font=ff)
        d.rounded_rectangle([x, y, x + tw + 36, y + 46], radius=10, fill=(30, 30, 36), outline=(70, 70, 80))
        d.text((x + 18, y + 10), pill, font=ff, fill=CREAM)
    # footer
    d.text((x, H - 92), url, font=font(30, 2), fill=(255, 255, 255))
    by = 'by Astra AI'
    bf = font(24, 5)
    d.text((W - 80 - d.textlength(by, font=bf), H - 88), by, font=bf, fill=(170, 168, 165))

CARDS = {
    'MIND': dict(mark='m-mark.png', wordmark='mind-logo-white.png', title='MIND',
                 prop='Persistent memory for you and every AI you use.', url='m-i-n-d.ai',
                 kicker='Apps · MCP server · Daebot'),
    'MIND_mcp': dict(mark='m-mark.png', title='MIND MCP',
                     prop='Give Claude, Cursor and any MCP agent a memory that lasts. 44 tools.',
                     url='m-i-n-d.ai/mcp', kicker='Open-source MCP server', pill='npx -y @astramindapp/mcp-server'),
    'daebot': dict(mark='daebot-head.webp', title='Daebot', prop='The open-source AI agent you sign in to with MIND.',
                   url='daebot.live', kicker='Open-source agent', box=420),
    'pinclaw-mind': dict(mark='m-mark.png', title='MIND for Pinclaw',
                         prop='Persistent MIND memory for Pinclaw and Nexting wearables.', url='m-i-n-d.ai',
                         kicker='MIND integration'),
    'omi-mind': dict(mark='m-mark.png', title='MIND for Omi',
                     prop='Every Omi conversation saved to your MIND memory.',
                     url='m-i-n-d.ai', kicker='MIND integration'),
    'nexting': dict(mark='m-mark.png', title='Nexting + MIND',
                    prop='Your coding agents, from your phone, with MIND memory.',
                    url='m-i-n-d.ai', kicker='MIND integration'),
    'mind-cursor-plugin': dict(mark='m-mark.png', title='MIND for Cursor',
                               prop='Persistent memory inside Cursor through the MIND MCP server.',
                               url='m-i-n-d.ai/mcp', kicker='Cursor plugin'),
    'oscar': dict(photo='oscar-portrait.jpg', mark=None, title='Oscar',
                  prop='The knowledge-graph expert agent. Cited answers over MCP or REST.',
                  url='oscar.theastraway.com', kicker='Expert agent'),
    'MINDworld': dict(mark='m-mark.png', title='MIND World', prop='Drive through MIND. An interactive world for m-i-n-d.ai.',
                      url='mindworld.vercel.app', kicker='Interactive experience'),
}

if __name__ == '__main__':
    names = sys.argv[1:] or list(CARDS)
    for i, n in enumerate(names):
        c = CARDS[n]
        bg = scene_bg(c['bgimg']) if c.get('bgimg') else background(sum(map(ord, n)) * 7)
        if c.get('photo'): place_photo(bg, c['photo'])
        elif c.get('mark'): place_mark(bg, c['mark'], box=c.get('box', 380))
        text_block(bg, c['title'], c['prop'], c['url'], kicker=c.get('kicker'), pill=c.get('pill'), wordmark=c.get('wordmark'))
        bg.convert('RGB').save(f'../{n}.png', optimize=True)
        print('wrote', n)
