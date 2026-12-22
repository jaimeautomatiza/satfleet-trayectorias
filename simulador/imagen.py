"""Dibuja la imagen que sale al compartir un lanzamiento (WhatsApp, X, Telegram...). 1200 x 630.

Mapa: Natural Earth (dominio publico). Letra: Inter (licencia OFL, en recursos/).
"""
import json
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'recursos')
W, H, S = 1200, 630, 2                 # se dibuja al doble y se reduce: bordes limpios
FONDO, MAR, TIERRA, BORDE = (11, 7, 17), (24, 16, 36), (58, 42, 82), (92, 70, 124)
LILA, AMARILLO, BLANCO, GRIS = (213, 107, 245), (255, 209, 102), (255, 255, 255), (186, 172, 204)
RT = 6371.0
_tierra = None


def _letra(peso, tam): return ImageFont.truetype(os.path.join(REC, f'Inter-{peso}.ttf'), int(tam * S))


def _xyz(lat, lon, h=0.):
    la, lo = np.radians(lat), np.radians(lon); r = 1 + np.asarray(h, float) / RT
    return np.stack([r * np.cos(la) * np.cos(lo), r * np.cos(la) * np.sin(lo), r * np.sin(la)], -1)


class Vista:
    """Bola del mundo vista desde el espacio, centrada en (lat, lon)."""
    def __init__(s, lat, lon, radio, cx, cy):
        c = _xyz(lat, lon); e = np.array([-math.sin(math.radians(lon)), math.cos(math.radians(lon)), 0]); s.c, s.e, s.n = c, e, np.cross(c, e)
        s.r, s.cx, s.cy = radio * S, cx * S, cy * S

    def __call__(s, lat, lon, h=0.):
        p = _xyz(lat, lon, h); x, y, z = p @ s.e, p @ s.n, p @ s.c
        # se ve si esta delante, o si sobresale por el borde de la bola
        return np.stack([s.cx + s.r * x, s.cy - s.r * y], -1), (z > 0) | (np.hypot(x, y) > 1), np.stack([x, y, z], -1)


def _poligono(v, anillo):
    """Recorta un pais por el horizonte y lo proyecta."""
    a = np.array(anillo); _, _, q = v(a[:, 1], a[:, 0]); z = q[:, 2]
    if (z <= 0).all(): return None
    o = []
    for i in range(len(q)):
        p, n = q[i], q[(i + 1) % len(q)]
        if p[2] > 0: o.append(p)
        if (p[2] > 0) != (n[2] > 0):
            k = p + (n - p) * p[2] / (p[2] - n[2]); o.append(k / np.linalg.norm(k[:2]))
    # entre dos cortes seguidos se sigue el borde redondo, no una recta
    s = []
    for i, p in enumerate(o):
        s.append(p); n = o[(i + 1) % len(o)]
        if math.hypot(*p[:2]) > .9999 and math.hypot(*n[:2]) > .9999:
            a0, a1 = math.atan2(p[1], p[0]), math.atan2(n[1], n[0]); d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            for k in np.linspace(0, 1, max(2, int(abs(d) / .03)))[1:-1]: s.append(np.array([math.cos(a0 + d * k), math.sin(a0 + d * k), 0]))
    return [(v.cx + v.r * p[0], v.cy - v.r * p[1]) for p in s] if len(s) > 2 else None


def _linea(d, v, P, color, ancho, borde=True):
    """P: filas (t, lat, lon, alt). Solo la parte visible."""
    q, ok, _ = v(P[:, 1], P[:, 2], P[:, 3]); tramo, tramos = [], []
    for p, b in zip(q, ok):
        if b: tramo.append(tuple(p))
        elif tramo: tramos.append(tramo); tramo = []
    if tramo: tramos.append(tramo)
    for c, w in (((FONDO, ancho + 4),) if borde else ()) + ((color, ancho),):
        for t in tramos:
            if len(t) > 1:
                d.line(t, fill=c, width=int(w * S), joint='curve')
                for e in (t[0], t[-1]): d.ellipse([e[0] - w * S / 2, e[1] - w * S / 2, e[0] + w * S / 2, e[1] + w * S / 2], fill=c)


def _partir(texto, letra, ancho, lineas):
    o = ['']
    for p in texto.split():
        k = (o[-1] + ' ' + p).strip()
        if letra.getlength(k) <= ancho * S or not o[-1]: o[-1] = k
        else: o.append(p)
    return o if len(o) <= lineas and all(letra.getlength(k) <= ancho * S for k in o) else None


def dibujar(perfil, salida):
    global _tierra
    if _tierra is None: _tierra = json.load(open(os.path.join(REC, 'tierra.json')))
    lat0, lon0 = perfil['launchSite']['lat'], perfil['launchSite']['lon']
    A = [(p['t'], lat0 + p['latOffsetDeg'], lon0 + p['lonOffsetDeg'], p['altKm'], p['segment']) for p in perfil['anchorPoints']]
    coge = lambda f: np.array([a[:4] for a in sorted(A) if f(a[4])], float).reshape(-1, 4)
    sube, orb, vuelve = coge(lambda s: s in ('ascent_stage1', 'stage2_insertion')), coge(lambda s: s == 'coast_arc'), coge(lambda s: s.startswith('booster'))
    # centro y tamano: que la subida quede entera en la mitad derecha
    m = _xyz(sube[:, 1], sube[:, 2]); c = m[0] + m[-1]; c /= np.linalg.norm(c); la, lo = math.degrees(math.asin(c[2])), math.degrees(math.atan2(c[1], c[0]))
    ang = math.acos(max(-1, min(1, float(m[0] @ m[-1])))); radio = min(820, max(300, 150 / math.sin(max(.05, ang / 2))))
    v = Vista(la, lo, radio, 835, 322)
    im = Image.new('RGB', (W * S, H * S), FONDO); d = ImageDraw.Draw(im)
    halo = Image.new('L', im.size, 0); hd = ImageDraw.Draw(halo); k = v.r * 1.02; hd.ellipse([v.cx - k, v.cy - k, v.cx + k, v.cy + k], fill=120)
    halo = halo.resize((W // 4, H // 4)).filter(ImageFilter.GaussianBlur(9)).resize(im.size); im.paste((123, 31, 162), (0, 0), halo)
    d.ellipse([v.cx - v.r, v.cy - v.r, v.cx + v.r, v.cy + v.r], fill=MAR)
    for a in _tierra:
        p = _poligono(v, a)
        if p: d.polygon(p, fill=TIERRA); d.line(p + p[:1], fill=BORDE, width=S)
    orb = orb[orb[:, 0] < sube[-1, 0] + 1500]          # solo el principio de la orbita; las vueltas siguientes estorban
    if len(orb): _linea(d, v, np.vstack([sube[-1:], orb]), tuple(int(.62 * a + .38 * b) for a, b in zip(LILA, MAR)), 3)
    # velo oscuro a la izquierda para que el texto se lea siempre
    x = np.linspace(0, 1, W * S); velo = np.clip((.56 - x) / .20, 0, 1); velo = (velo * velo * (3 - 2 * velo) * 240).astype('uint8')
    im.paste(FONDO, (0, 0), Image.fromarray(np.repeat(velo[None], H * S, 0))); d = ImageDraw.Draw(im)
    if len(vuelve): _linea(d, v, vuelve, AMARILLO, 5)
    _linea(d, v, sube, LILA, 8)
    # puntos con nombre
    usados = []
    def punto(P, color, texto, nota):
        (x, y), = v(np.array([P[1]]), np.array([P[2]]), np.array([P[3]]))[0]; r = 9 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=color, outline=FONDO, width=3 * S)
        f, g = _letra(700, 23), _letra(500, 19); an = max(f.getlength(texto), g.getlength(nota)); al = 56 * S
        cand = [(x + 24 * S, y - al / 2), (x - 24 * S - an, y - al / 2), (x - an / 2, y - al - 22 * S), (x - an / 2, y + 22 * S)]
        def malo(p):
            c = (p[0] - 6 * S, p[1] - 4 * S, p[0] + an + 6 * S, p[1] + al); fuera = max(0, 520 * S - c[0]) + max(0, c[2] - (W - 24) * S) + max(0, 24 * S - c[1]) + max(0, c[3] - (H - 24) * S)
            choca = sum(max(0, min(c[2], u[2]) - max(c[0], u[0])) * max(0, min(c[3], u[3]) - max(c[1], u[1])) for u in usados)
            q = v(sube[:, 1], sube[:, 2], sube[:, 3])[0]; pisa = ((q[:, 0] > c[0]) & (q[:, 0] < c[2]) & (q[:, 1] > c[1]) & (q[:, 1] < c[3])).sum()
            return fuera * 50 + choca + pisa * 400 * S
        p = min(cand, key=malo); usados.append((p[0], p[1], p[0] + an, p[1] + al))
        for t, l, c, yy in ((texto, f, color, 0), (nota, g, BLANCO, 28 * S)): d.text((p[0], p[1] + yy), t, font=l, fill=c, stroke_width=3 * S, stroke_fill=FONDO)
    T = {e['id']: e['t'] for e in perfil['events']}; tras = lambda t: f'after about {round(t / 60)} min'
    punto(sube[0], BLANCO, 'Launch', (perfil['launchSite'].get('locationName') or '').split(',')[0][:30] or 'Launch pad')
    if len(vuelve): punto(vuelve[-1], AMARILLO, 'Booster landing', tras(T.get('landing', vuelve[-1][0])))
    punto(sube[-1], LILA, 'In orbit', tras(T.get('seco1', sube[-1][0])))
    # texto
    nom = perfil['name'].split(' | '); mision = (nom[1] if len(nom) > 1 else nom[0]).replace('?', '').strip()
    for tam in (64, 56, 48, 40, 34):
        f = _letra(800, tam); ls = _partir(mision, f, 450, 3)
        if ls: break
    if not ls:                                          # nombre larguisimo: tres renglones y puntos suspensivos
        ls = ['']
        for p in mision.split():
            k = (ls[-1] + ' ' + p).strip()
            if f.getlength(k) <= 450 * S: ls[-1] = k
            elif len(ls) < 3: ls.append(p)
            else: ls[-1] += '...'; break
    alto = len(ls) * tam * 1.14; y = 300 - alto / 2
    d.text((56 * S, (y - 52) * S), perfil['vehicle'][:34], font=_letra(700, 28), fill=LILA)
    for i, t in enumerate(ls): d.text((56 * S, (y + i * tam * 1.14) * S), t, font=f, fill=BLANCO)
    y += alto + 22
    d.text((56 * S, y * S), 'Estimated trajectory' if perfil['grade'] == 'estimated' else 'Rough estimate of its path', font=_letra(500, 26), fill=GRIS)
    logo = Image.open(os.path.join(REC, 'logo.png')).convert('RGBA').resize((52 * S, 52 * S), Image.LANCZOS); im.paste(logo, (56 * S, 528 * S), logo)
    d.text((120 * S, 538 * S), 'SatFleet Live', font=_letra(700, 26), fill=BLANCO)
    im.resize((W, H), Image.LANCZOS).save(salida, quality=86, progressive=True)
