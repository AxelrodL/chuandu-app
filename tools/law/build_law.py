"""The laws the reader shows under a post: every law and regulation in force, from the official data of 全國法規資料庫.

  python -X utf8 tools/law/build_law.py out/law -o law

out/law holds the two archives of https://law.moj.gov.tw/api/ch/law/json and /order/json, unpacked (ChLaw.json, ChOrder.json,
in any folder below it). names.json, next to this program:
  short   {"law": ["short names people write for it"]}; 「證交法」 also gives 「證交法施行細則」
  gone    repealed laws that are kept because a book speaks of them; their text has been read through (see unwrap)
  indent  {"law 14": ["how the line begins"]}: lines that belong to the paragraph above, where the data does not show it

It writes, into the folder the site serves:
  index.json     {"v": date of the data, "from": [that of the laws, that of the regulations], "laws": [[name, file, last change, version, written anew, short names, former names, articles, repealed]], "other": [names]}
                 articles: "1~174,174-1,175". other: names the reader has to know, to not take them for another law
  <file>.json    {"n": name, "d": last change, "a": [{"no": "1", "x": text, a paragraph a line, "e": when it takes effect}]}
shi.json and xian.json (the rulings, from build_shi.py) are listed in the index when they are there.

A law that is repealed later stays, as it last was, marked as repealed. If the new data has clearly lost something, nothing is written.
"""
import argparse, hashlib, json, pathlib, re, sys, unicodedata

NEW = re.compile(r'（(?:新|舊)?\s*[\d.]+\s*(?:制定|訂定)）$')
CN = {**{c: i for i, c in enumerate('〇一二三四五六七八九')}, '零': 0}
NUM = '[〇一二三四五六七八九十百]+'
DAY = rf'({NUM})年({NUM})月({NUM})日'
LAW_END = re.compile(r'(?:法|條例|細則|規則|辦法|通則|標準|要點|準則|規程|綱要|條文)$')


def load(folder):
    laws, dates = {}, []
    for name in ('ChLaw.json', 'ChOrder.json'):
        found = sorted(pathlib.Path(folder).rglob(name))
        if len(found) != 1:
            sys.exit(f'{name}: found {len(found)} of them under {folder}, need one')
        j = json.loads(found[0].read_text(encoding='utf-8-sig'))
        dates.append('%04d-%02d-%02d' % tuple(map(int, re.match(r'(\d+)/(\d+)/(\d+)', j['UpdateDate']).groups())))
        for x in j['Laws']:
            x['asof'] = dates[-1]
            n = NEW.sub('', x['LawName'].strip())
            if n not in laws or (laws[n]['LawAbandonNote'] and not x['LawAbandonNote']):   # the one in force
                laws[n] = x
    return laws, dates


def roc(d):
    return f'{int(d[:4]) - 1911}-{d[4:6]}-{d[6:]}'


def num(s):
    if not re.search('[十百]', s):
        return int(''.join(str(CN[c]) for c in s))
    total = unit = 0
    for c in s:
        if c in CN:
            unit = CN[c]
        else:
            total += (unit or 1) * {'十': 10, '百': 100}[c]; unit = 0
    return total + unit


def past(part, today):
    """The note is about a change that has taken effect by now: nothing the reader needs to be told"""
    if re.search('定之|另定', part):
        return False
    day = lambda m: (num(m[0]) + 1911, num(m[1]), num(m[2]))
    now = tuple(map(int, today.split('-')))
    later = re.search(rf'自公布後({NUM})個?(月|年)後?施行', part)
    if later:
        made = re.search(DAY, part)
        if not made:
            return False
        y, m, d = day(made.groups()); m += num(later[1]) * (12 if later[2] == '年' else 1)
        return (y + (m - 1) // 12, (m - 1) % 12 + 1, d) <= now
    starts = re.findall(rf'自{DAY}起?施行', part)
    return bool(starts) and all(day(x) <= now for x in starts) and part.count('施行') <= len(starts) + part.count('施行日期') + part.count('施行細則')


def effect(note, today):
    """What the official note says of single articles: {'166-1': 'text', None: 'text about the whole law'}"""
    out, s = {}, re.sub(r'\s*\r\n\s*', '', note).strip()
    for part in re.split(r'(?:^|(?<=[。；]))\s*\d+\.(?=\D)', s):
        part = re.sub(r'\s+', ' ', part).strip()
        if not part or past(part, today):
            continue
        nos = set()
        for m in re.finditer(r'第 ?([\d\-、～~至及 ]+?) ?條', part):
            for a in re.split(r'[、及 ]+', m[1]):
                r = re.match(r'^(\d+)(?:-(\d+))?(?:[～~至](\d+))?$', a)
                if r:
                    nos |= {str(k) for k in range(int(r[1]), int(r[3]) + 1)} if r[3] else {a}
        for n in nos or {None}:
            out[n] = out[n] + '\n' + part if n in out else part
    return out


def history(text):
    """The changes of a law, first to last: [(date, was it written anew, its name before)]"""
    out = []
    for e in re.split(r'(?m)^\s*\d+\s*\.\s*(?=中華民國)', text.replace('\r', '')):
        e = re.sub(r'\s', '', e); m = re.match(r'中華民國([一二三四五六七八九十百零]+)年([一二三四五六七八九十]+)月([一二三四五六七八九十]+)日', e)
        if not m:
            continue
        anew = bool(re.search(r'修正(?:公布|發布)?(?:名稱[^，；。]{0,40})?(?:並修正|及)?全文', e.split('；')[0]))
        was, at = '', re.search(r'原名稱(?:為)?[：:]', e)
        if at:
            deep = 0
            for c in e[at.end():]:
                deep += (c in '（(') - (c in '）)')
                if deep < 0 or c in '；。' and not deep:
                    break
                was += c
        out.append(('%d-%02d-%02d' % tuple(map(num, m.groups())), anew, was.strip('「」')))
    return out


def rewritten(text):
    """when the whole law was last written anew (修正公布全文): the numbers of its articles may have changed. '': never"""
    return next((d for d, anew, _ in reversed(history(text)) if anew), '')


def former(text):
    """(names it had since its articles got the numbers they have now, names from before that)"""
    same, before, far = [], [], False
    for _, anew, was in reversed(history(text)):
        far = far or anew
        if was:
            (before if far else same).append(was)
    return same, before


ENUM = re.compile(r'\s*[（(]?[一二三四五六七八九十]+[、）)]|\s*[（(]?\d+[、.．）)]')


def width(t):
    return sum(2 if unicodedata.east_asian_width(c) in 'WFA' else 1 for c in t)


def unwrap(text, full):
    """A repealed law is given as it was typed, 64 columns to a line: put its lines back together. `full` collects the lines that
    fill the 64 columns and end a sentence too, where only the sense tells whether a new paragraph begins."""
    out = []
    for l in text.split('\n'):
        prev = out[-1] if out else None
        if prev and prev[1] >= 62 and not ENUM.match(l) and not re.search(r'[。：]$', prev[0]) or prev and re.match(r'\s{4}\S', l) and not ENUM.match(l):
            out[-1] = (prev[0] + l.strip(), width(l)); continue
        if prev and prev[1] >= 63 and not ENUM.match(l):
            full.append(prev[0][-24:] + ' ⏎ ' + l[:24])
        out.append((l, width(l)))
    return '\n'.join(l for l, _ in out)


def articles(x):
    """[(number, text)], and everything in the data that is not as expected. Provisions without 第…條 are left out"""
    out, odd, last = [], [], (0, 0)
    for a in x['LawArticles']:
        m = a['ArticleType'] == 'A' and re.fullmatch(r'第\s*(\d+)(?:-(\d+))?\s*條', a['ArticleNo'].strip())
        if not m:
            continue
        at = (int(m[1]), int(m[2] or 0))
        if at <= last:
            odd.append(f'{at} comes after {last}'); continue
        last = at
        text = '\n'.join(l.rstrip() for l in a['ArticleContent'].replace('\r', '').split('\n') if l.strip())
        if not text:
            odd.append(f'{at} is empty'); continue
        out.append((m[1] + ('-' + m[2] if m[2] else ''), text))
    lines = [l for _, t in out for l in t.split('\n')]
    if x['LawAbandonNote'] and sum(not re.search(r'[。：；:;）)」、，]$', l) for l in lines) > len(lines) / 10 and max(map(width, lines)) <= 66:
        full = []; out = [(no, unwrap(t, full)) for no, t in out]; odd += [f'one paragraph or two? {t}' for t in full]
    return out, odd


def runs(nos):
    """1, 2, 3, 3-1, 3-2, 4 → 1~3,3-1~2,4"""
    out = []
    for no in nos:
        a, b = (no.split('-') + [''])[:2]; k = int(b or a); at = a + '-' if b else ''
        if out and out[-1][0] == at and out[-1][2] == k - 1:
            out[-1][2] = k
        else:
            out.append([at, k, k])
    return ','.join(f'{at}{x}' + (f'~{y}' if y > x else '') for at, x, y in out)


def dump(x, rows):
    """JSON with one row a line, so that a change shows as the lines that changed"""
    s = json.dumps(x, ensure_ascii=False, separators=(',', ':')); inner = ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows)
    return s.replace('"@"', '[\n' + inner + '\n]')


def write(folder, name, x, arts):
    """A law into its file; returns its version, which changes when a word does"""
    s = dump({**x, 'a': '@'}, arts) + '\n'; p = folder / f'{name}.json'
    if not p.exists() or p.read_text(encoding='utf-8') != s:
        p.write_text(s, encoding='utf-8', newline='\n')
    return hashlib.sha256(s.encode()).hexdigest()[:7]


def shorts(conf, rows, laws):
    """{short name: law}. One that could mean two laws, or is the name of a law, stops the run"""
    out, bad = {}, []
    for n, l in conf.items():
        if n not in rows:
            bad.append(f'a short name for a law that is not there: {n}')
        for s in l:
            for t, to in [(s, n)] + [(s + e, n + e) for e in ('施行細則', '施行法') if n + e in rows]:
                if t in laws and not laws[t]['LawAbandonNote'] or out.get(t, to) != to:
                    bad.append(f'{t} could be {to} or {out.get(t, t)}')
                out[t] = to
    for n in rows:
        if n.startswith('中華民國') and n[4:] not in laws:
            out.setdefault(n[4:], n)
    if bad:
        sys.exit('\n'.join(bad))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('data'); ap.add_argument('-o', default='law')
    a = ap.parse_args(); dest = pathlib.Path(a.o); dest.mkdir(parents=True, exist_ok=True)
    conf = json.loads((pathlib.Path(__file__).parent / 'names.json').read_text(encoding='utf-8'))
    laws, dates = load(a.data); index = dest / 'index.json'
    j = json.loads(index.read_text(encoding='utf-8')) if index.exists() else {'v': '', 'laws': []}; was = {r[0]: r for r in j['laws']}
    if any(d < o for d, o in zip(dates, j.get('from') or [j['v']] * 2)):   # the official site has several machines, and some are a week behind
        print(f'this data is of {dates}, what is here is newer: only the short names are brought up to date')
        short = shorts(conf['short'], {n: r for n, r in was.items() if r[1] not in ('shi', 'xian')}, laws)
        for n, r in was.items():
            r[5] = [s for s, t in short.items() if t == n]; r[6] = [o for o in r[6] if o not in short]
        s = dump({**j, 'laws': '@', 'other': [o for o in j['other'] if o not in short]}, was.values()) + '\n'
        if index.read_text(encoding='utf-8') != s:
            index.write_text(s, encoding='utf-8', newline='\n'); print('short names changed')
        return
    rows, texts, same, before = {}, {}, {}, set()
    for n, x in laws.items():
        if x['LawAbandonNote'] and n not in conf['gone']:
            continue
        arts, odd = articles(x); far = former(x['LawHistories'] or '')
        for o in odd:
            print(f'{n}: {o}')
        for o in far[0]:
            same.setdefault(o, set()).add(n)
        before |= set(far[1])
        if not arts:
            continue   # written without 第…條: there is no article to show
        eff = effect(x['LawEffectiveNote'], x['asof']) if x['LawEffectiveNote'] else {}; out = []
        for no, text in arts:
            for b in conf['indent'].get(f'{n} {no}', []):
                if '\n' + b not in text:
                    sys.exit(f'{n} {no}: no line begins with {b}')
                text = text.replace('\n' + b, '\n    ' + b)
            e = '\n'.join(filter(None, (eff.get(no), eff.get(None)))); out.append({'no': no, 'x': text, **({'e': e} if e else {})})
        file = x['LawURL'].split('=')[-1]
        if not re.fullmatch(r'[A-Z]\d{7}', file):
            sys.exit(f'{n}: a file name of a new kind: {file}')
        texts[n] = (file, {'n': n, 'd': roc(x['LawModifiedDate'])}, out)
        rows[n] = [n, file, roc(x['LawModifiedDate']), '', rewritten(x['LawHistories'] or ''), [], [], runs(no for no, _ in arts), 1 if x['LawAbandonNote'] else 0]
    lost = [n for n in was if n not in rows and was[n][1] not in ('shi', 'xian')]
    if len(lost) > max(40, len(was) * .01) or (was and sum(r[7].count('~') for r in rows.values()) < sum(r[7].count('~') for r in was.values()) * .97) or [n for n in conf['must'] if n not in rows]:
        sys.exit(f'the new data has lost too much, nothing is written: {len(lost)} laws, {lost[:20]}')
    for n in lost:   # repealed, or renamed, since the last time: as it was
        rows[n] = was[n][:8] + [1]
    short = shorts(conf['short'], rows, laws); live = {n for n, x in laws.items() if not x['LawAbandonNote']}
    old = {o: next(iter(t)) for o, t in same.items() if len(t) == 1 and o not in laws and o not in short and o not in rows and LAW_END.search(o) and next(iter(t)) in rows}
    for n, (file, x, out) in texts.items():
        rows[n][3] = write(dest, file, x, out)
    for n, r in rows.items():
        r[5] = [s for s, t in short.items() if t == n]; r[6] = [o for o, t in old.items() if t == n]
    known = set(rows) | set(short) | set(old)
    ends = lambda n: any(n[k:] in known for k in range(1, len(n) - 1))   # a shorter name it could be taken for
    other = sorted(o for o in (set(laws) | before | set(same)) - known if LAW_END.search(o) and (ends(o) or o in live or laws.get(o, {}).get('LawLevel', '命令') != '命令'))
    order = list(rows.values())
    for name, file in (('釋字', 'shi'), ('憲判字', 'xian')):
        p = dest / f'{file}.json'
        if p.exists():
            s = p.read_text(encoding='utf-8'); x = json.loads(s)
            order.append([name, file, x['d'], hashlib.sha256(s.encode()).hexdigest()[:7], '', [], [], runs(r['no'] for r in x['a']), 0])
    s = dump({'v': min(dates), 'from': dates, 'laws': '@', 'other': other}, order) + '\n'
    if index.exists() and index.read_text(encoding='utf-8') == s:
        print('nothing changed'); return
    index.write_text(s, encoding='utf-8', newline='\n')
    print(f'{index}: {len(order)} laws, {sum(len(t[2]) for t in texts.values())} articles, {len(short)} short names, {len(old)} former names, {len(other)} other names, {len(s.encode()) / 1e6:.2f} MB'
          + (f'; repealed since: {lost}' if lost else ''))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
