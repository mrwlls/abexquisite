"""Estadísticas por jugador y por periodo a partir del play-by-play de FIBA.
Devuelve, para cada equipo, {pno: [linea_periodo_1, ..., linea_periodo_n]} y la lista de asistencias."""

FIELDS = ['sec', 'pts', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'oreb', 'dreb', 'reb',
          'ast', 'stl', 'blk', 'tov', 'pf', 'fd', 'blkr', 'pm']
FOULS = {'personal', 'offensive', 'technical', 'flagrant', 'unsportsmanlike', 'disqualifying'}


def period_index(e):
    return e['period'] - 1 + (4 if e['periodType'] == 'OVERTIME' else 0)


def elapsed(e):
    m, s = e['clock'].split(':')[:2]
    left = int(m) * 60 + int(s)
    if e['periodType'] == 'OVERTIME':
        return 2400 + 300 * (e['period'] - 1) + 300 - left
    return 600 * (e['period'] - 1) + 600 - left


def compute(d, nper):
    pbp = sorted(d['pbp'], key=lambda e: e['actionNumber'])
    by_num = {e['actionNumber']: e for e in pbp}
    stats = {t: {int(p): [dict.fromkeys(FIELDS, 0) for _ in range(nper)] for p in d['tm'][t]['pl']} for t in ('1', '2')}
    oncourt = {t: {int(p) for p, v in d['tm'][t]['pl'].items() if v.get('starter')} for t in ('1', '2')}
    assists = []  # (tno, pasador, tirador, actionNumber del tiro, puntos)
    prev_el, prev_s = 0, (0, 0)
    for e in pbp:
        per = min(period_index(e), nper - 1)
        el = elapsed(e)
        # minutos: el tiempo transcurrido desde el evento anterior es de quienes estaban en cancha
        if el > prev_el:
            for t in ('1', '2'):
                for p in oncourt[t]:
                    if p in stats[t]:
                        stats[t][p][per]['sec'] += el - prev_el
        prev_el = el
        # +/-: cambio de marcador repartido entre los que estaban en cancha
        s = (int(e['s1'] or 0), int(e['s2'] or 0))
        d1, d2 = s[0] - prev_s[0], s[1] - prev_s[1]
        if d1 or d2:
            for t, sign in (('1', d1 - d2), ('2', d2 - d1)):
                for p in oncourt[t]:
                    if p in stats[t]:
                        stats[t][p][per]['pm'] += sign
        prev_s = s
        t, pno, typ, sub, ok = str(e.get('tno', 0)), e.get('pno', 0), e['actionType'], e.get('subType', ''), e.get('success', 0)
        if t not in stats or pno not in stats[t]:
            continue
        r = stats[t][pno][per]
        if typ == 'substitution':
            (oncourt[t].add if sub == 'in' else oncourt[t].discard)(pno)
        elif typ in ('2pt', '3pt'):
            r['fga'] += 1
            if typ == '3pt':
                r['tpa'] += 1
            if ok:
                r['fgm'] += 1
                r['pts'] += 3 if typ == '3pt' else 2
                if typ == '3pt':
                    r['tpm'] += 1
            if 'blocked' in e.get('qualifier', []):
                r['blkr'] += 1
        elif typ == 'freethrow':
            r['fta'] += 1
            if ok:
                r['ftm'] += 1
                r['pts'] += 1
        elif typ == 'rebound':
            r['oreb' if sub == 'offensive' else 'dreb'] += 1
            r['reb'] += 1
        elif typ == 'assist':
            r['ast'] += 1
            shot = by_num.get(e.get('previousAction'))
            if shot and shot.get('pno'):
                pts = {'2pt': 2, '3pt': 3}.get(shot['actionType'], 1)
                assists.append((t, pno, shot['pno'], shot['actionNumber'], pts))
        elif typ == 'steal':
            r['stl'] += 1
        elif typ == 'block':
            r['blk'] += 1
        elif typ == 'turnover':
            r['tov'] += 1
        elif typ == 'foul' and sub in FOULS:
            r['pf'] += 1
        elif typ == 'foulon':
            r['fd'] += 1
    return stats, assists


def check(d, stats):
    """Compara la suma por periodos contra el box score de FIBA. Devuelve lista de diferencias."""
    keys = {'pts': 'sPoints', 'fgm': 'sFieldGoalsMade', 'fga': 'sFieldGoalsAttempted', 'tpm': 'sThreePointersMade',
            'ftm': 'sFreeThrowsMade', 'fta': 'sFreeThrowsAttempted', 'reb': 'sReboundsTotal', 'ast': 'sAssists',
            'stl': 'sSteals', 'blk': 'sBlocks', 'tov': 'sTurnovers', 'pf': 'sFoulsPersonal', 'fd': 'sFoulsOn',
            'pm': 'sPlusMinusPoints'}
    diffs = []
    for t in ('1', '2'):
        for pno, p in d['tm'][t]['pl'].items():
            lines = stats[t][int(pno)]
            for k, fk in keys.items():
                tot = sum(l[k] for l in lines)
                if tot != p.get(fk, 0):
                    diffs.append(f"{p['name']} {k}: pbp {tot} / box {p.get(fk, 0)}")
            m, s = p.get('sMinutes', '0:00').split(':')
            box = int(m) * 60 + int(s)
            sec = sum(l['sec'] for l in lines)
            if abs(sec - box) > 5:
                diffs.append(f"{p['name']} min: pbp {sec//60}:{sec%60:02d} / box {p.get('sMinutes')}")
    return diffs
