"""Build site/data/parks.json from cached official data (NPS API + TPWD pages).
Never invents values: anything not found in the source is left null -> shown as 'Unknown'."""
import json, os, re, glob, datetime, html as htmlmod
from bs4 import BeautifulSoup
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, 'raw')
OUT = os.path.join(ROOT, 'site', 'data')
os.makedirs(OUT, exist_ok=True)
TODAY = datetime.date.today()

# --- the 63 U.S. national parks (Sequoia & Kings Canyon share NPS code 'seki') ---
NP_CODES = set('''acad npsa arch badl bibe bisc blca brca cany care cave chis cong crla cuva deva dena drto ever gaar jeff
glac glba grca grte grba grsa grsm gumo hale havo hosp indu isro jotr katm kefj kova lacl lavo maca meve mora neri noca olym
pefo pinn redw romo sagu seki shen thro viis voya whsa wica wrst yell yose zion'''.split())

# --- activity groups used for the filter (raw names are kept for display) ---
GROUPS = {
 'Hiking': ['Hiking','Backcountry Hiking','Front-Country Hiking','Off-Trail Permitted Hiking','hiking_trails','primitive_hiking','nature/interpretive_trails'],
 'Camping': ['Camping','Backcountry Camping','Car or Front Country Camping','RV Camping','Group Camping','Canoe or Kayak Camping','Horse Camping (see also Horse/Stock Use)','Horse Camping (see also camping)','tent_camp','primitive_camp','water/elec_camp','water/elec/sewer_camp','group_camp'],
 'Fishing': ['Fishing','Fly Fishing','Freshwater Fishing','Saltwater Fishing','fishing','fishing_pier','fish_cleaning_shelter','tackle_loaner'],
 'Swimming': ['Swimming','Freshwater Swimming','Saltwater Swimming','Pool Swimming','swimming','swimming_pool','beach'],
 'Boating': ['Boating','Motorized Boating','Sailing','Jet Skiing','Water Skiing','Boat Tour','boat_ramp','boat_rental','water_skiing'],
 'Paddling': ['Paddling','Canoeing','Kayaking','Stand Up Paddleboarding','Whitewater Rafting','River Tubing','Tubing','paddling'],
 'Biking': ['Biking','Road Biking','Mountain Biking','biking','mountain_biking'],
 'Horseback riding': ['Horseback Riding','Horse Trekking','equestrian_trails','equestrian_fac'],
 'Wildlife & birding': ['Wildlife Watching','Birdwatching'],
 'Climbing': ['Climbing','Rock Climbing','Mountain Climbing','Ice Climbing','rock_climbing'],
 'Stargazing': ['Stargazing','Astronomy','Planetarium'],
 'Picnicking': ['Picnicking','picnic'],
 'Hunting': ['Hunting','Hunting and Gathering'],
 'Scenic driving': ['Scenic Driving','Self-Guided Tours - Auto','Auto and ATV','Auto Off-Roading','ATV Off-Roading'],
 'History & museums': ['Museum Exhibits','Living History','Reenactments','Historic Weapons Demonstration','historic_site','ccc','exhibit/interpretive_center'],
 'Caving': ['Caving'],
 'Winter sports': ['Skiing','Cross-Country Skiing','Downhill Skiing','Snowshoeing','Snowmobiling','Snow Play','Snow Tubing','Ice Skating','Dog Sledding'],
 'Snorkeling & diving': ['Snorkeling','SCUBA Diving'],
 'Guided tours': ['Guided Tours','Bus/Shuttle Guided Tour','Self-Guided Tours - Walking'],
 'Junior Ranger / kids': ['Junior Ranger Program','playground'],
 'Golf': ['Golf','Mini-Golf','golf'],
}
RAW2GROUP = {r: g for g, rs in GROUPS.items() for r in rs}
TPWD_LABEL = {
 'bay_access':'Bay access','beach':'Beach','biking':'Biking','boat_ramp':'Boat ramp','boat_rental':'Boat rentals','cabins':'Cabins',
 'cabins_consolidated':'Cabins','full_or_limited_cabins':'Cabins (full or limited service)','ccc':'CCC history','day_use_group_fac':'Day-use group facility',
 'day_use_only':'Day use only','dump_station':'RV dump station','equestrian_fac':'Equestrian facilities','equestrian_trails':'Equestrian trails',
 'exhibit/interpretive_center':'Exhibit / interpretive center','fish_cleaning_shelter':'Fish-cleaning shelter','fishing':'Fishing','fishing_pier':'Fishing pier',
 'golf':'Golf','group_camp':'Group camping','hiking_trails':'Hiking trails','historic_site':'Historic site','lake_access':'Lake access','motel/lodging':'Lodge / motel rooms',
 'mountain_biking':'Mountain biking','nature/interpretive_trails':'Nature / interpretive trails','overnight_group_fac':'Overnight group facility','paddling':'Paddling',
 'picnic':'Picnicking','playground':'Playground','primitive_camp':'Primitive / walk-in tent camping','primitive_hiking':'Primitive hiking','restaurant':'Restaurant',
 'restrooms':'Restrooms','river_access':'River access','rock_climbing':'Rock climbing','screened_shelter':'Screened shelters','showers':'Showers','store':'Park store',
 'swimming':'Swimming','swimming_pool':'Swimming pool','tackle_loaner':'Fishing tackle loaner','tent_camp':'Campsites with water','water/elec/sewer_camp':'Full-hookup (water/electric/sewer) campsites',
 'water/elec_camp':'Water & electric campsites','water_skiing':'Water skiing','wheelchair':'Wheelchair-accessible facilities','wifi':'Wi-Fi'}

def clean(t):
    if t is None: return None
    t = htmlmod.unescape(str(t)); t = re.sub(r'\s+', ' ', t).strip()
    return t or None
def money(x):
    try:
        v = float(x); return v
    except Exception: return None
def num(x):
    try: return int(float(x))
    except Exception: return None

# ---------------- NPS ----------------
def closed_all(h):
    return h and all((v or '').strip().lower() == 'closed' for v in h.values())
def closed_on(oh, d):
    """True if this operatingHours entry is closed all day on date d (exceptions or standard)."""
    for e in oh.get('exceptions', []):
        try:
            s = datetime.date.fromisoformat(e['startDate']); en = datetime.date.fromisoformat(e['endDate'])
        except Exception: continue
        if s <= d <= en:
            day = d.strftime('%A').lower(); v = (e.get('exceptionHours') or {}).get(day, '')
            return v.strip().lower() == 'closed' if v else closed_all(e.get('exceptionHours'))
    day = d.strftime('%A').lower(); v = (oh.get('standardHours') or {}).get(day)
    return v is not None and v.strip().lower() == 'closed'
def upcoming_months():
    out = []; y, m = TODAY.year, TODAY.month
    for i in range(12):
        out.append((y, m)); m += 1
        if m > 12: m = 1; y += 1
    return out
def month_days(y, m):
    d = datetime.date(y, m, 1)
    while d.month == m:
        yield d; d += datetime.timedelta(days=1)
def nps_open_profile(ohs):
    """Returns (openNow, monthsOpen dict m->bool) or (None, None) when no hours are published.
    A place counts as closed on a day only if every published hours entry is closed that day."""
    if not ohs: return None, None
    if all(closed_all(o.get('standardHours')) and not o.get('exceptions') for o in ohs):
        return None, None  # placeholder-style "Closed every day" with no dates: treat as unknown
    def open_day(d): return any(not closed_on(o, d) for o in ohs)
    months = {}
    for y, m in upcoming_months():
        months[m] = any(open_day(d) for d in month_days(y, m))
    return open_day(TODAY), months
def nps_season_notes(ohs):
    notes = []
    for o in ohs:
        for e in o.get('exceptions', []):
            try:
                if datetime.date.fromisoformat(e['endDate']) < TODAY: continue
            except Exception: pass
            st = 'Closed' if closed_all(e.get('exceptionHours')) else 'Modified hours'
            notes.append({'where': clean(o.get('name')), 'name': clean(e.get('name')), 'start': e.get('startDate'), 'end': e.get('endDate'), 'status': st})
    return notes[:12]
def hours_summary(h):
    if not h: return None
    vals = [h.get(d) for d in ['monday','tuesday','wednesday','thursday','friday','saturday','sunday']]
    if len(set(vals)) == 1: return 'Daily: ' + (vals[0] or 'Unknown')
    return '; '.join(f"{d[:3].title()}: {v}" for d, v in zip(['monday','tuesday','wednesday','thursday','friday','saturday','sunday'], vals))

parks_raw = json.load(open(os.path.join(RAW, 'nps_parks.json')))['data']
camps_raw = json.load(open(os.path.join(RAW, 'nps_campgrounds.json')))['data']
camps_by = {}
for c in camps_raw: camps_by.setdefault(c['parkCode'], []).append(c)

# NPS Places that NPS tags as lodging (plus clearly-named lodges in the 63 national parks)
places = {}
for f in glob.glob(os.path.join(RAW, 'nps_places_*.json')):
    for x in json.load(open(f)).get('data', []): places[x['id']] = x
LODGE_TAGS = {'lodging', 'hotel', 'motel'}
TITLE_RE = re.compile(r'\b(Lodge|Inn|Hotel|Chalet|Cabins|Motor Inn|Resort|Cottages)\b')
BAD_RE = re.compile(r'Bus Stop|Shuttle|Trailhead|Overlook|Wayside|Parking|Exhibit|Panel|Tour|Lobby|View|EV Charging|Stand|YARTS|Backdeck|Corral|Day Lodge|Boat|Restroom|Entrance|Campground|Rental|Superintendent|Memorial|Closure|Daily Life|Steakhouse|Store|Dining|Grill|\bRoom\b|Lounge|Cafe|Café|Restaurant|Garages|Marker|Information|Ruins|Earth Lodge|National Historic Landmark|Hot Springs Motel|Massanutten|Boekeloo|Buck Spring', re.I)
lodging_by = {}
for x in places.values():
    codes = [r['parkCode'] for r in x.get('relatedParks', [])]
    if len(codes) != 1: continue
    tags = {t.lower().strip() for t in x.get('tags', [])}
    t = x['title']
    if BAD_RE.search(t): continue
    if (tags & LODGE_TAGS) or (codes[0] in NP_CODES and TITLE_RE.search(t)):
        lodging_by.setdefault(codes[0], []).append({'name': clean(t), 'url': x.get('url') or None,
            'cabins': bool(re.search(r'Cabin|Cottage|Chalet', t))})

out = []
for p in parks_raw:
    code = p['parkCode']
    camps = []
    for c in camps_by.get(code, []):
        cs = c.get('campsites', {}); acc = c.get('accessibility', {})
        total = num(cs.get('totalSites'))
        fees = [{'cost': money(f.get('cost')), 'title': clean(f.get('title'))} for f in c.get('fees', []) if money(f.get('cost')) is not None]
        on, months = nps_open_profile(c.get('operatingHours', []))
        camps.append({
            'name': clean(c['name']),
            'sites': total if total else None,
            'tentOnly': num(cs.get('tentOnly')) or 0, 'rvOnly': num(cs.get('rvOnly')) or 0,
            'electric': num(cs.get('electricalHookups')) or 0, 'group': num(cs.get('group')) or 0,
            'horse': num(cs.get('horse')) or 0, 'walkBoat': num(cs.get('walkBoatTo')) or 0,
            'rvAllowed': acc.get('rvAllowed') == '1', 'rvMaxLength': num(acc.get('rvMaxLength')) or None,
            'classification': ', '.join(acc.get('classifications') or []) or None,
            'reservable': num(c.get('numberOfSitesReservable')), 'fcfs': num(c.get('numberOfSitesFirstComeFirstServe')),
            'fees': fees, 'reservationUrl': c.get('reservationUrl') or None,
            'url': c.get('url') or None,
            'hoursNote': clean((c.get('operatingHours') or [{}])[0].get('description')) if c.get('operatingHours') else None,
            'season': nps_season_notes(c.get('operatingHours', [])), 'openNow': on,
            'dumpStation': clean((c.get('amenities') or {}).get('dumpStation')),
            'showers': ', '.join((c.get('amenities') or {}).get('showers') or []) or None,
        })
    lod = lodging_by.get(code, [])
    has_tent = any((c['sites'] or 0) - c['rvOnly'] > 0 for c in camps) or any(c['tentOnly'] for c in camps)
    has_rv = any(c['rvAllowed'] or c['rvOnly'] for c in camps)
    has_hook = any(c['electric'] for c in camps)
    has_cabin = any(l['cabins'] for l in lod) or any(re.search(r'cabin', c['name'] or '', re.I) for c in camps)
    has_lodge = bool(lod)
    on, months = nps_open_profile(p.get('operatingHours', []))
    acts = sorted({a['name'] for a in p.get('activities', [])})
    addr = next((a for a in p.get('addresses', []) if a.get('type') == 'Physical'), None)
    img = (p.get('images') or [{}])[0] if p.get('images') else None
    out.append({
        'id': 'nps-' + code, 'source': 'NPS', 'code': code,
        'name': clean(p['fullName']), 'designation': clean(p.get('designation')) or None,
        'category': 'National Park' if code in NP_CODES else 'Other NPS site',
        'states': [s for s in (p.get('states') or '').split(',') if s],
        'lat': money(p.get('latitude')), 'lng': money(p.get('longitude')),
        'city': clean(addr.get('city')) if addr else None,
        'description': clean(p.get('description')),
        'image': {'url': img.get('url'), 'alt': clean(img.get('altText')), 'credit': clean(img.get('credit'))} if img and img.get('url') else None,
        'url': p.get('url') or None,
        'planUrl': (p.get('url') or '').rstrip('/') + '/planyourvisit/index.htm' if p.get('url') else None,
        'directionsUrl': p.get('directionsUrl') or None,
        'reservationUrl': None,
        'hours': [{'name': clean(o.get('name')), 'summary': hours_summary(o.get('standardHours')), 'description': clean(o.get('description'))} for o in p.get('operatingHours', [])][:6],
        'season': nps_season_notes(p.get('operatingHours', [])),
        'openNow': on, 'monthsOpen': months, 'statusText': None,
        'fees': [{'cost': money(f.get('cost')), 'title': clean(f.get('title')), 'description': clean(f.get('description'))} for f in p.get('entranceFees', [])][:8],
        'activities': acts,
        'activityGroups': sorted({RAW2GROUP[a] for a in acts if a in RAW2GROUP} | ({'Camping'} if camps else set())),
        'campgrounds': camps,
        'lodgingPlaces': lod,
        'lodging': {'tent': has_tent if camps else None, 'rv': has_rv if camps else None, 'rvHookups': has_hook if camps else None,
                    'cabin': True if has_cabin else None, 'lodge': True if has_lodge else None},
        'totalSites': sum(c['sites'] or 0 for c in camps) or None,
        'notices': [],
    })

# ---------------- TPWD ----------------
tp = json.load(open(os.path.join(RAW, 'tpwd_parks.json')))
def parse_facilities(path, page):
    s = BeautifulSoup(open(path, encoding='utf-8').read(), 'html.parser')
    rows = []
    for r in s.select('#facilities .chartrow'):
        h = r.select_one('.col2 h3'); 
        if not h: continue
        name = clean(h.get_text(' ', strip=True))
        sites = people = None
        for li in r.select('ul.rooms li'):
            t = clean(li.get_text(' ', strip=True)) or ''
            m = re.search(r'Number of (?:Sites|Rooms|Units|Cabins|Shelters)[^:]*:\s*(\d+)', t, re.I)
            if m: sites = int(m.group(1))
            m = re.search(r'People per [^:]*:\s*(\d+)', t, re.I)
            if m: people = int(m.group(1))
        desc = r.select_one('.col2 > p:not(.moreinfo)')
        price = clean(r.select_one('.col3').get_text(' ', strip=True)) if r.select_one('.col3') else None
        rows.append({'page': page, 'name': name, 'units': sites, 'peoplePer': people,
                     'description': clean(desc.get_text(' ', strip=True)) if desc else None, 'price': price})
    return rows
def classify(f):
    n = f['name'].lower(); pg = f['page'].lower()
    if 'group' in n: return 'group'
    if re.search(r'parking|picnic|pavilion|day[- ]use|crib|roll-?away|\bbed\b|boat|kayak|canoe|rental|pool|golf|tram|tour|admission|amphitheater|meeting|recreation hall|dining hall|tube|entrance|day pass|activity|pass\b|permit|fee', n):
        return None
    if re.search(r'cabin|yurt|cottage|bunkhouse|casita', n): return 'cabin'
    if re.search(r'lodg|motel|\broom|suite|\binn\b|hotel', n): return 'lodge'
    if 'shelter' in n: return 'shelter'
    if re.search(r'full hookup|sewer|electric|\bamp\b|\d+[- ]?amp|\brv\b|hookup|equestrian', n): return 'rv'
    if re.search(r'primitive|walk-in|hike-in|backpack|tent|water|campsite|camp|site', n): return 'tent'
    if 'cabin' in pg: return 'cabin'
    if 'shelter' in pg: return 'shelter'
    return None
def nicehtml_text(el):
    return clean(el.get_text(' ', strip=True)) if el else None

tp_out = []
for p in tp:
    pid = p['idname']; base = p['url'].rstrip('/')
    main = os.path.join(RAW, 'tpwd', f'{pid}.html')
    fees_txt = hours_txt = res_url = addr = meta_desc = None; facilities = []
    if os.path.exists(main):
        s = BeautifulSoup(open(main, encoding='utf-8').read(), 'html.parser')
        fees_txt = nicehtml_text(s.select_one('#parkfees .rowcontent'))
        hr = s.select_one('#parkhours .rowcontent')
        hours_txt = nicehtml_text(hr)
        a = s.find('a', string=re.compile('Make reservations online', re.I))
        if a: res_url = a['href']
        ad = s.select_one('p.address'); addr = nicehtml_text(ad)
        for pp in s.select('#content-core p'):
            if pp.find_parent(class_='orbit'): continue
            t = clean(pp.get_text(' ', strip=True))
            if t and len(t) >= 80: meta_desc = t; break
        for f in sorted(glob.glob(os.path.join(RAW, 'tpwd', f'{pid}__*.html'))):
            page = f.split('__', 1)[1][:-5]
            facilities += parse_facilities(f, page)
    for f in facilities: f['type'] = classify(f)
    seen = set(); dd = []
    for f in facilities:
        k = (f['name'], f['price'], f['units'])
        if k in seen: continue
        seen.add(k); dd.append(f)
    facilities = dd
    am = set(p.get('amenities') or [])
    def has(*k): return any(x in am for x in k)
    ftypes = {f['type'] for f in facilities}
    lodging = {
        'tent': True if (has('tent_camp', 'primitive_camp') or 'tent' in ftypes) else None,
        'rv': True if (has('water/elec_camp', 'water/elec/sewer_camp') or 'rv' in ftypes) else None,
        'rvHookups': True if (has('water/elec_camp', 'water/elec/sewer_camp')) else None,
        'cabin': True if (has('cabins', 'cabins_consolidated', 'full_or_limited_cabins') or 'cabin' in ftypes) else None,
        'lodge': True if (has('motel/lodging') or 'lodge' in ftypes) else None,
        'shelter': True if (has('screened_shelter') or 'shelter' in ftypes) else None,
    }
    overnight = [f for f in facilities if f['type'] in ('tent', 'rv', 'cabin', 'shelter', 'lodge', 'group')]
    status = clean(p.get('status'))
    notices = []
    for n in p.get('notices') or []:
        txt = clean(BeautifulSoup(htmlmod.unescape(n.get('message') or ''), 'html.parser').get_text(' ', strip=True))
        if txt: notices.append({'text': txt[:700], 'url': n.get('url'), 'type': n.get('type')})
    acts = sorted({TPWD_LABEL.get(a, a) for a in am})
    groups = sorted({RAW2GROUP[a] for a in am if a in RAW2GROUP})
    tp_out.append({
        'id': 'tpwd-' + pid, 'source': 'TPWD', 'code': pid,
        'name': clean(p.get('full_name') or p.get('name')), 'designation': clean(p.get('sub_name')) or None,
        'category': 'Texas State Park', 'states': ['TX'],
        'lat': money(p.get('lat')), 'lng': money(p.get('long')), 'city': clean(p.get('city')),
        'address': addr, 'phone': clean(p.get('phone')),
        'description': meta_desc if (meta_desc and len(meta_desc) > len(clean(p.get('blurb_text')) or '') - 3) else clean(p.get('blurb_text')),
        'image': {'url': p['image'], 'alt': clean(p.get('name')), 'credit': 'Texas Parks and Wildlife'} if p.get('image') else None,
        'url': base, 'planUrl': None, 'directionsUrl': base + '/map',
        'reservationUrl': res_url,
        'hoursText': hours_txt, 'hours': [], 'season': [],
        'openNow': (False if (status or '').lower() == 'closed' else True) if status else None,
        'monthsOpen': None, 'statusText': status,
        'feesText': fees_txt, 'fees': [],
        'activities': acts, 'activityGroups': groups,
        'facilities': overnight,
        'campgrounds': [], 'lodgingPlaces': [],
        'lodging': lodging,
        'totalSites': sum(f['units'] or 0 for f in overnight if f['type'] in ('tent', 'rv')) or None,
        'notices': notices,
    })

allp = out + tp_out
allp.sort(key=lambda x: x['name'])
meta = {
    'built': TODAY.isoformat(),
    'npsFetched': datetime.date.fromtimestamp(os.path.getmtime(os.path.join(RAW, 'nps_parks.json'))).isoformat(),
    'tpwdFetched': datetime.date.fromtimestamp(os.path.getmtime(os.path.join(RAW, 'tpwd_parks.json'))).isoformat(),
    'counts': {'nps': len(out), 'nationalParks': sum(1 for x in out if x['category'] == 'National Park'), 'tpwd': len(tp_out),
               'npsCampgrounds': sum(len(x['campgrounds']) for x in out)},
    'activityGroups': sorted(GROUPS.keys()),
}
json.dump({'meta': meta, 'parks': allp}, open(os.path.join(OUT, 'parks.json'), 'w'), separators=(',', ':'))
print(json.dumps(meta, indent=1))
print('size KB', os.path.getsize(os.path.join(OUT, 'parks.json')) // 1024)
