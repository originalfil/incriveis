"""Publishes the draft: rebuilds the public page in docs/ from data/current.json.

Run it only after the draft has been reviewed. It does not read the CIF website.
"""
import datetime, json, pathlib, sys

from model import build_datasets, check_table
from sitegen import build_site
from update import ROOT, HERE, core, dump, load, make_report


def main():
    config = load(HERE / 'config.json')
    archive = load(HERE / 'archive.json')
    history = {s: d for s, d in archive.items() if s >= config['chart_from']}
    current = load(ROOT / 'data/current.json')
    if current is None:
        print('Nothing to publish: data/current.json is missing.')
        return 1
    datasets, warnings = build_datasets(history, current, archive)
    build_site(ROOT / 'docs', datasets, current['fetched_at'][:10], config['base_url'], preview=False, keep=('preview',))
    dump(ROOT / 'data/published.json', current)
    report, text = make_report(config, current, current, datasets, check_table(current['table'], current['rounds']), warnings)
    report['published_at'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    dump(ROOT / 'report/report.json', report)
    (ROOT / 'report/REPORT.md').write_text(text.replace('Новых данных нет: черновик совпадает с опубликованной страницей.', f'Опубликовано {report["published_at"]}: страница совпадает с черновиком.'), encoding='utf-8')
    print(f'Published data of {current["fetched_at"]}: {report["points"]} points, place {report["place"]}.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
