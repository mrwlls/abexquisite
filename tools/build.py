"""Genera public/index.html a partir de los data.json de FIBA.
Uso: python3 -I tools/build.py [rama]   (por defecto: varonil)
- data/<rama>/<id_fiba>.json : un archivo por partido
- data/calendario.csv        : id,rama,jornada,fecha (AAAA-MM-DD)
- data/equipos.csv           : nombre_fiba,nombre,codigo,rama  (unifica nombres y abreviaturas)"""
import json, sys, os, re, csv, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import playerstats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rama = sys.argv[1] if len(sys.argv) > 1 else 'varonil'
src = os.path.join(ROOT, 'data', rama)
tpl = os.path.join(ROOT, 'tools', 'template.html')
out = os.path.join(ROOT, 'public', 'index.html')


def read_csv(name):
    p = os.path.join(ROOT, 'data', name)
    if not os.path.exists(p):
        return []
    with open(p, encoding='utf-8') as f:
        return list(csv.DictReader(f))


CAL = {r['id']: r for r in read_csv('calendario.csv') if r.get('rama', rama) == rama}
TEAMS = {r['nombre_fiba'].strip().upper(): r for r in read_csv('equipos.csv')}

PL_KEYS = {
    'min': 'sMinutes', 'pts': 'sPoints', 'fgm': 'sFieldGoalsMade', 'fga': 'sFieldGoalsAttempted',
    'tpm': 'sThreePointersMade', 'tpa': 'sThreePointersAttempted', 'ftm': 'sFreeThrowsMade',
    'fta': 'sFreeThrowsAttempted', 'oreb': 'sReboundsOffensive', 'dreb': 'sReboundsDefensive',
    'reb': 'sReboundsTotal', 'ast': 'sAssists', 'stl': 'sSteals', 'blk': 'sBlocks', 'tov': 'sTurnovers',
    'pf': 'sFoulsPersonal', 'fd': 'sFoulsOn', 'pm': 'sPlusMinusPoints', 'val': 'eff_5',
    'p2c': 'sPointsSecondChance',
}
TM_KEYS = {
    'fgm': 'tot_sFieldGoalsMade', 'fga': 'tot_sFieldGoalsAttempted', 'tpm': 'tot_sThreePointersMade',
    'tpa': 'tot_sThreePointersAttempted', 'ftm': 'tot_sFreeThrowsMade', 'fta': 'tot_sFreeThrowsAttempted',
    'oreb': 'tot_sReboundsOffensive', 'dreb': 'tot_sReboundsDefensive', 'reb': 'tot_sReboundsTotal',
    'ast': 'tot_sAssists', 'tov': 'tot_sTurnovers', 'stl': 'tot_sSteals', 'blk': 'tot_sBlocks',
    'pf': 'tot_sFoulsPersonal', 'paint': 'tot_sPointsInThePaint', 'p2c': 'tot_sPointsSecondChance',
    'fb': 'tot_sPointsFastBreak', 'pto': 'tot_sPointsFromTurnovers', 'bench': 'tot_sBenchPoints',
    'lead': 'tot_sBiggestLead', 'run': 'tot_sBiggestScoringRun',
}


def clock_secs(c):
    m, s = c.split(':')[:2]
    return int(m) * 60 + int(s)


def game(path, gid):
    d = json.load(open(path))
    teams = []
    for t in ('1', '2'):
        tm = d['tm'][t]
        q = [tm.get('p%d_score' % i, 0) for i in range(1, 5)]
        if 'ot_score' in tm:
            q.append(tm['ot_score'])
        players = []
        for pno, p in tm['pl'].items():
            row = {k: p.get(v, 0) for k, v in PL_KEYS.items()}
            row.update(pno=int(pno), n=p['name'], fn=p.get('firstName', ''), ln=p.get('familyName', ''),
                       num=p.get('shirtNumber', ''), pos=p.get('playingPosition', ''), st=p.get('starter', 0))
            players.append(row)
        players.sort(key=lambda r: (-r['st'], -clock_secs(r['min'] + ':0') if r['min'] else 0))
        alias = TEAMS.get(tm['name'].strip().upper(), {})
        teams.append({
            'name': alias.get('nombre') or tm['name'], 'code': alias.get('codigo') or tm['code'], 'coach': tm.get('coach', '').title(),
            'score': tm['score'], 'q': q, 'pl': players,
            'tot': {k: tm.get(v, 0) for k, v in TM_KEYS.items()},
            # x, y (0-100), anotado, '2'/'3', pno, periodo (5+ = TE), tipo de tiro
            'shots': [[round(s['x'], 1), round(s['y'], 1), s['r'], s['actionType'][0], s['pno'],
                       s['per'] + (4 if s.get('perType') == 'OVERTIME' else 0), s.get('subType', ''), s['actionNumber']] for s in tm['shot']],
        })
    nper = max(len(t['q']) for t in teams)
    for t in teams:
        t['q'] += [0] * (nper - len(t['q']))
    # estadísticas por cuarto de cada jugador (calculadas del play-by-play) y asistencias pasador->tirador
    per_stats, assists = playerstats.compute(d, nper)
    for msg in playerstats.check(d, per_stats):
        print('  aviso', gid, msg)
    for ti, t in enumerate(teams):
        for p in t['pl']:
            p['pq'] = [[l[k] for k in playerstats.FIELDS] for l in per_stats[str(ti + 1)][p['pno']]]
    links = [[int(a[0]), a[1], a[2], a[3], a[4]] for a in assists]
    pbp = []
    for e in sorted(d['pbp'], key=lambda e: e['actionNumber']):
        per = e['period'] + (4 if e['periodType'] == 'OVERTIME' else 0)
        plen = 300 if e['periodType'] == 'OVERTIME' else 600
        start = 2400 + 300 * (e['period'] - 1) if e['periodType'] == 'OVERTIME' else 600 * (e['period'] - 1)
        el = start + plen - clock_secs(e['clock'])
        pbp.append([per, e['gt'], e['tno'], e.get('pno', 0), e.get('player', ''), e['actionType'],
                    e.get('subType', ''), e.get('success', 0), int(e['s1'] or 0), int(e['s2'] or 0),
                    el, 1 if e.get('scoring') and e.get('success') and e['actionType'] in ('2pt', '3pt', 'freethrow') else 0])
    off = d.get('officials', {})
    refs = [re.sub(r'\s+', ' ', off[k]['name']).strip().title() for k in sorted(off) if k.startswith('referee')]
    cal = CAL.get(gid, {})
    return {'id': gid, 'jornada': cal.get('jornada', ''), 'fecha': cal.get('fecha', ''), 'teams': teams, 'pbp': pbp, 'ast': links, 'att': d.get('attendance'), 'refs': refs,
            'ot': nper > 4}


games = []
for f in sorted(os.listdir(src)):
    if f.endswith('.json'):
        games.append(game(os.path.join(src, f), f[:-5]))
games.sort(key=lambda g: (g['fecha'] or '9999', g['id']))
os.makedirs(os.path.dirname(out), exist_ok=True)

# logos: data/logos/<CODIGO>.png|jpg|webp -> public/logos/
logos = {}
ldir = os.path.join(ROOT, 'data', 'logos')
odir = os.path.join(ROOT, 'public', 'logos')
if os.path.isdir(ldir):
    os.makedirs(odir, exist_ok=True)
    for f in sorted(os.listdir(ldir)):
        code, ext = os.path.splitext(f)
        if ext.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.svg'):
            shutil.copyfile(os.path.join(ldir, f), os.path.join(odir, f))
            logos[code.upper()] = 'logos/' + f
html = open(tpl, encoding='utf-8').read().replace('/*__DATA__*/null', json.dumps(games, ensure_ascii=False, separators=(',', ':')))
html = html.replace('/*__LOGOS__*/{}', json.dumps(logos))
open(out, 'w', encoding='utf-8').write(html)
print('partidos:', [(g['id'], g['jornada'], g['fecha'], g['teams'][0]['code'], g['teams'][0]['score'], g['teams'][1]['code'], g['teams'][1]['score']) for g in games])
print('bytes:', len(html))
