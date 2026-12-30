"""Convierte las lecturas de Flight Replay (MIT, Erik Hill) en perfiles medidos para el simulador.

  git clone --depth 1 https://github.com/egnaro9/flight-replay
  python herramientas/construir_medidos.py flight-replay

Escribe plantillas/medidos.json. Solo hace falta repetirlo si un cohete cambia mucho; el robot no lo usa.
"""
import json
import os
import re
import sys
import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D = os.path.join(sys.argv[1], 'site', 'data')


def lee(n):
    with open(os.path.join(D, n+'.json'), encoding='utf-8') as f: d = json.load(f)
    V = {k: np.array([[t]+[np.nan if x is None else x for x in (s, h)] for t, s, h in zip(v['t'], v['speed_kmh'], v['alt_km'])], float) for k, v in d['vehicles'].items()}
    return d, V, {e['key']: e['t'] for e in d['events']}


def limpia(a): return a[~np.isnan(a[:, 1]) & ~np.isnan(a[:, 2])]


def seco(a):
    a = a[a[:, 0] > 300]
    if len(a) < 30: return None
    i = int(np.argmax(a[:, 1] >= a[:, 1].max()-40)); return float(a[i, 0]) if a[i, 0] < a[-1, 0]-3 else None


# ---- Falcon 9: altura y velocidad medianas por tipo de mision, en fraccion de vuelo (0-1 hasta MECO, 1-2 hasta SECO) ----
CLASES = [('s43', r'starlink-(6|12)-'), ('s53c', r'starlink-10-'), ('s53v', r'starlink-11-'), ('s70', r'starlink-(15|13)-'), ('s97', r'starlink-17-'), ('crew', r'crew-'), ('crs', r'crs-2-spx'), ('cygnus', r'-ng-2'),
          ('sso_barcaza', r'transporter-1[67]'), ('sso_base', r'cas500'), ('leo_barcaza', r'bluebird'), ('leo_base', r'globalstar|chorus'), ('oneweb', r'oneweb'), ('gto', r'mtg-s1|gps-iii|echostar|sirius|o3b')]
INC = dict(s43=43., s53c=53.16, s53v=53.05, s70=70., s97=97.6, crew=51.64, crs=51.64, cygnus=51.64, sso_barcaza=97.6, sso_base=97.6, leo_barcaza=53., leo_base=52., oneweb=87.9, gto=28.6)
FR = np.round(np.concatenate([np.arange(.1, 1, .05), np.arange(1, 2.001, .025)]), 3)
F9 = {k: [] for k, _ in CLASES}; SEC = {k: [] for k, _ in CLASES}; gto_seco = 488.
for n in sorted(os.listdir(D)):
    if not n.startswith('f9-') or 'insights' in n: continue
    k = next((k for k, r in CLASES if re.search(r, n)), None)
    if not k: continue
    d, V, ev = lee(n[:-5])
    if 'stage2' not in V or not ev.get('meco'): continue
    a = limpia(V['stage2']); m = ev['meco']; s = seco(a)
    if k == 'gto':                                             # el primer apagado no es la velocidad maxima: se ve en que la velocidad deja de subir
        b = a[(a[:, 0] > 420) & (a[:, 0] < 620)]; dv = np.gradient(b[:, 1], b[:, 0]); q = np.where(dv > 20)[0]; s = float(b[q[-1], 0])+1 if len(q) else None
    if not s or not 420 < s < 640 or a[0, 0] > 60 or np.max(np.diff(a[(a[:, 0] < s)][:, 0])) > (25 if 'starlink' in n else 60): print('fuera', n, s); continue
    t = np.where(FR <= 1, FR*m, m+(FR-1)*(s-m)); F9[k].append([np.interp(t, a[:, 0], a[:, 2]), np.interp(t, a[:, 0], a[:, 1])]); SEC[k].append((m, s))
sal = {'fuente': 'Flight Replay, Erik Hill, https://flightreplay.org, licencia MIT', 'fraccion': FR.tolist(), 'falcon9': {}, 'vuelos': []}
for k, v in F9.items():
    if not v: continue
    q = np.median(v, 0); e = np.array(v)-q; sal['falcon9'][k] = dict(n=len(v), inc=INC[k], meco=float(np.median([x[0] for x in SEC[k]])), seco=float(np.median([x[1] for x in SEC[k]])), h=np.round(q[0], 2).tolist(), v=np.round(q[1]).tolist())
    print(k, len(v), SEC[k][0], 'h final %.0f v final %.0f dispersion %.1f km' % (q[0][-1], q[1][-1], np.mean(abs(e[:, 0]))))


# ---- Starship, New Glenn y Electron: vuelo completo con el mismo formato que las plantillas del DLR ----
def recorrido(t, v, h, ida=None):
    vz = np.gradient(h, t); w = np.sqrt(np.maximum(0, (v/3.6)**2-(vz*1e3)**2)); w = w if ida is None else w*ida
    return np.degrees(np.concatenate([[0], np.cumsum((w[1:]+w[:-1])/2*np.diff(t)/(6378137+h[1:]*1e3))]))


def suave(x, n=9):
    k = np.hanning(n+2)[1:-1]; return np.convolve(np.pad(x, n//2, mode='edge'), k/k.sum(), 'valid')


def completo(nom, coh, ns, sube, fin, meco, sep, lat, inc, rumbo, peri, apo, **extra):
    g = np.arange(0., fin+1, 1.); H, U = [], []
    for n in ns:
        _, V, _ = lee(n); a = limpia(V[sube]); H.append(np.interp(g, a[:, 0], a[:, 2])); U.append(np.interp(g, a[:, 0], a[:, 1]))
    h, u = suave(np.median(H, 0), 15), suave(np.median(U, 0), 5); h[0] = u[0] = 0; d = recorrido(g, u, h); j = [i for i in range(len(g)) if i % 8 == 0 or i == len(g)-1]
    return dict(vuelo=nom, cohete=coh, medido=len(ns), inc=inc, lat=lat, rumbo=rumbo, peri=peri, apo=apo, etapas={'e1': meco, 'i2': sep, 'e2': fin}, p=[[float(g[i]), round(float(d[i]), 4), 0., round(float(h[i]), 2), round(float(u[i]))] for i in j], **extra), g, d, h


def vuelta(ns, etapa, M, sep, base, fin=None):
    """La primera etapa: altura leida; el recorrido, de la velocidad horizontal, y si vuelve a la base se obliga a acabar en ella."""
    P = np.array(M['p']); H, U, Z = [], [], []; f = [lee(n)[1][etapa] for n in ns]; fin = fin or float(np.median([a[~np.isnan(a[:, 2]), 0][-1] for a in f])); g = np.arange(sep, fin+.1, 1.)
    for a in f:
        q = a[~np.isnan(a[:, 2])]; H.append(np.interp(g, q[:, 0], q[:, 2], right=np.nan)); q = limpia(a); U.append(np.interp(g, q[:, 0], q[:, 1], right=np.nan))
    h = np.nanmedian(H, 0); u = np.nanmedian(U, 0); h[-1] = 0; j = ~np.isnan(h); h = suave(np.interp(g, g[j], h[j]), 9); h[-1] = 0; j = ~np.isnan(u); u = suave(np.interp(g, g[j], u[j]), 5); d0 = float(np.interp(sep, P[:, 0], P[:, 1])); v0 = float(np.interp(sep+10, P[:, 0], P[:, 1])-np.interp(sep, P[:, 0], P[:, 1]))/10
    if base:                                                   # desde la torre hacia atras con la velocidad leida; el giro, que no se ve en el directo, con una curva suave
        r = recorrido(g, u, h); r = r[-1]-r; i = int(np.argmax(g >= 205)); x = np.arange(i+1)/i; L = g[i]-g[0]; v1 = (r[i+1]-r[i]); d = r.copy()
        d[:i+1] = (2*x**3-3*x**2+1)*d0+(x**3-2*x**2+x)*L*v0+(3*x**2-2*x**3)*r[i]+(x**3-x**2)*L*v1
    else: d = d0+recorrido(g, suave(np.median(U, 0), 5), h)
    return [[float(a), round(float(b), 4), round(float(c), 2)] for a, b, c in list(zip(g, d, h))[::6]]+[[float(g[-1]), round(float(d[-1]), 4), 0.]]


M, *_ = completo('starship-v3', 'Starship', ['ss14', 'ss15', 'ss16'], 'ship', 490., 139., 141., 25.997, 30.5, 107., -40., 278., ses2=1556, circular=275.); M['vuelve'] = vuelta(['ss15', 'ss16'], 'booster', M, 145., True, 389.); M['fases'] = {'baja': 205., 'land0': 366., 'land1': 389.}; sal['vuelos'].append(M)
M, *_ = completo('newglenn-ng2', 'New Glenn', ['bo_newglenn_ng2'], 'stage2', 781., 183., 199., 28.47, 28.6, 94., 170., 185.); M['vuelve'] = vuelta(['bo_newglenn_ng2'], 'stage1', M, 190., False, 548.); M['fases'] = {'entry0': 374., 'land0': 512., 'land1': 548.}; sal['vuelos'].append(M)
M, *_ = completo('electron-n101', 'Electron', ['rl_electron_n101'], 'rocket', 543., 150., 157., -39.26, 42., 85., 189., 500.); sal['vuelos'].append(M)
with open(os.path.join(RAIZ, 'plantillas', 'medidos.json'), 'w', encoding='utf-8') as f: json.dump(sal, f, separators=(',', ':'))
for M in sal['vuelos']: print(M['vuelo'], M['p'][-1], (M.get('vuelve') or [[0]])[-1], [[round(b*111.2) for b in x[1:2]]+[x[0], x[2]] for x in (M.get('vuelve') or [])[::5]])
