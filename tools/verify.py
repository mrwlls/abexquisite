"""Verifica data.json de FIBA antes de agregarlos a la liga.
Uso: python3 -I tools/verify.py <rama> <archivo.json> [<archivo.json> ...]
Revisa: que el partido esté terminado, que cuadren marcadores, que no esté repetido
y que los equipos existan en data/equipos.csv. No modifica nada: solo reporta."""
import json, sys, os, csv, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def signature(d):
    t = d['tm']
    key = [t['1']['name'], t['2']['name'], t['1']['score'], t['2']['score']]
    key += [(e['actionNumber'], e['actionType'], e.get('subType', ''), e.get('gt', '')) for e in d['pbp'][:40]]
    return hashlib.sha1(json.dumps(key).encode()).hexdigest()


def load_teams():
    path = os.path.join(ROOT, 'data', 'equipos.csv')
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return {r['nombre_fiba'].strip().upper(): r for r in csv.DictReader(f)}


def check(path, rama, existing, teams):
    errs, warns = [], []
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        return [f'no es un JSON válido ({e})'], [], None
    if 'tm' not in d or 'pbp' not in d:
        return ['no parece un data.json de FIBA LiveStats (faltan tm/pbp)'], [], None
    a, b = d['tm']['1'], d['tm']['2']
    if not any(e['actionType'] == 'game' and e.get('subType') == 'end' for e in d['pbp']):
        errs.append('el partido no está terminado (no hay evento de fin de partido)')
    for t in (a, b):
        q = sum(t.get(f'p{i}_score', 0) for i in range(1, 5)) + t.get('ot_score', 0)
        if q != t['score']:
            errs.append(f"{t['name']}: los cuartos suman {q} pero el marcador es {t['score']}")
        pts = sum(p.get('sPoints', 0) for p in t['pl'].values())
        if pts != t['score']:
            errs.append(f"{t['name']}: los jugadores suman {pts} pts pero el marcador es {t['score']}")
        if not any(p.get('sMinutes', '0:00') not in ('0:00', '') for p in t['pl'].values()):
            errs.append(f"{t['name']}: ningún jugador tiene minutos")
        if teams and t['name'].strip().upper() not in teams:
            warns.append(f"equipo nuevo o con nombre distinto: '{t['name']}' (agregar a data/equipos.csv)")
        elif teams:
            r = teams[t['name'].strip().upper()]
            if r.get('rama') and r['rama'] != rama:
                errs.append(f"'{t['name']}' está registrado en la rama {r['rama']}, no en {rama}")
    last = max(d['pbp'], key=lambda e: e['actionNumber'])
    if (int(last['s1'] or 0), int(last['s2'] or 0)) != (a['score'], b['score']):
        errs.append(f"el play-by-play termina {last['s1']}-{last['s2']} pero el marcador es {a['score']}-{b['score']}")
    if a['score'] == b['score']:
        errs.append('marcador empatado')
    sig = signature(d)
    if sig in existing:
        errs.append(f'partido repetido: ya está cargado como {existing[sig]}')
    coaches = (a.get('coach', ''), b.get('coach', ''))
    if any(not c for c in coaches):
        warns.append('falta el nombre de algún entrenador')
    summary = f"{a['name']} {a['score']} - {b['score']} {b['name']}" + (' (TE)' if d.get('inOT') or a.get('ot_score') else '')
    return errs, warns, (sig, summary)


def main():
    rama, files = sys.argv[1], sys.argv[2:]
    folder = os.path.join(ROOT, 'data', rama)
    existing = {}
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f.endswith('.json'):
                existing[signature(json.load(open(os.path.join(folder, f), encoding='utf-8')))] = f
    teams = load_teams()
    ok = True
    for path in files:
        errs, warns, info = check(path, rama, existing, teams)
        name = os.path.basename(path)
        print(('OK    ' if not errs else 'ERROR ') + name + (f'  ->  {info[1]}' if info else ''))
        for e in errs:
            print('   x ' + e)
        for w in warns:
            print('   ! ' + w)
        if errs:
            ok = False
        elif info:
            existing[info[0]] = name
    sys.exit(0 if ok else 1)


main()
