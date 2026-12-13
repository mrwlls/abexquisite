"""Tablero de temporada para el apartado de coaches (equipo propio, por defecto Aztecas UDLAP).
Todo sale de los data.json de FIBA: se recorre el play-by-play de cada partido llevando quién está en
cancha y se acumulan posesiones, puntos y estadísticas por quinteto, jugador, dupla, trío, tramo, etc.
El resultado es un diccionario listo para dibujar (tablas y gráficas) en la página."""
import itertools, math
from collections import defaultdict
from playerstats import period_index, elapsed

SHOT = {'jumpshot': 'Tiro en suspensión', 'drivinglayup': 'Bandeja en penetración', 'layup': 'Bandeja',
        'turnaroundjumpshot': 'Tiro de giro', 'tipinlayup': 'Palmeo', 'tipindunk': 'Palmeo con clavada',
        'pullupjumpshot': 'Pull-up', 'reverselayup': 'Bandeja reversa', 'fadeaway': 'Fadeaway', 'hookshot': 'Gancho',
        'stepbackjumpshot': 'Step-back', 'floatingjumpshot': 'Flotadora', 'eurostep': 'Eurostep', 'dunk': 'Clavada',
        'alleyoop': 'Alley-oop'}
TOV = {'badpass': 'Mal pase', 'ballhandling': 'Pérdida de control', 'offensive': 'Falta en ataque',
       'outofbounds': 'Balón fuera', 'travel': 'Pasos', '24sec': '24 segundos', 'backcourt': 'Campo atrás',
       'doubledribble': 'Dobles', '3sec': '3 segundos', '5sec': '5 segundos', '8sec': '8 segundos', 'other': 'Otra'}
FOULS = {'personal', 'offensive', 'technical', 'flagrant', 'unsportsmanlike', 'disqualifying'}
ZONES = ['Zona restringida', 'Pintura', 'Media distancia', 'Triple de esquina', 'Triple lateral', 'Triple frontal']
SEQ = ['0-3 min', '3-6 min', '6-9 min', '9+ min']
ACC = ['0-10 min', '10-20 min', '20-30 min', '30+ min']


def zone(x, y, three):
    if x > 50:
        x, y = 100 - x, 100 - y
    xm, ym = x * 0.28, y * 0.15
    dx, dy = xm - 1.575, ym - 7.5
    dist = math.hypot(dx, dy)
    ang = abs(math.degrees(math.atan2(dy, dx)))
    if three:
        return 'Triple de esquina' if (xm < 3 and abs(dy) > 5.5) else ('Triple frontal' if ang < 35 else 'Triple lateral')
    if dist <= 1.25:
        return 'Zona restringida'
    if xm <= 5.8 and abs(dy) <= 2.45:
        return 'Pintura'
    return 'Media distancia'


class Acc:
    __slots__ = ('sec', 'pf', 'pa', 't', 'o')

    def __init__(self):
        self.sec = 0
        self.pf = self.pa = 0
        self.t = defaultdict(float)   # nuestro: fga fgm tpa tpm fta ftm oreb dreb tov ast stl
        self.o = defaultdict(float)   # rival

    @staticmethod
    def poss(s):
        return s['fga'] - s['oreb'] + s['tov'] + 0.44 * s['fta']

    def summary(self):
        pt, po = self.poss(self.t), self.poss(self.o)
        efg = lambda s: (s['fgm'] + 0.5 * s['tpm']) / s['fga'] * 100 if s['fga'] else None
        ortg = self.pf / pt * 100 if pt > 0 else None
        drtg = self.pa / po * 100 if po > 0 else None
        return {'min': round(self.sec / 60, 1), 'pf': self.pf, 'pa': self.pa, 'pm': self.pf - self.pa,
                'poss': round((pt + po) / 2, 1), 'ortg': r1(ortg), 'drtg': r1(drtg),
                'net': r1(ortg - drtg) if ortg is not None and drtg is not None else None,
                'efg': r1(efg(self.t)), 'oefg': r1(efg(self.o)),
                'tovp': r1(self.t['tov'] / pt * 100) if pt > 0 else None,
                'orbp': r1(self.t['oreb'] / (self.t['oreb'] + self.o['dreb']) * 100) if (self.t['oreb'] + self.o['dreb']) else None,
                'pace': r1((pt + po) / 2 * 2400 / self.sec) if self.sec else None}


def r1(x):
    return None if x is None else round(x, 1)


def pct(m, a):
    return round(m / a * 100, 1) if a else None


def build(games, code, name_of):
    """games: lista de (gid, d, cal) con d = data.json; code = código del equipo propio.
    name_of(ti_str, pno, d) -> (nombre corto, número) para un jugador."""
    A = defaultdict(Acc)
    players = {}          # key jugador -> info
    pgame = defaultdict(list)
    shots_u, shots_o = [], []
    tovs = []
    rival_runs, clutch_games, starters_rows = [], [], []
    entries = defaultdict(list)
    stint_len = defaultdict(list)
    rotmaps = []
    clutch_pl = defaultdict(lambda: defaultdict(float))
    clutch_end = defaultdict(int)
    box_t, box_o = defaultdict(float), defaultdict(float)
    quarters = []
    origin = []
    hurt = []
    games_rows = []

    def pk(u, pno):   # clave estable del jugador en la temporada (por número y apellido)
        p = d['tm'][u]['pl'][str(pno)]
        return f"{p.get('shirtNumber', '')}|{p.get('familyName', '')}".upper()

    for gid, d, cal in games:
        u = '1' if d['tm']['1']['code'] == code or d['tm']['1'].get('_code') == code else '2'
        o = '2' if u == '1' else '1'
        T, O = d['tm'][u], d['tm'][o]
        nper = 4 + (1 if 'ot_score' in T else 0)
        total = 2400 + 300 * (nper - 4)
        rival = O.get('_name') or O['name']
        local = u == '1'
        for pno, p in T['pl'].items():
            k = pk(u, pno)
            nm, num = name_of(u, int(pno), d)
            info = players.setdefault(k, {'k': k, 'n': nm, 'num': num, 'pj': 0, 'tit': 0, 'sec': 0})
            info['n'], info['num'] = nm, num
            m, s = (p.get('sMinutes') or '0:00').split(':')
            sec = int(m) * 60 + int(s)
            if sec > 0:
                info['pj'] += 1
                info['tit'] += 1 if p.get('starter') else 0
                info['sec'] += sec
                g = {k2: p.get(v, 0) for k2, v in dict(pts='sPoints', reb='sReboundsTotal', oreb='sReboundsOffensive',
                     ast='sAssists', stl='sSteals', blk='sBlocks', tov='sTurnovers', pf='sFoulsPersonal', fd='sFoulsOn',
                     fgm='sFieldGoalsMade', fga='sFieldGoalsAttempted', tpm='sThreePointersMade', tpa='sThreePointersAttempted',
                     ftm='sFreeThrowsMade', fta='sFreeThrowsAttempted', pm='sPlusMinusPoints', val='eff_5').items()}
                g.update(gid=gid, fecha=cal.get('fecha', ''), rival=rival, sec=sec, tit=p.get('starter', 0))
                pgame[k].append(g)
        for key in ('FieldGoalsMade', 'FieldGoalsAttempted', 'ThreePointersMade', 'ThreePointersAttempted', 'FreeThrowsMade',
                    'FreeThrowsAttempted', 'ReboundsOffensive', 'ReboundsDefensive', 'Turnovers', 'Assists', 'Steals',
                    'PointsInThePaint', 'PointsSecondChance', 'PointsFastBreak', 'PointsFromTurnovers', 'BenchPoints'):
            box_t[key] += T.get('tot_s' + key, 0)
            box_o[key] += O.get('tot_s' + key, 0)
        box_t['pts'] += T['score']; box_o['pts'] += O['score']
        quarters.append(([T.get(f'p{i}_score', 0) for i in range(1, 5)], [O.get(f'p{i}_score', 0) for i in range(1, 5)]))
        origin.append({'rival': rival, 'pts': O['score'], 'pintura': O.get('tot_sPointsInThePaint', 0),
                       'perdida': O.get('tot_sPointsFromTurnovers', 0), 'segunda': O.get('tot_sPointsSecondChance', 0),
                       'contra': O.get('tot_sPointsFastBreak', 0), 'triples': 3 * O.get('tot_sThreePointersMade', 0),
                       'libres': O.get('tot_sFreeThrowsMade', 0), 'banca': O.get('tot_sBenchPoints', 0)})
        top = sorted(O['pl'].values(), key=lambda p: -p.get('sPoints', 0))[:2]
        for p in top:
            hurt.append({'rival': rival, 'n': p.get('name', ''), 'pts': p.get('sPoints', 0),
                         'tc': f"{p.get('sFieldGoalsMade', 0)}/{p.get('sFieldGoalsAttempted', 0)}",
                         'tp': f"{p.get('sThreePointersMade', 0)}/{p.get('sThreePointersAttempted', 0)}",
                         'tl': f"{p.get('sFreeThrowsMade', 0)}/{p.get('sFreeThrowsAttempted', 0)}", 'reb': p.get('sReboundsTotal', 0)})
        st = [name_of(u, int(p), d)[0] for p, v in T['pl'].items() if v.get('starter')]
        starters_rows.append({'rival': rival, 'fecha': cal.get('fecha', ''), 'q': st})

        # ---- recorrido del play-by-play ----
        pbp = sorted(d['pbp'], key=lambda e: e['actionNumber'])
        on = {t: {int(p) for p, v in d['tm'][t]['pl'].items() if v.get('starter')} for t in ('1', '2')}
        entry = {p: 0 for p in on[u]}
        cum = defaultdict(float)
        onmap = {}
        prev_el, prev = 0, (0, 0)
        margins = [(0, 0)]
        rot = defaultdict(lambda: [0.0] * math.ceil(total / 60))
        gacc = Acc()
        clutch_sec = 0
        cl_pf = cl_pa = 0
        played_keys = {pk(u, int(p)) for p, v in T['pl'].items() if (v.get('sMinutes') or '0:00') != '0:00'}
        pno_key = {int(p): pk(u, int(p)) for p in T['pl']}

        def keys(el_now, per, margin):
            onu = sorted(on[u])
            ks = [('team',), ('lu', tuple(pno_key[p] for p in onu)), ('game', gid)]
            onk = {pno_key[p] for p in onu}
            for k in played_keys:
                ks.append(('on' if k in onk else 'off', k))
            for a, b in itertools.combinations(sorted(onk), 2):
                ks.append(('duo', a, b))
            for c in itertools.combinations(sorted(onk), 3):
                ks.append(('trio',) + c)
            for p in onu:
                seqm = (el_now - entry.get(p, 0)) / 60
                accm = cum[p] / 60
                bs = SEQ[min(3, int(seqm // 3))]
                ba = ACC[min(3, int(accm // 10))]
                ks += [('fs', pno_key[p], bs), ('fa', pno_key[p], ba), ('fsT', bs), ('faT', ba)]
            pstart = per * 600 if per < 4 else 2400 + (per - 4) * 300
            if el_now - pstart < 180:
                lab = f'Primeros 3 min del {per + 1}.º cuarto' if per < 4 else 'Primeros 3 min del tiempo extra'
                ks.append(('arr', lab))
                ks += [('arrp', lab, pno_key[p]) for p in onu]
            if el_now >= total - 300:
                ks.append(('arr', 'Últimos 5 min del partido'))
                ks += [('arrp', 'Últimos 5 min del partido', pno_key[p]) for p in onu]
            if per >= 3 and (per > 3 or el_now >= 2100) and abs(margin) <= 5:
                ks.append(('clutch',))
            return ks

        for e in pbp:
            per = period_index(e)
            el = elapsed(e)
            margin_prev = prev[0] - prev[1] if u == '1' else prev[1] - prev[0]
            dt = el - prev_el
            if dt > 0:
                ks = keys(prev_el, per, margin_prev)
                for k in ks:
                    A[k].sec += dt
                gacc.sec += dt
                if ('clutch',) in ks:
                    clutch_sec += dt
                for p in on[u]:
                    cum[p] += dt
                    t0 = prev_el
                    while t0 < el:                      # mapa de rotación por minuto
                        b = int(t0 // 60)
                        nxt = min(el, (b + 1) * 60)
                        if b < len(rot[p]):
                            rot[p][b] += nxt - t0
                        t0 = nxt
                prev_el = el
            s = (int(e['s1'] or 0), int(e['s2'] or 0))
            su, so = (s[0], s[1]) if u == '1' else (s[1], s[0])
            pu, po_ = (prev[0], prev[1]) if u == '1' else (prev[1], prev[0])
            du, do = su - pu, so - po_
            ks = keys(el, per, margin_prev)
            if du or do:
                for k in ks:
                    A[k].pf += max(du, 0)
                    A[k].pa += max(do, 0)
                gacc.pf += max(du, 0); gacc.pa += max(do, 0)
                if ('clutch',) in ks:
                    cl_pf += max(du, 0); cl_pa += max(do, 0)
                margins.append((el, su - so))
            prev = s
            t, pno, typ, sub, ok = str(e.get('tno', 0)), e.get('pno', 0), e['actionType'], e.get('subType', ''), e.get('success', 0)
            onmap[e['actionNumber']] = frozenset(on[u])
            side = 't' if t == u else ('o' if t == o else None)
            inc = []
            if typ in ('2pt', '3pt'):
                inc = ['fga'] + (['fgm'] if ok else []) + (['tpa'] if typ == '3pt' else []) + (['tpm'] if typ == '3pt' and ok else [])
            elif typ == 'freethrow':
                inc = ['fta'] + (['ftm'] if ok else [])
            elif typ == 'rebound':
                inc = ['oreb' if sub == 'offensive' else 'dreb']
            elif typ == 'turnover':
                inc = ['tov']
            elif typ in ('assist', 'steal'):
                inc = ['ast' if typ == 'assist' else 'stl']
            if side and inc:
                for k in ks:
                    for f in inc:
                        getattr(A[k], side)[f] += 1
                for f in inc:
                    getattr(gacc, side)[f] += 1
            # momentos clave: producción individual y cómo terminan nuestras posesiones
            if ('clutch',) in ks and side == 't':
                if pno and t == u:
                    c = clutch_pl[pno_key[pno]]
                    if typ in ('2pt', '3pt'):
                        c['fga'] += 1; c['fgm'] += 1 if ok else 0; c['pts'] += (3 if typ == '3pt' else 2) if ok else 0
                    elif typ == 'freethrow':
                        c['fta'] += 1; c['ftm'] += 1 if ok else 0; c['pts'] += 1 if ok else 0
                    elif typ == 'rebound':
                        c['reb'] += 1
                    elif typ == 'steal':
                        c['stl'] += 1
                    elif typ == 'turnover':
                        c['tov'] += 1
                if typ in ('2pt', '3pt') and ok:
                    clutch_end['Canasta'] += 1
                elif typ == 'turnover':
                    clutch_end['Pérdida'] += 1
                elif typ == 'freethrow' and sub.split('of')[0] == sub.split('of')[-1]:
                    clutch_end['Tiros libres'] += 1
            if ('clutch',) in ks and side == 'o' and typ == 'rebound' and sub != 'offensive':
                clutch_end['Tiro fallado sin rebote ofensivo'] += 1
            # pérdidas propias
            if typ == 'turnover' and t == u:
                within = el - (per * 600 if per < 4 else 2400 + (per - 4) * 300)
                tovs.append({'gid': gid, 'rival': rival, 'fecha': cal.get('fecha', ''), 'type': TOV.get(sub, 'Otra'),
                             'p': pno_key.get(pno) if pno else None, 'per': per, 'bin': min(3, int(within // 150)) if per < 4 else None,
                             'an': e['actionNumber'], 'el': el, 'lu': tuple(pno_key[x] for x in sorted(on[u]))})
            if typ == 'foul' and sub in FOULS and t == u and pno:
                pass
            if typ == 'substitution' and t == u and pno:
                if sub == 'in':
                    on[u].add(pno); entry[pno] = el
                    entries[pno_key[pno]].append((gid, el))
                else:
                    if pno in on[u]:
                        stint_len[pno_key[pno]].append(el - entry.get(pno, 0))
                    on[u].discard(pno)
            elif typ == 'substitution' and t == o and pno:
                (on[o].add if sub == 'in' else on[o].discard)(pno)
        for p in on[u]:
            stint_len[pno_key[p]].append(total - entry.get(p, 0))

        # robos y puntos del rival tras cada pérdida
        evs = pbp
        idx = {e['actionNumber']: i for i, e in enumerate(evs)}
        for tv in [x for x in tovs if x['gid'] == gid]:
            i = idx[tv['an']]
            tv['stolen'] = any(evs[j]['actionType'] == 'steal' and str(evs[j].get('tno')) == o
                               for j in range(max(0, i - 2), min(len(evs), i + 3)))
            pts = 0
            base = (int(evs[i]['s1'] or 0), int(evs[i]['s2'] or 0))
            for j in range(i + 1, len(evs)):
                ej = evs[j]
                tj = str(ej.get('tno'))
                if tj == u and ej['actionType'] in ('2pt', '3pt', 'freethrow', 'turnover') or \
                   (tj == u and ej['actionType'] == 'rebound' and ej.get('subType') != 'offensive') or \
                   (tj == o and ej['actionType'] == 'turnover'):
                    break
                sj = (int(ej['s1'] or 0), int(ej['s2'] or 0))
                pts = (sj[1] - base[1]) if u == '1' else (sj[0] - base[0])
            tv['pts'] = max(pts, 0)

        # tiros (con quién estaba en cancha nuestro en cada tiro del rival)
        for s_ in T['shot']:
            shots_u.append([round(s_['x'], 1), round(s_['y'], 1), s_['r'], s_['actionType'][0], pno_key.get(s_['pno']),
                            SHOT.get(s_.get('subType', ''), 'Otro'), zone(s_['x'], s_['y'], s_['actionType'] == '3pt'), gid])
        for s_ in O['shot']:
            onu = onmap.get(s_['actionNumber'], frozenset())
            shots_o.append([round(s_['x'], 1), round(s_['y'], 1), s_['r'], s_['actionType'][0], rival,
                            SHOT.get(s_.get('subType', ''), 'Otro'), zone(s_['x'], s_['y'], s_['actionType'] == '3pt'),
                            [pno_key[x] for x in onu]])

        # qué pasa cuando entra cada jugador: diferencia en los 3 min antes y 3 min después
        def margin_at(tt):
            m = 0
            for el_, mg in margins:
                if el_ <= tt:
                    m = mg
                else:
                    break
            return m
        for k, lst in entries.items():
            for i, (g_, el_) in enumerate(lst):
                if g_ == gid and isinstance(el_, (int, float)):
                    lst[i] = (g_, el_, margin_at(el_) - margin_at(max(0, el_ - 180)), margin_at(min(total, el_ + 180)) - margin_at(el_))

        # rachas del rival: 8+ puntos del rival con 2 o menos nuestros
        sc = []
        p_ = (0, 0)
        for e in pbp:
            s = (int(e['s1'] or 0), int(e['s2'] or 0))
            if s != p_:
                du_ = (s[0] - p_[0]) if u == '1' else (s[1] - p_[1])
                do_ = (s[1] - p_[1]) if u == '1' else (s[0] - p_[0])
                sc.append({'el': elapsed(e), 'per': period_index(e), 'gt': e['gt'], 'du': du_, 'do': do_,
                           'lu': tuple(pno_key[x] for x in sorted(onmap[e['actionNumber']]))})
                p_ = s
        cands = []
        for i in range(len(sc)):
            if sc[i]['do'] <= 0:
                continue
            a = b = 0
            for j in range(i, len(sc)):
                a += sc[j]['do']; b += sc[j]['du']
                if b > 2:
                    break
                if sc[j]['do'] > 0 and a >= 8:
                    cands.append((a - b, i, j, a, b))
        cands.sort(key=lambda x: (-x[0], x[2] - x[1]))
        used = set()
        for _, i, j, a, b in cands:
            if any(x in used for x in range(i, j + 1)):
                continue
            used.update(range(i, j + 1))
            lus = defaultdict(float)
            for x in range(i, j):
                lus[sc[x]['lu']] += sc[x + 1]['el'] - sc[x]['el']
            lu = max(lus, key=lus.get) if lus else sc[i]['lu']
            pn = lambda q: f"{q + 1}.º C" if q < 4 else 'TE'
            rival_runs.append({'rival': rival, 'fecha': cal.get('fecha', ''), 'tramo': f"{pn(sc[i]['per'])} {sc[i]['gt']} → {pn(sc[j]['per'])} {sc[j]['gt']}",
                               'parcial': f'{b}-{a}', 'min': round((sc[j]['el'] - sc[i]['el']) / 60, 1), 'lu': list(lu), 'el': sc[i]['el']})

        clutch_games.append({'rival': rival, 'fecha': cal.get('fecha', ''), 'min': round(clutch_sec / 60, 1), 'pf': cl_pf, 'pc': cl_pa,
                             'final': f"{T['score']}-{O['score']}", 'res': 'G' if T['score'] > O['score'] else 'P'})
        rot_rows = sorted(((pno_key[p], [round(v / 60, 2) for v in rot[p]]) for p in rot), key=lambda r: -sum(r[1]))
        mins = math.ceil(total / 60)
        mg = [margin_at((i + 1) * 60) for i in range(mins)]
        rotmaps.append({'gid': gid, 'rival': rival, 'fecha': cal.get('fecha', ''), 'rows': rot_rows, 'margin': mg, 'nper': nper})
        gs = gacc.summary()
        games_rows.append({'gid': gid, 'fecha': cal.get('fecha', ''), 'rival': rival, 'sede': 'Local' if local else 'Visita',
                           'res': 'G' if T['score'] > O['score'] else 'P', 'pf': T['score'], 'pc': O['score'], 'poss': gs['poss'],
                           'ortg': gs['ortg'], 'drtg': gs['drtg'], 'net': gs['net'], 'efg': gs['efg'], 'tovp': gs['tovp'], 'orbp': gs['orbp'],
                           'tp': f"{T.get('tot_sThreePointersMade', 0)}/{T.get('tot_sThreePointersAttempted', 0)}",
                           'tl': f"{T.get('tot_sFreeThrowsMade', 0)}/{T.get('tot_sFreeThrowsAttempted', 0)}",
                           'tov': T.get('tot_sTurnovers', 0), 'stl_o': O.get('tot_sSteals', 0)})

    return assemble(A, players, pgame, games_rows, quarters, box_t, box_o, shots_u, shots_o, tovs, rival_runs,
                    clutch_games, clutch_pl, clutch_end, starters_rows, entries, stint_len, rotmaps, origin, hurt)


def assemble(A, players, pgame, games_rows, quarters, bt, bo, shots_u, shots_o, tovs, rival_runs, clutch_games,
             clutch_pl, clutch_end, starters_rows, entries, stint_len, rotmaps, origin, hurt):
    G = max(1, len(games_rows))
    name = {k: v['n'] for k, v in players.items()}
    team = A[('team',)].summary()
    played = [k for k, v in players.items() if v['sec'] > 0]
    tot_sec = A[('team',)].sec

    # --- jugadores (temporada) ---
    TmMP = tot_sec / 60 * 5
    tm_use = bt['FieldGoalsAttempted'] + 0.44 * bt['FreeThrowsAttempted'] + bt['Turnovers']
    prow = []
    for k in played:
        P = players[k]
        g = pgame[k]
        S = lambda f: sum(x[f] for x in g)
        mp = P['sec'] / 60
        fga, fta, tov = S('fga'), S('fta'), S('tov')
        prow.append({'k': k, 'n': P['n'], 'num': P['num'], 'pj': P['pj'], 'tit': P['tit'], 'min': r1(mp / P['pj']),
                     'pts': r1(S('pts') / P['pj']), 'reb': r1(S('reb') / P['pj']), 'ast': r1(S('ast') / P['pj']),
                     'stl': r1(S('stl') / P['pj']), 'tov': r1(tov / P['pj']), 'fgp': pct(S('fgm'), fga),
                     'tp': f"{S('tpm')}/{S('tpa')}", 'tpp': pct(S('tpm'), S('tpa')), 'ftp': pct(S('ftm'), fta),
                     'ts': r1(S('pts') / (2 * (fga + 0.44 * fta)) * 100) if (fga + 0.44 * fta) else None,
                     'usg': r1(100 * (fga + 0.44 * fta + tov) * (TmMP / 5) / (mp * tm_use)) if mp and tm_use else None,
                     'pm': S('pm'), 'pm40': r1(S('pm') / mp * 40) if mp else None, 'val': r1(S('val') / P['pj']),
                     'totpts': S('pts'), 'sec': P['sec']})
    prow.sort(key=lambda r: -r['sec'])

    # --- cuatro factores y estilo (temporada, nosotros vs rivales) ---
    def side(b, opp):
        fga, fgm, tpm, tpa = b['FieldGoalsAttempted'], b['FieldGoalsMade'], b['ThreePointersMade'], b['ThreePointersAttempted']
        fta, ftm = b['FreeThrowsAttempted'], b['FreeThrowsMade']
        poss = fga - b['ReboundsOffensive'] + b['Turnovers'] + 0.44 * fta
        return {'eFG% (tiro efectivo)': (fgm + 0.5 * tpm) / fga * 100 if fga else 0,
                '% de posesiones con pérdida': b['Turnovers'] / poss * 100 if poss else 0,
                '% de rebote ofensivo': b['ReboundsOffensive'] / (b['ReboundsOffensive'] + opp['ReboundsDefensive']) * 100 if (b['ReboundsOffensive'] + opp['ReboundsDefensive']) else 0,
                'Tasa de tiros libres (TLI/TCI)': fta / fga if fga else 0,
                '% de 2 puntos': (fgm - tpm) / (fga - tpa) * 100 if (fga - tpa) else 0,
                '% de triples': tpm / tpa * 100 if tpa else 0,
                '% de tiros libres': ftm / fta * 100 if fta else 0,
                '% de tiros que son triples': tpa / fga * 100 if fga else 0,
                '% de canastas asistidas': b['Assists'] / fgm * 100 if fgm else 0,
                'Robos por partido': b['Steals'] / G, 'Puntos en la pintura por partido': b['PointsInThePaint'] / G,
                'Puntos de 2a oportunidad por partido': b['PointsSecondChance'] / G,
                'Puntos de contraataque por partido': b['PointsFastBreak'] / G,
                'Puntos tras pérdida por partido': b['PointsFromTurnovers'] / G,
                'Puntos de la banca por partido': b['BenchPoints'] / G}
    st, so = side(bt, bo), side(bo, bt)
    lower = {'% de posesiones con pérdida'}
    neutral = {'% de tiros que son triples'}
    factors = []
    for k in st:
        a, b = st[k], so[k]
        adv = '—' if k in neutral or abs(a - b) < 1e-9 else ('nosotros' if ((a < b) if k in lower else (a > b)) else 'rivales')
        factors.append({'k': k, 'u': round(a, 2 if 'Tasa' in k else 1), 'o': round(b, 2 if 'Tasa' in k else 1), 'adv': adv})

    qu = [r1(sum(q[0][i] for q in quarters) / G) for i in range(4)]
    qo = [r1(sum(q[1][i] for q in quarters) / G) for i in range(4)]
    qd = [sum(q[0][i] - q[1][i] for q in quarters) for i in range(4)]

    def zones_tbl(sh):
        out = []
        n = len(sh) or 1
        for z in ZONES:
            zs = [s for s in sh if s[6] == z]
            m = sum(1 for s in zs if s[2] == 1)
            v = 3 if z.startswith('Triple') else 2
            out.append({'z': z, 'm': m, 'a': len(zs), 'p': pct(m, len(zs)), 'share': r1(len(zs) / n * 100),
                        'pps': round(m * v / len(zs), 2) if zs else None})
        return out

    def types_tbl(sh):
        c = defaultdict(lambda: [0, 0])
        for s in sh:
            if s[3] == '2':
                c[s[5]][1] += 1
                c[s[5]][0] += 1 if s[2] == 1 else 0
        return sorted([{'t': t, 'm': v[0], 'a': v[1], 'p': pct(v[0], v[1])} for t, v in c.items()], key=lambda r: -r['a'])

    # --- rotaciones ---
    def summ(key):
        return A[key].summary() if key in A else None
    onoff = []
    for k in played:
        on, off = summ(('on', k)), summ(('off', k))
        if not on:
            continue
        onoff.append({'k': k, 'n': name[k], 'minon': on['min'], 'minoff': off['min'] if off else 0,
                      'neton': on['net'], 'netoff': off['net'] if off else None,
                      'diff': r1(on['net'] - off['net']) if off and on['net'] is not None and off['net'] is not None else None,
                      'drton': on['drtg'], 'drtoff': off['drtg'] if off else None, 'efgon': on['efg'], 'efgoff': off['efg'] if off else None,
                      'tovon': on['tovp'], 'tovoff': off['tovp'] if off else None, 'orbon': on['orbp'], 'orboff': off['orbp'] if off else None,
                      'paceon': on['pace']})
    onoff.sort(key=lambda r: -r['minon'])

    def combos(kind, min_min):
        rows = []
        for key, acc in A.items():
            if key[0] != kind:
                continue
            s = acc.summary()
            if s['min'] < min_min:
                continue
            rows.append({'ps': list(key[1:]) if kind != 'lu' else list(key[1]), 'n': ' + '.join(name.get(x, x) for x in (key[1:] if kind != 'lu' else key[1])),
                         **s, 'conf': 'Alta' if s['min'] >= 60 else 'Media' if s['min'] >= 20 else 'Baja'})
        return sorted(rows, key=lambda r: (-(r['net'] if r['net'] is not None else -999)))
    scale = max(0.5, min(1, G / 10))  # con pocos partidos se bajan los mínimos de minutos (hasta la mitad)
    duos = combos('duo', 20 * scale)
    trios = combos('trio', 15 * scale)
    lus = sorted(combos('lu', 0), key=lambda r: -r['min'])

    arr = []
    for key, acc in A.items():
        if key[0] == 'arr':
            s = acc.summary()
            share = sorted(((A[('arrp', key[1], k)].sec / acc.sec * 100 if acc.sec else 0, k) for k in played if ('arrp', key[1], k) in A), reverse=True)[:3]
            arr.append({'t': key[1], 'pf': s['pf'], 'pa': s['pa'], 'pm': s['pm'], 'top': [f"{name[k]} {round(v)}%" for v, k in share]})
    order = {f'Primeros 3 min del {i}.º cuarto': i for i in range(1, 5)}
    arr.sort(key=lambda r: order.get(r['t'], 9))

    ent = []
    for k, lst in entries.items():
        vals = [x for x in lst if len(x) == 4]
        if not vals:
            continue
        b = sum(x[2] for x in vals) / len(vals)
        a = sum(x[3] for x in vals) / len(vals)
        ent.append({'n': name[k], 'k': k, 'e': len(vals), 'antes': r1(b), 'despues': r1(a), 'cambio': r1(a - b)})
    ent.sort(key=lambda r: -r['cambio'])

    cl_players = []
    for k, c in clutch_pl.items():
        cl_players.append({'n': name[k], 'k': k, 'pts': int(c['pts']), 'tc': f"{int(c['fgm'])}/{int(c['fga'])}",
                           'tl': f"{int(c['ftm'])}/{int(c['fta'])}", 'tov': int(c['tov']), 'reb': int(c['reb']), 'stl': int(c['stl'])})
    cl_players.sort(key=lambda r: -r['pts'])
    cl_tot = sum(clutch_end.values()) or 1
    cl_end = [{'t': t, 'n': clutch_end.get(t, 0), 'p': r1(clutch_end.get(t, 0) / cl_tot * 100)}
              for t in ('Canasta', 'Tiro fallado sin rebote ofensivo', 'Pérdida', 'Tiros libres')]

    # impacto ajustado por compañeros (regresión ridge sobre quintetos)
    impact, proj = ridge(A, played, name, lus)

    # --- pérdidas ---
    tv_types = defaultdict(lambda: [0, 0, 0])
    for t in tovs:
        r = tv_types[t['type']]
        r[0] += 1; r[1] += 1 if t.get('stolen') else 0; r[2] += t.get('pts', 0)
    ntov = len(tovs) or 1
    tov_types = sorted([{'t': k, 'n': v[0], 'p': r1(v[0] / ntov * 100), 'rob': v[1], 'pts': v[2], 'ppp': round(v[2] / v[0], 2)}
                        for k, v in tv_types.items()], key=lambda r: -r['n'])
    bins = [[0] * 4 for _ in range(4)]
    for t in tovs:
        if t['per'] < 4 and t['bin'] is not None:
            bins[t['per']][t['bin']] += 1
    by_q = []
    for q in range(4):
        qt = [t for t in tovs if t['per'] == q]
        by_q.append({'q': f'{q + 1}.º cuarto', 'n': len(qt), 'pp': r1(len(qt) / G), 'rob': sum(1 for t in qt if t.get('stolen')),
                     'pts': sum(t.get('pts', 0) for t in qt)})
    tov_pl = []
    for k in played:
        mine = [t for t in tovs if t['p'] == k]
        g = pgame[k]
        S = lambda f: sum(x[f] for x in g)
        mp = players[k]['sec'] / 60
        use = S('fga') + 0.44 * S('fta') + S('tov')
        types = defaultdict(int)
        for t in mine:
            types[t['type']] += 1
        tov_pl.append({'n': name[k], 'k': k, 'tov': len(mine), 'pp': r1(len(mine) / max(1, players[k]['pj'])),
                       'p40': r1(len(mine) / mp * 40) if mp else None, 'pct': r1(S('tov') / use * 100) if use else None,
                       'astto': round(S('ast') / S('tov'), 2) if S('tov') else None,
                       'rob': sum(1 for t in mine if t.get('stolen')), 'pts': sum(t.get('pts', 0) for t in mine),
                       'mal': types['Mal pase'], 'ctrl': types['Pérdida de control'], 'fuera': types['Balón fuera'],
                       'fa': types['Falta en ataque'], 'otras': len(mine) - types['Mal pase'] - types['Pérdida de control'] - types['Balón fuera'] - types['Falta en ataque']})
    tov_pl.sort(key=lambda r: -r['tov'])
    tov_games = [{'fecha': g['fecha'], 'rival': g['rival'], 'n': sum(1 for t in tovs if t['gid'] == g['gid']),
                  'rob': sum(1 for t in tovs if t['gid'] == g['gid'] and t.get('stolen')),
                  'pts': sum(t.get('pts', 0) for t in tovs if t['gid'] == g['gid'])} for g in games_rows]
    lu_tov = sorted([{'n': r['n'], 'min': r['min'], 'tov': sum(1 for t in tovs if list(t['lu']) == r['ps']), 'tovp': r['tovp']}
                     for r in lus if r['min'] >= 10 * scale], key=lambda r: -(r['tovp'] or 0))[:12]

    # --- defensa ---
    def_pl = []
    for k in played:
        con = [s for s in shots_o if k in s[7]]
        sin = [s for s in shots_o if k not in s[7]]
        efg = lambda sh: r1(sum((1.5 if s[3] == '3' else 1) for s in sh if s[2] == 1) / len(sh) * 100) if sh else None
        rim = lambda sh: pct(sum(1 for s in sh if s[6] == 'Zona restringida' and s[2] == 1), sum(1 for s in sh if s[6] == 'Zona restringida'))
        three = lambda sh: pct(sum(1 for s in sh if s[3] == '3' and s[2] == 1), sum(1 for s in sh if s[3] == '3'))
        e1, e2 = efg(con), efg(sin)
        def_pl.append({'n': name[k], 'k': k, 'min': r1(players[k]['sec'] / 60), 'tiros': len(con), 'efgcon': e1, 'efgsin': e2,
                       'dif': r1(e1 - e2) if e1 is not None and e2 is not None else None, 'aro_con': rim(con), 'aro_sin': rim(sin),
                       'tp_con': three(con), 'tp_sin': three(sin)})
    def_pl.sort(key=lambda r: -r['min'])

    # --- cansancio ---
    def fat(kind, labels, key=None):
        out = []
        for lab in labels:
            k = (kind, lab) if key is None else (kind, key, lab)
            s = A[k].summary() if k in A else None
            out.append({'b': lab, 'min': s['min'] if s else 0, 'net': s['net'] if s and s['min'] >= 10 * scale else None,
                        'efg': s['efg'] if s else None, 'pts40': r1(s['pf'] / s['min'] * 40) if s and s['min'] else None,
                        'tov40': r1(A[k].t['tov'] / s['min'] * 40) if s and s['min'] else None})
        return out
    curves = [{'n': name[k], 'k': k, 'seq': fat('fs', SEQ, k), 'acc': fat('fa', ACC, k)} for k in [r['k'] for r in prow]]
    split = []
    for k in [r['k'] for r in prow]:
        L = stint_len.get(k, [])
        if not L:
            continue
        mins = [x / 60 for x in L]
        tot = sum(mins)
        split.append({'n': name[k], 'k': k, 'min': r1(tot), 'tramos': len(L), 'tpp': r1(len(L) / max(1, players[k]['pj'])),
                      'prom': r1(tot / len(L)), 'max': r1(max(mins)), 'largos': r1(sum(m for m in mins if m >= 8) / tot * 100) if tot else None})

    # --- fichas ---
    fichas = {}
    team_ts = (bt['pts'] / (2 * (bt['FieldGoalsAttempted'] + 0.44 * bt['FreeThrowsAttempted'])) * 100) if bt['FieldGoalsAttempted'] else None
    for r in prow:
        k = r['k']
        g = pgame[k]
        S = lambda f: sum(x[f] for x in g)
        mp = players[k]['sec'] / 60
        on, off = summ(('on', k)), summ(('off', k))
        sh = [s for s in shots_u if s[4] == k]
        mates = sorted([d for d in duos if k in d['ps']], key=lambda d: -(d['net'] or -999))
        tv = next((x for x in tov_pl if x['k'] == k), None)
        strengths, work = auto_player(r, S, mp, team_ts, bt, tot_sec, sh, zones_tbl)
        fichas[k] = {'games': [{'fecha': x['fecha'], 'rival': x['rival'], 'min': round(x['sec'] / 60, 1), 'pts': x['pts'], 'reb': x['reb'],
                                'ast': x['ast'], 'stl': x['stl'], 'tov': x['tov'], 'tc': f"{x['fgm']}/{x['fga']}", 'tp': f"{x['tpm']}/{x['tpa']}",
                                'tl': f"{x['ftm']}/{x['fta']}", 'pm': x['pm'], 'val': x['val'], 'tit': x['tit']} for x in g],
                     'tiles': {'min': r['min'], 'pts': r['pts'], 'pts40': r1(S('pts') / mp * 40) if mp else None, 'reb': r['reb'],
                               'oreb': r1(S('oreb') / max(1, r['pj'])), 'ast': r['ast'], 'stl': r['stl'], 'ts': r['ts'], 'usg': r['usg'],
                               'pm': r['pm'], 'pm40': r['pm40'], 'pj': r['pj'], 'tit': r['tit']},
                     'zones': zones_tbl(sh), 'on': on, 'off': off,
                     'mates': {'best': mates[:2], 'worst': mates[-1:] if len(mates) > 2 else []},
                     'tov': tv, 'seq': fat('fs', SEQ, k), 'fort': strengths, 'trab': work}

    s_team = {'games': len(games_rows), 'w': sum(1 for g in games_rows if g['res'] == 'G'),
              'ppg': r1(bt['pts'] / G), 'oppg': r1(bo['pts'] / G), **team,
              'oefg_r': r1((bo['FieldGoalsMade'] + 0.5 * bo['ThreePointersMade']) / bo['FieldGoalsAttempted'] * 100) if bo['FieldGoalsAttempted'] else None,
              'tovpg': r1(bt['Turnovers'] / G), 'wl_home': [sum(1 for g in games_rows if g['sede'] == 'Local' and g['res'] == x) for x in 'GP'],
              'wl_away': [sum(1 for g in games_rows if g['sede'] == 'Visita' and g['res'] == x) for x in 'GP'],
              'bench': r1(bt['BenchPoints'] / G), 'obench': r1(bo['BenchPoints'] / G), 'qd': qd}
    rival_runs.sort(key=lambda r: (r['fecha'], r['el']))
    return {
        'team': s_team, 'games': games_rows, 'factors': factors, 'quarters': {'u': qu, 'o': qo, 'd': qd},
        'shots_u': shots_u, 'zones': zones_tbl(shots_u), 'types': types_tbl(shots_u), 'players': prow,
        'auto': auto_team(s_team, factors, zones_tbl(shots_u), prow, bt, bo, G),
        'rot': {'onoff': onoff, 'duos': duos, 'trios': trios, 'lus': lus, 'maps': rotmaps, 'arr': arr, 'starters': starters_rows,
                'entries': ent, 'runs': [{**r, 'lu': ' + '.join(name.get(x, x) for x in r['lu'])} for r in rival_runs],
                'clutch_games': clutch_games, 'clutch_players': cl_players, 'clutch_end': cl_end,
                'impact': impact, 'proj': proj, 'names': name},
        'tov': {'total': len(tovs), 'pg': r1(len(tovs) / G), 'stolen': sum(1 for t in tovs if t.get('stolen')),
                'pts': sum(t.get('pts', 0) for t in tovs), 'types': tov_types, 'bins': bins, 'byq': by_q, 'players': tov_pl,
                'games': tov_games, 'lus': lu_tov, 'auto': auto_tov(tov_types, tov_pl, bins, len(tovs), G)},
        'def': {'shots': [s[:7] for s in shots_o], 'zones': zones_tbl(shots_o), 'zones_u': zones_tbl(shots_u), 'types': types_tbl(shots_o),
                'players': def_pl, 'origin': origin, 'hurt': hurt, 'efg': s_team.get('oefg_r'),
                'auto': auto_def(zones_tbl(shots_o), def_pl, origin, G)},
        'fat': {'seq': fat('fsT', SEQ), 'acc': fat('faT', ACC), 'curves': curves, 'split': split,
                'auto': auto_fat(fat('fsT', SEQ), split)},
        'fichas': fichas,
    }


def ridge(A, played, name, lus, lam=60.0):
    try:
        import numpy as np
    except ImportError:
        return [], []
    rows = [(r['ps'], r['net'], r['poss']) for r in lus if r['net'] is not None and r['poss'] and r['poss'] > 0]
    if not rows:
        return [], []
    idx = {k: i for i, k in enumerate(played)}
    X = np.zeros((len(rows), len(played)))
    y = np.zeros(len(rows))
    w = np.zeros(len(rows))
    for i, (ps, net, poss) in enumerate(rows):
        for p in ps:
            if p in idx:
                X[i, idx[p]] = 1
        y[i], w[i] = net, poss
    mu = np.average(y, weights=w)
    W = np.diag(w)
    beta = np.linalg.solve(X.T @ W @ X + lam * np.eye(len(played)), X.T @ W @ (y - mu))
    impact = sorted([{'n': name[k], 'k': k, 'v': round(float(beta[idx[k]]), 1)} for k in played], key=lambda r: -r['v'])
    base = [k for k in played if A[('on', k)].sec >= 3600] if len(played) else []
    if len(base) < 7:
        base = sorted(played, key=lambda k: -A[('on', k)].sec)[:9]
    lu_min = {tuple(sorted(r['ps'])): r['min'] for r in lus}
    proj = []
    for c in itertools.combinations(base, 5):
        v = mu + sum(beta[idx[k]] for k in c)
        proj.append({'n': ' + '.join(name[k] for k in c), 'v': round(float(v), 1), 'min': lu_min.get(tuple(sorted(c)), 0)})
    proj.sort(key=lambda r: -r['v'])
    return impact, proj[:10]


# ---------- lecturas automáticas (frases a partir de los números) ----------
def auto_team(t, factors, zones, prow, bt, bo, G):
    F = {f['k']: f for f in factors}
    fort, deb = [], []
    for f in factors:
        if f['adv'] == 'nosotros':
            fort.append(f"{f['k']}: {f['u']} contra {f['o']} de los rivales.")
        elif f['adv'] == 'rivales':
            deb.append(f"{f['k']}: {f['u']} contra {f['o']} de los rivales.")
    best = max((z for z in zones if z['a'] >= 5), key=lambda z: z['pps'] or 0, default=None)
    worst = min((z for z in zones if z['a'] >= 5), key=lambda z: z['pps'] if z['pps'] is not None else 9, default=None)
    if best:
        fort.insert(0, f"Mejor zona de tiro: {best['z'].lower()} ({best['m']}/{best['a']}, {best['p']}%, {best['pps']} puntos por tiro).")
    if worst and worst is not best:
        deb.insert(0, f"Zona menos productiva: {worst['z'].lower()} ({worst['m']}/{worst['a']}, {worst['p']}%, {worst['pps']} puntos por tiro).")
    qd = t['qd']
    bad_q = [i for i in range(4) if qd[i] < 0]
    if bad_q:
        deb.append('Cuartos con diferencia negativa en la temporada: ' + ', '.join(f"{i + 1}.º ({qd[i]})" for i in bad_q) + '.')
    lead = sorted(prow, key=lambda r: -(r['pts'] or 0))[:3]
    watch = [f"{r['n']}: {r['pts']} pts, {r['reb']} reb y {r['ast']} ast por partido; {r['fgp']}% de campo, {r['tp']} en triples, +/- {r['pm']:+d}." for r in lead]
    return {'fort': fort[:6], 'deb': deb[:6], 'watch': watch}


def auto_tov(types, pl, bins, n, G):
    out = []
    if types:
        t0 = types[0]
        out.append(f"La pérdida más común es {t0['t'].lower()}: {t0['n']} de {n} ({t0['p']}%), y le dio {t0['pts']} puntos al rival.")
    worst = max(pl, key=lambda r: r['tov'], default=None)
    if worst and worst['tov']:
        out.append(f"{worst['n']} es quien más pierde: {worst['tov']} ({worst['p40']} por 40 min), {worst['pct']}% de sus posesiones.")
    flat = [(bins[q][b], q, b) for q in range(4) for b in range(4)]
    top = max(flat)
    if top[0]:
        out.append(f"Tramo más crítico: {top[1] + 1}.º cuarto, minutos {top[2] * 2.5:g}–{(top[2] + 1) * 2.5:g} ({top[0]} pérdidas).")
    return out


def auto_def(zones, dpl, origin, G):
    out = []
    z = max((z for z in zones if z['a']), key=lambda z: z['share'], default=None)
    if z:
        out.append(f"El rival tira más desde {z['z'].lower()} ({z['share']}% de sus tiros) y ahí mete {z['p']}%.")
    good = [r for r in dpl if r['dif'] is not None and r['min'] >= 10]
    if good:
        b = min(good, key=lambda r: r['dif'])
        w = max(good, key=lambda r: r['dif'])
        out.append(f"Con {b['n']} en cancha el rival tira {b['efgcon']}% efectivo y sin él {b['efgsin']}% ({b['dif']:+}).")
        if w is not b:
            out.append(f"Con {w['n']} en cancha el rival tira {w['efgcon']}% efectivo y sin él {w['efgsin']}% ({w['dif']:+}).")
    if origin:
        pint = sum(o['pintura'] for o in origin) / G
        out.append(f"El rival anota {pint:.1f} puntos por partido en la pintura y {sum(o['perdida'] for o in origin) / G:.1f} tras nuestras pérdidas.")
    return out


def auto_fat(seq, split):
    out = []
    vals = [s for s in seq if s['net'] is not None]
    if vals:
        b = max(vals, key=lambda s: s['net'])
        w = min(vals, key=lambda s: s['net'])
        out.append(f"El equipo rinde mejor cuando sus jugadores llevan {b['b']} seguidos en cancha (net {b['net']:+}) y peor con {w['b']} ({w['net']:+}).")
    if split:
        lng = max(split, key=lambda r: r['prom'] or 0)
        out.append(f"{lng['n']} juega los tramos más largos: {lng['prom']} min en promedio, el más largo de {lng['max']} min.")
    return out


def auto_player(r, S, mp, team_ts, bt, tot_sec, sh, zones_tbl):
    fort, work = [], []
    if r['ts'] is not None and team_ts and r['ts'] > team_ts + 2:
        fort.append(f"Anota con buena eficiencia: {r['ts']}% de tiro verdadero contra {team_ts:.1f}% del equipo.")
    elif r['ts'] is not None and team_ts and r['ts'] < team_ts - 4 and S('fga') >= 5:
        work.append(f"Eficiencia baja: {r['ts']}% de tiro verdadero contra {team_ts:.1f}% del equipo.")
    zs = [z for z in zones_tbl(sh) if z['a'] >= 3]
    if zs:
        b = max(zs, key=lambda z: z['pps'] or 0)
        fort.append(f"Su mejor zona es {b['z'].lower()}: {b['m']}/{b['a']} ({b['p']}%).")
    if mp:
        team_reb40 = (bt['ReboundsOffensive'] + bt['ReboundsDefensive']) / (tot_sec / 60) * 40 / 5 if tot_sec else 0
        reb40 = S('reb') / mp * 40
        if reb40 > team_reb40 * 1.3:
            fort.append(f"Reboteador: {reb40:.1f} rebotes por 40 min (promedio por jugador del equipo {team_reb40:.1f}).")
        ast40 = S('ast') / mp * 40
        if ast40 >= 4:
            fort.append(f"Genera juego: {ast40:.1f} asistencias por 40 min.")
        tov40 = S('tov') / mp * 40
        team_tov40 = bt['Turnovers'] / (tot_sec / 60) * 40 / 5 if tot_sec else 0
        if tov40 > team_tov40 * 1.25 and S('tov') >= 2:
            work.append(f"Pierde {tov40:.1f} balones por 40 min (promedio por jugador del equipo {team_tov40:.1f}).")
        pf40 = S('pf') / mp * 40
        if pf40 >= 5:
            work.append(f"Problemas de faltas: {pf40:.1f} por 40 min.")
    if S('fta') >= 4 and S('ftm') / S('fta') < 0.65:
        work.append(f"Tiros libres: {S('ftm')}/{S('fta')} ({S('ftm') / S('fta') * 100:.0f}%).")
    return fort, work
