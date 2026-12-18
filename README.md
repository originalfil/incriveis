# Incríveis — Torneio CIF

Unofficial team page: Incríveis points, league position and goals by matchday in the Torneio CIF (Lisbon), seasons 2014/15–2026/27.

- Page: https://originalfil.github.io/incriveis/ (PT), `/en/`, `/ru/`
- Draft of the next update: https://originalfil.github.io/incriveis/preview/
- Data as CSV: `docs/data/`, taken from the tournament pages on https://www.cif.org.pt

## How it updates

1. `pipeline/update.py --publish` (GitHub Actions, Saturday, Sunday and Monday morning, or on a push that changes `.trigger`) reads the official table, all matchdays and the cup stages of the current season, saves them to `data/current.json`, recomputes everything and compares the table computed from results with the official one.
2. If there are new results and the data passes the sanity gate (`hold_reason` in `update.py`), the public page in `docs/` is rebuilt straight away and the snapshot is recorded in `data/published.json`. Otherwise only the draft in `docs/preview/` changes, the run fails and GitHub notifies the owner; `python pipeline/promote.py` publishes it by hand.
3. `report/REPORT.md`, `report/report.json` and `report/last_run.json` say what the last run found and did.

## Layout

- `pipeline/pages/index.ru.html` — the page (Russian source); `i18n_pt.py` and `i18n_en.py` hold its translations
- `pipeline/archive.json` — every finished season since 2014/15 (league and cup matches, final tables), collected by `pipeline/archive.py`; `pipeline/config.json` — the current season and the first season shown in the charts
- `pipeline/scrape.py`, `model.py`, `sitegen.py` — reading the website, the numbers, the site
- Standard-library Python only; `pipeline/vendor/d3.min.js` is D3 v7 (ISC licence)

A new season: run the `archive` workflow (it adds the finished season to `pipeline/archive.json`) and update `pipeline/config.json`.

The CIF history pages sometimes leave out part of a season's matches, differently on each request; `archive.py` reads a page repeatedly and merges the answers until the match count agrees with the final table.
