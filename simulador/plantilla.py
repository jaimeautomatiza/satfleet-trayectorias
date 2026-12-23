"""Cohetes sin ficha propia: se coge un vuelo parecido ya reconstruido y se coloca en la base y la orbita que tocan.

Las plantillas salen de IGEL 2024, del centro aeroespacial aleman (DLR), con licencia CC BY 4.0 (ver plantillas/igel2024.json).
Son vuelos simulados por ellos, no medidos: suelen subir unos kilometros de mas. Por eso salen como "rough".
"""
import json
import math
import os
import numpy as np
from motor import grav, run, MU, RE, WE

ARCHIVO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'plantillas', 'igel2024.json')
_d = None


def _todas():
    global _d
    if _d is None:
        with open(ARCHIVO, encoding='utf-8') as f: _d = json.load(f)['vuelos']
    return _d


def _es(coh, nombre):
    c, n = coh.lower(), nombre.lower()
    return c.startswith(n) and not c[len(n):len(n)+1].isalnum()            # "Long March 3B/E" si; "Long March 5B" no es "Long March 5"


def buscar(coh, O, lat, orbita_abrev):
    """El vuelo mas parecido del mismo cohete, o None."""
    if not os.path.exists(ARCHIVO): return None
    gto = (orbita_abrev or '').upper() in ('GTO', 'GSTO', 'GEO', 'GSO'); P = [d for d in _todas() if _es(coh, d['cohete'])]
    lejos = [d for d in P if d['apo'] > 1e4]
    if gto: P = lejos or [d for d in P if d['peri'] < 300]                 # sin vuelo a GTO, vale una orbita de espera baja
    else: P = [d for d in P if d['apo'] <= 1e4]
    return min(P, key=lambda d: abs(d['inc']-(O['inc'] if not gto else abs(lat)))+.2*abs(d['lat']-lat)+abs(d['p'][-1][3]-300)/200, default=None)


def _punto(la, lo, s, b):
    """A s radianes de (la, lo) con rumbo b -> latitud, longitud y rumbo con el que se llega (todo en radianes)."""
    q = np.arcsin(np.clip(np.sin(la)*np.cos(s)+np.cos(la)*np.sin(s)*np.cos(b), -1, 1)); y, x = np.sin(b)*np.sin(s)*np.cos(la), np.cos(s)-np.sin(la)*np.sin(q)
    return q, lo+np.arctan2(y, x)


def _encaja(M, T):
    """Tiempos de la plantilla -> tiempos publicados de este vuelo, si los hay y tienen sentido."""
    E = M['etapas']; a, b = [0.], [0.]
    for k, e in (('srb', 'srb'), ('meco', 'e1'), ('ses1', 'i2'), ('seco1', 'e2')):
        if k in T and e in E and E[e] > a[-1]+1 and T[k] > b[-1]+1 and .7 < T[k]/E[e] < 1.45: a.append(E[e]); b.append(float(T[k]))
    fin = M['p'][-1][0]
    if fin > a[-1]: a.append(fin); b.append(b[-1]+(fin-a[-2]))
    return lambda t: np.interp(t, a, b)


def volar_plantilla(vuelo, v, t_final):
    M = next(d for d in _todas() if d['vuelo'] == vuelo); P = np.array(M['p'], float); T = dict(v['tiempos']); la, lo = math.radians(v['lat']), math.radians(v['lon'])
    en = _encaja(M, T); t, s, d, h = en(P[:, 0]), np.radians(P[:, 1]), np.radians(P[:, 2]), P[:, 3]
    inc = v['inc'] if M['apo'] <= 1e4 or abs(M['inc']-v['inc']) > 8 else max(M['inc'], abs(v['lat'])+.05)
    sur = 90 < M['rumbo'] < 270 if abs(M['inc']-inc) < 6 and 100 > abs(M['rumbo']-90) > 3 else v['sur']
    n = max(2, int(np.sum(s > s[-1]-math.radians(3)))); R = RE/1e3+h[-1]; vi = math.sqrt(MU/1e9*(2/R-1/(RE/1e3+(M['peri']+M['apo'])/2))); vg = P[-1, 4]/3600

    def llega(az):
        """-> inclinacion, posicion y direccion (este, norte) de la velocidad inercial al apagar"""
        q, w = _punto(la, lo, s[[-n, -1]], az+d[[-n, -1]]); e, u = (w[1]-w[0])*math.cos(q[1]), q[1]-q[0]; g = math.hypot(e, u); e, u = vg*e/g+WE*R*math.cos(q[1]), vg*u/g; g = math.hypot(e, u)
        return math.degrees(math.acos(max(-1, min(1, math.cos(q[1])*e/g)))), q[1], w[1], e/g, u/g
    az_ = lambda f: math.radians(90+f if sur else 90-f)
    F = np.arange(-15., 150, 1.); I = np.array([llega(az_(f))[0] for f in F]); i0 = int(np.argmin(I)); F, I = F[i0:], I[i0:]; k = int(np.argmax(I >= inc)) if (I >= inc).any() else len(I)-1
    f = F[k] if k == 0 or I[k] < inc else F[k-1]+(inc-I[k-1])/(I[k]-I[k-1])
    if abs(M['inc']-inc) < 1.5 and abs(M['lat']-v['lat']) < 1.5 and inc < abs(v['lat'])+5: f = (M['rumbo']-90)*(1 if sur else -1)      # casi hacia el este: el rumbo de verdad
    i, q, w, e, u = llega(az_(f)); q_, w_ = _punto(la, lo, s, az_(f)+d); w_[0] = lo; q_[0] = la
    S = np.stack([t, np.degrees(q_), np.degrees(w_), h, P[:, 4]], 1)
    # despues del apagado: orbita libre
    a, b = RE/1e3+M['peri'], RE/1e3+M['apo']; vh = min(vi, math.sqrt(MU/1e9*2*a*b/(a+b))/R); vr = math.copysign(math.sqrt(vi*vi-vh*vh), h[-1]-h[-3]); l = w+WE*t[-1]
    U, E, N = np.array([math.cos(q)*math.cos(l), math.cos(q)*math.sin(l), math.sin(q)]), np.array([-math.sin(l), math.cos(l), 0]), np.array([-math.sin(q)*math.cos(l), -math.sin(q)*math.sin(l), math.cos(q)])
    y = (*(U*R*1e3), *((U*vr+(E*e+N*u)*vh)*1e3)); C = []; run(lambda _, y: (*y[3:6], *grav(y[:3])), float(t[-1]), float(t_final), y, 10, C); O = []
    for a, y in C:
        r = np.array(y[:3])/1e3; g = np.linalg.norm(r); al = g-RE/1e3
        if al > 1900 or al < .75*h[-1] and al < 160: break
        c = np.array(y[3:6])/1e3-np.cross([0, 0, WE], r); O.append((a, math.degrees(math.asin(r[2]/g)), (math.degrees(math.atan2(r[1], r[0])-WE*a)+180) % 360-180, al, np.linalg.norm(c)*3600))
    X = M['etapas']; j = lambda x: float(en(x)); T.update(meco=j(X['e1']), seco1=float(t[-1])); T['sep'] = T['meco']+1; T['ses1'] = max(T['sep']+1, j(X['i2'])) if 'i2' in X else T['sep']+1
    if 'srb' in X: T['srb'] = j(X['srb'])
    if 'e2' not in X: T['meco'] = T['seco1']-2; T['sep'], T['ses1'] = T['meco']+1, T['meco']+1.5                 # una sola etapa y aceleradores (Long March 5B)
    T = {k: x for k, x in T.items() if k in ('maxq', 'srb', 'meco', 'sep', 'ses1', 'fairing', 'seco1')}
    return dict(sube=S, vuelve=None, orbita=np.array(O) if O else S[-1:], fallo=0., inc=i, rumbo=math.degrees(az_(f)) % 360, tiempos=T)
