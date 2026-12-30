"""Falcon 9: corrige la subida simulada con la altura y la velocidad que llevan de verdad los vuelos de cada tipo.

El simulador pone el rumbo, el sitio y la vuelta de la primera etapa. Las curvas medidas (plantillas/medidos.json, lecturas de
Flight Replay) ponen la altura y la velocidad hasta el apagado de la segunda, estiradas a la cronologia de cada vuelo.
"""
import json
import math
import os
import re
import numpy as np
from motor import MU, RE, WE, grav, run

ARCHIVO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'plantillas', 'medidos.json')
_d = None


def datos():
    global _d
    if _d is None:
        with open(ARCHIVO, encoding='utf-8') as f: _d = json.load(f)
    return _d


def clase(nombre, orbita_abrev, inc, modo, base):
    """Que tipo de vuelo de Falcon 9 es."""
    n = nombre.lower(); v = 'vandenberg' in base.lower()
    if 'starlink group' in n: return 's43' if inc < 47 else ('s53v' if v else 's53c') if inc < 62 else 's70' if inc < 85 else 's97'
    if re.search(r'crew-|axiom|ax-\d|fram2|polaris|haven', n): return 'crew'
    if re.search(r'cygnus|\bng-\d', n): return 'cygnus'
    if re.search(r'crs|dragon', n): return 'crs'
    if 'oneweb' in n: return 'oneweb'
    if (orbita_abrev or '').upper() in ('GTO', 'GSTO', 'GEO', 'GSO', 'MEO', 'TLI', 'HCO', 'L1', 'L2', 'LO', 'HEO'): return 'gto'
    if inc > 90: return 'sso_base' if modo == 'base' else 'sso_barcaza'
    return 'leo_base' if modo == 'base' else 's70' if 60 < inc < 80 else 'leo_barcaza'


def corrige(r, cl, inc, t_final):
    """r: resultado de volar(). Cambia altura y velocidad, mueve el punto por su camino y vuelve a calcular la orbita."""
    D = datos(); C = D['falcon9'].get(cl)
    if not C: return r
    FR = np.array(D['fraccion']); m, s = r['tiempos']['meco'], r['tiempos']['seco1']; A = r['sube']; O = r['orbita']; S = np.vstack([A, O[1:]]); t = S[:, 0]
    f = np.where(t <= m, t/m, 1+(t-m)/(s-m)); w = np.clip((f-.1)/.15, 0, 1); q = f <= 2.0001
    giro = WE*RE*3.6*(math.cos(math.radians(C['inc']))-math.cos(math.radians(inc)))*np.clip((f-.5)/1.5, 0, 1)          # el giro de la Tierra ayuda distinto segun la inclinacion
    H = np.interp(f, FR, C['h']); V = np.interp(f, FR, C['v'])+giro; h = S[:, 3]+(H-S[:, 3])*w; v = S[:, 4]+(V-S[:, 4])*w
    hz = lambda h, v: np.sqrt(np.maximum(0, (v/3.6)**2-(np.gradient(h, t, edge_order=1)*1e3)**2))/(RE+h*1e3)*RE/1e3
    t_, i_ = np.unique(t, return_index=True); S, t, h, v, f, q = S[i_], t_, h[i_], v[i_], f[i_], q[i_]
    d0 = np.concatenate([[0], np.cumsum(np.hypot(np.diff(S[:, 1]), np.diff(np.unwrap(S[:, 2], period=360))*np.cos(np.radians(S[1:, 1]))))]); dif = (hz(h, v)-hz(S[:, 3], S[:, 4]))*np.gradient(t); extra = np.degrees(np.cumsum(np.where(q & (f > .25), dif, 0))/(RE/1e3))
    lo = np.unwrap(S[:, 2], period=360); d = np.maximum.accumulate(d0+extra); N = np.stack([t, np.interp(d, d0, S[:, 1]), np.interp(d, d0, lo), h, v], 1)[q]
    # orbita libre desde el apagado corregido
    a, b = N[-1], N[-4]; la, l = math.radians(a[1]), math.radians(a[2]); n, e = a[1]-b[1], (a[2]-b[2])*math.cos(la); g = math.hypot(n, e); dh = float(np.clip((a[3]-N[-8][3])/(a[0]-N[-8][0]), -.2, .2)); vh = math.sqrt((a[4]/3.6)**2-(dh*1e3)**2); R = RE*(1-math.sin(la)**2/298.257)+a[3]*1e3
    U, E, NN = np.array([math.cos(la)*math.cos(l), math.cos(la)*math.sin(l), math.sin(la)]), np.array([-math.sin(l), math.cos(l), 0]), np.array([-math.sin(la)*math.cos(l), -math.sin(la)*math.sin(l), math.cos(la)])
    vel = E*(vh*e/g+WE*R*math.cos(la))+NN*vh*n/g+U*dh*1e3; y = (*(U*R), *vel); Q = []; run(lambda _, y: (*y[3:6], *grav(y[:3])), a[0], t_final, y, 5, Q); L = []
    for x, y in Q[1:]:
        p = np.array(y[:3]); z = np.linalg.norm(p); s_ = p[2]/z; c = np.array(y[3:6])-np.cross([0, 0, WE], p); L.append((x, math.degrees(math.asin(s_)), math.degrees(math.atan2(p[1], p[0])-WE*(x-a[0])), (z-RE*(1-s_*s_/298.257))/1e3, np.linalg.norm(c)*3.6))
    if not L or min(x[3] for x in L) < 100: return r                 # la medida no da una orbita: mejor lo simulado
    vv = np.linalg.norm(vel); r = dict(r, sube=N[N[:, 0] <= m+1e-6], orbita=np.vstack([N[N[:, 0] >= m-1e-6], L]), clase=cl)
    if r['vuelve'] is not None:                                        # la primera etapa empieza donde la deja la subida corregida
        B = r['vuelve'].copy(); k = np.exp(-(B[:, 0]-m)/40); p = N[N[:, 0] <= m+1e-6][-1]
        for j in (1, 2, 3): B[:, j] += (p[j]-B[0, j])*k
        B[:, 3] = np.maximum(B[:, 3], 0); r['vuelve'] = B
    return r
