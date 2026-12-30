"""Cuaderno de notas del simulador: que vuelos se cubren y cuanto se acierta. Lo escribe solo en precision.json y ESTADO.md.

Al despegar cada vuelo se guarda un resumen de lo previsto. Dias despues se compara con lo que paso de verdad:
  - la inclinacion, con el catalogo de satelites (la trae aprender.py)
  - la altura y la velocidad, con las lecturas de Flight Replay si ese vuelo aparece alli (se mira una vez por semana)
"""
import csv
import datetime as dt
import io
import json
import os
import numpy as np
from aprender import baja

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ARCHIVO = os.path.join(RAIZ, 'precision.json'); GUARDA = 250
FR = 'https://raw.githubusercontent.com/egnaro9/flight-replay/main/site/'; TS = [30, 60, 90, 120, 150, 200, 250, 300, 400, 500]
leer = lambda p, d: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d
fecha = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


def resumen(d):
    P = [p for p in d['anchorPoints'] if not p['segment'].startswith('booster')]; t = [p['t'] for p in P]; f = lambda k: [round(float(np.interp(x, t, [p[k] for p in P])), 1) for x in TS]
    return dict(inc=d['targetOrbit']['inclinationDeg'], h=f('altKm'), v=f('speedKmh'))


def anotar(vuelos, falta, carpeta, memoria, red=True):
    ahora = dt.datetime.now(dt.timezone.utc); N = leer(ARCHIVO, {'mirado': '', 'vuelos': {}}); V = N['vuelos']
    for i, d in {**vuelos, **falta}.items():                                 # se apunta mientras esta pendiente: vale lo ultimo previsto antes de despegar
        if fecha(d['net']) < ahora-dt.timedelta(hours=1): continue
        a = os.path.join(carpeta, i+'.json'); V[i] = dict(n=d['name'], net=d['net'], c=d.get('grade') or '', **({'aprox': True} if d.get('aprox') else {}), **({'por': d['reason']} if 'grade' not in d else resumen(leer(a, None)) if os.path.exists(a) else {}))
    for i in [i for i, x in V.items() if i not in vuelos and i not in falta and fecha(x['net']) > ahora]: del V[i]             # se retraso mucho
    H = list((memoria or {}).get('vuelos', {}).values())
    for x in V.values():                                                     # inclinacion de verdad
        if 'inc_real' in x or fecha(x['net']) > ahora: continue
        r = x['n'].split('|')[0].strip().lower(); q = [h for h in H if 'inc' in h and h['r'].lower() == r and h.get('o') not in ('GTO', 'GSTO', 'GEO', 'GSO') and abs((fecha(h['net']+':00+00:00')-fecha(x['net'])).total_seconds()) < 6*3600]
        if len(q) == 1: x['inc_real'] = q[0]['inc']
    if red and (not N['mirado'] or (ahora-fecha(N['mirado'])).days >= 7):
        try:
            L = json.loads(baja(FR+'api/flights.json'))['flights']; N['mirado'] = ahora.isoformat(timespec='minutes')
            for f in L:
                u = f.get('launch_utc'); q = [x for x in V.values() if u and x.get('h') and 'fallo_km' not in x and abs((fecha(x['net'])-fecha(u)).total_seconds()) < 1800 and x['n'].lower().startswith(f['vehicle'].lower())]
                if len(q) == 1:
                    R = [r for r in csv.DictReader(io.StringIO(baja(FR+f"flights/{f['id']}/telemetry.csv"))) if r['stage'] not in ('booster',) and r['alt_km'] and r['speed_kmh'] and (r['stage'] != 'stage1' or float(r['t_s']) < 140)]
                    t = np.array([float(r['t_s']) for r in R]); a = np.array([float(r['alt_km']) for r in R]); v = np.array([float(r['speed_kmh']) for r in R]); k = [j for j, s in enumerate(TS) if (abs(t-s) < 3).any()]
                    if len(k) > 3: q[0]['fallo_km'] = round(float(np.mean([abs(q[0]['h'][j]-np.median(a[abs(t-TS[j]) < 3])) for j in k])), 1); q[0]['fallo_kmh'] = round(float(np.mean([abs(q[0]['v'][j]-np.median(v[abs(t-TS[j]) < 3])) for j in k])))
        except Exception as e: print('  precision: Flight Replay no responde', e, flush=True)
    N['vuelos'] = dict(sorted(V.items(), key=lambda k: k[1]['net'], reverse=True)[:GUARDA])
    with open(ARCHIVO, 'w', encoding='utf-8') as f: f.write('{\n "mirado": '+json.dumps(N['mirado'])+',\n "vuelos": {\n'+',\n'.join(f'  {json.dumps(k)}: {json.dumps(x, ensure_ascii=False)}' for k, x in N['vuelos'].items())+'\n }\n}\n')
    estado(N['vuelos'], ahora)


def estado(V, ahora):
    H = [x for x in V.values() if fecha(x['net']) < ahora]; P = sorted((x for x in V.values() if fecha(x['net']) >= ahora), key=lambda x: x['net']); s = ['# Estado del simulador', '', 'Lo escribe el robot. No hace falta tocarlo.', '']; nom = {'estimated': 'buena', 'rough': 'aproximada', '': 'sin trayectoria'}
    if H:
        c = sum(bool(x['c']) for x in H); s += [f'- **Cubiertos:** {c} de los ultimos {len(H)} lanzamientos ({100*c//len(H)} %)']
        q = [x for x in H if 'inc_real' in x and 'inc' in x]
        if q: s += [f"- **Direccion acertada** (menos de 2 grados de fallo): {sum(abs(x['inc']-x['inc_real']) < 2 for x in q)} de {len(q)}"]
        q = [x['fallo_km'] for x in H if 'fallo_km' in x]
        if q: s += [f'- **Fallo medio de altura:** {np.mean(q):.1f} km en {len(q)} vuelos con lecturas del directo']
        s += ['']
    s += ['## Proximos', '', '| Fecha (UTC) | Vuelo | Trayectoria | Motivo |', '|---|---|---|---|']+[f"| {x['net'][:7]+' (sin dia)' if x.get('aprox') else x['net'][:16].replace('T', ' ')} | {x['n'].replace('|', '-')} | {nom[x['c']]} | {x.get('por', '')} |" for x in P]
    if H: s += ['', '## Ultimos', '', '| Fecha | Vuelo | Trayectoria | Inclinacion prevista / real | Fallo de altura |', '|---|---|---|---|---|']+[f"| {x['net'][:10]} | {x['n'].replace('|', '-')} | {nom[x['c']]} | {x.get('inc', '-')} / {x.get('inc_real', '-')} | {str(x['fallo_km'])+' km' if 'fallo_km' in x else '-'} |" for x in sorted(H, key=lambda x: x['net'], reverse=True)[:40]]
    with open(os.path.join(RAIZ, 'ESTADO.md'), 'w', encoding='utf-8') as f: f.write('\n'.join(s)+'\n')
