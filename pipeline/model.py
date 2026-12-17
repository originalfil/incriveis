"""Turns the season data (history + current) into the four datasets the page reads.

Values are produced in Russian (the language of the source page) and localised by `localize`.
"""
TEAM = 'Incríveis'
TOTAL_ROUNDS = 34
POSTPONED = 'матч перенесён'
LEAGUE, CUP = 'лига', 'кубок'

VALUES = {
    'pt': {'дома': 'casa', 'в гостях': 'fora', 'В': 'V', 'Н': 'E', 'П': 'D', 'идёт': 'em curso', 'завершён': 'concluída',
           POSTPONED: 'jogo adiado', LEAGUE: 'campeonato', CUP: 'taça'},
    'en': {'дома': 'home', 'в гостях': 'away', 'В': 'W', 'Н': 'D', 'П': 'L', 'идёт': 'ongoing', 'завершён': 'finished',
           POSTPONED: 'match postponed', LEAGUE: 'league', CUP: 'cup'},
}


def label(season):
    return season[:4] + '/' + season[7:]


def blank():
    return {'P': 0, 'Pts': 0, 'W': 0, 'D': 0, 'L': 0, 'GF': 0, 'GA': 0}


def apply(row, gf, ga):
    row['P'] += 1; row['GF'] += gf; row['GA'] += ga
    if gf > ga:
        row['W'] += 1; row['Pts'] += 3
    elif gf == ga:
        row['D'] += 1; row['Pts'] += 1
    else:
        row['L'] += 1


def standings_from_results(table, rounds):
    """League table recomputed from every played match (3 points a win, 1 a draw)."""
    st = {t['team']: blank() for t in table}
    for matches in rounds.values():
        for m in matches:
            if m['hg'] is None:
                continue
            for team, gf, ga in ((m['home'], m['hg'], m['ag']), (m['away'], m['ag'], m['hg'])):
                apply(st.setdefault(team, blank()), gf, ga)
    return st


def check_table(table, rounds):
    """Differences between the official table and the one recomputed from results."""
    st = standings_from_results(table, rounds)
    official = {t['team']: t for t in table}
    diffs = []
    for team in sorted(set(st) | set(official)):
        if team not in official:
            diffs.append({'team': team, 'field': 'team', 'official': None, 'computed': 'in results only'}); continue
        o, c = official[team], st[team]
        for key, field in (('games', 'P'), ('w', 'W'), ('d', 'D'), ('l', 'L'), ('gf', 'GF'), ('ga', 'GA'), ('pts', 'Pts')):
            if o[key] != c[field]:
                diffs.append({'team': team, 'field': key, 'official': o[key], 'computed': c[field]})
    return diffs


def season_rows(season, data, current):
    """Rows of the seasons / rounds / fixtures datasets for one season."""
    table, rounds = data['table'], {int(k): v for k, v in data['rounds'].items()}
    teams = [t['team'] for t in table]
    official = {t['team']: t for t in table}
    lab = label(season)
    played_rounds = [n for n, ms in rounds.items() if any(m['hg'] is not None for m in ms)]
    last_round = max(played_rounds) if played_rounds else 0
    st = {t: blank() for t in teams}
    round_rows, fixtures, warnings = [], [], []
    for n in range(1, TOTAL_ROUNDS + 1):
        mine = None
        for m in rounds.get(n, []):
            if TEAM in (m['home'], m['away']):
                home = m['home'] == TEAM
                mine = {'opp': m['away'] if home else m['home'], 'venue': 'дома' if home else 'в гостях',
                        'gf': None, 'ga': None, 'res': '', 'date': m.get('date')}
                if m['hg'] is not None:
                    gf, ga = (m['hg'], m['ag']) if home else (m['ag'], m['hg'])
                    mine.update(gf=gf, ga=ga, res='В' if gf > ga else 'Н' if gf == ga else 'П')
            if m['hg'] is not None:
                apply(st[m['home']], m['hg'], m['ag']); apply(st[m['away']], m['ag'], m['hg'])
        if mine and mine['res'] == '':
            fixtures.append({'round': n, 'date': mine['date'] or '', 'opp': mine['opp'], 'venue': mine['venue']})
        if n > last_round:
            continue
        # A matchday without the team is a bye only when the rest of the league played it. A matchday
        # that was not played, or holds just a stray rearranged match, gets no row (2019/20 was cut short).
        played_here = sum(1 for m in rounds.get(n, []) if m['hg'] is not None)
        if not mine and played_here < len(teams) // 4:
            continue
        rank = sorted(teams, key=lambda t: (-st[t]['Pts'], -(st[t]['GF'] - st[t]['GA']), -st[t]['GF'], t))
        pos = rank.index(TEAM) + 1
        note = POSTPONED if mine and mine['res'] == '' else ''
        x = st[TEAM]
        played = bool(mine and mine['res'])
        round_rows.append({'key': f'{lab}-{n:02d}', 'season': lab, 'round': n,
                           'opp': mine['opp'] if played else '', 'venue': mine['venue'] if played else '',
                           'gf': mine['gf'] if played else '', 'ga': mine['ga'] if played else '', 'res': mine['res'] if played else '',
                           'games': x['P'], 'pts': x['Pts'], 'gf_cum': x['GF'], 'ga_cum': x['GA'], 'pos': pos, 'note': note})
    if round_rows and round_rows[-1]['pos'] != official[TEAM]['pos']:
        # the official table decides the latest position (tie-breaks, deductions)
        if current:
            warnings.append(f'место по расчёту {round_rows[-1]["pos"]}, в официальной таблице {official[TEAM]["pos"]}: показано официальное')
        round_rows[-1]['pos'] = official[TEAM]['pos']
    o = official[TEAM]
    leader = min(table, key=lambda t: t['pos'])
    season_row = {'season': lab, 'tournament': data['name'], 'status': 'идёт' if current else 'завершён', 'teams': len(teams),
                  'place': o['pos'], 'games': o['games'], 'w': o['w'], 'd': o['d'], 'l': o['l'], 'gf': o['gf'], 'ga': o['ga'], 'gd': o['gd'],
                  'pts': o['pts'], 'pts_field': 3 * o['w'] + o['d'],
                  'ppg': round(o['pts'] / o['games'], 2) if o['games'] else 0,
                  'gf_pg': round(o['gf'] / o['games'], 2) if o['games'] else 0,
                  'ga_pg': round(o['ga'] / o['games'], 2) if o['games'] else 0,
                  'leader': leader['team'], 'leader_pts': leader['pts']}
    return season_row, round_rows, fixtures, warnings


def h2h_rows(archive, current):
    """Every played league and cup match of the team, all archived seasons plus the current one."""
    rows = []

    def add(season, comp, stage, m):
        if TEAM not in (m['home'], m['away']) or m['hg'] is None:
            return
        home = m['home'] == TEAM
        gf, ga = (m['hg'], m['ag']) if home else (m['ag'], m['hg'])
        rows.append({'key': f'{label(season)}-{len(rows) + 1:03d}', 'season': label(season), 'comp': comp, 'stage': stage,
                     'opp': m['away'] if home else m['home'], 'venue': 'дома' if home else 'в гостях',
                     'gf': gf, 'ga': ga, 'res': 'В' if gf > ga else 'Н' if gf == ga else 'П'})

    seasons = [(s, archive[s]) for s in sorted(archive)] + [(current['season'], current)]
    for season, data in seasons:
        for n in sorted(data['rounds'], key=int):
            for m in data['rounds'][n]:
                add(season, LEAGUE, str(n), m)
        for stage, matches in data.get('cup', {}).items():
            for m in matches:
                add(season, CUP, stage, m)
    return rows


def build_datasets(history, current, archive=None):
    """history: {season: data} for the finished seasons shown in the charts; current: the season in
    progress; archive: every finished season on record, for the head-to-head history."""
    seasons, rounds, fixtures, warnings = [], [], [], []
    for season in sorted(history):
        if not any(t['team'] == TEAM for t in history[season]['table']):
            continue  # a season the team did not play in
        s, r, _, _ = season_rows(season, history[season], False)
        seasons.append(s); rounds += r
    s, r, f, w = season_rows(current['season'], current, True)
    seasons.append(s); rounds += r; warnings += w
    fixtures = sorted(f, key=lambda x: (x['date'] or '9999', x['round']))
    standings = [{'pos': t['pos'], 'team': t['team'], 'games': t['games'], 'pts': t['pts'], 'w': t['w'], 'd': t['d'], 'l': t['l'],
                  'gf': t['gf'], 'ga': t['ga'], 'gd': t['gd']} for t in current['table']]
    h2h = h2h_rows(archive if archive is not None else history, current)
    return {'seasons': seasons, 'rounds': rounds, 'fixtures': fixtures, 'standings': standings, 'h2h': h2h}, warnings


def localize(datasets, lang):
    if lang == 'ru':
        return datasets
    mp = VALUES[lang]
    out = {}
    for name, rows in datasets.items():
        out[name] = [{k: (mp.get(v, v) if isinstance(v, str) else v) for k, v in row.items()} for row in rows]
    return out


COLUMNS = {
    'seasons': ['season', 'tournament', 'status', 'teams', 'place', 'games', 'w', 'd', 'l', 'gf', 'ga', 'gd', 'pts', 'pts_field', 'ppg', 'gf_pg', 'ga_pg', 'leader', 'leader_pts'],
    'rounds': ['key', 'season', 'round', 'opp', 'venue', 'gf', 'ga', 'res', 'games', 'pts', 'gf_cum', 'ga_cum', 'pos', 'note'],
    'fixtures': ['round', 'date', 'opp', 'venue'],
    'standings': ['pos', 'team', 'games', 'pts', 'w', 'd', 'l', 'gf', 'ga', 'gd'],
    'h2h': ['key', 'season', 'comp', 'stage', 'opp', 'venue', 'gf', 'ga', 'res'],
}
