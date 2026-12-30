"""Cohetes sin vuelo propio en las plantillas: fisica de su ficha + forma de subida de cohetes parecidos.

  altura:    la media de los vuelos conocidos mas parecidos (medidos o del DLR), estirada a los tiempos y a la orbita de este cohete
  velocidad: la que dan su empuje y su peso, segundo a segundo, despues de pagar lo que cuesta subir a esa altura

Se supone una carga normal y la diferencia se reparte para llegar justo a la velocidad de la orbita. Por eso siempre
encuentra solucion y no salen subidas absurdas. El resultado tiene el mismo formato que una plantilla.

Ficha: etapas = lista de {prop, seca, F (vacio), Fsl (nivel del mar), isp, pausa (s antes de encender), t (s, si se conoce)}
       aceleradores = {n, prop, seca, F, Fsl, isp, t, suelta}; ini = s en que enciende la primera etapa si no es en el suelo
Pesos en toneladas y empujes en kN.
"""
import math
import numpy as np
from scipy.interpolate import PchipInterpolator, UnivariateSpline
from motor import MU, RE, WE, G0, atm, cd_asc

R0 = RE/1e3


def horario(F, T=None):
    """Encendido y apagado de cada etapa. Si hay cronologia publicada y es coherente, manda ella."""
    T = T or {}; h = []; t = F.get('ini', 0.); N = len(F['etapas'])
    for i, e in enumerate(F['etapas']):
        if i: t += e.get('pausa', 3.)
        d = e.get('t') or e['prop']*e['isp']*G0/e['F']
        if i == 0 and .75 < (T.get('meco', 0)-t)/d < 1.35: d = T['meco']-t
        if i == 1:
            if h[0][1] < T.get('ses1', 0) < h[0][1]+30: t = T['ses1']
            if N == 2 and .6 < (T.get('seco1', 0)-t)/d < 1.4: d = T['seco1']-t
        h.append((t, t+d)); t += d
    return h


def sucesos(F, h):
    E = {'e1': h[0][1]}
    if F.get('aceleradores'): E['srb'] = F['aceleradores']['suelta']
    for i, (a, b) in enumerate(h[1:], 2): E[f'i{i}'], E[f'e{i}'] = a, b
    return E


def _cerca(M, E, fin, hf, srb):
    a = M['etapas']; f = M['p'][-1]; e1 = E.get('e1')
    return 3*abs(math.log(a['e1']/e1))+2*abs(math.log(f[0]/fin))+abs(math.log(f[3]/hf))+.6*(('srb' in a) != srb)-(.3 if M.get('medido') else 0)


def altura(E, hf, srb, P, n=3, alturas=None, solido=False):
    """Curva de altura (t, km): media pesada de los vuelos mas parecidos, sin repetir cohete."""
    if alturas or solido:                   # combustible solido: arranca mucho mas rapido y ningun vuelo conocido se le parece; se usan los puntos de paso normales
        fin = max(E.values()); q = [[0, 0], [E['e1']*.45, 30*(E['e1']*.45/65)**1.9]] if not alturas else [[0, 0], [30, 2.], [60, 9.]]
        q += alturas or [[E['e1'], 30*(E['e1']/65)**1.7]]+([[E['e2'], min(.75*hf, 30*(E['e1']/65)**1.7+1.05*(E['e2']-E['e1']))]] if 'e3' in E else [])+([[E['e3'], .5*hf], [(E['e3']+E['i4'])/2, .85*hf]] if 'i4' in E else [])
        q = [x for x in q if x[0] < fin-30]+[[fin, hf]]; g = np.arange(0., fin+.1, 2.); return g, PchipInterpolator(*zip(*q))(g), ['puntos de paso']
    fin = max(E.values()); c = sorted(((max(.05, _cerca(M, E, fin, hf, srb)+.35), i, M) for i, M in enumerate(P) if 'e2' in M['etapas']), key=lambda k: k[0]); vis, H, W, nom = set(), [], [], []; g = np.arange(0., fin+.1, 2.)
    for d, _, M in c:
        if M['cohete'] in vis: continue
        vis.add(M['cohete']); p = np.array(M['p'], float); a, b = [0.], [0.]
        for k in ('srb', 'e1', 'i2', 'e2', 'i3', 'e3'):
            if k in M['etapas'] and k in E and M['etapas'][k] > a[-1]+1 and E[k] > b[-1]+1: a.append(M['etapas'][k]); b.append(E[k])
        a[-1], b[-1] = p[-1, 0], fin; x = np.interp(g, np.interp(p[:, 0], a, b), p[:, 3]); q = np.interp(g, [0, E['e1']*.6, fin], [0, 0, 1])
        H.append(x*(1+(hf/p[-1, 3]-1)*q)); W.append(1/d**2); nom.append(M['cohete'])
        if len(H) == n: break
    return g, np.average(H, 0, W), nom


def perfil(F, v, P, ex=()):
    """-> plantilla {p, etapas, inc, lat, rumbo, peri, apo, ...} para volar_plantilla. v: lat, inc, sur, tiempos, ins_km, apo_km"""
    P = [M for M in P if M['cohete'] not in ex]; H = horario(F, v.get('tiempos')); E = sucesos(F, H); hf = v['ins_km']; B = F.get('aceleradores'); fin = H[-1][1]; g, h, de = altura(E, hf, bool(B), P, 3, F.get('alturas'), F.get('solido'))
    s = UnivariateSpline(g, h, s=len(g)*.25, k=4); h = np.maximum(0, s(g)-s(0)*np.exp(-g/20)); vz = np.gradient(h, g)*1e3; az = np.gradient(vz, g); vz[-1] = 0 if v['apo_km'] < hf+1 else vz[-1]
    c = math.cos(math.radians(v['inc']))/math.cos(math.radians(v['lat'])); c = max(-1., min(1., c)); gira = WE*RE*math.cos(math.radians(v['lat']))*c      # ayuda (o estorbo) del giro de la Tierra
    Ro = RE+hf*1e3; meta = math.sqrt(max(1., MU*(2/Ro-2/(2*RE+(hf+max(hf, v['apo_km']))*1e3))-vz[-1]**2)); area = math.pi/4*F['diametro']**2*1.15; et = F['etapas']; tc = (v.get('tiempos') or {}).get('fairing') or F.get('t_cofia') or float(np.interp(110, h[:int(np.argmax(h))+1], g[:int(np.argmax(h))+1]))
    k_ = (lambda t: (B.get('k0', 1.)+(B.get('k1', 1.)-B.get('k0', 1.))*t/B['t'])/((B.get('k0', 1.)+B.get('k1', 1.))/2)) if B else None

    def sube(car):
        m = sum(e['prop']+e['seca'] for e in et)*1e3+F['cofia']*1e3+car+(B['n']*(B['prop']+B['seca'])*1e3 if B else 0); U = []; dt = 2.; cof = False; srb = not B; sueltas = 0; w = 0.
        for t, hh, z, a in zip(g, h, vz, az):
            U.append(w); rho, p, son = atm(hh*1e3); T = md = 0.
            for e, (i, j) in zip(et, H):
                x = max(0., min(t+dt, j)-max(t, i))/dt; q = e['prop']*1e3*x/(j-i); md += q; T += q*e['isp']*G0*(1-(1-e.get('Fsl', e['F'])/e['F'])*p/101325)
            if B and t < B['t']: q = k_(t)*B['n']*B['prop']*1e3/B['t']; md += q; T += q*B['isp']*G0*(1-(1-B.get('Fsl', B['F'])/B['F'])*p/101325)
            R = RE+hh*1e3; vt = math.hypot(w, z); D = .5*rho*vt*vt*cd_asc(vt/son)*(area+(B['n']*B.get('area', 3.) if B and not srb else 0)); ui = w+gira
            N = a+MU/R**2-ui*ui/R; X = T/m; f = z/vt if vt > 1 else 1.; X_ = X*X-(N+D/m*f)**2
            w = max(0., w+dt*((math.sqrt(X_) if X_ > 0 else 0.)-(D/m*w/vt if vt > 1 else 0)-(w*z/R))); m -= md*dt
            if not srb and t+dt >= B['suelta']: m -= B['n']*B['seca']*1e3; srb = True
            if not cof and t >= tc: m -= F['cofia']*1e3; cof = True
            while sueltas < len(et)-1 and t+dt >= H[sueltas][1]: m -= et[sueltas]['seca']*1e3; sueltas += 1
        return np.array(U), w+gira
    U, uf = sube(F['carga']*650.); falta = (meta-gira)/max(1., U[-1])
    U = U*(1+(falta-1)*(g/g[-1])**.5)      # carga normal (dos tercios del maximo) y se cuadra con la velocidad de la orbita
    d = np.degrees(np.concatenate([[0], np.cumsum((U[1:]+U[:-1])/2*np.diff(g)/(RE+h[1:]*1e3))])); V = np.hypot(U, vz)*3.6; j = np.unique(np.concatenate([np.arange(0, len(g), 4), [len(g)-1]]))
    return dict(vuelo='guiado', cofia=tc if F['cofia'] else None, sin_cofia=not F['cofia'], cohete=F['nombre'], inc=v['inc'], lat=v['lat'], rumbo=90., peri=hf if v['apo_km'] >= hf else v['apo_km'], apo=max(hf, v['apo_km']), etapas=E, de=de, ajuste=round(float(falta), 3),
                p=[[round(float(g[i]), 1), round(float(d[i]), 4), 0., round(float(h[i]), 2), round(float(V[i]))] for i in j])


def ficha_minima(masa_t, empuje_kn, carga_leo_kg, etapas, diametro):
    """Cohete que no esta en cohetes.json: ficha con proporciones normales a partir del peso o del empuje. -> (ficha, motivo)"""
    M, F = masa_t or 0, empuje_kn or 0
    if not M and not F: return None, 'no hay ni peso ni empuje'
    if etapas is not None and etapas < 2: return None, 'cohete de una sola etapa'
    if M and F and not 1.05 < F/(M*G0) < 2.6: F = 0
    M = M or F/(1.35*G0); F = min(F or 1.35*G0*M, 1.45*G0*M); car = (carga_leo_kg or 25*M)/1e3; s = .18*M; p = M-s-.65*car-.006*M
    return dict(nombre='automatica', diametro=diametro or .62*M**(1/3), cofia=.006*M, carga=car, etapas=[dict(prop=.93*p, seca=.07*p, F=1.1*F, Fsl=F, isp=305.), dict(prop=.9*s, seca=.1*s, F=.72*G0*(s+car), isp=335., pausa=4.)]), ''
