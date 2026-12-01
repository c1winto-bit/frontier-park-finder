"""Politely fetch TPWD state park pages and cache raw HTML (1 request/sec)."""
import json, os, time, re, sys
import requests
from bs4 import BeautifulSoup
UA = "Mozilla/5.0 (compatible; 290FrontierParksBuild/1.0; static cache, ~1 req/sec)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'raw', 'tpwd')
S = requests.Session(); S.headers['User-Agent'] = UA
def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        return open(path, encoding='utf-8').read()
    time.sleep(1.0)
    r = S.get(url, timeout=30)
    if r.status_code != 200:
        print('HTTP', r.status_code, url, flush=True); return None
    open(path, 'w', encoding='utf-8').write(r.text)
    return r.text
parks = json.load(open(os.path.join(ROOT, 'raw', 'tpwd_parks.json')))
for p in parks:
    pid = p['idname']; base = p['url'].rstrip('/')
    h = get(base, os.path.join(RAW, f'{pid}.html'))
    if not h: continue
    s = BeautifulSoup(h, 'html.parser')
    subs = set()
    for a in s.find_all('a', href=True):
        m = re.match(r'^(?:https://tpwd\.texas\.gov)?/state-parks/' + re.escape(pid) + r'/fees-facilities/([a-z0-9\-]+)/?$', a['href'])
        if m and m.group(1) not in ('accessibility-information',):
            subs.add(m.group(1))
    for sub in sorted(subs):
        get(f'{base}/fees-facilities/{sub}', os.path.join(RAW, f'{pid}__{sub}.html'))
    print(pid, sorted(subs), flush=True)
print('DONE')
