"""Programa principal: mira los proximos lanzamientos y deja una trayectoria por vuelo.

  python simulador/generar.py                 lee The Space Devs
  python simulador/generar.py archivo.json    usa un archivo (para pruebas)
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import signal
import sys
import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI); sys.path.insert(0, AQUI)
from automatica import ficha_automatica, tiempos_automaticos   # noqa: E402
from orbita import orbita                                      # noqa: E402
from spacedevs import pedir, tiempos, aterrizaje               # noqa: E402
from plantilla import buscar, volar_plantilla                 # noqa: E402
from volar import volar                                        # noqa: E402
try: from imagen import dibujar                                # noqa: E402
except ImportError: dibujar = None                             # sin Pillow no hay imagen, pero todo lo demas funciona

SAL = os.path.join(RAIZ, 'trayectorias'); VERSION = 2; DIBUJO = 2; DIAS = 14
SIN_AUTOMATICA = ('starship', 'haste', 'new shepard')          # no son un vuelo normal de dos etapas a orbita
leer = lambda p, d=None: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else d


def guardar(p, d):
    with open(p, 'w', encoding='utf-8') as f: json.dump(d, f, ensure_ascii=False, indent=1); f.write('\n')


def preparar(l, fichas, mano):
    """-> (plan, motivo). El plan lleva todo lo que necesita el simulador."""
    nom = l['name']; ro = l.get('rocket') or {}; c = {**{k: v for k, v in ro.items() if k != 'configuration'}, **(ro.get('configuration') or {})}; coh = c.get('full_name') or c.get('name') or nom.split('|')[0].strip()
    pad = l.get('pad') or {}; lat, lon = float(pad['latitude']), float(pad['longitude']); base = (pad.get('location') or {}).get('name') or ''
    if any(k in coh.lower() for k in SIN_AUTOMATICA): return None, 'este cohete necesita un modelo propio', coh, False
    m = next((x for x in mano if x['contiene'].lower() in nom.lower()), {})
    F = next((f for f in fichas if any(coh.lower() == k.lower() or coh.lower().startswith(k.lower() + ' ') for k in f['coincide'])), None)
    T = {**tiempos(l), **m.get('tiempos', {})}; modo, km = aterrizaje(l)
    if 'inc' in m: O = dict(inc=m['inc'], sur=m['sur'], ins_km=200., apo_km=300., avisos=[])
    else:
        O, por = orbita(nom, ((l.get('mission') or {}).get('orbit') or {}).get('abbrev'), lat, base)
        if O is None: return None, por, coh, F is not None
    M = None if F else buscar(coh, O, lat, ((l.get('mission') or {}).get('orbit') or {}).get('abbrev'))
    if M:                                                   # cohete sin ficha propia pero con un vuelo parecido del DLR
        return dict(plantilla=M['vuelo'], v=dict(lat=lat, lon=lon, inc=O['inc'], sur=O['sur'], tiempos=T), fin=5700, grado='rough',
                    avisos=[a for a in O['avisos'] if 'espera' not in a or M['apo'] < 1e4]+['forma del vuelo: IGEL 2024 (DLR, CC BY 4.0), adaptada'], ficha='plantilla', cohete=coh, pad=pad.get('name') or '', base=base), '', coh, True
    if F:
        V = dict(F['motor']); carga = m.get('carga_kg', F['carga_kg']); tip = F.get('tiempos_tipicos'); tip = tip.get(modo, tip.get('barcaza', tip)) if tip else tip
        if not all(k in T for k in ('meco', 'ses1', 'seco1')):
            if not tip: return None, 'todavia no hay cronologia', coh, True
            T = dict(tip); O['avisos'].append('cronologia tipica del cohete, no la oficial de este vuelo')
        elif V.get('srb') and 'srb' not in T: T['srb'] = tip['srb']
        for k, d in (F.get('correccion_s') or {}).items():
            if k in T: T[k] += d
        if 'apogeo_km' in F: O['apo_km'], O['ins_km'] = F['apogeo_km'], F['insercion_km']
    else:
        V, carga = ficha_automatica(c.get('launch_mass'), c.get('to_thrust'), c.get('leo_capacity'), c.get('max_stage'))
        if V is None: return None, carga, coh, False
        modo = 'desechable'; T0 = tiempos_automaticos(V); T = T if all(k in T for k in ('meco', 'ses1', 'seco1')) and T['meco'] > 90 else T0
    for a, b in (('insercion_km', 'ins_km'), ('apogeo_km', 'apo_km')):
        if a in m: O[b] = float(m[a])
    if 'dragon' in nom.lower() or 'crew-' in nom.lower() or 'crs' in nom.lower() or 'axiom' in nom.lower():
        if F and 'Falcon 9' in F['coincide']:
            V['fairing'] = 0.; carga = 12500; T['fairing'] = T['ses1'] + 1; O['ins_km'], O['apo_km'] = 198., 210.
            if not re.search(r'crs|cargo', nom.lower()): V.update(V.get('tripulado', {}))      # con astronautas empuja mas suave
    elif F and 'insercion_tope_km' in F: O['ins_km'] = min(O['ins_km'], F['insercion_tope_km'])
    T.setdefault('maxq', 70); T.setdefault('fairing', T['ses1'] + 30); T.setdefault('sep', T['meco'] + 3)
    if modo != 'desechable' and 'giro' not in V and not all(k in T for k in ('entry0', 'entry1', 'land0', 'land1')):
        return None, 'falta la cronologia del aterrizaje', coh, F is not None
    if modo == 'barcaza' and 'giro' not in V and not km: return None, 'falta la distancia de la barcaza', coh, F is not None
    v = dict(lat=lat, lon=lon, payload=carga, inc=O['inc'], sur=O['sur'], ins_km=O['ins_km'], apo_km=O['apo_km'], tiempos=T, modo=modo, ship_km=km)
    fin = min(T['seco1'] + 900, T.get('ses2', 1e9)) if any('orbita de espera' in a for a in O['avisos']) else 5700
    return dict(V=V, v=v, fin=fin, grado='estimated' if F else 'rough', avisos=O['avisos'], ficha=F['nombre'] if F else 'automatica', cohete=coh, pad=pad.get('name') or '', base=base), '', coh, F is not None


def revisar(r):
    """No publicar disparates."""
    S = np.vstack([r['sube'], r['orbita']])
    if not np.isfinite(S).all(): return 'numeros invalidos'
    if r['fallo'] > 1.5: return f"el camino no encaja con los datos (fallo {r['fallo']:.1f})"
    if S[S[:, 0] > 200][:, 3].min() < 60: return 'el cohete se cae'
    if S[:, 3].max() > 2000: return 'sube demasiado'
    return ''


def empaquetar(l, p, r, firma):
    T = r['tiempos']; lat0, lon0 = p['v']['lat'], p['v']['lon']; P = []
    def pon(S, ts, seg):
        lo = np.unwrap(S[:, 2], period=360); lo = lo - round((lo[0] - lon0) / 360) * 360
        for t in ts:
            f = lambda c: float(np.interp(t, S[:, 0], c))
            P.append(dict(t=round(float(t), 1), latOffsetDeg=round(f(S[:, 1]) - lat0, 4), lonOffsetDeg=round(f(lo) - lon0, 4), altKm=round(max(0., f(S[:, 3])), 2),
                          speedKmh=round(f(S[:, 4])), segment=seg(t) if callable(seg) else seg, confidence=p['grado']))
    p['fin'] = min(p['fin'], r['orbita'][-1, 0]); m, s = T['meco'], T['seco1']; B = np.vstack([r['sube'], r['orbita']])
    pon(B, list(np.arange(0, m, 8)) + [m], 'ascent_stage1')
    pon(B, sorted({m + 2, s, *np.arange(m + 12, s, 12)}), 'stage2_insertion')
    pon(B, list(np.arange(s + 30, p['fin'], 60)) + [p['fin']], 'coast_arc')
    if r['vuelve'] is not None:
        pon(r['vuelve'], sorted({m + 2, T['land1'], *np.arange(m + 10, T['land0'], 10), *np.arange(T['land0'], T['land1'], 3)}),
            lambda t: 'booster_landing' if t >= T['land0'] else 'booster_entry' if t >= T['entry0'] else 'booster_boostback')
    ev = [dict(id=i, t=round(T[k]), label=e) for k, i, e in (('maxq', 'max_q', 'Max-Q'), ('srb', 'srb_sep', 'Booster Sep'), ('meco', 'meco', 'MECO'), ('sep', 'stage_sep', 'Stage Sep'), ('ses1', 'ses1', 'SES-1'),
          ('fairing', 'fairing_sep', 'Fairing Sep'), ('entry0', 'entry_burn_start', 'Entry Burn'), ('land1', 'landing', 'Landing'), ('seco1', 'seco1', 'SECO-1'), ('ses2', 'ses2', 'SES-2')) if k in T]
    return dict(profileId=l['id'], launchId=l['id'], version=1, name=l['name'], vehicle=p['cohete'], grade=p['grado'], source='SatFleet simulator (not telemetry)', sheet=p['ficha'], notes=p['avisos'], inputHash=firma,
                launchSite=dict(name=p['pad'], locationName=p['base'], lat=lat0, lon=lon0), targetOrbit=dict(inclinationDeg=round(r['inc'], 2), headingDeg=round(r['rumbo'], 1)),
                events=[dict(id='liftoff', t=0, label='Liftoff')] + sorted(ev, key=lambda e: e['t']), anchorPoints=P)


def main():
    os.makedirs(SAL, exist_ok=True); ls = leer(sys.argv[1])['results'] if len(sys.argv) > 1 else pedir(DIAS)
    fichas = [leer(f) for f in sorted(glob.glob(os.path.join(RAIZ, 'fichas', '*.json')))]; mano = leer(os.path.join(RAIZ, 'datos_a_mano.json'), [])
    ind = leer(os.path.join(SAL, 'index.json'), {'launches': {}})['launches']; nuevo, falta = {}, {}
    ahora = dt.datetime.now(dt.timezone.utc)
    for l in ls:
        i = l['id']; prec = ((l.get('net_precision') or {}).get('abbrev') or '').upper()
        if prec in ('M', 'Q1', 'Q2', 'Q3', 'Q4', 'H1', 'H2', 'Y', 'FY'): continue      # fecha sin concretar
        base = dict(name=l['name'], net=l['net'])
        try:
            p, por, coh, tiene = preparar(l, fichas, mano)
            if p is None: falta[i] = dict(base, rocket=coh, reason=por, sheet=tiene); print('SIN  ', l['name'], '->', por, flush=True); continue
            firma = hashlib.sha256(json.dumps([VERSION, p], sort_keys=True).encode()).hexdigest()[:16]; arch = os.path.join(SAL, i + '.json')
            if (leer(arch) or {}).get('inputHash') != firma:
                if hasattr(signal, 'SIGALRM'): signal.signal(signal.SIGALRM, _tarde); signal.alarm(600)
                r = volar_plantilla(p['plantilla'], p['v'], p['fin']) if 'plantilla' in p else volar(p['V'], p['v'], p['fin']); por = revisar(r)
                if hasattr(signal, 'SIGALRM'): signal.alarm(0)
                if por: raise ValueError(por)
                guardar(arch, empaquetar(l, p, r, firma)); print('NUEVA', l['name'], p['grado'], flush=True)
            else:
                print('IGUAL', l['name'], flush=True); d = leer(arch)
                if d['name'] != l['name']: d['name'] = l['name']; guardar(arch, d)   # le han puesto nombre definitivo
            nuevo[i] = dict(base, rocket=coh, grade=p['grado'], file=i + '.json', hash=firma)
            foto = imagen(i, firma)
            if foto: nuevo[i]['image'], nuevo[i]['imageHash'] = i + '.jpg', foto
            if p['grado'] == 'rough' and 'plantilla' not in p: falta[i] = dict(base, rocket=coh, reason='solo tiene ficha automatica', sheet=False)
        except Exception as e:                                  # un vuelo raro no puede parar a los demas
            if hasattr(signal, 'SIGALRM'): signal.alarm(0)
            falta[i] = dict(base, rocket='', reason=f'error: {e}', sheet=False); print('ERROR', l['name'], '->', e, flush=True)
            if os.path.exists(os.path.join(SAL, i + '.json')): os.remove(os.path.join(SAL, i + '.json'))
    for i, d in ind.items():                                    # los ya lanzados se guardan 3 dias
        if i not in nuevo and i not in falta and 0 <= (ahora - dt.datetime.fromisoformat(d['net'].replace('Z', '+00:00'))).total_seconds() < 3 * 86400: nuevo[i] = d
    for f in glob.glob(os.path.join(SAL, '*.*')):
        n = os.path.splitext(os.path.basename(f))[0]
        if n != 'index' and n not in nuevo: os.remove(f)
    guardar(os.path.join(SAL, 'index.json'), dict(launches=nuevo, missing=falta)); avisar(falta)


def imagen(i, firma):
    """Imagen para compartir. Solo se dibuja si el vuelo o el dibujo han cambiado. Un fallo aqui no estropea nada mas."""
    if dibujar is None: return None
    d = leer(os.path.join(SAL, i + '.json')); arch = os.path.join(SAL, i + '.jpg')
    marca = hashlib.sha256(json.dumps([DIBUJO, firma, d['name'], d['launchSite']]).encode()).hexdigest()[:16]
    vieja = (leer(os.path.join(SAL, 'index.json'), {'launches': {}})['launches'].get(i) or {}).get('imageHash')
    try:
        if vieja != marca or not os.path.exists(arch): dibujar(d, arch); print('  imagen', d['name'], flush=True)
        return marca
    except Exception as e: print('  sin imagen', d['name'], '->', e, flush=True); return None


def _tarde(*_): raise TimeoutError('tarda demasiado')


def avisar(falta):
    """Deja aviso.md solo con lo que no se haya avisado ya. GitHub lo convierte en un correo."""
    p = os.path.join(RAIZ, 'avisados.json'); ya = leer(p, {}); n = {}
    for i, d in falta.items():
        if d['sheet'] or d['reason'].startswith('error'): k = i                  # a este vuelo le falta un dato
        elif d['reason'].startswith('no se'): continue                           # secreto o sin publicar: no puedes hacer nada
        else: k = 'cohete: ' + d['rocket']                                       # cohete sin ficha: se avisa una sola vez
        if ya.get(k) != d['reason']: ya[k] = d['reason']; n[k] = d
    guardar(p, ya)
    a = os.path.join(RAIZ, 'aviso.md')
    if os.path.exists(a): os.remove(a)
    if not n: return
    with open(a, 'w', encoding='utf-8') as f:
        f.write('Estos vuelos necesitan algo para tener una buena trayectoria:\n\n')
        for d in sorted(n.values(), key=lambda d: d['net']):
            f.write(f"- **{d['name']}** ({d['net'][:16].replace('T', ' ')} UTC): {d['reason']}\n")
        f.write('\nPasale esta lista a Claude junto con la cronologia oficial, si la encuentras.\n')


if __name__ == '__main__': main()
