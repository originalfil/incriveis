"""One-off collector: reads the CIF history pages of finished seasons into pipeline/archive.json.

For every season it stores the tournament name, the official final table, all league matches
by matchday and all cup (Taça CIF) matches by stage. Run it when a season ends or to rebuild
the archive:  python pipeline/archive.py 2014 2025
"""
import html
import json
import pathlib
import re
import sys
import time

from scrape import ScrapeError, get, text

HERE = pathlib.Path(__file__).resolve().parent
# The pages leave <p> and <li> unclosed, so a block runs from one stage heading to the next.
HEADING = re.compile(r'<li class="frst">\s*<h2>(.*?)</h2>', re.S)
MATCH = re.compile(r'<p>\s*([^<]*?)\s*<b>\s*(\d*)\s*</b>\s*-\s*([^<]*?)\s*<b>\s*(\d*)\s*</b>', re.S)
COLS = {'#': 'pos', 'equipa': 'team', 'jgs': 'games', 'pts': 'pts', 'v': 'w', 'e': 'd', 'd': 'l', 'gm': 'gf', 'gs': 'ga', 'dif. g': 'gd'}


def parse_history(page, season):
    stated = re.search(r'Na época\s+(\d{4})-(\d{4})\s+jogou-se o\s+([^,<]+)', page)
    if not stated or f'{stated.group(1)}-{stated.group(2)}' != season:
        return None  # the site answers unknown seasons with another season's page
    table = []
    m = re.search(r'<table[^>]*class="global-table"[^>]*>(.*?)</table>', page, re.S)
    if m:
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', m.group(1), re.S)
        head = [h for h in (text(c).lower() for c in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', rows[0], re.S)) if h]
        for row in rows[1:]:
            cells = [c for c in (text(c) for c in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)) if c != '']
            if len(cells) != len(head):
                continue
            rec = {COLS[h]: (v if COLS[h] == 'team' else int(v)) for h, v in zip(head, cells) if h in COLS}
            table.append(rec)
    league, cup = {}, {}
    heads = list(HEADING.finditer(page))
    for i, head in enumerate(heads):
        stage = text(head.group(1))
        end = heads[i + 1].start() if i + 1 < len(heads) else len(page)
        stop = page.find('</dd>', head.end(), end)
        body = page[head.end():stop if stop > 0 else end]
        matches = []
        for home, hg, away, ag in MATCH.findall(body):
            if hg == '' or ag == '':
                continue
            matches.append({'home': text(home), 'away': text(away), 'hg': int(hg), 'ag': int(ag)})
        jornada = re.match(r'(\d+)ª\s*Jornada', stage)
        if jornada:
            league.setdefault(jornada.group(1), []).extend(matches)
        elif matches:
            cup.setdefault(stage, []).extend(matches)
    return {'name': html.unescape(stated.group(3)).strip(), 'table': table, 'rounds': league, 'cup': cup}


def collect(season, max_tries=12):
    """A history page can leave out a varying part of a season's matches, so it is read several
    times and the answers are merged until the number of league matches agrees with the table."""
    merged, seen_league, seen_cup, tries = None, set(), set(), 0
    while tries < max_tries:
        tries += 1
        data = parse_history(get(f'https://www.cif.org.pt/futebol/torneio-cif-{season}/historico'), season)
        if not data:
            return None, tries
        if merged is None:
            merged = {'name': data['name'], 'table': data['table'], 'rounds': {}, 'cup': {}}
        for n, matches in data['rounds'].items():
            for m in matches:
                key = (n, m['home'], m['away'])
                if key not in seen_league:
                    seen_league.add(key); merged['rounds'].setdefault(n, []).append(m)
        for stage, matches in data['cup'].items():
            for m in matches:
                key = (stage, m['home'], m['away'])
                if key not in seen_cup:
                    seen_cup.add(key); merged['cup'].setdefault(stage, []).append(m)
        expected = sum(t['games'] for t in merged['table']) // 2
        if len(seen_league) >= expected:
            break
        time.sleep(1.5)
    merged['rounds'] = {n: merged['rounds'][n] for n in sorted(merged['rounds'], key=int)}
    return merged, tries


def main(first, last):
    out = {}
    for year in range(first, last + 1):
        season = f'{year}-{year + 1}'
        try:
            data, tries = collect(season)
        except ScrapeError as exc:
            print(f'{season}: {exc}'); continue
        if not data:
            print(f'{season}: no history page'); continue
        out[season] = data
        n = sum(len(v) for v in data['rounds'].values()); c = sum(len(v) for v in data['cup'].values())
        expected = sum(t['games'] for t in data['table']) // 2
        print(f"{season}: {data['name']}; teams {len(data['table'])}; league matches {n} of {expected} in {len(data['rounds'])} matchdays after {tries} read(s); cup matches {c} in stages {list(data['cup'])}")
        time.sleep(0.5)
    (HERE / 'archive.json').write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main(int(sys.argv[1]), int(sys.argv[2])))
