"""Lee los proximos lanzamientos de The Space Devs (Launch Library 2)."""
import datetime as dt
import json
import re
import time
import urllib.request

URL = 'https://ll.thespacedevs.com/2.3.0/launches/upcoming/?mode=detailed&format=json&limit=50&hide_recent_previous=true&net__lte={}'


def pedir(dias=14):
    f = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=dias)).strftime('%Y-%m-%dT%H:%M:%SZ')
    q = urllib.request.Request(URL.format(f), headers={'User-Agent': 'satfleet-trayectorias'})
    for i in range(3):
        try:
            with urllib.request.urlopen(q, timeout=60) as r: return json.load(r)['results']
        except Exception as e:                                     # caida o cupo agotado: otro intento y, si no, hasta la proxima vuelta
            print('Space Devs no responde:', e, flush=True)
            if i < 2: time.sleep(45)
    return None


def segundos(s):
    m = re.fullmatch(r'(-)?P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?', s or '')
    if not m: return None
    t = sum(float(v or 0) * k for v, k in zip(m.groups()[1:], (86400, 3600, 60, 1)))
    return -t if m.group(1) else t


NOMBRES = [('maxq', r'max.?q'), ('meco', r'^(meco|beco)(?!.*2)'), ('sep', r'^stage (2|1) sep|stage separation|^stage sep'), ('ses1', r'^ses-?1|^ses$'),
           ('fairing', r'fairing'), ('entry0', r'entry burn start'), ('entry1', r'entry burn (shut|cut|end)'), ('land0', r'stage 1 landing burn|^landing burn'),
           ('land1', r'^stage 1 landing$|^landing$'), ('seco1', r'^seco-?1|^seco$'), ('ses2', r'^ses-?2'), ('seco2', r'^seco-?2'),
           ('bb0', r'boostback burn start'), ('bb1', r'boostback burn (shut|cut|end)'), ('srb', r'(srb|booster) (jettison|sep)')]


def tiempos(lanz):
    T = {}
    for e in lanz.get('timeline') or []:
        t = segundos(e.get('relative_time')); a = ((e.get('type') or {}).get('abbrev') or '').strip().lower()
        if t is None or t <= 0: continue
        for k, p in NOMBRES:
            if k not in T and re.search(p, a): T[k] = t; break
    return T


def aterrizaje(lanz):
    """-> ('barcaza', km) | ('base', None) | ('desechable', None)"""
    et = (lanz.get('rocket') or {}).get('launcher_stage') or []
    a = (et[0].get('landing') or {}) if et else {}
    t = ((a.get('type') or {}).get('abbrev') or '').upper()
    if a.get('attempt') and t == 'ASDS': return 'barcaza', a.get('downrange_distance')
    if a.get('attempt') and t == 'RTLS': return 'base', None
    return 'desechable', None
