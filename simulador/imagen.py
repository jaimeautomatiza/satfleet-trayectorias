"""Dibuja la imagen que sale al compartir un lanzamiento (WhatsApp, X, Telegram...). 1200 x 630.

Vista en 3D: la camara esta lejos, detras de la base y a un lado, y se ve la curva de la Tierra.
Alturas y distancias van a la misma escala: no se exagera nada.
Si cambias algo del dibujo, sube DIBUJO en generar.py para que se rehagan todas las imagenes.

Mapa: Natural Earth (dominio publico). Letra: Inter (licencia OFL, en recursos/).
"""
import json
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos')
W, H, S = 1200, 630, 2                 # se dibuja al doble y se reduce: bordes limpios
RT = 6371.0
FONDO, LILA, AMARILLO, BLANCO, GRIS = (11, 7, 17), (213, 107, 245), (255, 209, 102), (255, 255, 255), (186, 172, 204)
NEGRO, MAR, TIE, BOR, AIRE = (np.array(c, float) for c in ((7, 4, 13), (20, 13, 33), (82, 58, 118), (136, 106, 178), (150, 70, 205)))
# Camara, en largos de la subida: cuanto se aleja hacia atras, hacia un lado y hacia arriba; a que punto mira (0 base, 1 orbita);
# y el hueco de la imagen que llena la trayectoria (x0, y0, x1, y1)
CAMARA = 1.3, 1.3, .8, .42, (530, 125, 945, 430)
_t = None


def _letra(peso, tam): return ImageFont.truetype(os.path.join(REC, f'Inter-{peso}.ttf'), int(tam * S))


def _xyz(lat, lon, h=0.):
    la, lo = np.radians(lat), np.radians(lon)
    r = 1 + np.asarray(h, float) / RT
    return np.stack([r * np.cos(la) * np.cos(lo), r * np.cos(la) * np.sin(lo), r * np.sin(la)], -1)


def _partir(texto, letra, ancho, lineas):
    o = ['']
    for p in texto.split():
        k = (o[-1] + ' ' + p).strip()
        if letra.getlength(k) <= ancho * S or not o[-1]:
            o[-1] = k
        else:
            o.append(p)
    return o if len(o) <= lineas and all(letra.getlength(k) <= ancho * S for k in o) else None


def nor(a): return a / np.linalg.norm(a)


def mascara(la, lo, med, px=3400):
    """Trozo de mapa alrededor de (la,lo) en proyeccion acimutal: sin problemas con polos ni antimeridiano."""
    global _t
    if _t is None:
        _t = json.load(open(os.path.join(REC, 'tierra.json')))
    c = _xyz(la, lo)
    e = np.array([-math.sin(math.radians(lo)), math.cos(math.radians(lo)), 0])
    n = np.cross(c, e)
    k = px / 2 / math.tan(math.radians(med) / 2)
    t = Image.new('L', (px, px), 0)
    d = ImageDraw.Draw(t)
    b = Image.new('L', (px, px), 0)
    bd = ImageDraw.Draw(b)
    for a in _t:
        a = np.array(a)
        q = _xyz(a[:, 1], a[:, 0])
        z = q @ c
        if z.max() < math.cos(math.radians(med * 1.5)):
            continue
        f = k / np.maximum(1 + z, .08)
        p = [tuple(x) for x in np.stack([px / 2 + q @ e * f, px / 2 - q @ n * f], -1)]
        if len(p) > 2:
            d.polygon(p, fill=255)
            bd.line(p + p[:1], fill=255, width=4)
    return (np.asarray(t, 'float32') / 255, np.asarray(b.filter(ImageFilter.GaussianBlur(1)), 'float32') / 255), c, e, n, k, px


def dibujar(perfil, salida):
    atras, lado, alto, mira, caja = CAMARA
    L = perfil['launchSite']
    la0, lo0 = L['lat'], L['lon']
    A = [(p['t'], la0 + p['latOffsetDeg'], lo0 + p['lonOffsetDeg'], p['altKm'], p['segment']) for p in perfil['anchorPoints']]
    coge = lambda f: np.array([a[:4] for a in sorted(A) if f(a[4])], float).reshape(-1, 4)
    sube, orb, vue = coge(lambda s: s in ('ascent_stage1', 'stage2_insertion')), coge(lambda s: s == 'coast_arc'), coge(lambda s: s.startswith('booster'))
    X = lambda P, h=None: _xyz(P[:, 1], P[:, 2], P[:, 3] if h is None else h)
    p0 = _xyz(la0, lo0)
    m = X(sube)
    dr = nor(m[-1] - p0 * (m[-1] @ p0))
    lat = np.cross(dr, p0)      # lat: a la derecha del rumbo
    largo = math.acos(min(1, float(m[-1] @ p0) / np.linalg.norm(m[-1]))) * RT
    atras, lado, alto = atras * largo, lado * largo, alto * largo
    for _ in range(12):
        suelo = nor(p0 - dr * atras / RT + lat * lado / RT)
        cam = suelo * (1 + alto / RT)
        u = m[-1] - cam                                  # si el final de la subida queda tras el horizonte, la camara sube y se acerca
        x = max(0, min(1, -(cam @ u) / (u @ u)))
        if np.linalg.norm(cam + x * u) > 1 + 25 / RT:
            break
        alto, atras = alto * 1.2, atras * .85
    obj = m[-1] * mira + p0 * (1 - mira)
    obj = nor(obj) * (1 + 90 / RT)
    F = nor(obj - cam)
    R = nor(np.cross(F, suelo))
    U = np.cross(R, F)
    w, h = W * S, H * S
    # encuadre automatico: la subida y la vuelta llenan siempre el mismo hueco, a la derecha del texto
    q = np.vstack([m] + ([X(vue)] if len(vue) else [])) - cam
    a, b = (q @ R) / (q @ F), -(q @ U) / (q @ F)
    x0, y0, x1, y1 = (k * S for k in caja)
    fo = min((x1 - x0) / np.ptp(a), (y1 - y0) / np.ptp(b))
    CX = (x0 + x1) / 2 - fo * (a.max() + a.min()) / 2
    CY = (y0 + y1) / 2 - fo * (b.max() + b.min()) / 2

    def pr(q):
        v = q - cam
        z = v @ F
        t = np.stack([CX + fo * (v @ R) / np.maximum(z, 1e-6), CY - fo * (v @ U) / np.maximum(z, 1e-6)], -1)
        D = np.linalg.norm(v, axis=1)
        u = v / D[:, None]
        b = u @ cam
        dd = b * b - (cam @ cam - 1)
        tt = np.where(dd > 0, -b - np.sqrt(np.maximum(dd, 0)), 9)
        return t, (z > 1e-3) & ~((tt > 0) & (tt < D - 4 / RT)), z
    xx, yy = np.meshgrid(np.arange(w, dtype='float32') + .5, np.arange(h, dtype='float32') + .5)
    r = F + R * ((xx - CX) / fo)[..., None] - U * ((yy - CY) / fo)[..., None]
    r /= np.linalg.norm(r, axis=-1, keepdims=True)
    b = r @ cam
    c2 = cam @ cam
    dd = b * b - (c2 - 1)
    toca = (dd > 0) & (b < 0)
    roza = np.sqrt(np.maximum(c2 - b * b, 0))
    hz = (roza - 1) * RT                                 # a que altura pasa cada rayo sobre el suelo
    im = np.zeros((h, w, 3), 'float32') + NEGRO
    rng = np.random.default_rng(7)
    for _ in range(620):
        x, y = int(rng.integers(2, w - 3)), int(rng.integers(2, h - 3))
        k = rng.random()**3
        im[y:y + 2, x:x + 2] += np.array([190, 170, 230]) * (.25 + .9 * k)
    ha = np.where(b < 0, np.exp(-np.maximum(hz, 0) / 38) * .85 + np.exp(-np.maximum(hz, 0) / 9) * .6, 0)[..., None]
    im = im * (1 - np.clip(ha, 0, 1)) + (AIRE * np.clip(ha, 0, 1.25))
    t = -b - np.sqrt(np.maximum(dd, 0))
    q = cam + r * t[..., None]
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    med = nor(p0 + m[-1])
    (T, B), c, e, n, k, px = mascara(math.degrees(math.asin(med[2])), math.degrees(math.atan2(med[1], med[0])), min(110, max(20, 2 + math.degrees(math.acos(max(-1, float((q @ med)[toca].min())))))))
    f = k / (1 + q @ c)
    u, v = np.clip(px / 2 + (q @ e) * f, 0, px - 2), np.clip(px / 2 - (q @ n) * f, 0, px - 2)
    i, j = v.astype(int), u.astype(int)
    fy, fx = v - i, u - j
    bi = lambda M: M[i, j] * (1 - fy) * (1 - fx) + M[i + 1, j] * fy * (1 - fx) + M[i, j + 1] * (1 - fy) * fx + M[i + 1, j + 1] * fy * fx
    s = MAR + (TIE - MAR) * bi(T)[..., None]
    s += (BOR - s) * (bi(B) * .75)[..., None]
    LA, LO = np.degrees(np.arcsin(np.clip(q[..., 2], -1, 1))), np.degrees(np.arctan2(q[..., 1], q[..., 0]))                # reticula cada 5 grados
    an = np.maximum(t * RT / fo * .0095, .012) / np.maximum(-np.sum(r * q, -1), .12)**.6
    for Z, cc in ((LA, 1), (LO, np.maximum(np.cos(np.radians(LA)), .1))):
        dz = np.abs((Z + 2.5) % 5 - 2.5) * cc
        s += (np.clip(1 - dz / an, 0, 1) * 17)[..., None] * np.array([.9, .7, 1.1])
    ro = np.maximum(-np.sum(r * q, -1), 0)
    ne = np.exp(-ro * 7)[..., None]
    s = s * (1 - ne * .8) + AIRE * ne * .95
    im = np.where(toca[..., None], s, im)
    im = Image.fromarray(np.clip(im, 0, 255).astype('uint8'))
    zr = np.linalg.norm(p0 - cam)

    def densa(P, n=3):
        # puntos intermedios sobre la esfera: asi no hay saltos en los polos ni al cruzar los 180 grados
        k, x = np.linspace(0, len(P) - 1, (len(P) - 1) * n + 1), np.arange(len(P))
        q = _xyz(P[:, 1], P[:, 2])
        q = np.stack([np.interp(k, x, q[:, i]) for i in range(3)], -1)
        q /= np.linalg.norm(q, axis=1, keepdims=True)
        return np.stack([np.interp(k, x, P[:, 0]), np.degrees(np.arcsin(np.clip(q[:, 2], -1, 1))), np.degrees(np.arctan2(q[:, 1], q[:, 0])), np.interp(k, x, P[:, 3])], -1)

    def tira(d, P, col, an, h=None, amin=1.6):
        a, ok, z = pr(X(P, h))
        for x in range(len(a) - 1):
            if ok[x] and ok[x + 1]:
                g = max(amin, an * (zr / z[x])**.62) * S
                u = a[x + 1] - a[x]
                l = float(np.hypot(*u))
                no = np.array([-u[1], u[0]]) / max(l, 1e-6) * g / 2
                ex2 = u / max(l, 1e-6) * .8
                if l > 0:
                    d.polygon([tuple(a[x] - ex2 + no), tuple(a[x + 1] + ex2 + no), tuple(a[x + 1] + ex2 - no), tuple(a[x] - ex2 - no)], fill=col)
    sd, vd = densa(sube), densa(vue) if len(vue) else vue
    od = densa(np.vstack([sube[-1:], orb[orb[:, 0] < sube[-1, 0] + 1500]])) if len(orb) else orb
    if len(sd):                                                # cortina hasta el suelo: es lo que da la sensacion de altura
        c = Image.new('RGBA', im.size, (0,) * 4)
        d = ImageDraw.Draw(c)
        for P, col, al in ((sd, LILA, 40), (vd, AMARILLO, 16)):
            if not len(P):
                continue
            a, o1, _ = pr(X(P))
            g, o2, _ = pr(X(P, np.zeros(len(P))))
            for x in range(len(a) - 1):
                if o1[x] and o1[x + 1]:
                    d.polygon([tuple(a[x]), tuple(a[x + 1]), tuple(g[x + 1]), tuple(g[x])], fill=col + (al,))
        lejos = Image.new('L', im.size, 0)
        ld = ImageDraw.Draw(lejos)
        a, o1, _ = pr(X(sd))
        g, o2, _ = pr(X(sd, np.zeros(len(sd))))
        for x in range(len(a) - 1):
            if not (o2[x] and o2[x + 1]):
                ld.polygon([tuple(a[x]), tuple(a[x + 1]), tuple(g[x + 1]), tuple(g[x])], fill=255)
        al = np.asarray(c.getchannel('A')).copy()
        al[toca & (np.asarray(lejos) > 0)] = 0
        c.putalpha(Image.fromarray(al))
        im.paste(c, (0, 0), c)
        c = Image.new('RGBA', im.size, (0,) * 4)
        d = ImageDraw.Draw(c)
        for tt in range(60, int(sube[-1, 0]), 40):
            q1 = sd[np.abs(sd[:, 0] - tt).argmin()][None]
            a, o1, _ = pr(X(q1))
            g, o2, _ = pr(X(q1, np.zeros(1)))
            if o1[0] and o2[0]:
                d.line([tuple(a[0]), tuple(g[0])], fill=LILA + (95,), width=S)
        tira(d, sd, (0, 0, 0, 130), 4, np.zeros(len(sd)))
        im.paste(c, (0, 0), c)
    br = Image.new('RGB', im.size)
    d = ImageDraw.Draw(br)
    if len(vd):
        tira(d, vd, (150, 112, 30), 13)
    tira(d, sd, (168, 60, 215), 18)
    br = br.resize((w // 4, h // 4)).filter(ImageFilter.GaussianBlur(9)).resize((w, h))
    im = Image.fromarray(np.minimum(255, np.asarray(im).astype('uint16') + (np.asarray(br) * 1.15).astype('uint16')).astype('uint8'))
    d = ImageDraw.Draw(im)
    if len(od):
        tira(d, od, tuple(int(.6 * a + .4 * b) for a, b in zip(LILA, (60, 25, 90))), 3.5)
    if len(vd):
        tira(d, vd, AMARILLO, 5)
    tira(d, sd, LILA, 8)
    tira(d, sd, (246, 214, 255), 2.6, amin=.8)
    x = np.linspace(0, 1, w)
    ve = np.clip((.46 - x) / .40, 0, 1)
    ve = (ve * ve * (3 - 2 * ve) * 175).astype('uint8')
    im.paste(FONDO, (0, 0), Image.fromarray(np.repeat(ve[None], h, 0)))
    d = ImageDraw.Draw(im)
    nom = perfil['name'].split(' | ')
    mi = (nom[1] if len(nom) > 1 else nom[0]).replace('?', '').strip()
    for tam in (64, 56, 48, 40, 34):
        f = _letra(800, tam)
        ls = _partir(mi, f, 450, 3)
        if ls:
            break
    if not ls:                                          # nombre larguisimo: tres renglones y puntos suspensivos
        ls = ['']
        for p in mi.split():
            k = (ls[-1] + ' ' + p).strip()
            if f.getlength(k) <= 450 * S:
                ls[-1] = k
            elif len(ls) < 3:
                ls.append(p)
            else:
                ls[-1] += '...'
                break
    A2 = len(ls) * tam * 1.14
    y = 300 - A2 / 2
    us = [(56 * S, (y - 56) * S, 56 * S + max(f.getlength(k) for k in ls), (y + A2 + 60) * S)]
    ln = np.vstack([pr(X(sd))[0]] + ([pr(X(vd))[0]] if len(vd) else []))

    def punto(P, col, te, no):
        a, ok, _ = pr(X(P[None]))
        if not ok[0]:
            return
        x, y = a[0]
        rr = 9 * S
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col, outline=FONDO, width=3 * S)
        f, g = _letra(700, 23), _letra(500, 19)
        an = max(f.getlength(te), g.getlength(no))
        al = 56 * S
        cand = [(x + 22 * S, y - al / 2), (x - 22 * S - an, y - al / 2), (x - an / 2, y - al - 20 * S), (x - an / 2, y + 20 * S), (x + 16 * S, y + 14 * S), (x + 16 * S, y - al - 12 * S), (x - an - 16 * S, y - al - 12 * S), (x - an - 16 * S, y + 14 * S), (x + 22 * S, y + 36 * S)]

        def malo(p):
            c = (p[0] - 6 * S, p[1] - 4 * S, p[0] + an + 6 * S, p[1] + al)
            fu = max(0, 500 * S - c[0]) + max(0, c[2] - (W - 24) * S) + max(0, 24 * S - c[1]) + max(0, c[3] - (H - 24) * S)
            ch = sum(max(0, min(c[2], q[2]) - max(c[0], q[0])) * max(0, min(c[3], q[3]) - max(c[1], q[1])) for q in us)
            return fu * 50 + ch * 5 + ((ln[:, 0] > c[0]) & (ln[:, 0] < c[2]) & (ln[:, 1] > c[1]) & (ln[:, 1] < c[3])).sum() * 60 * S
        p = min(cand, key=malo)
        us.append((p[0], p[1], p[0] + an, p[1] + al))
        for tx, l, co, yy in ((te, f, col, 0), (no, g, BLANCO, 28 * S)):
            d.text((p[0], p[1] + yy), tx, font=l, fill=co, stroke_width=3 * S, stroke_fill=FONDO)
    ev = {e['id']: e['t'] for e in perfil['events']}
    tr = lambda t: f'after about {round(t / 60)} min'
    punto(sube[0], BLANCO, 'Launch', (L.get('locationName') or '').split(',')[0][:42] or 'Launch pad')
    if len(vue):
        punto(vue[-1], AMARILLO, 'Booster landing', tr(ev.get('landing', vue[-1][0])))
    punto(sube[-1], LILA, 'In orbit', tr(ev.get('seco1', sube[-1][0])))
    d.text((56 * S, (y - 52) * S), perfil['vehicle'][:34], font=_letra(700, 28), fill=LILA)
    for i2, tx in enumerate(ls):
        d.text((56 * S, (y + i2 * tam * 1.14) * S), tx, font=f, fill=BLANCO)
    y += A2 + 22
    d.text((56 * S, y * S), 'Estimated trajectory' if perfil['grade'] == 'estimated' else 'Rough estimate of its path', font=_letra(500, 26), fill=GRIS)
    lg = Image.open(os.path.join(REC, 'logo.png')).convert('RGBA').resize((52 * S, 52 * S), Image.LANCZOS)
    im.paste(lg, (56 * S, 528 * S), lg)
    d.text((120 * S, 538 * S), 'SatFleet Live', font=_letra(700, 26), fill=BLANCO)
    if perfil.get('sheet') == 'plantilla':
        te, f = 'Path adapted from IGEL 2024 (DLR), CC BY 4.0', _letra(500, 16)
        d.text((W * S - 24 * S - f.getlength(te), 598 * S), te, font=f, fill=GRIS)
    im.resize((W, H), Image.LANCZOS).save(salida, quality=88, progressive=True)
