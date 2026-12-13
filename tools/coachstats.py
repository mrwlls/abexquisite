"""Estadísticas para el apartado de coaches, a partir del play-by-play de FIBA:
quintetos, rotación, con/sin jugador, momentos clave (clutch), tiempos muertos y eficiencia."""
from playerstats import period_index, elapsed

FOULS = {'personal', 'offensive', 'technical', 'flagrant', 'unsportsmanlike', 'disqualifying'}


def compute(d, nper):
    pbp = sorted(d['pbp'], key=lambda e: e['actionNumber'])
    total = 2400 + 300 * max(0, nper - 4)
    teams = ('1', '2')
    on = {t: {int(p) for p, v in d['tm'][t]['pl'].items() if v.get('starter')} for t in teams}
    start = {t: {p: 0 for p in on[t]} for t in teams}
    stints = {t: {} for t in teams}
    fouls = {t: {} for t in teams}
    lineups = {t: {} for t in teams}
    onoff = {t: {} for t in teams}          # pno -> [sec, pf, pa]
    clutch_sec = 0
    clutch_team = {t: dict(pts=0, fgm=0, fga=0, ftm=0, fta=0, tov=0) for t in teams}
    clutch_pl = {t: {} for t in teams}
    timeouts = []
    prev_el, prev = 0, (0, 0)

    def lu(t):
        key = tuple(sorted(on[t]))
        return lineups[t].setdefault(key, [0, 0, 0])   # sec, pf, pa

    def is_clutch(per, el, score):
        if per < 3:
            return False
        if per == 3 and el < 2100:
            return False
        return abs(score[0] - score[1]) <= 5

    for e in pbp:
        per = min(period_index(e), nper - 1)
        el = elapsed(e)
        dt = el - prev_el
        if dt > 0:
            for t in teams:
                lu(t)[0] += dt
                for p in on[t]:
                    onoff[t].setdefault(p, [0, 0, 0])[0] += dt
            if is_clutch(per, el, prev):
                clutch_sec += dt
            prev_el = el
        s = (int(e['s1'] or 0), int(e['s2'] or 0))
        d1, d2 = s[0] - prev[0], s[1] - prev[1]
        if d1 or d2:
            for t, pf, pa in (('1', d1, d2), ('2', d2, d1)):
                r = lu(t)
                r[1] += max(pf, 0)
                r[2] += max(pa, 0)
                for p in on[t]:
                    o = onoff[t].setdefault(p, [0, 0, 0])
                    o[1] += max(pf, 0)
                    o[2] += max(pa, 0)
        clutch_now = is_clutch(per, el, prev)
        prev = s
        t, pno, typ, sub, ok = str(e.get('tno', 0)), e.get('pno', 0), e['actionType'], e.get('subType', ''), e.get('success', 0)
        if typ == 'timeout' and t in teams:
            timeouts.append({'t': int(t), 'per': per, 'gt': e['gt'], 'el': el, 's': list(s), 'i': e['actionNumber']})
        if t not in teams:
            continue
        if typ == 'substitution' and pno:
            if sub == 'in':
                on[t].add(pno)
                start[t][pno] = el
            else:
                if pno in on[t]:
                    stints[t].setdefault(pno, []).append([start[t].get(pno, 0), el])
                on[t].discard(pno)
        elif typ == 'foul' and sub in FOULS and pno:
            fouls[t].setdefault(pno, []).append(el)
        if clutch_now and pno:
            c = clutch_pl[t].setdefault(pno, dict(pts=0, fgm=0, fga=0, tpm=0, tpa=0, ftm=0, fta=0, reb=0, ast=0, stl=0, tov=0))
            ct = clutch_team[t]
            if typ in ('2pt', '3pt'):
                c['fga'] += 1; ct['fga'] += 1
                if typ == '3pt':
                    c['tpa'] += 1
                if ok:
                    v = 3 if typ == '3pt' else 2
                    c['fgm'] += 1; ct['fgm'] += 1; c['pts'] += v; ct['pts'] += v
                    if typ == '3pt':
                        c['tpm'] += 1
            elif typ == 'freethrow':
                c['fta'] += 1; ct['fta'] += 1
                if ok:
                    c['ftm'] += 1; ct['ftm'] += 1; c['pts'] += 1; ct['pts'] += 1
            elif typ == 'rebound':
                c['reb'] += 1
            elif typ == 'assist':
                c['ast'] += 1
            elif typ == 'steal':
                c['stl'] += 1
            elif typ == 'turnover':
                c['tov'] += 1; ct['tov'] += 1
    for t in teams:
        for p in on[t]:
            stints[t].setdefault(p, []).append([start[t].get(p, 0), total])

    # tiempos muertos: parcial de los 2 minutos siguientes y primera acción del equipo que lo pidió
    scored = [(elapsed(e), int(e['s1'] or 0), int(e['s2'] or 0)) for e in pbp]
    for to in timeouts:
        after = [x for x in scored if x[0] <= to['el'] + 120]
        end = after[-1] if after else (to['el'], *to['s'])
        mine = (end[1] - to['s'][0], end[2] - to['s'][1]) if to['t'] == 1 else (end[2] - to['s'][1], end[1] - to['s'][0])
        to['run'] = list(mine)
        first = None
        seen = False
        ft = None
        for e in pbp:
            if e['actionNumber'] == to['i']:
                seen = True
                continue
            if not seen or str(e.get('tno')) != str(to['t']):
                continue
            typ, ok = e['actionType'], e.get('success', 0)
            if typ == 'freethrow':
                ft = ft or [0, 0]
                ft[1] += 1
                ft[0] += 1 if ok else 0
                if e.get('subType', '').split('of')[0] == e.get('subType', '').split('of')[-1]:
                    first = f'Tiros libres {ft[0]}/{ft[1]}'
                    break
                continue
            if typ in ('2pt', '3pt'):
                first = (f"Anotó {'triple' if typ == '3pt' else 'de 2'}" if ok else f"Falló {'triple' if typ == '3pt' else 'tiro de 2'}")
                break
            if typ == 'turnover':
                first = 'Pérdida'
                break
        to['first'] = first or '–'
        del to['i']

    def eff(t, o):
        a, b = d['tm'][t], d['tm'][o]
        g = lambda x, k: x.get('tot_s' + k, 0)
        poss = g(a, 'FieldGoalsAttempted') - g(a, 'ReboundsOffensive') + g(a, 'Turnovers') + 0.44 * g(a, 'FreeThrowsAttempted')
        return dict(poss=poss, pts=a['score'], fga=g(a, 'FieldGoalsAttempted'), fgm=g(a, 'FieldGoalsMade'),
                    tpm=g(a, 'ThreePointersMade'), fta=g(a, 'FreeThrowsAttempted'), ftm=g(a, 'FreeThrowsMade'),
                    tov=g(a, 'Turnovers'), oreb=g(a, 'ReboundsOffensive'), odreb=g(b, 'ReboundsDefensive'))

    out = {'total': total, 'clutch_sec': clutch_sec, 'timeouts': timeouts, 'eff': [eff('1', '2'), eff('2', '1')], 'teams': []}
    for t in teams:
        out['teams'].append({
            'lineups': sorted([[list(k), v[0], v[1], v[2]] for k, v in lineups[t].items() if v[0] > 0 or v[1] or v[2]], key=lambda x: -x[1]),
            'stints': {str(p): v for p, v in stints[t].items()},
            'fouls': {str(p): v for p, v in fouls[t].items()},
            'onoff': {str(p): v for p, v in onoff[t].items()},
            'clutch': clutch_team[t],
            'clutch_pl': {str(p): v for p, v in clutch_pl[t].items()},
        })
    return out
