"""Reads the current season from the CIF website: the official table and every matchday's matches.

Standard library only. `fetch_current(config)` returns a plain dict; `parse_table` and
`parse_round` work on HTML text so they can be tested on saved pages.
"""
import datetime
import html
import re
import time
import urllib.request

MONTHS = {'janeiro': 1, 'fevereiro': 2, 'março': 3, 'marco': 3, 'abril': 4, 'maio': 5, 'junho': 6,
          'julho': 7, 'agosto': 8, 'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12}
HEADERS = {'#': 'pos', 'equipa': 'team', 'pts': 'pts', 'jgs': 'games', 'v': 'w', 'e': 'd', 'd': 'l',
           'gm': 'gf', 'gs': 'ga', 'dif. g': 'gd'}
CUP_STAGES = [('pre-eliminatoria', 'Pré-eliminatória'), ('primeira-eliminatoria', 'Primeira eliminatória'),
              ('segunda-eliminatoria', 'Segunda eliminatória'), ('meias-finais', 'Meias finais'), ('final', 'Final')]
UA = 'Mozilla/5.0 (compatible; incriveis-page updater; +https://github.com/originalfil/incriveis)'


class ScrapeError(Exception):
    pass


def text(fragment):
    return html.unescape(re.sub(r'<[^>]+>', '', fragment)).strip()


def get(url, tries=3):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=40) as resp:
                if resp.status != 200:
                    raise ScrapeError(f'{url}: HTTP {resp.status}')
                return resp.read().decode('utf-8', errors='replace')
        except Exception as exc:  # network errors are retried
            last = exc
            time.sleep(2 + 3 * attempt)
    raise ScrapeError(f'{url}: {last}')


def describe(page):
    """A short description of an unexpected page, for the failure message."""
    title = re.search(r'<title[^>]*>(.*?)</title>', page, re.S)
    body = re.sub(r'\s+', ' ', text(re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', page, flags=re.S)))
    return f"page of {len(page)} characters, title {text(title.group(1))[:80] if title else None!r}, text starts {body[:160]!r}"


def get_table(url, tries=4):
    """The website now and then answers with a page that has no table; ask again before giving up."""
    last = None
    for attempt in range(tries):
        page = get(url)
        try:
            return parse_table(page)
        except ScrapeError as exc:
            last = f'{exc} ({describe(page)})'
            if attempt < tries - 1:
                time.sleep(20 * (attempt + 1))
    raise ScrapeError(last)


def parse_table(page):
    m = re.search(r'<table[^>]*id="tabela-classificacao"[^>]*>(.*?)</table>', page, re.S)
    if not m:
        raise ScrapeError('league table not found on the classificação page')
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', m.group(1), re.S)
    head = [text(c).lower() for c in re.findall(r'<th[^>]*>(.*?)</th>', rows[0], re.S)]
    missing = [h for h in HEADERS if h not in head]
    if missing:
        raise ScrapeError(f'league table columns changed, missing: {missing}')
    table = []
    for row in rows[1:]:
        cells = [text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
        if len(cells) != len(head):
            continue
        rec = {}
        for name, value in zip(head, cells):
            key = HEADERS.get(name)
            if key:
                rec[key] = value if key == 'team' else int(value)
        table.append(rec)
    if not table:
        raise ScrapeError('league table has no rows')
    return table


TOKEN = re.compile(r'<h1[^>]*>\s*([^<,]+,\s*\d{1,2}\s+[^\s<]+\s+\d{4})\s*</h1>|<article class="games-list"([^>]*)>(.*?)</article>', re.S)


def parse_date(label):
    m = re.search(r'(\d{1,2})\s+([^\s]+)\s+(\d{4})', label)
    month = MONTHS.get(m.group(2).lower()) if m else None
    if not month:
        raise ScrapeError(f'unreadable date: {label!r}')
    return datetime.date(int(m.group(3)), month, int(m.group(1))).isoformat()


def parse_round(page):
    start = page.find('class="holder-resultados"')
    if start < 0:
        if 'class="games-list"' in page:
            raise ScrapeError('results block not found on a page that lists matches')
        return []
    matches, date = [], None
    for tok in TOKEN.finditer(page, start):
        if tok.group(1):
            date = parse_date(tok.group(1))
            continue
        attrs, body = tok.group(2), tok.group(3)
        teams = [text(t) for t in re.findall(r'<li>\s*<h1[^>]*>(.*?)</h1>\s*<figure', body, re.S)]
        scores = [text(s) for s in re.findall(r'<div>\s*<h1[^>]*>(.*?)</h1>\s*</div>', body, re.S)]
        clock = re.search(r'<h2>(.*?)</h2>', body, re.S)
        gid = re.search(r'data-game-id="(\d+)"', attrs)
        if len(teams) != 2 or len(scores) != 2:
            raise ScrapeError('match block layout changed on a resultados page')
        played = all(re.fullmatch(r'\d+', s) for s in scores)
        if not played and any(s for s in scores):
            raise ScrapeError(f'unreadable score {scores!r} for {teams[0]} v {teams[1]}')
        matches.append({'id': int(gid.group(1)) if gid else None, 'date': date, 'time': text(clock.group(1)) if clock else None,
                        'home': teams[0], 'away': teams[1],
                        'hg': int(scores[0]) if played else None, 'ag': int(scores[1]) if played else None})
    return matches


def fetch_current(config, pause=0.4):
    base = f"https://www.cif.org.pt/futebol/{config['season_slug']}"
    table = get_table(f'{base}/classificacao')
    rounds = {}
    for n in range(1, config['rounds'] + 1):
        matches = parse_round(get(f'{base}/resultados/{n}'))
        if matches:
            rounds[str(n)] = matches
        time.sleep(pause)
    if not rounds:
        raise ScrapeError('no matches found on any resultados page')
    cup = {}
    for slug, stage in CUP_STAGES:
        matches = parse_round(get(f'{base}/taca/{slug}'))
        if matches:
            cup[stage] = matches
        time.sleep(pause)
    return {'season': config['season'], 'name': config['name'],
            'fetched_at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'table': table, 'rounds': rounds, 'cup': cup}
