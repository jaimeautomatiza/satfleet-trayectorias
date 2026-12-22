"""Ficha automatica: rellena con valores normales lo que Space Devs no da.

Solo hace falta el empuje o el peso al despegue. Trata cualquier cohete como si fuera de dos etapas,
asi que es una aproximacion: por eso sale marcada como "rough".
"""
G0 = 9.80665


def ficha_automatica(masa_t=None, empuje_kn=None, carga_leo_kg=None, etapas=None):
    """Devuelve (ficha, carga_kg), o (None, motivo) si faltan demasiados datos."""
    M, F = (masa_t or 0) * 1e3, (empuje_kn or 0) * 1e3
    if not M and not F:
        return None, 'no hay ni peso ni empuje'
    if etapas is not None and etapas < 2:
        return None, 'cohete de una sola etapa'
    if M and F and not 1.05 < F / (M * G0) < 2.6:
        F = 0                      # dato incoherente (p. ej. empuje sin aceleradores): manda el peso
    if not M: M = F / (1.35 * G0)
    if not F: F = 1.35 * G0 * M
    F = min(F, 1.4 * G0 * M)       # si empuja mas es por los aceleradores, que duran poco: se usa la media
    carga = .6 * (carga_leo_kg or .025 * M)
    cofia = .006 * M
    seg = .18 * M                  # segunda etapa completa
    pri = M - seg - carga - cofia
    isp1, isp2 = 305., 335.
    return dict(
        nombre='automatica',
        m1dry=.07 * pri, m1prop=.93 * pri, m2dry=.09 * seg, m2prop=.91 * seg, fairing=cofia,
        F1sl=F, F1vac=1.10 * F, isp1vac=isp1, isp1sl=277., F2=.72 * G0 * (seg + carga), isp2=isp2,
        Aref=.55 * (M / 1e3) ** (2 / 3) * .6, CdA_b=5., F1eng=1., entry_thr=1., gmax=5.,
        bucket=1., bucket_w=0., t_vert=8., t_kick=8., dm_w=.3), carga


def altura_tipica(t):
    return max(35., 68 + .5 * (t - 150))


def tiempos_automaticos(V):
    t1 = .96 * V['m1prop'] * V['isp1vac'] * G0 / (V['F1vac'] * .97)
    t2 = .97 * V['m2prop'] * V['isp2'] * G0 / V['F2']
    # casi todos los cohetes pasan por alturas parecidas a la misma hora; evita subidas absurdas
    V['h_meco'] = altura_tipica(t1)
    return dict(maxq=70, meco=t1, sep=t1 + 3, ses1=t1 + 7, fairing=t1 + 30, seco1=t1 + 7 + t2)
