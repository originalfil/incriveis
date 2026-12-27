"""Weekly update: read the CIF website, rebuild the data, check it and build the draft.

Writes data/current.json (the snapshot), docs/preview/ (the draft site) and report/ (what changed
and whether the checks passed). The public page in docs/ is only rebuilt by promote.py.
"""
import datetime, json, pathlib, sys

from model import TEAM, build_datasets, check_table
from scrape import ScrapeError, fetch_current
from sitegen import build_site

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = ROOT / 'pipeline'
RES_WORD = {'В': 'победа', 'Н': 'ничья', 'П': 'поражение'}


def load(path, default=None):
    path = pathlib.Path(path)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def dump(path, value):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def core(snapshot):
    """The snapshot without the fetch time, for comparing two of them."""
    return None if snapshot is None else {'table': snapshot['table'], 'rounds': snapshot['rounds'], 'cup': snapshot.get('cup', {})}


def played(snapshot):
    out = {}
    snapshot = snapshot or {'rounds': {}}
    for n, matches in snapshot['rounds'].items():
        for m in matches:
            if m['hg'] is not None:
                out[(f'тур {int(n)}', m['home'], m['away'])] = (m['hg'], m['ag'])
    for stage, matches in snapshot.get('cup', {}).items():
        for m in matches:
            if m['hg'] is not None:
                out[(f'кубок, {stage}', m['home'], m['away'])] = (m['hg'], m['ag'])
    return out


def make_report(config, current, published, datasets, diffs, warnings):
    lab = datasets['seasons'][-1]['season']
    season = datasets['seasons'][-1]
    rows = [r for r in datasets['rounds'] if r['season'] == lab]
    mine = [r for r in rows if r['res']]
    last = mine[-1] if mine else None
    before = mine[-2] if len(mine) > 1 else None
    new_all = {k: v for k, v in played(current).items() if played(published).get(k) != v}
    removed = [k for k in played(published) if k not in played(current)]
    new_mine = sorted(k for k in new_all if TEAM in k[1:])
    nxt = datasets['fixtures'][0] if datasets['fixtures'] else None
    pending = core(current) != core(published)
    report = {
        'fetched_at': current['fetched_at'], 'pending': pending,
        'checks_ok': not diffs, 'table_differences': diffs, 'warnings': warnings,
        'season': lab, 'games': season['games'], 'points': season['pts'], 'place': season['place'], 'teams': season['teams'],
        'last_match': last and {'round': last['round'], 'opp': last['opp'], 'venue': last['venue'], 'gf': last['gf'], 'ga': last['ga'], 'res': last['res']},
        'place_before': before and before['pos'],
        'new_results_league': len(new_all), 'changed_or_removed_results': len(removed),
        'new_results_team': [{'stage': k[0], 'home': k[1], 'away': k[2], 'score': f'{new_all[k][0]}:{new_all[k][1]}'} for k in new_mine],
        'next_fixture': nxt,
        'preview_url': config['base_url'] + '/preview/', 'live_url': config['base_url'] + '/',
    }
    lines = [f'# Incríveis: обновление данных', '',
             f'Данные с сайта CIF от {current["fetched_at"]}.', '']
    if not pending:
        lines.append('Новых данных нет: черновик совпадает с опубликованной страницей.')
    else:
        if new_mine:
            for k in new_mine:
                lines.append(f'- Новый результат команды: {k[0]}, {k[1]} {new_all[k][0]}:{new_all[k][1]} {k[2]}')
        else:
            lines.append('- Новых результатов Incríveis нет; изменились другие матчи или таблица.')
        lines.append(f'- Новых или изменённых результатов лиги и кубка: {len(new_all)}' + (f'; исчезло с сайта: {len(removed)}' if removed else ''))
    if last:
        lines.append(f'- Последний матч: тур {last["round"]}, {last["opp"]} ({last["venue"]}), {last["gf"]}:{last["ga"]}, {RES_WORD[last["res"]]}')
    place_note = f' (после предыдущего матча было {before["pos"]})' if before else ''
    lines.append(f'- Сейчас: очки {season["pts"]}, игр {season["games"]}, место {season["place"]} из {season["teams"]}{place_note}')
    if nxt:
        lines.append(f'- Следующий матч: {nxt["date"] or "дата не указана"}, {nxt["opp"]} ({nxt["venue"]}), тур {nxt["round"]}')
    lines.append('')
    if diffs:
        lines.append(f'**Самопроверка не прошла:** таблица, посчитанная из результатов, расходится с официальной в {len(diffs)} местах:')
        for d in diffs[:12]:
            lines.append(f'- {d["team"]}, {d["field"]}: официально {d["official"]}, по результатам {d["computed"]}')
    else:
        lines.append(f'Самопроверка: таблица, посчитанная из результатов, совпала с официальной по всем {season["teams"]} командам.')
    for w in warnings:
        lines.append(f'Предупреждение: {w}.')
    lines += ['', f'Черновик: {report["preview_url"]}', f'Опубликованная страница: {report["live_url"]}', '']
    return report, '\n'.join(lines)


def hold_reason(current, published, diffs):
    """Why new data must not be published without a person looking at it, or None.

    A table that is one match behind the results (or carries a points deduction) is normal and is
    published; data that lost results or teams, or disagrees by more than one match, is held back."""
    if published is None:
        return None
    if len(current['table']) != len(published['table']):
        return f"the league table has {len(current['table'])} teams, the published one {len(published['table'])}"
    lost = [k for k in played(published) if k not in played(current)]
    if lost:
        return f'{len(lost)} published result(s) are no longer on the website, e.g. {lost[0][0]}: {lost[0][1]} v {lost[0][2]}'
    far = [d for d in diffs if d['field'] == 'games' and (d['official'] is None or abs(d['official'] - d['computed']) > 1)]
    if far:
        return f"the table and the results disagree by more than one match for {far[0]['team']}"
    return None


FAILURES_BEFORE_ALERT = 3


def main():
    config = load(HERE / 'config.json')
    archive = load(HERE / 'archive.json')
    history = {s: d for s, d in archive.items() if s >= config['chart_from']}
    previous = load(ROOT / 'data/current.json')
    published = load(ROOT / 'data/published.json')
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        # --offline rebuilds the draft from the saved snapshot without reading the website
        current = previous if '--offline' in sys.argv and previous else fetch_current(config)
        teams = [t['team'] for t in current['table']]
        if TEAM not in teams or len(teams) < 10:
            raise ScrapeError(f'unexpected league table: {len(teams)} teams, {TEAM} present: {TEAM in teams}')
    except ScrapeError as exc:
        # One unlucky read is not worth an e-mail: there are several attempts each morning.
        # The run is marked as failed only when the website could not be read three times in a row.
        before = load(ROOT / 'report/last_run.json') or {}
        failures = (before.get('failures', 1) if before.get('ok') is False else 0) + 1
        last_ok = before.get('ran_at') if before.get('ok') else before.get('last_ok_at')
        dump(ROOT / 'report/last_run.json', {'ran_at': now, 'ok': False, 'changed': False, 'failures': failures,
                                             'last_ok_at': last_ok, 'message': str(exc)})
        print(f'UPDATE FAILED ({failures} in a row): {exc}')
        return 1 if failures >= FAILURES_BEFORE_ALERT else 0
    changed = core(current) != core(previous)
    if not changed:
        current = previous  # keep the old fetch time so that nothing is rewritten
    else:
        dump(ROOT / 'data/current.json', current)
    datasets, warnings = build_datasets(history, current, archive)
    diffs = check_table(current['table'], current['rounds'])
    build_site(ROOT / 'docs/preview', datasets, current['fetched_at'][:10], config['base_url'], preview=True)
    report, text = make_report(config, current, published, datasets, diffs, warnings)
    dump(ROOT / 'report/report.json', report)
    (ROOT / 'report/REPORT.md').write_text(text, encoding='utf-8')
    status = {'ran_at': now, 'ok': True, 'changed': changed, 'pending': report['pending'], 'checks_ok': report['checks_ok'],
              'published': False, 'held': None, 'message': 'new data' if changed else 'no change on the CIF website'}
    print(text)
    code = 0
    if '--publish' in sys.argv and report['pending']:
        held = hold_reason(current, published, diffs)
        if held:
            status.update(held=held, message='new data, NOT published: ' + held)
            print(f'NOT PUBLISHED: {held}')
            code = 2
        else:
            import promote  # imported here because promote itself imports this module
            promote.main()
            status.update(published=True, pending=False, message='new data, published')
    dump(ROOT / 'report/last_run.json', status)
    return code


if __name__ == '__main__':
    sys.exit(main())
