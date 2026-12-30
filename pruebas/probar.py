"""Pruebas rapidas, sin internet:  python pruebas/probar.py"""
import datetime as dt
import json
import os
import sys
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(RAIZ, 'simulador'))
import aprender as A
from orbita import escrita, orbita

SAT = 'OBJECT_NAME,OBJECT_ID,NORAD_CAT_ID,OBJECT_TYPE,OPS_STATUS_CODE,OWNER,LAUNCH_DATE,LAUNCH_SITE,DECAY_DATE,PERIOD,INCLINATION,APOGEE,PERIGEE,RCS,DATA_STATUS_CODE,ORBIT_CENTER,ORBIT_TYPE\n' \
      'YAOGAN-51 01A,2026-290A,1,PAY,+,PRC,2026-12-24,XICH,,95,35.01,500,490,,,EA,ORB\nYAOGAN-51 01B,2026-290B,2,PAY,+,PRC,2026-12-24,XICH,,95,35.0,500,490,,,EA,ORB\nCZ-2C R/B,2026-290C,3,R/B,,PRC,2026-12-24,XICH,,95,34.9,500,490,,,EA,ORB\n' \
      'MEZCLA A,2026-291A,4,PAY,+,US,2026-12-24,AFETR,,95,28.5,500,490,,,EA,ORB\nMEZCLA B,2026-291B,5,PAY,+,US,2026-12-24,AFETR,,95,51.6,500,490,,,EA,ORB\nSECRETO,2026-251A,6,PAY,+,US,2026-11-07,AFWTR,,,,,,,NEA,EA,ORB\n'
GC = '#Launch_Tag\tLaunch_JD\tMission\tPerigee\tApogee\tApoflag\tInc\tAzimuth\n2026-251 \t2461\tSBST R-4\t 300\t 300\t?\t 70.0 \t -\n2026-262 \t2461\tC5\t -\t -\t \t -\t -\n'
S = A.de_satcat(SAT); assert S == {'2026-290': 35.0}, S
assert A.de_gcat(GC) == {'2026-251': 70.0}
f = lambda n, r, m, b, inc, o='LEO': dict(net=f'2026-{n:02d}-01T00:00', r=r, m=m, b=b, o=o, inc=inc)
X, J, V, MH = 'Xichang Satellite Launch Center, China', 'Jiuquan Satellite Launch Center, China', 'Vandenberg SFB, CA, USA', 'Rocket Lab Launch Complex 1, Mahia Peninsula, New Zealand'
H = dict(vuelos={str(i): x for i, x in enumerate([
    f(12, 'Long March 2C', 'Yaogan 51-01 to 03', X, 35.), f(11, 'Long March 2C', 'Yaogan 51-07 to 09', X, 35.), f(9, 'Long March 2C', 'Yaogan 48', X, 35.1), f(8, 'Long March 2C', 'Shiyan 30', X, 35.),
    f(12, 'Falcon 9 Block 5', 'USSF-432', V, 70.), f(11, 'Falcon 9 Block 5', 'USSF-627', V, 70.),
    f(12, 'Electron', 'A (StriX Launch 14)', MH, 50.3), f(10, 'Electron', 'B (StriX Launch 13)', MH, 42.), f(9, 'Electron', 'C (StriX Launch 12)', MH, 97.6), f(8, 'Electron', 'D (BlackSky Gen-3 5)', MH, 42.)])})
P = lambda *a: A.predecir(H, *a)[0]
assert P('Long March 2C', 'Yaogan 51-10 to 12', X, 'LEO') == 35.0
assert P('Long March 2C', 'Unknown Payload', X, 'LEO') == 35.0                 # costumbre de ese cohete en esa base
assert P('Long March 2C', 'Unknown Payload', J, 'LEO') is None                 # en otra base no se sabe
assert P('Falcon 9 Block 5', 'USSF-900', V, 'LEO') == 70.0
assert P('Electron', 'E (StriX Launch 15)', MH, 'LEO') is None                 # los hermanos no coinciden: no se inventa
assert P('Electron', 'F (BlackSky Gen-3 6)', MH, 'LEO') is None                # un solo hermano no basta
assert escrita('satellites to a 53 degree inclination orbit') == 53 and escrita('Orbit with an inclination of 97.4 degrees') == 97.4 and escrita('a 500 km orbit') is None
O = orbita('Long March 6A | Yaogan 50-06', 'LEO', 38.86, 'Taiyuan')[0]; assert O['inc'] > 140 and O['sur']
assert orbita('Falcon 9 | NROL-77', 'LEO', 28.56, 'Cape Canaveral SFS')[0] is None
assert orbita('Falcon 9 | Starlink Group 6-1', 'LEO', 28.56, 'Cape Canaveral')[0]['inc'] == 43
print('Todo bien')
