"""Vuela un lanzamiento: ficha + datos del vuelo -> camino completo."""
import math
import numpy as np
from scipy.optimize import least_squares
from motor import Launch, elements, run, grav, norm, unit, up, dot, vrel, alt, G0, MU, RE


def rumbo_inicial(lat, inc, sur):
    c = math.cos(math.radians(inc)) / math.cos(math.radians(lat))
    b = math.asin(max(-1., min(1., c)))
    return math.pi - b if sur else b


def _ajusta_etapa2(V, T):
    """Con la duracion publicada, el empuje medio es el que gasta el combustible de la segunda etapa."""
    dt = T['seco1'] - T['ses1']
    V['F2'] = min(V['F2'] * 1.25, max(V['F2'] * .5, .98 * V['m2prop'] * V['isp2'] * G0 / dt))


def desechable(s, inc, sur):
    az = rumbo_inicial(s.L['lat'], inc, sur); q = s.thr_prop(); x, P, mejor = None, [], None
    for _ in range(9):
        ini = [(2, .5, .5, 0.), (5, .4, .4, 0.), (9, .3, .3, 0.), (.7, .6, .6, 0.)] if x is None else [tuple(x)]
        x, e, c = s.multi(s.solve_exp, ini, az, q)
        A, D = [], []
        y = s.stage1(az, x[0], q, A); z = s.stage2(y, x[1], x[2], s.dm, D)
        i = elements(z[:3], z[3:6])[2]; P.append((az, i))
        if mejor is None or abs(i - inc) < abs(mejor[3] - inc): mejor = (A, D, c, i, az)
        if abs(i - inc) < .03: break
        # cerca de la inclinacion minima (= latitud) la relacion es muy curva: pasos cortos
        g = (P[-1][1] - P[-2][1]) / (P[-1][0] - P[-2][0]) if len(P) > 1 and P[-1][0] != P[-2][0] else (45 if sur else -45)
        az += max(-.12, min(.12, (inc - i) / (g or -45)))
    A, D, c, i, az = mejor
    return A, [], D, c, i, az


def barcaza(s, inc, sur):
    s.solve(verbose=False); q = s.sol; A, B, D = [], [], []
    y = s.stage1(q['az'], q['x1'][0], q['x1'][1], A); b = s.booster(y, q['x1'][2], B)
    z = s.stage2(y, q['x2'][0], q['x2'][1], q['x2'][2] * 1000, D)
    fallo = abs(s.downrange(s.T['land1'], b[:3]) - s.L['ship_km']) / 20
    r = norm(z[:3])
    fallo += abs(r - RE * (1 - math.sin(math.radians(s.ground(s.T['seco1'], z[:3])[0])) ** 2 / 298.257) - s.L['orbit']['ins_km'] * 1e3) / 1e4
    return A, B, D, fallo, elements(z[:3], z[3:6])[2], q['az']


def medido(s, inc, sur, base):
    """Cohete con la subida medida en vuelos reales (Falcon 9): giro y potencia fijos, solo se busca el rumbo."""
    V, T = s.V, s.T; az = rumbo_inicial(s.L['lat'], inc, sur); P = []; x2, V0 = (.5, .32, 0.), s.L['payload']
    if base: V.update(alfa=V['base']['alfa']); s.L['payload'] = V['base']['carga']
    giro = V['base']['giro'] if base else V['giro']
    M = V['base']['meta'] if base else V['meta']
    def apunta(az, giro):
        """Giro y morro para pasar por la altura y la velocidad de subida que llevan los vuelos reales."""
        fin = T['meco']
        def res(x):
            V['alfa'] = x[1]; T['meco'] = M['t']; y = s.stage1(az, x[0], V.get('pot', 1.)); T['meco'] = fin
            return [(alt(y[:3])/1e3-M['h'])/.5, (dot(vrel(y[:3], y[3:6]), up(y[:3]))-M['vz'])/10]
        o = least_squares(res, (giro, V['alfa']), x_scale=[.3, 2], diff_step=5e-3, bounds=([.05, -8], [8, 14]), max_nfev=12); V['alfa'] = float(o.x[1]); return float(o.x[0])
    for _ in range(7):
        giro = apunta(az, giro); y = s.stage1(az, giro, V.get('pot', 1.)); s.L['payload'] = V0
        c, x2 = min(((float(np.sum(np.square(e))), tuple(x)) for x, e in (s.solve2(y, k) for k in ([x2] if P else [x2, (.8, .8, 0.), (.3, .1, 0.)]))), key=lambda k: k[0])
        z = s.stage2(y, x2[0], x2[1], x2[2]*1000); i = elements(z[:3], z[3:6])[2]; P.append((az, i))
        if base: s.L['payload'] = V['base']['carga']
        if abs(i - inc) < .03: break
        g = (P[-1][1] - P[-2][1]) / (P[-1][0] - P[-2][0]) if len(P) > 1 and P[-1][0] != P[-2][0] else (50 if sur else -50)
        az += max(-.12, min(.12, (inc - i) / (g or 50)))
    A, B, D = [], [], []; y = s.stage1(az, giro, V.get('pot', 1.), A); s.L['payload'] = V0
    s.stage2(y, x2[0], x2[1], x2[2]*1000, D)
    if s.L.get('modo') == 'desechable': return A, [], D, c, i, az
    if base:                                                # horas publicadas -> horas reales de la vuelta
        k = V['base']['correccion_s']; m0 = T['meco']
        for n, d in (('bb0', 14), ('bb1', 68), ('entry0', 232)): T[n] = T.get(n, m0+d)+k[n]
        T['entry1'] = T['entry0']+V['base']['entrada_s']
    else:
        T['entry0'] = T.get('entry0', T['meco']+211); T['entry1'] = T['entry0']+V['entrada_s']
    T['land0'] = 1e9; b = (*y[:6], V['base']['m1sep'] if base else V['m1sep']); t = T['meco']
    if base: V['entry_thr'] = V['base']['entry_thr']
    if base:
        b = run(s.f_boost(0), t, T['bb0'], b, .5, B); u = up(b[:3]); w = vrel(b[:3], b[3:6]); vz = dot(w, u)
        hd = unit(tuple(w[k]-vz*u[k] for k in range(3))); b0 = b
        k = math.radians(V['base'].get('baja', 0)); hd = tuple(math.cos(k)*a1+math.sin(k)*a2 for a1, a2 in zip(hd, u))      # empuja tambien un poco hacia abajo
        def vuela(e, reg):
            f = s.f_boost(0, e, hd); T['land0'] = 1e9; q = b0
            for a1, a2 in ((T['bb0'], T['bb1']), (T['bb1'], T['entry0']), (T['entry0'], T['entry1'])): q = run(f, a1, a2, q, .5, reg)
            return s.aterriza(q, T['entry1'], reg)
        def falta(e):                                       # km que se queda corto (+) o se pasa (-) al volver
            q = vuela(e, []); la, lo, _ = s.ground(T['land1'], q[:3])
            return (math.radians(la-s.L['lat'])*math.cos(az)+math.radians(lo-s.L['lon'])*math.cos(math.radians(s.L['lat']))*math.sin(az))*6371
        lo, hi = .2, 1.8
        for _ in range(16): e = (lo+hi)/2; lo, hi = (e, hi) if falta(e) > 0 else (lo, e)
        vuela((lo+hi)/2, B)
    else:
        f = s.f_boost(0); b = run(f, t, T['entry0'], b, .5, B); b = run(f, T['entry0'], T['entry1'], b, .5, B); s.aterriza(b, T['entry1'], B)
    return A, B, D, c, i, az


def vuelta_a_base(s, inc, sur):
    az = rumbo_inicial(s.L['lat'], inc, sur); q = .99; s.T['bb0'] = s.T.get('bb0', s.T['meco'] + 12); s.T['bb1'] = s.T.get('bb1', s.T['meco'] + 62)
    P = []; x2 = (.7, .9, 0.)
    for _ in range(6):
        x, e, c = s.multi(s.solve_rtls, [(.3, 1., .9), (.1, .9, .9), (.6, 1.1, 1.5), (2., .9, .9)] if not P else [tuple(x)], az, q)
        A, B, D = [], [], []
        y = s.stage1(az, x[0], q, A); s.booster(y, x[2], B, x[1]); x2, e2 = s.solve2(y, x2)
        z = s.stage2(y, x2[0], x2[1], x2[2] * 1000, D); i = elements(z[:3], z[3:6])[2]; P.append((az, i))
        if abs(i - inc) < .03: break
        g = (P[-1][1] - P[-2][1]) / (P[-1][0] - P[-2][0]) if len(P) > 1 else (50 if sur else -50)
        az += max(-.12, min(.12, (inc - i) / g))
    return A, B, D, c + float(np.sum(np.square(e2))), i, az


def volar(ficha, vuelo, t_final=5700):
    """vuelo: lat, lon, payload, inc, sur, apo_km, ins_km, tiempos, modo (desechable|barcaza|base), ship_km"""
    V = dict(ficha); T = dict(vuelo['tiempos'])
    L = dict(lat=vuelo['lat'], lon=vuelo['lon'], alt=vuelo.get('alt', 50), payload=vuelo['payload'], south=vuelo['sur'], modo=vuelo['modo'], ship_km=vuelo.get('ship_km'),
             orbit=dict(inc=vuelo['inc'], apo_km=vuelo['apo_km'], peri_km=vuelo.get('peri_km', vuelo['apo_km']), ins_km=vuelo['ins_km']), timeline=T)
    if vuelo['modo'] == 'desechable' and 'giro' not in V: _ajusta_etapa2(V, T)
    s = Launch(V, L); s.dt = vuelo.get('dt', .5)
    A, B, D, fallo, inc, az = medido(s, vuelo['inc'], vuelo['sur'], vuelo['modo'] == 'base') if 'giro' in V else dict(desechable=desechable, barcaza=barcaza, base=vuelta_a_base)[vuelo['modo']](s, vuelo['inc'], vuelo['sur'])
    z = D[-1][1]; C = []; f = lambda t, y: (*y[3:6], *grav(y[:3])); t = T['seco1']; c = z[:6]
    if T.get('ses2') and T['ses2'] < t_final:
        # segundo encendido: lo justo para llegar a la altura final por el otro lado
        c = run(f, t, T['ses2'], c, 5, C); r, v = c[:3], c[3:6]; R = norm(r); a = (R + L['orbit']['peri_km'] * 1e3 + RE) / 2
        dv = max(0., math.sqrt(MU * (2 / R - 1 / a)) - norm(v)); k = unit(v); c = (*r, *(v[i] + dv * k[i] for i in range(3))); t = T['ses2']
    run(f, t, t_final, c, 5, C)
    return dict(sube=s.table(A), vuelve=s.table(B) if B else None, orbita=np.vstack([s.table(D), s.table(C)]), fallo=float(fallo), inc=float(inc), rumbo=math.degrees(az) % 360, tiempos=T)
