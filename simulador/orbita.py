"""A que orbita va y hacia donde sale. Si no se sabe con seguridad, lo dice: no se inventa.

Orden: datos a mano > inclinacion escrita en Space Devs > constelaciones conocidas > tipo de orbita > vuelos anteriores (aprender.py)
"""
import json
import os
import re
import aprender

STARLINK = {2: 70., 3: 97.6, 4: 53.2, 5: 43., 6: 43., 7: 53.05, 8: 53.05, 9: 53.05, 10: 53.16, 11: 53.05, 12: 43., 13: 97.6, 15: 70., 17: 97.6}
AL_NORTE = ('guiana', 'kourou', 'baikonur', 'vostochny', 'plesetsk', 'saxavord', 'and\u00f8ya', 'andoya', 'esrange', 'arctic')
AL_SUR = ('vandenberg', 'jiuquan', 'taiyuan', 'xichang', 'wenchang', 'haiyang', 'sriharikota', 'satish', 'alcantara', 'mahia', 'tanegashima', 'uchinoura', 'starbase', 'kii', 'naro', 'pacific spaceport')
with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'constelaciones.json'), encoding='utf-8') as f: CONST = json.load(f)


def hacia(inc, lat, b):
    """True si sale hacia el sur. Las polares, por donde hay mar o permiso; las demas, por la costumbre de cada base."""
    if inc > 60 and abs(inc-90) < 30: return not any(k in b for k in AL_NORTE)
    if any(k in b for k in ('cape', 'kennedy', 'wallops')): return inc < 45
    return any(k in b for k in AL_SUR)


def escrita(texto):
    """Inclinacion escrita en la descripcion de la mision: '53 degree inclination', 'inclination of 97.4 deg'."""
    t = (texto or '').lower(); g = re.search(r'(\d{1,3}(?:\.\d+)?)\s*[- ]?(?:\u00b0|deg(?:rees?)?)[- ]*(?:orbital )?inclin', t) or re.search(r'inclin\w*\s*(?:of|:|=|at)?\s*(?:about |around |~)?(\d{1,3}(?:\.\d+)?)\s*(?:\u00b0|deg)', t)
    return float(g.group(1)) if g and 0 <= float(g.group(1)) < 180 else None


def orbita(nombre, orbita_abrev, lat, base, texto='', cohete='', memoria=None):
    """-> dict(inc, sur, ins_km, apo_km, avisos) o (None, motivo)"""
    n, b, o = nombre.lower(), base.lower(), (orbita_abrev or '').upper(); todo = ' '.join((n+' '+(texto or '')).lower().split())
    av, ins, apo = [], 200., 300.
    polar_sur = not any(k in b for k in AL_NORTE); alta = o in ('GTO', 'GSTO', 'GEO', 'GSO') or o in ('TLI', 'HCO', 'L1', 'L2', 'LO') and any(k in b for k in ('cape', 'kennedy')); c = None if alta else next((c for c in CONST if re.search(c['busca'], todo) and c.get('base', '') in b), None); e = None if alta else escrita(texto)
    g = re.search(r'starlink group (\d+)', n); inc = STARLINK.get(int(g.group(1))) if g else None
    if e is not None and not g: inc, sur = e, hacia(e, lat, b); av.append('inclinacion escrita en Space Devs')
    elif g and inc is not None and 'starship' not in n:
        ins, apo = 138., 280.
        sur = polar_sur if inc > 60 else 'vandenberg' in b
        if inc < 45 and 'vandenberg' not in b:
            sur = True; av.append('salida hacia el sureste supuesta')
    elif re.search(r'\b(crew-\d|crs|cygnus|progress ms|soyuz ms|axiom|ax-\d|starliner|dream chaser|htv)', n):
        inc, sur = 51.64, False
    elif re.search(r'shenzhou|tianzhou|mengzhou', n): inc, sur = 41.5, False
    elif re.search(r'amazon leo|kuiper', n): inc, sur, ins, apo = 51.9, False, 200., 465.
    elif re.search(r'satnet|guowang', n):
        # Larga Marcha 12 y 8A -> 50 grados; 5B y 6A -> 86,5 (asi han ido los grupos anteriores)
        inc = 50. if re.search(r'long march (12|8)', n) else 86.5
        sur = True; av.append('inclinacion de los grupos anteriores')
    elif re.search(r'geely|geesat', n): inc, sur, apo = 50., True, 600.; av.append('inclinacion de los grupos anteriores')
    elif 'oneweb' in n: inc, sur = 87.9, polar_sur
    elif c: inc = c['inc']; sur = hacia(inc, lat, b); apo = 500. if inc > 60 else 300.; av.append('inclinacion de los vuelos anteriores de esta constelacion')
    elif o == 'SSO' or re.search(r'sun.?synch', todo): inc, sur, apo = 97.6, polar_sur, 500.
    elif alta:
        inc, sur, ins, apo = max(abs(lat) + .05, 5.5), False, 185., 230.
        av.append('solo hasta la orbita de espera')
    else:
        inc, por = aprender.predecir(memoria, cohete, nombre.split('|')[-1].strip(), base, o) if memoria else (None, None)
        if inc is not None: sur = hacia(inc, lat, b); apo = 500. if inc > 60 else 300.; av.append(por)
        elif o == 'PO': inc, sur, apo = 90., polar_sur, 500.; av.append('inclinacion polar supuesta')
        else: return None, 'no se sabe la inclinacion de la orbita'
    if o == 'MEO' or o == 'ELLIPTICAL': ins, apo = 190., 250.; av.append('solo hasta la orbita de espera')
    if min(inc, 180 - inc) < abs(lat)+.05: inc = abs(lat) + .05 if inc < 90 else 179.95-abs(lat)      # desde una base no se puede ir a menos que su latitud
    return dict(inc=inc, sur=sur, ins_km=ins, apo_km=apo, avisos=av), ''
