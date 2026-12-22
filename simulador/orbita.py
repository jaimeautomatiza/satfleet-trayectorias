"""A que orbita va y hacia donde sale. Si no se sabe con seguridad, lo dice: no se inventa."""
import re

STARLINK = {2: 70., 3: 97.6, 4: 53.2, 5: 43., 6: 43., 7: 53.05, 8: 53.05, 9: 53.05, 10: 53.16, 11: 53.05, 12: 43., 15: 70., 17: 97.6}
AL_NORTE = ('guiana', 'kourou', 'baikonur', 'vostochny', 'plesetsk', 'saxavord', 'and\u00f8ya', 'andoya', 'esrange')


def orbita(nombre, orbita_abrev, lat, base):
    """-> dict(inc, sur, ins_km, apo_km, avisos) o (None, motivo)"""
    n, b, o = nombre.lower(), base.lower(), (orbita_abrev or '').upper()
    av, ins, apo = [], 200., 300.
    polar_sur = not any(k in b for k in AL_NORTE)
    g = re.search(r'starlink group (\d+)', n)
    if g:
        inc = STARLINK.get(int(g.group(1)))
        if inc is None: return None, f'no se la inclinacion del grupo {g.group(1)} de Starlink'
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
    elif o == 'SSO': inc, sur, apo = 97.6, polar_sur, 500.
    elif o == 'PO': inc, sur, apo = 90., polar_sur, 500.; av.append('inclinacion polar supuesta')
    elif o in ('GTO', 'GSTO', 'GEO', 'GSO'):
        inc, sur, ins, apo = max(abs(lat) + .05, 5.5), False, 185., 230.
        av.append('solo hasta la orbita de espera')
    else: return None, 'no se sabe la inclinacion de la orbita'
    if min(inc, 180 - inc) < abs(lat): inc = abs(lat) + .05
    return dict(inc=inc, sur=sur, ins_km=ins, apo_km=apo, avisos=av), ''
