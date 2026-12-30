"""Memoria de orbitas: a que inclinacion fueron de verdad los lanzamientos anteriores.

Space Devs dice que cohete, que carga y de donde salio; el catalogo de satelites dice en que orbita acabo. Con las dos cosas:
  - vuelos hermanos: si los dos ultimos vuelos de la misma familia (BlackSky, Yaogan 50, USSF...) fueron a la misma, el siguiente tambien
  - costumbre:       si casi todos los vuelos de ese cohete desde esa base van a la misma, se usa esa
Si no hay acuerdo, no se dice nada. Se guarda en historial.json. Peticiones: Space Devs, 4 el primer dia y luego 1 al dia;
CelesTrak, 1 al dia; GCAT, 1 a la semana (solo para satelites secretos). Si una fuente falla, se sigue con lo que ya habia.
"""
import csv
import datetime as dt
import io
import json
import os
import re
import statistics
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); ARCHIVO = os.path.join(RAIZ, 'historial.json'); GUARDA = 500
LL2 = 'https://ll.thespacedevs.com/2.3.0/launches/previous/?mode=normal&format=json&limit={}&offset={}'
SATCAT = 'https://celestrak.org/pub/satcat.csv'; GCAT = 'https://planet4589.org/space/gcat/tsv/launch/launch.tsv'
ahora = lambda: dt.datetime.now(dt.timezone.utc)


def baja(url, seg=90):
    q = urllib.request.Request(url, headers={'User-Agent': 'satfleet-trayectorias (github.com/jaimeautomatiza/satfleet-trayectorias)'})
    with urllib.request.urlopen(q, timeout=seg) as r: return r.read().decode('utf-8', 'replace')


def cargar():
    try:
        with open(ARCHIVO, encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return {'mirado': {}, 'vuelos': {}}


def guardar(H):
    v = dict(sorted(H['vuelos'].items(), key=lambda k: k[1]['net'], reverse=True)[:GUARDA])
    with open(ARCHIVO, 'w', encoding='utf-8') as f:
        f.write('{\n "mirado": '+json.dumps(H['mirado'])+',\n "vuelos": {\n'+',\n'.join(f'  {json.dumps(k)}: {json.dumps(x, ensure_ascii=False)}' for k, x in v.items())+'\n }\n}\n')


def toca(H, k, horas):
    try: return (ahora()-dt.datetime.fromisoformat(H['mirado'][k])).total_seconds() > horas*3600
    except (KeyError, ValueError): return True


def apunta(H, resultados):
    """Mete en la memoria los lanzamientos ya hechos que da Space Devs."""
    for l in resultados:
        d = l.get('launch_designator')
        if not d or 'fail' in ((l.get('status') or {}).get('abbrev') or '').lower(): continue
        ro = l.get('rocket') or {}; c = ro.get('configuration') or {}; p = l.get('pad') or {}; n = l['name']
        x = H['vuelos'].setdefault(d, {}); x.update(net=l['net'][:16], r=c.get('full_name') or n.split('|')[0].strip(), m=n.split('|')[-1].strip(), b=(p.get('location') or {}).get('name') or '', o=((l.get('mission') or {}).get('orbit') or {}).get('abbrev') or '')


def de_satcat(texto):
    """satcat.csv de CelesTrak -> {lanzamiento: inclinacion}, solo si todos los satelites del vuelo van igual."""
    P, B = {}, {}
    for f in csv.DictReader(io.StringIO(texto)):
        try: i = float(f['INCLINATION'])
        except (KeyError, TypeError, ValueError): continue
        t = f.get('OBJECT_TYPE') or ''
        if t.startswith('PAY'): P.setdefault(f['OBJECT_ID'][:8], []).append(i)
        elif t.startswith('R/B'): B.setdefault(f['OBJECT_ID'][:8], []).append(i)
    s = {}
    for k in {*P, *B}:
        v = P.get(k) or B[k]; m = statistics.median(v)
        if sum(abs(x-m) < 1.5 for x in v) >= .7*len(v): s[k] = round(m, 1)
    return s


def de_gcat(texto):
    """launch.tsv de GCAT (J. McDowell, CC BY 4.0) -> {lanzamiento: inclinacion}"""
    c, s = None, {}
    for r in texto.split('\n'):
        f = [x.strip() for x in r.split('\t')]
        if r.startswith('#Launch_Tag'): c = (0, f.index('Inc'))
        elif c and re.fullmatch(r'\d{4}-\d{3}', f[0]) and len(f) > c[1]:
            try: i = float(f[c[1]])
            except ValueError: continue
            if i > 0: s[f[0]] = i
    return s


def actualizar():
    """Una vez al dia. Nunca lanza errores: si algo falla se queda lo anterior."""
    H = cargar(); V = H['vuelos']; avisa = lambda n, e: print(f'  memoria: {n} no responde ({e}); se sigue con lo guardado', flush=True)
    if toca(H, 'spacedevs', 20):
        try:
            for i in range(4 if len(V) < 200 else 1): apunta(H, json.loads(baja(LL2.format(100 if len(V) < 200 or i else 40, i*100)))['results'])
            H['mirado']['spacedevs'] = ahora().isoformat(timespec='minutes')
        except Exception as e: avisa('Space Devs', e)
    faltan = lambda: [k for k, x in V.items() if 'inc' not in x]
    if faltan() and toca(H, 'satcat', 20):
        try:
            S = de_satcat(baja(SATCAT)); H['mirado']['satcat'] = ahora().isoformat(timespec='minutes')
            for k in faltan():
                if k in S: V[k]['inc'] = S[k]
        except Exception as e: avisa('CelesTrak', e)
    if faltan() and toca(H, 'gcat', 24*7):
        try:
            S = de_gcat(baja(GCAT, 180)); H['mirado']['gcat'] = ahora().isoformat(timespec='minutes')
            for k in faltan():
                if k in S: V[k]['inc'] = S[k]
        except Exception as e: avisa('GCAT', e)
    guardar(H); return H


VACIO = re.compile(r'^(unknown( payload)?|\d+ (x )?satellites?|satellites?|payloads?|demo( flight)?|maiden flight|test flight|tbd|classified.*|rideshare|kosmos|cosmos|sentinel|)$')


def familias(mision):
    """'The Fast And The Curious (BlackSky Gen-3 7)' -> ['blacksky gen-3', ...]: el nombre sin el numero de orden."""
    m = mision.lower().replace('?', ''); q = re.findall(r'\(([^()]*)\)', m); s = []
    for x in q+[re.sub(r'\([^()]*\)', ' ', m)]:
        for y in re.split(r'\s*/\s*', x.strip()):
            y = re.sub(r'^(\d+\s*x\s+|kosmos\s+)', '', y); g = re.match(r'(yaogan|shiyan|shijian)[ -](\d+)', y)
            k = re.match(r'starlink group (\d+)', y)
            if g: y = f'{g.group(1)} {g.group(2)}'
            elif k: y = f'starlink group {k.group(1)}'
            else: y = re.sub(r'[\s\-]*\b(group|grp|launch|flight|mission|no\.?|batch|sv)?\s*#?\s*(tbd|\d+)\b(\s*(to|&|and|-|,)\s*[\w\-]*\d+)*\s*$', '', y)
            y = y.strip(' -,.&')
            if len(y) > 2 and not VACIO.match(y) and not y.isdigit(): s.append(y)
    return s


def _acuerdo(v, tol=1.):
    """Los dos ultimos coinciden, y no hay tres distintas entre las cuatro ultimas."""
    if len(v) < 2 or abs(v[0]-v[1]) > tol: return None
    return round(statistics.median([x for x in v[:4] if abs(x-v[0]) <= tol]), 1)


def predecir(H, cohete, mision, base, orbita_abrev):
    """-> (inclinacion, explicacion), (None, motivo) si los vuelos hermanos se contradicen, o (None, None) si no hay nada"""
    V = sorted((x for x in H['vuelos'].values() if 'inc' in x), key=lambda x: x['net'], reverse=True); b = base.split(',')[0].lower(); G = ('GTO', 'GSTO', 'GEO', 'GSO'); r = cohete.lower()
    o = orbita_abrev or ''; aqui = lambda x: x['b'].split(',')[0].lower() == b
    for f in dict.fromkeys(familias(mision)):
        W = [x for x in V if f in familias(x['m']) and x['o'] not in G]
        for S in ([x for x in W if aqui(x) and x['o'] == o and x['r'].lower() == r], [x for x in W if aqui(x) and x['o'] == o], [x for x in W if x['o'] == o and f not in ('nrol', 'ussf')]):      # siempre el mismo tipo de orbita; mejor con el mismo cohete y desde la misma base
            i = _acuerdo([x['inc'] for x in S])
            if i is not None: return i, f'inclinacion de los vuelos anteriores de {f}'
            if len(S) >= 2: return None, 'los vuelos anteriores no coinciden'                      # hay hermanos, pero cada uno fue a un sitio: no se inventa
    if re.match(r'falcon 9|electron', r): return None, None         # llevan de todo a todas partes: su costumbre no dice nada
    S = [x['inc'] for x in V if x['r'].lower() == r and x['b'].split(',')[0].lower() == b and x['o'] == (orbita_abrev or '') and x['o'] not in G][:6]
    if len(S) >= 4:
        m = statistics.median(S)
        if sum(abs(x-m) <= 1.5 for x in S) >= .8*len(S): return round(m, 1), 'inclinacion habitual de este cohete desde esa base'
    return None, None
