"""Builds the static site: PT at /, EN at /en/, RU at /ru/, plus assets and the data as CSV.

The page body and its script come from pages/index.ru.html (Russian); the other languages are
made by ordered text replacements (i18n_pt.py, i18n_en.py). A small `dash` object stands in for
the dashboard runtime the page was first written for.
"""
import base64, csv, datetime, io, json, pathlib, re, shutil, tempfile

from model import COLUMNS, localize
import i18n_en, i18n_pt

HERE = pathlib.Path(__file__).resolve().parent
D3 = (HERE / 'vendor/d3.min.js').read_text(encoding='utf-8')
LOGO = (HERE / 'brand/logo_192.png').read_bytes()
FAVICON = (HERE / 'brand/logo_64.png').read_bytes()
PAIRS = {'pt': i18n_pt.PAIRS, 'en': i18n_en.PAIRS}
DATASETS = ['seasons', 'rounds', 'fixtures', 'standings', 'h2h']

LANGS = {
  'pt': dict(path='', html_lang='pt-PT', label='PT',
             title='Incríveis — Torneio CIF', desc='Pontos, lugar e golos dos Incríveis por jornada no Torneio CIF desde 2014.',
             months=['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'],
             date=lambda d, m: f"{d.day} de {m[d.month-1]} de {d.year}",
             foot='Atualizado em {date}. Fonte: site do CIF ({links}). Dados: {data}. Página não oficial, feita pela equipa.',
             links=['classificação','resultados','histórico'], lang_nav='Língua', draft='Rascunho por publicar: pode diferir da página pública.', logo_alt='Emblema dos Incríveis'),
  'en': dict(path='en/', html_lang='en-GB', label='EN',
             title='Incríveis — Torneio CIF', desc='Incríveis points, league position and goals by matchday in the Torneio CIF since 2014.',
             months=['January','February','March','April','May','June','July','August','September','October','November','December'],
             date=lambda d, m: f"{d.day} {m[d.month-1]} {d.year}",
             foot='Updated on {date}. Source: CIF website ({links}). Data: {data}. Unofficial page made by the team.',
             links=['table','results','history'], lang_nav='Language', draft='Unpublished draft: it may differ from the public page.', logo_alt='Incríveis crest'),
  'ru': dict(path='ru/', html_lang='ru', label='RU',
             title='Incríveis — Torneio CIF', desc='Очки, место и голы Incríveis по турам в Torneio CIF с 2014 года.',
             months=['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря'],
             date=lambda d, m: f"{d.day} {m[d.month-1]} {d.year}",
             foot='Обновлено {date}. Источник: сайт CIF ({links}). Данные: {data}. Неофициальная страница, сделана командой.',
             links=['таблица','результаты','история'], lang_nav='Язык', draft='Черновик, ещё не опубликован: может отличаться от публичной страницы.', logo_alt='Эмблема Incríveis'),
}
FLAGS = {
  'pt': '<rect width="12" height="20" fill="#046a38"/><rect x="12" width="18" height="20" fill="#da291c"/><circle cx="12" cy="10" r="4.2" fill="#ffe900"/><rect x="10.2" y="7.7" width="3.6" height="4.6" rx="1.3" fill="#fff" stroke="#da291c" stroke-width=".9"/>',
  'en': '<rect width="30" height="20" fill="#012169"/><path d="M0 0l30 20M30 0L0 20" stroke="#fff" stroke-width="4"/><path d="M0 0l30 20M30 0L0 20" stroke="#c8102e" stroke-width="1.6"/><path d="M15 0v20M0 10h30" stroke="#fff" stroke-width="6.6"/><path d="M15 0v20M0 10h30" stroke="#c8102e" stroke-width="4"/>',
  'ru': '<rect width="30" height="20" fill="#fff"/><rect y="6.67" width="30" height="6.67" fill="#0039a6"/><rect y="13.33" width="30" height="6.67" fill="#d52b1e"/>',
}
flag = lambda k: f'<svg class="site-flag" viewBox="0 0 30 20" width="21" height="14" aria-hidden="true">{FLAGS[k]}</svg>'
SRC = ['https://www.cif.org.pt/futebol/torneio-cif-2026-2027/classificacao',
       'https://www.cif.org.pt/futebol/torneio-cif-2026-2027/resultados',
       'https://www.cif.org.pt/futebol/torneio-cif-2025-2026/historico']
TOKENS = """
:root{color-scheme:light dark;--brand-yellow:#ffef00;--brand-black:#0b0b0b;--brand-red:#ed1f23;
--color-fg:#141413;--color-fg-muted:#5f5e59;--color-bg:#f6f5ef;--color-panel:#ffffff;--color-border-line:#e2e0d5;--color-ok:#1f7a48;--color-warn:#a86a12;--color-bad:#c8161c;
--font-anthropic-sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;--font-anthropic-serif:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--cds-font-size-caption:12.5px;--cds-font-size-body:15px;--cds-font-size-heading:19px;--cds-font-size-title:30px;--cds-font-weight-medium:600;
--cds-gap-xs:4px;--cds-gap-sm:8px;--cds-gap-md:12px;--cds-gap-lg:16px;--cds-gap-xl:30px;--cds-pad-xs:4px;--cds-pad-sm:8px;--cds-pad-md:12px;--cds-pad-lg:16px;--cds-pad-xl:24px;--cds-radius:10px;
--cds-chart-muted:#c8c6bc;--cds-chart-grid:#eceae1;--cds-chart-axis:#b5b3a9;--cds-chart-reference:#8f8d85;--cds-chart-status-critical:#c8161c;--cds-text-secondary:#5f5e59;
--cds-surface-popover:#ffffff;--cds-border:#d8d6cb;--cds-shadow-popover:0 6px 20px rgba(0,0,0,.16);--c0:#111111;--c1:#e01b22;--c2:#b89b00;--c3:#6b6a64;--hl:#fff7a6;}
@media (prefers-color-scheme: dark){:root{--color-fg:#f3f2ec;--color-fg-muted:#a9a79e;--color-bg:#0e0e0d;--color-panel:#1a1a18;--color-border-line:#35342f;--color-ok:#5fca8e;--color-warn:#e0b05a;--color-bad:#ff7b72;
--cds-chart-muted:#57564f;--cds-chart-grid:#2b2a26;--cds-chart-axis:#55544d;--cds-text-secondary:#a9a79e;--cds-surface-popover:#262522;--cds-border:#45443d;--cds-shadow-popover:0 6px 20px rgba(0,0,0,.6);--c0:#ffef00;--c1:#ff6166;--c2:#d8c84a;--c3:#9b9a92;--hl:#3a3600;}.site-bar span[aria-current]{border-color:var(--brand-yellow)}}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--color-bg);color:var(--color-fg);font-family:var(--font-anthropic-sans)}
body::before{content:"";display:block;height:12px;background:repeating-linear-gradient(90deg,var(--brand-yellow) 0 28px,#ffffff 28px 56px);border-bottom:3px solid var(--brand-black)}
#dash-root{max-width:1120px;margin:0 auto;padding:10px 16px 12px}
.site-bar{max-width:1120px;margin:0 auto;padding:12px 16px 0;display:flex;justify-content:flex-end;gap:6px;font:600 13px var(--font-anthropic-sans)}
.site-flag{display:block;border-radius:2px;box-shadow:0 0 0 1px rgba(128,128,128,.45);overflow:hidden}
.site-bar a,.site-bar span{display:inline-flex;align-items:center;gap:7px;padding:5px 11px;border-radius:999px;text-decoration:none;color:var(--color-fg-muted);border:1px solid var(--color-border-line);background:var(--color-panel)}
.site-bar a:hover{color:var(--color-fg);border-color:var(--color-fg-muted)}
.site-bar span[aria-current]{color:var(--brand-yellow);background:var(--brand-black);border-color:var(--brand-black)}
.site-foot{max-width:1120px;margin:0 auto;padding:8px 16px 36px;color:var(--color-fg-muted);font:12.5px/1.5 var(--font-anthropic-sans)}
.site-foot a{color:inherit}
.dash-select{font:inherit;padding:6px 30px 6px 10px;border:1px solid var(--color-border-line);border-radius:8px;background-color:var(--color-panel);color:var(--color-fg)}
[hidden]{display:none!important}
.site-draft{background:var(--brand-red);color:#fff;text-align:center;font:600 13px/1.4 var(--font-anthropic-sans);padding:7px 12px}
#top{display:grid;grid-template-columns:auto 1fr;column-gap:20px;row-gap:6px;align-items:center}
#top .site-logo{grid-row:1 / span 2;width:104px;height:auto;display:block;filter:drop-shadow(0 2px 6px rgba(0,0,0,.18))}
#top .inc-title{margin:0;align-self:end;font-weight:800;letter-spacing:-.02em;font-size:34px}
#top .inc-lead{align-self:start}
#dash-root .inc-tile{border-top:4px solid var(--brand-yellow)}
#dash-root .inc-tile-value{font-weight:750;letter-spacing:-.01em}
#dash-root .inc-h2{padding-left:10px;border-left:5px solid var(--brand-yellow);line-height:1.2}
#dash-root .inc-note{border-left-color:var(--brand-yellow)}
#dash-root .inc-table tr.inc-hl td{background:var(--hl)}
@media (max-width:560px){#top{column-gap:12px}#top .site-logo{grid-row:1;width:60px}#top .inc-title{align-self:center;font-size:26px}#top .inc-lead{grid-column:1 / -1}
#table-versus .inc-table th{white-space:normal;vertical-align:bottom}#table-versus .inc-table th,#table-versus .inc-table td{padding:6px 5px}}
"""
SHIM = """
(function(){
  var RAW = __DATA__, calcs = {}, cache = {}, draws = {}, watchers = [];
  function run(name){ document.querySelectorAll('[data-draw="' + name + '"]').forEach(function(el){ try { draws[name](el); } catch (e) { console.error(name, e); } }); }
  var dash = window.dash = {
    colors: ['var(--c0)', 'var(--c1)', 'var(--c2)', 'var(--c3)'],
    data: function(id){
      if (calcs[id]) {
        if (!(id in cache)) { try { cache[id] = calcs[id].fn.apply(null, calcs[id].inputs.map(function(i){ return dash.data(i).data; })); } catch (e) { console.error(id, e); return {status: 'error', data: null}; } }
        return {status: 'ok', data: cache[id]};
      }
      if (RAW[id]) return {status: 'ok', data: RAW[id], columns: Object.keys(RAW[id][0] || {})};
      return {status: 'missing', data: []};
    },
    calc: function(id, def){ calcs[id] = def; }, loader: function(){},
    draw: function(name, fn){ if (fn) draws[name] = fn; else run(name); },
    onData: function(fn){ watchers.push(fn); try { fn(); } catch (e) { console.error(e); } },
    params: function(){ return {}; }, setParams: function(){}, resetParams: function(){}, setLink: function(){}, refresh: function(){},
    renderAll: function(){ watchers.forEach(function(f){ try { f(); } catch (e) { console.error(e); } }); Object.keys(draws).forEach(run); }
  };
})();
"""
BOOT = """
dash.renderAll();
(function(){ var w = window.innerWidth, t; window.addEventListener('resize', function(){ if (window.innerWidth === w) return; w = window.innerWidth; clearTimeout(t); t = setTimeout(dash.renderAll, 150); }); })();
"""


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('"', '&quot;')


def page_source(lang):
    """The page in the given language, as (body html, script text)."""
    page = (HERE / 'pages/index.ru.html').read_text(encoding='utf-8')
    if lang != 'ru':
        for ru, other in PAIRS[lang]:
            if ru not in page:
                raise RuntimeError(f'{lang}: source text to translate not found: {ru[:60]!r}')
            page = page.replace(ru, other)
        left = [l.strip()[:80] for l in page.split('\n') if re.search('[А-Яа-яЁё]', l)]
        if left:
            raise RuntimeError(f'{lang}: untranslated text left: {left[:3]}')
    m = re.search(r'<script>(.*)</script>', page, re.S)
    body = re.sub(r'<meta name="dash-[^>]*>\s*', '', page[:m.start()]).replace(' dash-skeleton', '')
    return body, m.group(1)


def render(lang, datasets, build_date, base_url, preview):
    L = LANGS[lang]
    body, script = page_source(lang)
    data = {n: [{k: (None if v == '' else v) for k, v in row.items()} for row in localize(datasets, lang)[n]] for n in DATASETS}
    up = '../' if L['path'] else ''
    assert '<header id="top">' in body
    body = body.replace('<header id="top">', f'<header id="top">\n    <img class="site-logo" src="{up}assets/logo.png" width="192" height="192" alt="{esc(L["logo_alt"])}">')
    d = datetime.date.fromisoformat(build_date)
    links = ', '.join(f'<a href="{u}" rel="noopener">{t}</a>' for u, t in zip(SRC, L['links']))
    datalinks = ', '.join(f'<a href="{up}data/{n}.csv">{n}.csv</a>' for n in DATASETS)
    foot = L['foot'].format(date=L['date'](d, L['months']), links=links, data=datalinks)
    nav = '<nav class="site-bar" aria-label="%s">%s</nav>' % (L['lang_nav'], ''.join(
        (f'<span aria-current="page">{flag(k)}{o["label"]}</span>' if k == lang else f'<a href="{up}{o["path"]}" lang="{o["html_lang"]}">{flag(k)}{o["label"]}</a>') for k, o in LANGS.items()))
    draft = f'<div class="site-draft" role="note">{esc(L["draft"])}</div>' if preview else ''
    og_image = f'\n<meta property="og:image" content="{base_url}/assets/logo.png">' if base_url else ''
    shim = SHIM.replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('</', '<\\/'))
    return f"""<!doctype html>
<html lang="{L['html_lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(L['title'])}</title>
<meta name="description" content="{esc(L['desc'])}">
<meta property="og:title" content="{esc(L['title'])}">
<meta property="og:description" content="{esc(L['desc'])}">
<meta property="og:type" content="website">
<meta name="robots" content="noindex">
<link rel="icon" type="image/png" href="{up}assets/favicon.png">{og_image}
<style>{TOKENS}</style>
<script src="{up}assets/d3.min.js"></script>
</head>
<body>
{draft}{nav}
<div id="dash-root">{body}</div>
<footer class="site-foot">{foot}</footer>
<script>{shim}</script>
<script>(function(){{
{script}
}})();</script>
<script>{BOOT}</script>
</body>
</html>
"""


def to_csv(rows, columns):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n')
    w.writeheader()
    for row in rows:
        w.writerow({c: row[c] for c in columns})
    return buf.getvalue()


def build_site(out_dir, datasets, build_date, base_url='', preview=False, keep=()):
    """Writes the whole site into out_dir, replacing what is there except the names in `keep`."""
    out_dir = pathlib.Path(out_dir)
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / 'assets').mkdir(); (tmp / 'data').mkdir()
    (tmp / 'assets/d3.min.js').write_text(D3, encoding='utf-8')
    (tmp / 'assets/logo.png').write_bytes(LOGO); (tmp / 'assets/favicon.png').write_bytes(FAVICON)
    en = localize(datasets, 'en')
    for n in DATASETS:
        (tmp / 'data' / f'{n}.csv').write_text(to_csv(en[n], COLUMNS[n]), encoding='utf-8')
    for lang, L in LANGS.items():
        p = tmp / L['path'] / 'index.html'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(render(lang, datasets, build_date, base_url, preview), encoding='utf-8')
    if not preview:
        (tmp / '.nojekyll').write_text('')
    out_dir.mkdir(parents=True, exist_ok=True)
    for child in out_dir.iterdir():
        if child.name in keep:
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for child in tmp.iterdir():
        shutil.move(str(child), str(out_dir / child.name))
    shutil.rmtree(tmp, ignore_errors=True)
