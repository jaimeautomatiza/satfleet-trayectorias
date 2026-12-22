"""Compara un vuelo real con su prediccion.

  python simulador/comparar.py <id o trozo del nombre> lecturas.csv

lecturas.csv: una linea por lectura del directo ->  T,altura_km,velocidad_kmh
T en segundos o como m:ss. Si falta un dato, se deja vacio. Ejemplo:  2:30,71.5,8050
La velocidad de los directos de SpaceX es respecto al suelo, igual que la del simulador.
"""
import csv
import glob
import json
import os
import sys
import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def seg(t):
    p = [float(x) for x in t.strip().upper().replace('T+', '').split(':')]
    return sum(x * 60 ** i for i, x in enumerate(reversed(p)))


def comparar(perfil, filas, etapa='cohete'):
    P = sorted((p for p in perfil['anchorPoints'] if p['segment'].startswith('booster') == (etapa == 'primera')), key=lambda p: p['t'])
    t = np.array([p['t'] for p in P]); f = lambda k, x: float(np.interp(x, t, [p[k] for p in P])); eh, ev = [], []
    print(f"{'T':>6} {'altura real':>12} {'prevista':>9} {'dif':>7}   {'vel. real':>9} {'prevista':>9} {'dif':>7}")
    for x, h, v in filas:
        if not t[0] <= x <= t[-1]: continue
        a, b = f('altKm', x), f('speedKmh', x)
        if h is not None: eh.append(a - h)
        if v is not None: ev.append(b - v)
        d = lambda r, p, n: (f'{r:.{n}f}', f'{p:.{n}f}', f'{p - r:+.{n}f}') if r is not None else ('-', f'{p:.{n}f}', '-')
        q, w = d(h, a, 1), d(v, b, 0); print(f'{int(x) // 60:>3}:{int(x) % 60:02d} {q[0]:>12} {q[1]:>9} {q[2]:>7}   {w[0]:>9} {w[1]:>9} {w[2]:>7}')
    if eh:
        m = float(np.mean(np.abs(eh))); print(f"\nAltura: fallo medio {m:.1f} km, maximo {np.max(np.abs(eh)):.1f} km -> {'BIEN' if m < 5 else 'REGULAR' if m < 15 else 'MAL'}")
    if ev: print(f'Velocidad: fallo medio {np.mean(np.abs(ev)):.0f} km/h, maximo {np.max(np.abs(ev)):.0f} km/h')
    return eh, ev


if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    c = [d for d in (json.load(open(p, encoding='utf-8')) for p in glob.glob(os.path.join(RAIZ, 'trayectorias', '*.json')) if not p.endswith('index.json')) if sys.argv[1].lower() in (d['name'] + d['launchId']).lower()]
    if len(c) != 1: sys.exit('Vuelos que encajan: ' + (', '.join(d['name'] for d in c) or 'ninguno'))
    n = lambda x: float(x) if x.strip() else None
    F = [(seg(r[0]), n(r[1]), n(r[2]) if len(r) > 2 else None) for r in csv.reader(open(sys.argv[2], encoding='utf-8')) if r and r[0].strip()[:1].isdigit() or r and r[0].strip().upper().startswith('T+')]
    print(c[0]['name']); comparar(c[0], F, 'primera' if 'primera' in sys.argv[3:] else 'cohete')
