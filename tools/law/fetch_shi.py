"""釋字 and 憲判字 from the Constitutional Court's site, one page at a time, kept in a folder.

  python tools/law/fetch_shi.py out/law/cons 443 785 111-20     # 釋字第443號, 第785號, 111年憲判字第20號
  python tools/law/fetch_shi.py out/law/cons --new law           # every one that is not in law/shi.json, law/xian.json

A page already in the folder is not asked for again. The site gets one request every few seconds.
"""
import html, json, pathlib, re, subprocess, sys, time

SITE = 'https://cons.judicial.gov.tw'
LISTS = {'shi.html': '/judcurrent.aspx?fid=2195', 'xian.html': '/judcurrentNew1.aspx?fid=38'}
WAIT = 4


def get(folder, name, path):
    f = folder / name
    if f.exists(): return f.read_text(encoding='utf8')
    time.sleep(WAIT)
    # curl, not urllib: some certificates here lack a field that newer Pythons insist on. curl checks them too
    s = subprocess.run(['curl', '-sS', '-f', '--connect-timeout', '15', '-m', '40', '--retry', '4', '--retry-delay', '10', '--retry-all-errors', '-A', 'Mozilla/5.0', SITE + path], capture_output=True, check=True).stdout.decode('utf8')
    if '</html>' not in s[-400:].lower(): raise SystemExit(f'{name}: the page is cut short')
    f.write_text(s, encoding='utf8', newline='\n'); return s


def links(folder):
    """What the site itself links each number to: {'443': '/docdata.aspx?...', '111-20': ...}"""
    out = {}
    for name, path in LISTS.items():
        for href, t in re.findall(r'<a[^>]*href="([^"]*docdata\.aspx\?fid=(?:100|38)&(?:amp;)?id=\d+)"[^>]*>(.*?)</a>', get(folder, name, path), re.S):
            t = re.sub(r'<[^>]+>|\s', '', html.unescape(t)); m = re.match(r'(?:釋字第)?(\d+)(?!年|\d)', t); r = re.match(r'(\d+)年憲判字第(\d+)號', t)
            if m or r: out[m[1] if m else f'{r[1]}-{r[2]}'] = '/' + html.unescape(href).lstrip('/')
    return out


def main(a):
    folder = pathlib.Path(a[0]); folder.mkdir(parents=True, exist_ok=True)
    at = links(folder); ids = a[1:]
    if ids[0] == '--new':
        have = {r['no'] for f in ('shi.json', 'xian.json') if (pathlib.Path(ids[1]) / f).exists() for r in json.loads((pathlib.Path(ids[1]) / f).read_text(encoding='utf8'))['a']}
        ids = sorted((i for i in at if i not in have), key=lambda i: [int(x) for x in i.split('-')])
    if len(at) < 873: raise SystemExit(f'the site lists only {len(at)} rulings')
    lost = [i for i in ids if i not in at]
    print(len(at), 'on the site;', len(ids), 'wanted:', ' '.join(ids), flush=True)
    if lost: print('! not on the site:', ' '.join(lost))
    for i in ids:
        if i in at: get(folder, i + '.html', at[i])
    print('done')


if __name__ == '__main__': main(sys.argv[1:])
