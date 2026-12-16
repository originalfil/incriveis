# Incríveis — Torneio CIF

Unofficial team page: Incríveis points, league position and goals by matchday in the Torneio CIF (Lisbon), seasons 2021/22–2026/27.

- Page: https://originalfil.github.io/incriveis/ (PT), `/en/`, `/ru/`
- Draft of the next update: https://originalfil.github.io/incriveis/preview/
- Data as CSV: `docs/data/`, taken from the tournament pages on https://www.cif.org.pt

## How it updates

1. `pipeline/update.py` (GitHub Actions, Monday and Tuesday morning, or on a push that changes `.trigger`) reads the official table and all matchdays of the current season, saves them to `data/current.json`, recomputes everything, compares the table computed from results with the official one, builds the draft into `docs/preview/` and writes `report/REPORT.md` and `report/report.json`.
2. After a review, `python pipeline/promote.py` rebuilds the public page in `docs/` from the same data and records it in `data/published.json`. Nothing is published without this step.

## Layout

- `pipeline/pages/index.ru.html` — the page (Russian source); `i18n_pt.py` and `i18n_en.py` hold its translations
- `pipeline/archive.json` — every finished season since 2014/15 (league and cup matches, final tables), collected by `pipeline/archive.py`; `pipeline/config.json` — the current season and the first season shown in the charts
- `pipeline/scrape.py`, `model.py`, `sitegen.py` — reading the website, the numbers, the site
- Standard-library Python only; `pipeline/vendor/d3.min.js` is D3 v7 (ISC licence)

A new season: run the `archive` workflow (it adds the finished season to `pipeline/archive.json`) and update `pipeline/config.json`.

The CIF history pages sometimes leave out part of a season's matches, differently on each request; `archive.py` reads a page repeatedly and merges the answers until the match count agrees with the final table.
