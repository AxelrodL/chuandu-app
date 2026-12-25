"""The pages fetch_shi.py kept → the rulings the reader shows: shi.json (釋字), xian.json (憲判字): number, date, name, issue, holding.

  python -X utf8 tools/law/build_shi.py out/law/cons -o law

The pages in the folder are added to the rulings that are there already. Then run build_law.py, which lists them in the index.
Nothing is guessed: a page without its number, date, issue or holding stops the run.
"""
import html, json, pathlib, re, sys
from build_law import dump


def plain(s): return html.unescape(re.sub(r'<[^>]+>', '', s)).replace('\xa0', ' ')


def fields(page):
    """[(title, html of what it says)], in the order of the page."""
    s = page[page.index('<!--Article_Start-->'):]
    at = [(m.end(), m.start(), plain(m[1]).strip()) for m in re.finditer(r'<li class="title"[^>]*>(.*?)</li>', s, re.S)]
    return [(t, s[a:(at[k + 1][1] if k + 1 < len(at) else len(s))]) for k, (a, _, t) in enumerate(at)]


def paragraphs(h):
    """A numbered paragraph is a line; what has no number of its own belongs to the one above: four spaces before it."""
    out = []
    for no, t in re.findall(r'<li>\s*<label>(.*?)</label>\s*<pre[^>]*>(.*?)</pre>', h, re.S):
        for k, line in enumerate(x for x in plain(t).split('\n') if x.strip()):
            out.append(('' if plain(no).strip() and not k or not out else '    ') + re.sub(r'^[\s\u3000]+|[\s\u3000]+$', '', line))
    return out


def read(name, page):
    f = fields(page); first = {}
    for t, h in f: first.setdefault(t, h)
    one = lambda *ts: next((plain(first[t]).strip() for t in ts if t in first), '')
    title = re.search(r'<title>\s*(.*?)\s*</title>', page, re.S)[1]
    if '-' in name:
        no = re.search(r'(\d+)年憲判字第(\d+)號', re.sub(r'\s', '', one('判決字號'))); no = f'{no[1]}-{no[2]}' if no else ''
        day, issue, body = one('判決日期'), [plain(first.get('案由', '')).strip()], first.get('主文', '')
    else:
        no = re.search(r'釋字第(\d+)號', re.sub(r'\s', '', one('解釋字號'))); no = no[1] if no else ''
        day, issue, body = one('解釋公布院令'), [plain(x).strip() for x in re.findall(r'<li>(.*?)</li>', first.get('解釋爭點', ''), re.S)], first.get('解釋文', '')
    d = re.search(r'(\d+)年\s*(\d+)月\s*(\d+)日', day); case = re.search(r'【(.+?)】', title + one('解釋字號', '判決字號'))
    text = paragraphs(body); names = next((k for k, l in enumerate(text) if re.match(r'\s*大法官會議主席', l)), None)
    if names is not None:   # the oldest ones carry the justices' names below the holding
        if re.search('[，。；：]', ''.join(text[names:])): raise SystemExit(f'{name}: more than names below the holding')
        text = text[:names]
    return {'no': no, 'date': f'{int(d[1])}-{int(d[2]):02}-{int(d[3]):02}' if d else '', 'case': case[1] if case else '',
            'issue': [re.sub(r'\s+', ' ', x) for x in issue if x], 'text': text}


def main(a):
    folder, dest = pathlib.Path(a[0]), pathlib.Path(a[a.index('-o') + 1]); dest.mkdir(parents=True, exist_ok=True); new, bad = {'shi': {}, 'xian': {}}, []
    for p in folder.glob('[0-9]*.html'):
        r = read(p.stem, p.read_text(encoding='utf8')); miss = [k for k in ('no', 'date', 'issue', 'text') if not r[k]]
        if miss or r['no'] != p.stem: bad.append(f'{p.stem}: {r["no"]} missing {miss}')
        new['xian' if '-' in p.stem else 'shi'][r['no']] = {'no': r['no'], 'd': r['date'], **({'t': r['case']} if r['case'] else {}), 'q': r['issue'], 'x': '\n'.join(r['text'])}
    if bad: raise SystemExit('\n'.join(bad))
    for file, name in (('shi', '釋字'), ('xian', '憲判字')):
        p = dest / f'{file}.json'; had = {r['no']: r for r in json.loads(p.read_text(encoding='utf8'))['a']} if p.exists() else {}
        rows = sorted({**had, **new[file]}.values(), key=lambda r: [int(x) for x in r['no'].split('-')])
        if not rows: continue
        s = dump({'n': name, 'd': max((r['d'] for r in rows), key=lambda d: [int(x) for x in d.split('-')]), 'a': '@'}, rows) + '\n'
        if not p.exists() or p.read_text(encoding='utf8') != s: p.write_text(s, encoding='utf8', newline='\n')
        print(f'{p}: {len(rows)}, {len(rows) - len(had)} new')


if __name__ == '__main__': main(sys.argv[1:])
