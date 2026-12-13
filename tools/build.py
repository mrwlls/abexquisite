"""Genera public/index.html a partir de los data.json de FIBA.
Uso: python3 -I tools/build.py [rama]   (por defecto: varonil)
- data/<rama>/<id_fiba>.json : un archivo por partido
- data/calendario.csv        : id,rama,jornada,fecha (AAAA-MM-DD),hora (HH:MM),sede
- data/equipos.csv           : nombre_fiba,nombre,codigo,rama  (unifica nombres y abreviaturas)"""
import json, sys, os, re, csv, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import playerstats
import coachstats
import season
import base64, hashlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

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


import unicodedata, datetime


def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFD', x or '') if unicodedata.category(c) != 'Mn').upper().strip()


# plantillas: data/plantillas/<CODIGO>.csv (numero,nombres,apellido_paterno,...) y staff.csv
ROSTERS, STAFF = {}, {}
_pdir = os.path.join(ROOT, 'data', 'plantillas')
if os.path.isdir(_pdir):
    for f in sorted(os.listdir(_pdir)):
        if f == 'staff.csv':
            for r in csv.DictReader(open(os.path.join(_pdir, f), encoding='utf-8')):
                STAFF.setdefault(r['equipo'], []).append({'rol': r['rol'], 'nombre': r['nombre']})
        elif f.endswith('.csv'):
            ROSTERS[f[:-4].upper()] = list(csv.DictReader(open(os.path.join(_pdir, f), encoding='utf-8')))
TODAY = datetime.date.today()


def age(born):
    try:
        b = datetime.date.fromisoformat(born)
    except ValueError:
        return None
    return TODAY.year - b.year - ((TODAY.month, TODAY.day) < (b.month, b.day))


def roster_public(code):
    out = []
    for r in ROSTERS.get(code, []):
        first = r['nombres'].split()[0]
        out.append({'num': r['numero'], 'full': f"{r['nombres']} {r['apellido_paterno']} {r['apellido_materno']}".strip(),
                    'name': f"{first} {r['apellido_paterno']}", 'pos': r.get('posicion', ''),
                    'alt': r.get('estatura_cm', ''), 'peso': r.get('peso_kg', ''), 'edad': age(r.get('nacimiento', ''))})
    return out


def apply_roster(code, p, gid):
    for r in ROSTERS.get(code, []):
        if str(r['numero']) != str(p['num']):
            continue
        if norm(r['apellido_paterno']) != norm(p['ln']) and norm(r['apellido_paterno']) not in norm(p['ln']):
            print(f"  aviso {gid}: #{p['num']} es '{p['fn']} {p['ln']}' en FIBA pero '{r['nombres']} {r['apellido_paterno']}' en la plantilla de {code}; no se cambió")
            return
        first = r['nombres'].split()[0]
        p.update(fn=first, ln=r['apellido_paterno'], n=f"{first[0]}. {r['apellido_paterno']}",
                 full=f"{r['nombres']} {r['apellido_paterno']} {r['apellido_materno']}".strip(),
                 rpos=r.get('posicion', ''), alt=r.get('estatura_cm', ''), peso=r.get('peso_kg', ''),
                 edad=age(r.get('nacimiento', '')))
        return


COACH = {}
RAWS = []   # (gid, data.json, calendario, nombres) para el tablero de temporada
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
    'lchg': 'tot_sLeadChanges', 'ties': 'tot_sTimesScoresLevel', 'tlead': 'tot_sTimeLeading',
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
        code_final = (TEAMS.get(tm['name'].strip().upper(), {}).get('codigo') or tm['code'])
        for row in players:
            apply_roster(code_final, row, gid)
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
    COACH[gid] = coachstats.compute(d, nper)   # solo para el apartado cifrado de coaches
    for ti, t in enumerate(teams):
        d['tm'][str(ti + 1)]['_code'] = t['code']
        d['tm'][str(ti + 1)]['_name'] = t['name']
    RAWS.append((gid, d, CAL.get(gid, {}), {str(ti + 1): {p['pno']: (p['n'], p['num']) for p in t['pl']} for ti, t in enumerate(teams)}))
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
    return {'id': gid, 'jornada': cal.get('jornada', ''), 'fecha': cal.get('fecha', ''),
            'hora': cal.get('hora', ''), 'sede': cal.get('sede', ''), 'teams': teams, 'pbp': pbp, 'ast': links, 'att': d.get('attendance'), 'refs': refs,
            'ot': nper > 4}


games = []
for f in sorted(os.listdir(src)):
    if f.endswith('.json'):
        games.append(game(os.path.join(src, f), f[:-5]))
games.sort(key=lambda g: (g['fecha'] or '9999', g['hora'] or '', g['id']))
RAW_BY_ID = {r[0]: r[1] for r in RAWS}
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
# fotos: data/fotos/<CODIGO>/<numero>.jpg|png -> public/fotos/<CODIGO>/<numero>.jpg (recorte a la cara)
fotos = {}
fdir = os.path.join(ROOT, 'data', 'fotos')
if os.path.isdir(fdir):
    from PIL import Image
    for code in sorted(os.listdir(fdir)):
        cdir = os.path.join(fdir, code)
        if not os.path.isdir(cdir):
            continue
        os.makedirs(os.path.join(ROOT, 'public', 'fotos', code), exist_ok=True)
        for f in sorted(os.listdir(cdir)):
            num, ext = os.path.splitext(f)
            if ext.lower() not in ('.jpg', '.jpeg', '.png', '.webp'):
                continue
            im = Image.open(os.path.join(cdir, f)).convert('RGB')
            w, h = im.size
            side = int(min(w * 0.62, h * 0.62))
            x0, y0 = (w - side) // 2, int(h * 0.06)
            # ubica la cabeza: primera fila con pelo oscuro sobre la pared clara
            g = im.convert('L')
            px = g.load()
            top = None
            for y in range(int(h * 0.6)):
                dark = [x for x in range(int(w * 0.15), int(w * 0.85)) if px[x, y] < 90]
                if len(dark) > w * 0.04:
                    top = y
                    break
            if top is not None:
                band = [x for y in range(top, min(h, top + int(h * 0.08)), 2)
                        for x in range(0, w, 2) if px[x, y] < 90]
                if band:
                    band.sort()
                    hw = band[int(len(band) * 0.95)] - band[int(len(band) * 0.05)]   # ancho del pelo
                    side = int(max(w * 0.35, min(w * 0.75, hw * 2.6)))
                    cx = sum(band) / len(band)
                    x0 = int(max(0, min(w - side, cx - side / 2)))
                y0 = max(0, min(h - side, top - int(side * 0.16)))
            im.crop((x0, y0, x0 + side, y0 + side)).resize((256, 256), Image.LANCZOS).save(
                os.path.join(ROOT, 'public', 'fotos', code, num + '.jpg'), quality=88)
            fotos.setdefault(code.upper(), {})[num] = f'fotos/{code}/{num}.jpg'
html = open(tpl, encoding='utf-8').read().replace('/*__DATA__*/null', json.dumps(games, ensure_ascii=False, separators=(',', ':')))
html = html.replace('/*__LOGOS__*/{}', json.dumps(logos))
html = html.replace('/*__FOTOS__*/{}', json.dumps(fotos))

# apartado de coaches: se cifra con AES-256-GCM; la clave sale de la contraseña (PBKDF2-SHA256)
pw_file = os.path.join(ROOT, 'data', 'secretos', 'coaches.txt')
if os.path.exists(pw_file):
    pw = open(pw_file, encoding='utf-8').read().strip()
    salt_file = os.path.join(ROOT, 'data', 'secretos', 'coaches_salt.txt')
    salt = bytes.fromhex(open(salt_file).read().strip()) if os.path.exists(salt_file) else os.urandom(16)
    iv, iters = os.urandom(12), 310000
    key = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt, iters, 32)
    OWN = 'AZT'   # equipo propio para el tablero de temporada
    own = sorted([r for r in RAWS if OWN in (r[1]['tm']['1'].get('_code'), r[1]['tm']['2'].get('_code'))], key=lambda r: (r[2].get('fecha') or '9999', r[0]))
    names = {r[0]: r[3] for r in own}
    seas = season.build([(g, d, c) for g, d, c, _ in own], OWN, lambda u, pno, d: next(v[u][pno] for k, v in names.items() if RAW_BY_ID[k] is d)) if own else None
    payload = {'games': COACH, 'season': seas, 'own': OWN}
    plain = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    ct = AESGCM(key).encrypt(iv, plain, None)
    b64 = lambda x: base64.b64encode(x).decode()
    html = html.replace('/*__COACH__*/null', json.dumps({'s': b64(salt), 'i': b64(iv), 'c': b64(ct), 'n': iters}))
    assert pw not in html
else:
    print('  aviso: no hay contraseña de coaches (data/secretos/coaches.txt); el apartado queda vacío')
html = html.replace('/*__ROSTERS__*/{}', json.dumps({c: {'players': roster_public(c), 'staff': STAFF.get(c, [])} for c in set(ROSTERS) | set(STAFF)}, ensure_ascii=False))
open(out, 'w', encoding='utf-8').write(html)
print('partidos:', [(g['id'], g['jornada'], g['fecha'], g['teams'][0]['code'], g['teams'][0]['score'], g['teams'][1]['code'], g['teams'][1]['score']) for g in games])
print('bytes:', len(html))
