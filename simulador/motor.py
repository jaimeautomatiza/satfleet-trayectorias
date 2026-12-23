"""Simulador generico de ascenso de dos etapas (prototipo SatFleet).

Entrada: ficha del cohete + datos del lanzamiento (base, cronologia, barcaza, orbita).
Incognitas que se resuelven solas para que TODO encaje con esos datos:
  etapa 1: giro inicial, potencia media, potencia de la quema de aterrizaje
           -> caer a la distancia de la barcaza, a altura 0, a velocidad 0, a la hora publicada
  etapa 2: masa de carga equivalente y ley de cabeceo (2 numeros)
           -> llegar a la orbita de insercion justo en el SECO-1 publicado
  rumbo:   el que da la inclinacion pedida
"""
import math
import numpy as np
from scipy.optimize import least_squares, brentq

MU, RE, J2, WE, G0 = 398600.4418e9, 6378137.0, 1.08262668e-3, 7.2921159e-5, 9.80665
E2 = 0.00669437999014

# ---------- atmosfera US76 hasta 86 km, exponencial despues ----------
_L = [(0, 288.15, -.0065), (11e3, 216.65, 0), (20e3, 216.65, .001), (32e3, 228.65, .0028),
      (47e3, 270.65, 0), (51e3, 270.65, -.0028), (71e3, 214.65, -.002), (86e3, 186.9, 0)]
_P = [101325.0]
for (h0, T0, L), (h1, _, _) in zip(_L, _L[1:]):
    _P.append(_P[-1] * (((T0 + L * (h1 - h0)) / T0) ** (-G0 / (287.053 * L)) if L else math.exp(-G0 * (h1 - h0) / (287.053 * T0))))


def atm(h):
    h = max(h, 0.0)
    if h > 86e3:
        return 6.9e-6 * math.exp(-(h - 86e3) / 6200), 0.37 * math.exp(-(h - 86e3) / 6200), 275.0
    for i in range(len(_L) - 1, -1, -1):
        if h >= _L[i][0]:
            h0, T0, L = _L[i]
            T = T0 + L * (h - h0)
            p = _P[i] * ((T / T0) ** (-G0 / (287.053 * L)) if L else math.exp(-G0 * (h - h0) / (287.053 * T0)))
            return p / (287.053 * T), p, math.sqrt(1.4 * 287.053 * T)


def dot(a, b): return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
def norm(a): return math.sqrt(dot(a, a))
def unit(a):
    n = norm(a) or 1.0
    return (a[0]/n, a[1]/n, a[2]/n)
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def geo2ecef(lat, lon, h):
    la, lo = math.radians(lat), math.radians(lon)
    N = RE / math.sqrt(1 - E2 * math.sin(la)**2)
    return ((N+h)*math.cos(la)*math.cos(lo), (N+h)*math.cos(la)*math.sin(lo), (N*(1-E2)+h)*math.sin(la))


def ecef2geo(r):
    x, y, z = r
    p = math.hypot(x, y)
    la = math.atan2(z, p * (1 - E2))
    for _ in range(4):
        N = RE / math.sqrt(1 - E2 * math.sin(la)**2)
        la = math.atan2(z + E2 * N * math.sin(la), p)
    N = RE / math.sqrt(1 - E2 * math.sin(la)**2)
    h = p/math.cos(la) - N if abs(la) < 1.3 else z/math.sin(la) - N*(1-E2)
    return math.degrees(la), math.degrees(math.atan2(y, x)), h


def alt(r):  # altura rapida (elipsoide), buena a pocos metros
    R = norm(r); s = r[2]/R
    return R - RE * math.sqrt((1-E2)/(1-E2*(1-s*s)))


def up(r):
    la, lo, _ = ecef2geo(r)
    la, lo = math.radians(la), math.radians(lo)
    return (math.cos(la)*math.cos(lo), math.cos(la)*math.sin(lo), math.sin(la))


def grav(r):
    R = norm(r); k = -MU/R**3; q = 1.5*J2*(RE/R)**2; z2 = 5*r[2]*r[2]/(R*R)
    return (k*r[0]*(1-q*(z2-1)), k*r[1]*(1-q*(z2-1)), k*r[2]*(1-q*(z2-3)))


def vrel(r, v): return (v[0]+WE*r[1], v[1]-WE*r[0], v[2])


def cd_asc(M):
    return float(np.interp(M, [0, .8, 1.1, 1.5, 2.5, 5], [.30, .32, .50, .42, .30, .22]))


def cd_baja(M, alto=1.):
    """El propulsor cayendo de cola: el aire frena mas cerca de la velocidad del sonido."""
    return float(np.interp(M, [0, .7, 1., 1.5, 2.5, 4.2, 6], [.75, .85, 1.2, 1.25, 1.1, alto, alto]))


def step(f, t, y, dt):
    def add(a, b, s): return tuple(p + s*q for p, q in zip(a, b))
    k1 = f(t, y); k2 = f(t+dt/2, add(y, k1, dt/2)); k3 = f(t+dt/2, add(y, k2, dt/2)); k4 = f(t+dt, add(y, k3, dt))
    return tuple(a + dt/6*(p+2*q+2*r_+s) for a, p, q, r_, s in zip(y, k1, k2, k3, k4))


def run(f, t0, t1, y, dt=0.5, log=None):
    n = max(1, int(math.ceil((t1-t0)/dt - 1e-9))); h = (t1-t0)/n
    for i in range(n):
        if log is not None: log.append((t0+i*h, y))
        y = step(f, t0+i*h, y, h)
    if log is not None: log.append((t1, y))
    return y


def elements(r, v):
    R, V = norm(r), norm(v); a = 1/(2/R - V*V/MU)
    H = cross(r, v); e = math.sqrt(max(0, 1 - dot(H, H)/(MU*a)))
    return a, e, math.degrees(math.acos(H[2]/norm(H))), a*(1+e)-RE, a*(1-e)-RE


class Launch:
    def __init__(s, V, L):
        s.V, s.L = V, L; s.T = L['timeline']; s.dt = 0.5

    # ---- etapa 1 ----
    def f1(s, az, kick, thr):
        V, T = s.V, s.T
        def f(t, y):
            r, v, m = y[:3], y[3:6], y[6]
            h = alt(r); rho, p, c = atm(h); vr = vrel(r, v); sp = norm(vr)
            u = up(r)
            if t < V['t_vert'] or sp < 1:
                d = u
            elif t < V['t_vert'] + V['t_kick']:
                e = unit((-r[1], r[0], 0)); n = cross(u, e)
                k = math.radians(kick) * min(1, (t-V['t_vert'])/(V['t_kick']*.5))
                hz = tuple(math.sin(az)*a + math.cos(az)*b for a, b in zip(e, n))
                d = tuple(math.cos(k)*a + math.sin(k)*b for a, b in zip(u, hz))
            else:
                e = unit((-r[1], r[0], 0)); n = cross(u, e); vu = dot(vr, u); ve = dot(vr, e); vn = dot(vr, n)
                fw = ve*math.sin(az)+vn*math.cos(az); lt = ve*math.cos(az)-vn*math.sin(az)
                g_ = math.atan2(vu, fw) + math.radians(V.get('alfa', 0))*min(1, max(0, (t-80)/20)); c_ = max(-.05, min(.05, -.004*lt))
                hz = tuple((math.sin(az)+c_*math.cos(az))*a + (math.cos(az)-c_*math.sin(az))*b for a, b in zip(e, n))
                d = unit(tuple(math.cos(g_)*a + math.sin(g_)*b for a, b in zip(hz, u)))
            q = thr * (V['bucket'] if T['maxq']-V['bucket_w'] < t < T['maxq']-V.get('b_off',-5) else 1) * min(1, V.get('p0', 1)+(1-V.get('p0', 1))*t/25) * (1 - V.get('afloja', 0)*max(0, t-V.get('afloja_t', 0))/100)
            F = q*(V['F1vac'] - (V['F1vac']-V['F1sl'])*p/101325)
            md = q*V['F1vac']/(V['isp1vac']*G0)
            if F/m > V['gmax']*G0:
                k = V['gmax']*G0*m/F; F *= k; md *= k
            B = V.get('srb')
            if B and t < B['burn']:
                k = B['n']*(B['k0']+(B['k1']-B['k0'])*t/B['burn'])   # empuje que decae
                F += k*(B['Fvac']-B['Ae']*p); md += k*B['Fvac']/(B['isp']*G0)
            D = .5*rho*sp*sp*cd_asc(sp/c)*V.get('cd', 1)*(V['Aref']+(B['A'] if B and t < T['srb'] else 0))
            g = grav(r); vh = unit(vr) if sp > 1 else (0, 0, 0)
            return (*v, *(g[i] + (F*d[i] - D*vh[i])/m for i in range(3)), -md)
        return f

    def f_boost(s, land, bb=0, hd=None):
        V, T = s.V, s.T
        def f(t, y):
            r, v, m = y[:3], y[3:6], y[6]
            h = alt(r); rho, p, c = atm(h); vr = vrel(r, v); sp = norm(vr); vh = unit(vr)
            F = 0
            if bb and T['bb0'] < t < T['bb1']:
                g = grav(r); a = bb*3*V['F1eng']*1.08/m
                return (*v, *(g[i] - a*hd[i] for i in range(3)), -a*m/(V['isp1vac']*G0))
            if T['entry0'] < t < T['entry1']: F = 3*V['F1eng']*V['entry_thr']
            elif t > T['land0']: F = land*V['F1eng']
            D = .5*rho*sp*sp*V['CdA_b']*(cd_baja(sp/c, V['cd_baja']) if V.get('cd_baja') else 1)
            a = (F*1.0 + (D if F == 0 or t > T['land0'] else V.get('fr', .3)*D))/m   # con el motor de cara, el aire frena menos
            g = grav(r)
            return (*v, *(g[i] - a*vh[i] for i in range(3)), -F/(V['isp1sl']*G0))
        return f

    def y0(s):
        L = s.L; r = geo2ecef(L['lat'], L['lon'], L.get('alt', 100))
        V = s.V; B = V.get('srb'); m = (V.get('m0') or V['m1dry']+V['m1prop']+V['m2dry']+V['m2prop']+V['fairing'])+L['payload']+(B['n']*B['m0'] if B else 0)
        return (*r, -WE*r[1], WE*r[0], 0.0, m)

    def stage1(s, az, kick, thr, log=None):
        # ECI == ECEF en t=0
        f = s.f1(az, kick, thr); B = s.V.get('srb'); y = s.y0(); t = 0; cuts = []
        if B: cuts.append((s.T['srb'], None))
        if s.T['fairing'] < s.T['meco']: cuts.append((s.T['fairing'], s.V['fairing']))
        for tc, dm in sorted(cuts):
            y = run(f, t, tc, y, s.dt, log); t = tc
            # al soltar los aceleradores se va lo que les quede de masa
            y = (*y[:6], y[6]-(dm if dm else B['n']*B['mdry']))
        return run(f, t, s.T['meco'], y, s.dt, log)

    def booster(s, y, land, log=None, bb=0):
        V = s.V; m = y[6] - (V['m2dry']+V['m2prop']+V['fairing']+s.L['payload'])
        y = (*y[:6], m); hd = None; seq = [(s.T['meco'], s.T['entry0'])]
        if bb:
            y = run(s.f_boost(land), s.T['meco'], s.T['bb0'], y, s.dt, log); u = up(y[:3]); w = vrel(y[:3], y[3:6]); vz = dot(w, u)
            hd = unit(tuple(w[i]-vz*u[i] for i in range(3))); seq = [(s.T['bb0'], s.T['bb1']), (s.T['bb1'], s.T['entry0'])]
        f = s.f_boost(land, bb, hd)
        for a, b in seq+[ (s.T['entry0'], s.T['entry1']), (s.T['entry1'], s.T['land0']), (s.T['land0'], s.T['land1'])]:
            y = run(f, a, b, y, s.dt if a < s.T['land0'] else .25, log)
        return y

    def aterriza(s, y, t, log):
        """Desde el final de la quema de entrada: busca cuando encender para posarse a velocidad cero."""
        V, T = s.V, s.T; P = [(t, y)]; f = s.f_boost(V['aterriza']); T['land0'] = 1e9
        while alt(P[-1][1][:3]) > 0 and P[-1][0] < t+400: P.append((P[-1][0]+.5, step(f, P[-1][0], P[-1][1], .5)))
        def fin(a, reg=None):
            i = min(len(P)-1, max(0, int((a-t)/.5))); T['land0'] = 0; q, w = P[i]
            while dot(vrel(w[:3], w[3:6]), up(w[:3])) < -1 and q < a+90:
                w = step(f, q, w, .25); q += .25
                if reg is not None: reg.append((q, w))
            return q, w
        lo, hi = t, P[-1][0]
        for _ in range(18):
            a = (lo+hi)/2; lo, hi = (a, hi) if alt(fin(a)[1][:3]) > 0 else (lo, a)
        reg = []; q, w = fin(lo, reg); log += [k for k in P[1:] if k[0] <= lo]+reg; T['land0'], T['land1'] = lo, q
        return w

    def ground(s, t, r):
        a = -WE*t; c, k = math.cos(a), math.sin(a)
        return ecef2geo((c*r[0]-k*r[1], k*r[0]+c*r[1], r[2]))

    def downrange(s, t, r):
        la, lo, _ = s.ground(t, r)
        p, q = math.radians(s.L['lat']), math.radians(la); d = math.radians(lo-s.L['lon'])
        x = math.sin(p)*math.sin(q)+math.cos(p)*math.cos(q)*math.cos(d)
        return 6371*math.acos(max(-1, min(1, x)))

    def solve1(s, az, x0=(3.0, .92, .9)):
        def res(x):
            y = s.stage1(az, x[0], x[1]); b = s.booster(y, x[2])
            t = s.T['land1']
            return [(s.downrange(t, b[:3])-s.L['ship_km'])/5, (alt(b[:3]))/1500, dot(vrel(b[:3], b[3:6]), up(b[:3]))/60]
        o = least_squares(res, x0, x_scale=[1, .05, .2], diff_step=1e-3, bounds=([.2, .6, .05], [15, 1.05, 3.2]))
        return o.x, o.fun

    def thr_prop(s):
        """Potencia media para que la etapa 1 gaste justo su combustible al apagado publicado."""
        V = s.V; f = V['m1prop']/(V['F1vac']/(V['isp1vac']*G0)); t = s.T['meco']-(1-V['bucket'])*(V['bucket_w']+V.get('b_off', -5)*-1); lo, hi = .5, 1.05
        for _ in range(14):
            q = (lo+hi)/2; y = s.stage1(.7, 2., q); B = V.get('srb')
            m = y[6]-(V['m2dry']+V['m2prop']+s.L['payload']+(V['fairing'] if s.T['fairing'] > s.T['meco'] else 0))-V['m1dry']
            lo, hi = (q, hi) if m > 0 else (lo, q)
        return (lo+hi)/2

    def multi(s, fn, starts, *a):
        """Prueba varios arranques y se queda con el mejor: evita soluciones absurdas."""
        best = None
        for x0 in starts:
            q = fn(*a, x0)
            if best is None or q[2] < best[2]: best = q
            if best[2] < .05: break
        return best

    def solve_rtls(s, az, thr=.99, x0=(2., .9, .9)):
        P = geo2ecef(s.L['lat'], s.L['lon'], 0)
        def res(x):
            y = s.stage1(az, x[0], thr); hz = s.ground(s.T['meco'], y[:3]); b = s.booster(y, x[2], None, x[1]); t = s.T['land1']; g = s.ground(t, b[:3])
            fwd = (math.radians(g[0]-s.L['lat'])*math.cos(az)+math.radians(g[1]-s.L['lon'])*math.cos(math.radians(s.L['lat']))*math.sin(az))*6371
            return [fwd/5, alt(b[:3])/1500, dot(vrel(b[:3], b[3:6]), up(b[:3]))/60]
        o = least_squares(res, x0, x_scale=[1, .1, .2], diff_step=2e-3, bounds=([.01, .3, .05], [15, 1.4, 3.2])); return o.x, o.fun, float(np.sum(o.fun**2))

    def solve_exp(s, az, thr=1.0, x0=(2., .5, .4, 0.)):
        """Cohete desechable: giro inicial, cabeceo y masa equivalente (la carga real casi nunca se publica)."""
        O = s.L['orbit']; ra = O['apo_km']*1e3+RE; k = .15*s.L['payload']
        def res(x):
            y = s.stage1(az, x[0], thr); z = s.stage2(y, x[1], x[2], x[3]*k); r, v = z[:3], z[3:6]; R = norm(r)
            return [(alt(r)-O['ins_km']*1e3)/1000, dot(v, up(r))/10, (norm(v)-math.sqrt(2*MU*(1/R-1/(R+ra))))/10, x[3]*s.V.get('dm_w', .05)]+([(alt(y[:3])/1e3-s.V['h_meco'])/6] if 'h_meco' in s.V else [])
        o = least_squares(res, x0, x_scale=[1, .1, .1, .5], diff_step=2e-3, bounds=([.05, -2, -3, -5], [20, 4, 6, 5])); s.dm = o.x[3]*k
        return o.x, o.fun, float(np.sum(o.fun[:3]**2))

    # ---- etapa 2 ----
    def f2(s, a, b):
        V, T = s.V, s.T
        def f(t, y):
            r, v, m = y[:3], y[3:6], y[6]; u = up(r)
            w = vrel(r, v); vz = dot(w, u); hz = unit(tuple(w[i]-vz*u[i] for i in range(3)))
            th = math.atan(a - b*(t-T['ses1'])/300)
            F = min(V['F2'], V.get('gmax2', 99)*G0*m) if t >= T['ses1'] else 0      # al final afloja para no pasarse de aceleracion
            g = grav(r); vr = vrel(r, v); sp = norm(vr); rho = atm(alt(r))[0]; D = .5*rho*sp*.6*V['Aref']
            return (*v, *(g[i] + F*(math.cos(th)*hz[i]+math.sin(th)*u[i])/m - D*vr[i]/m for i in range(3)), -F/(V['isp2']*G0))
        return f

    def stage2(s, y, a, b, dm, log=None):
        V, T = s.V, s.T; f = s.f2(a, b)
        y = (*y[:6], V['m2dry']+V['m2prop']+V['fairing']+s.L['payload']+dm)
        y = run(f, T['meco'], T['ses1'], y, 1, log)
        if T['fairing'] < T['meco']: return run(f, T['ses1'], T['seco1'], (*y[:6], y[6]-V['fairing']), 1, log)
        y = run(f, T['ses1'], T['fairing'], y, 1, log)
        y = (*y[:6], y[6]-V['fairing']); return run(f, T['fairing'], T['seco1'], y, 1, log)

    def solve2(s, y, x0=(.7, .9, 0.)):
        O = s.L['orbit']; ra, rp = O['apo_km']*1e3+RE, O['ins_km']*1e3
        def res(x):
            z = s.stage2(y, x[0], x[1], x[2]*1000); r, v = z[:3], z[3:6]; R = norm(r)
            vt = math.sqrt(2*MU*(1/R - 1/(R+ra)))
            return [(alt(r)-rp)/500, dot(v, up(r))/10, (norm(v)-vt)/10]
        o = least_squares(res, x0, x_scale=[.1, .1, 1], diff_step=1e-3)
        return o.x, o.fun

    def solve(s, verbose=True):
        south = s.L['south']; inc = s.L['orbit']['inc']; la = math.radians(s.L['lat'])
        b = math.asin(math.cos(math.radians(inc))/math.cos(la)); az = math.pi-b if south else b
        x1, x2, prev = (3., .92, .9), (.7, .9, 0.), None
        for it in range(8):
            x1, e1 = s.solve1(az, x1); y = s.stage1(az, x1[0], x1[1]); x2, e2 = s.solve2(y, x2)
            z = s.stage2(y, x2[0], x2[1], x2[2]*1000); i = elements(z[:3], z[3:6])[2]
            if verbose: print(f'  it{it} az={math.degrees(az):.2f} kick={x1[0]:.2f} pot={x1[1]:.3f} aterr={x1[2]:.2f} e1={np.round(e1,3)} | a={x2[0]:.3f} b={x2[1]:.3f} dm={x2[2]:.2f}t e2={np.round(e2,3)} inc={i:.3f}')
            s.sol = dict(az=az, x1=x1, x2=x2)
            if abs(i-inc) < .005: break
            k = (i-prev[1])/(az-prev[0]) if prev else (57.3 if south else -57.3)
            prev = (az, i); az += (inc-i)/k          # secante
        return s.sol

    def full(s, t_end=5400):
        q = s.sol; T = s.T; L1, LB, L2 = [], [], []
        y = s.stage1(q['az'], q['x1'][0], q['x1'][1], L1); s.booster(y, q['x1'][2], LB)
        z = s.stage2(y, q['x2'][0], q['x2'][1], q['x2'][2]*1000, L2)
        s.orb1 = elements(z[:3], z[3:6])
        coast = lambda t, y: (*y[3:6], *grav(y[:3]))
        c = run(coast, T['seco1'], T['ses2'], z[:6], 5, L2)
        r, v = c[:3], c[3:6]; R = norm(r); rp = s.L['orbit']['peri_km']*1e3+RE
        a = (R+max(rp, 0))/2; dv = math.sqrt(MU*(2/R-1/a)) - norm(v); s.dv2 = dv
        k = unit(v); c = (*r, *(v[i]+dv*k[i] for i in range(3)))
        s.orb2 = elements(c[:3], c[3:6]); run(coast, T['seco2'], t_end, c, 5, L2)
        return L1, LB, L2

    def table(s, log):
        o = []
        for t, y in log:
            la, lo, h = s.ground(t, y[:3]); o.append((t, la, lo, h/1000, norm(vrel(y[:3], y[3:6]))*3.6, s.downrange(t, y[:3])))
        return np.array(o)


