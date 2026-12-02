# -*- coding: utf-8 -*-
# Genera las TEXTURAS PROPIAS (negro, gris y azul) y las mete en la web: static/plantilla.html → static/index.html
# Texturas: fibra de carbono (fondo), grano fino, metal cepillado (tarjetas) y circuito azul (cabecera). Todo hecho con código.
import os, io, base64, random, math
from PIL import Image, ImageDraw, ImageFilter
AQ = os.path.dirname(os.path.abspath(__file__)); random.seed(7)

def b64(im, fmt='PNG', **kw):
    buf = io.BytesIO(); im.save(buf, fmt, **kw); return 'data:image/%s;base64,%s' % (fmt.lower(), base64.b64encode(buf.getvalue()).decode())

def carbono(n=24):
    """tejido de fibra de carbono: cuadros de hilos en dos sentidos con brillo suave"""
    im = Image.new('RGB', (n * 2, n * 2), (10, 11, 14)); d = ImageDraw.Draw(im); h = n // 2
    for cy in range(0, n * 2, h):
        for cx in range(0, n * 2, h):
            vert = ((cx // h) + (cy // h)) % 2 == 0
            for k in range(h):
                v = int(16 + 12 * math.sin(math.pi * k / h))
                if vert: d.line([(cx + k, cy), (cx + k, cy + h - 1)], fill=(v, v + 1, v + 4))
                else: d.line([(cx, cy + k), (cx + h - 1, cy + k)], fill=(v - 3, v - 2, v + 1))
    return im.filter(ImageFilter.GaussianBlur(0.4))

def grano(n=160):
    im = Image.new('L', (n, n)); px = im.load()
    for y in range(n):
        for x in range(n): px[x, y] = random.randint(0, 255)
    a = im.point(lambda v: 18 if v > 200 else (10 if v > 120 else 0))
    out = Image.new('RGBA', (n, n), (160, 190, 255, 0)); out.putalpha(a); return out

def metal(w=400, h=120):
    """metal cepillado oscuro (gris azulado): líneas horizontales finas de distinto brillo"""
    im = Image.new('RGB', (w, h), (22, 25, 32)); d = ImageDraw.Draw(im)
    for y in range(h):
        base = 24 + random.randint(-4, 4)
        for x0 in range(0, w, random.randint(30, 80)):
            v = base + random.randint(-3, 5); d.line([(x0, y), (x0 + random.randint(40, 140), y)], fill=(v, v + 3, v + 9))
    return im.filter(ImageFilter.BoxBlur(0.6))

def circuito(w=520, h=260):
    """pistas de circuito azules con nodos (transparente), para la cabecera y la red de agentes"""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for _ in range(26):
        x, y = random.randrange(0, w, 20), random.randrange(0, h, 20); col = (60, 150, 255, random.randint(40, 110))
        for _ in range(random.randint(2, 5)):
            dx, dy = random.choice([(1, 0), (0, 1), (1, 1), (1, -1)]); L = random.randint(2, 6) * 20
            x2, y2 = max(0, min(w, x + dx * L)), max(0, min(h, y + dy * L)); d.line([(x, y), (x2, y2)], fill=col, width=2); x, y = x2, y2
        d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(110, 200, 255, 150), width=2)
    return im

T = {'TEX_CARBONO': b64(carbono()), 'TEX_GRANO': b64(grano()), 'TEX_METAL': b64(metal(), 'JPEG', quality=82), 'TEX_CIRCUITO': b64(circuito())}
os.makedirs(os.path.join(AQ, 'static', 'tex'), exist_ok=True)
for k, v in T.items():      # copia en PNG para verlas
    open(os.path.join(AQ, 'static', 'tex', k.lower() + ('.jpg' if 'METAL' in k else '.png')), 'wb').write(base64.b64decode(v.split(',', 1)[1]))
html = open(os.path.join(AQ, 'static', 'plantilla.html'), encoding='utf-8').read()
for k, v in T.items(): html = html.replace('{{%s}}' % k, v)
open(os.path.join(AQ, 'static', 'index.html'), 'w', encoding='utf-8').write(html)
print('WEB OK', len(html) // 1024, 'KB')
