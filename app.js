(function(){
'use strict';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const UNK = '<span class="unknown">Unknown</span>';
const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const STATE_NAMES = {AL:'Alabama',AK:'Alaska',AS:'American Samoa',AZ:'Arizona',AR:'Arkansas',CA:'California',CO:'Colorado',CT:'Connecticut',DE:'Delaware',DC:'District of Columbia',FL:'Florida',GA:'Georgia',GU:'Guam',HI:'Hawaii',ID:'Idaho',IL:'Illinois',IN:'Indiana',IA:'Iowa',KS:'Kansas',KY:'Kentucky',LA:'Louisiana',ME:'Maine',MD:'Maryland',MA:'Massachusetts',MI:'Michigan',MN:'Minnesota',MS:'Mississippi',MO:'Missouri',MT:'Montana',NE:'Nebraska',NV:'Nevada',NH:'New Hampshire',NJ:'New Jersey',NM:'New Mexico',NY:'New York',NC:'North Carolina',ND:'North Dakota',MP:'Northern Mariana Islands',OH:'Ohio',OK:'Oklahoma',OR:'Oregon',PA:'Pennsylvania',PR:'Puerto Rico',RI:'Rhode Island',SC:'South Carolina',SD:'South Dakota',TN:'Tennessee',TX:'Texas',UT:'Utah',VT:'Vermont',VI:'U.S. Virgin Islands',VA:'Virginia',WA:'Washington',WV:'West Virginia',WI:'Wisconsin',WY:'Wyoming'};
const LODG = {tent:'⛺ Tent', rv:'🚐 RV', rvHookups:'🔌 RV hookups', cabin:'🛖 Cabin', lodge:'🏨 Lodge / hotel', shelter:'🏕 Screened shelter'};
let PARKS = [], META = {}, filtered = [], shown = 0, map, markers, view = 'list';
const PAGE = 36;

fetch('data/parks.json').then(r => r.json()).then(d => {
  PARKS = d.parks; META = d.meta;
  const states = [...new Set(PARKS.flatMap(p => p.states))].sort((a,b)=>(STATE_NAMES[a]||a).localeCompare(STATE_NAMES[b]||b));
  $('#state').insertAdjacentHTML('beforeend', states.map(s => `<option value="${s}">${esc(STATE_NAMES[s]||s)}</option>`).join(''));
  $('#act').insertAdjacentHTML('beforeend', META.activityGroups.map(a => `<option>${esc(a)}</option>`).join(''));
  const c = META.counts;
  $('#dataDate').innerHTML = `Data last fetched from official sources: NPS on <b>${esc(META.npsFetched)}</b>, Texas Parks and Wildlife on <b>${esc(META.tpwdFetched)}</b>. Includes ${c.nps} NPS sites (all 63 national parks — Sequoia &amp; Kings Canyon are managed as one unit) with ${c.npsCampgrounds} NPS campgrounds, plus ${c.tpwd} Texas state parks, natural areas and historic sites.`;
  readHash(); apply(); route();
}).catch(e => { $('#count').textContent = 'Could not load park data.'; console.error(e); });

// ---------- filters ----------
const els = ['#q','#cat','#state','#act','#when'];
els.forEach(s => $(s).addEventListener(s === '#q' ? 'input' : 'change', () => { apply(); writeHash(); }));
document.querySelectorAll('input[name=lodg]').forEach(i => i.addEventListener('change', () => { apply(); writeHash(); }));
$('#reset').addEventListener('click', () => { els.forEach(s => $(s).value=''); document.querySelectorAll('input[name=lodg]').forEach(i=>i.checked=false); apply(); writeHash(); });
$('#more').addEventListener('click', () => renderMore());
$('#vList').addEventListener('click', () => setView('list'));
$('#vMap').addEventListener('click', () => setView('map'));

function norm(s){ return (s||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9 ]/g,' '); }
function apply(){
  const q = norm($('#q').value).trim(), cat = $('#cat').value, st = $('#state').value, act = $('#act').value, when = $('#when').value;
  const lodg = [...document.querySelectorAll('input[name=lodg]:checked')].map(i => i.value);
  filtered = PARKS.filter(p => {
    if (cat && p.category !== cat) return false;
    if (st && !p.states.includes(st)) return false;
    if (act && !p.activityGroups.includes(act)) return false;
    if (q && !q.split(/\s+/).every(w => norm(p.name + ' ' + (p.designation||'') + ' ' + (p.city||'')).includes(w))) return false;
    for (const l of lodg) if (p.lodging[l] !== true) return false;
    if (when === 'now' && p.openNow !== true) return false;
    if (when && when !== 'now') {
      if (p.monthsOpen) { if (p.monthsOpen[when] === false) return false; }
      else if (p.openNow === false) return false; // TPWD: currently closed with no reopening date published
    }
    return true;
  });
  const hint = $('#whenHint');
  if (when === 'now') { hint.hidden = false; hint.textContent = '“Open now” uses the official hours and closure dates (NPS) or the current park status (Texas Parks and Wildlife). Parks with no published hours are hidden.'; }
  else if (when) { hint.hidden = false; hint.textContent = `Hides parks whose official hours show them fully closed for all of ${MONTHS[when-1]}. Texas state parks don’t publish month-by-month seasons, so they show unless they are closed right now. Individual campgrounds may still be closed — check each park.`; }
  else hint.hidden = true;
  $('#count').textContent = `${filtered.length.toLocaleString()} park${filtered.length===1?'':'s'} found`;
  $('#results').innerHTML = ''; shown = 0; renderMore();
  if (view === 'map') drawMap();
}
function stayLine(p){
  const ks = Object.keys(LODG).filter(k => p.lodging[k] === true);
  return ks.length ? ks.map(k => LODG[k]).join(' · ') : '<span class="unknown">No overnight options listed</span>';
}
function statusBadge(p){
  if (p.openNow === true) return '<span class="b open">Open now</span>';
  if (p.openNow === false) return p.source === 'NPS' ? '<span class="b closed" title="Every hours entry NPS lists for this site shows closed today">Listed closed now</span>' : '<span class="b closed">Closed now</span>';
  return '<span class="b">Hours unknown</span>';
}
function catBadge(p){
  if (p.category === 'National Park') return '<span class="b np">National Park</span>';
  if (p.category === 'Texas State Park') return `<span class="b tx">${esc(p.designation || 'Texas State Park')}</span>`;
  return `<span class="b">${esc(p.designation || 'NPS site')}</span>`;
}
function card(p){
  const img = p.image ? `style="background-image:url('${esc(p.image.url)}')"` : '';
  const where = [p.city, p.states.map(s=>STATE_NAMES[s]||s).join(', ')].filter(Boolean).join(', ');
  return `<article class="card" tabindex="0" data-id="${esc(p.id)}">
    <div class="ph" ${img} role="img" aria-label="${esc(p.image?.alt||p.name)}"></div>
    <div class="bd"><h3>${esc(p.name)}</h3>
      <div class="meta">${esc(where) || UNK}</div>
      <div class="badges">${catBadge(p)}${statusBadge(p)}${p.totalSites?`<span class="b">${p.totalSites.toLocaleString()} campsites</span>`:''}</div>
      <div class="stay">${stayLine(p)}</div>
    </div></article>`;
}
function renderMore(){
  const next = filtered.slice(shown, shown + PAGE);
  $('#results').insertAdjacentHTML('beforeend', next.map(card).join(''));
  shown += next.length;
  $('#more').hidden = shown >= filtered.length || view === 'map';
}
$('#results').addEventListener('click', e => { const c = e.target.closest('.card'); if (c) openPark(c.dataset.id); });
$('#results').addEventListener('keydown', e => { if (e.key === 'Enter') { const c = e.target.closest('.card'); if (c) openPark(c.dataset.id); } });

// ---------- map ----------
function setView(v){
  view = v; $('#vList').classList.toggle('on', v==='list'); $('#vMap').classList.toggle('on', v==='map');
  $('#map').hidden = v !== 'map'; $('#results').hidden = v === 'map'; $('#more').hidden = v === 'map' || shown >= filtered.length;
  if (v === 'map') drawMap();
}
function drawMap(){
  if (typeof L === 'undefined') { $('#map').textContent = 'Map could not load.'; return; }
  if (!map) {
    map = L.map('map', {scrollWheelZoom:false}).setView([39, -98], 4);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'}).addTo(map);
    markers = L.layerGroup().addTo(map);
  }
  setTimeout(() => map.invalidateSize(), 50);
  markers.clearLayers(); const pts = [];
  filtered.forEach(p => {
    if (p.lat == null || p.lng == null || (p.lat === 0 && p.lng === 0)) return;
    const color = p.category === 'National Park' ? '#3f5a38' : p.category === 'Texas State Park' ? '#8a2f1f' : '#b0893e';
    const m = L.circleMarker([p.lat, p.lng], {radius: 6, color: '#fff', weight: 1.5, fillColor: color, fillOpacity: .95});
    m.bindPopup(`<a href="#park/${esc(p.id)}">${esc(p.name)}</a><br>${stayLine(p)}`);
    markers.addLayer(m); pts.push([p.lat, p.lng]);
  });
  if (pts.length) map.fitBounds(pts, {padding: [20, 20], maxZoom: 9});
}

// ---------- detail ----------
function openPark(id){ location.hash = 'park/' + id; }
window.addEventListener('hashchange', route);
function route(){
  const m = location.hash.match(/^#park\/(.+)$/);
  if (!m) { $('#detail').hidden = true; document.body.style.overflow=''; return; }
  const p = PARKS.find(x => x.id === decodeURIComponent(m[1])); if (!p) return;
  $('#dBody').innerHTML = detail(p); $('#detail').hidden = false; document.body.style.overflow='hidden';
  $('#detail').scrollTop = 0;
  if (typeof L !== 'undefined' && p.lat != null && p.lng != null) {
    const mm = L.map('mini', {scrollWheelZoom:false}).setView([p.lat, p.lng], p.category==='Texas State Park'?11:8);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 18, attribution: '&copy; OpenStreetMap contributors'}).addTo(mm);
    L.marker([p.lat, p.lng]).addTo(mm);
  }
  $('#dClose').focus();
}
let lastListHash = '';
$('#dClose').addEventListener('click', () => { location.hash = lastListHash || '#'; });
$('#detail').addEventListener('click', e => { if (e.target.id === 'detail') location.hash = lastListHash || '#'; });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#detail').hidden) location.hash = lastListHash || '#'; });

const money = v => v == null ? UNK : (v === 0 ? 'Free' : '$' + v.toFixed(2).replace(/\.00$/,''));
const fmtDate = s => { if(!s) return '?'; const d = new Date(s + 'T12:00:00'); return d.toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'}); };
function detail(p){
  const where = [p.city, p.states.map(s=>STATE_NAMES[s]||s).join(', ')].filter(Boolean).join(', ');
  const gmaps = p.lat != null ? `https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lng}` : null;
  const srcName = p.source === 'NPS' ? 'National Park Service' : 'Texas Parks and Wildlife';
  let h = '';
  h += p.image ? `<div class="hero" style="background-image:url('${esc(p.image.url)}')" role="img" aria-label="${esc(p.image.alt||'')}"></div>${p.image.credit?`<div class="credit">Photo: ${esc(p.image.credit)}</div>`:''}` : '';
  h += `<div class="dsec"><div class="badges" style="margin-top:10px">${catBadge(p)}${statusBadge(p)}</div><h2 id="dTitle">${esc(p.name)}</h2>
    <div class="meta">${esc(where)||UNK}${p.address?` · ${esc(p.address)}`:''}${p.phone?` · ${esc(p.phone)}`:''}</div>
    ${p.description?`<p>${esc(p.description)}</p>`:''}
    <div class="links">
      ${p.url?`<a class="btn" href="${esc(p.url)}" target="_blank" rel="noopener">Official park page ↗</a>`:''}
      ${reservationLinks(p)}
      ${gmaps?`<a class="btn ghost" href="${gmaps}" target="_blank" rel="noopener">Directions (Google Maps) ↗</a>`:''}
    </div></div>`;
  if (p.notices && p.notices.length) h += `<div class="dsec"><h3>Current alerts (from ${srcName})</h3>${p.notices.map(n=>`<div class="notice">${esc(n.text)} ${n.url?`<a href="${esc(n.url)}" target="_blank" rel="noopener">More ↗</a>`:''}</div>`).join('')}</div>`;
  h += `<div class="dsec"><h3>Location</h3>${p.lat!=null?`<div id="mini" class="mini"></div><p class="src">Coordinates ${p.lat.toFixed(4)}, ${p.lng.toFixed(4)} (from ${srcName}).</p>`:`<p>${UNK}</p>`}</div>`;
  h += `<div class="dsec"><h3>Places to stay</h3><div class="stays">${Object.keys(LODG).filter(k=>k!=='shelter'||p.source==='TPWD').map(k=>`<div>${LODG[k]}<br><b>${p.lodging[k]===true?'Yes':(p.lodging[k]===false?'No':'<span class="unknown">Not listed</span>')}</b></div>`).join('')}</div>`;
  h += p.source === 'NPS' ? npsStay(p) : tpwdStay(p);
  h += `</div>`;
  h += `<div class="dsec"><h3>Hours &amp; seasons</h3>${hours(p)}</div>`;
  h += `<div class="dsec"><h3>Fees</h3>${fees(p)}</div>`;
  h += `<div class="dsec"><h3>Activities</h3>${p.activities.length?`<div class="acts">${p.activities.map(a=>`<span class="b">${esc(a)}</span>`).join('')}</div>`:`<p>${UNK}</p>`}</div>`;
  h += `<div class="dpromo">🔨 Planning a camp setup? <a href="https://www.etsy.com/shop/290frontierco" target="_blank" rel="noopener"><b>DIY homestead &amp; camp build plans</b></a> from 290 Frontier Company on Etsy — and how-to videos on <a href="https://www.youtube.com/@TXHomesteadingforBeginners" target="_blank" rel="noopener"><b>Homesteading for Beginners</b></a>.</div>`;
  h += `<div class="dsec"><p class="src">Source: ${srcName}${p.source==='NPS'?' Data API':' park pages'}, fetched ${esc(p.source==='NPS'?META.npsFetched:META.tpwdFetched)}. “Unknown” or “Not listed” means the official source didn’t say. Always confirm on the official page before you go.</p></div>`;
  return h;
}
function reservationLinks(p){
  if (p.source === 'TPWD') return p.reservationUrl ? `<a class="btn rust" href="${esc(p.reservationUrl)}" target="_blank" rel="noopener">Reserve (Texas State Parks) ↗</a>` : '';
  const hasRes = (p.campgrounds||[]).some(c => c.reservationUrl);
  return hasRes ? `<a class="btn rust" href="#campgrounds" onclick="document.getElementById('campgrounds').scrollIntoView({behavior:'smooth'});return false;">Campground reservations ↓</a>` : (p.planUrl?`<a class="btn ghost" href="${esc(p.planUrl)}" target="_blank" rel="noopener">Plan your visit ↗</a>`:'');
}
function npsStay(p){
  let h = '';
  const c = p.campgrounds || [];
  h += `<h4 id="campgrounds" style="margin-top:12px">NPS campgrounds (${c.length})</h4>`;
  if (!c.length) h += `<p>No campgrounds listed by NPS for this site.</p>`;
  else h += `<div class="tablewrap"><table><thead><tr><th>Campground</th><th>Sites</th><th>Site types</th><th>Fees</th><th>Season / status</th><th>Reserve</th></tr></thead><tbody>${c.map(cg=>{
    const types = [];
    if (cg.electric) types.push(`${cg.electric} electric hookup`);
    if (cg.rvOnly) types.push(`${cg.rvOnly} RV-only`);
    if (cg.tentOnly) types.push(`${cg.tentOnly} tent-only`);
    if (cg.group) types.push(`${cg.group} group`);
    if (cg.horse) types.push(`${cg.horse} horse`);
    if (cg.walkBoat) types.push(`${cg.walkBoat} walk/boat-in`);
    if (cg.rvAllowed) types.push(`RVs allowed${cg.rvMaxLength?` (max ${cg.rvMaxLength} ft)`:''}`);
    const fee = cg.fees.length ? cg.fees.slice(0,3).map(f=>`${money(f.cost)}${f.title?` <span class="src">${esc(f.title)}</span>`:''}`).join('<br>') + (cg.fees.length>3?'<br><span class="src">+ more on reservation page</span>':'') : UNK;
    const seas = cg.season.length ? cg.season.slice(0,2).map(s=>`${esc(s.status)}: ${fmtDate(s.start)} – ${fmtDate(s.end)}${s.name&&s.name!==s.status?` (${esc(s.name)})`:''}`).join('<br>') : (cg.hoursNote?esc(cg.hoursNote.slice(0,160))+(cg.hoursNote.length>160?'…':''):UNK);
    return `<tr><td data-label="Campground"><b>${esc(cg.name)}</b>${cg.classification?`<br><span class="src">${esc(cg.classification)}</span>`:''}</td><td data-label="Sites">${cg.sites??UNK}</td><td data-label="Site types">${types.join('; ')||UNK}</td><td data-label="Fees">${fee}</td><td data-label="Season">${seas}</td><td data-label="Reserve">${cg.reservationUrl?`<a href="${esc(cg.reservationUrl)}" target="_blank" rel="noopener">Reserve ↗</a>`:'<span class="unknown">No online link</span>'}</td></tr>`;}).join('')}</tbody></table></div><p class="src">Campground details come from the NPS Data API, which can lag behind the park’s own campground page — season dates and nightly prices sometimes differ by a few dollars or days. Confirm on the reservation page.</p>`;
  const l = p.lodgingPlaces || [];
  h += `<h4 style="margin-top:14px">Lodges, hotels &amp; cabins listed by NPS</h4>`;
  h += l.length ? `<ul>${l.map(x=>`<li>${x.url?`<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.name)}</a>`:esc(x.name)}</li>`).join('')}</ul><p class="src">From NPS “Places” entries tagged as lodging. Some may be in nearby towns or seasonal — check the park’s lodging page.</p>`
    : `<p><span class="unknown">None listed in the NPS data.</span> ${p.planUrl?`See <a href="${esc(p.planUrl)}" target="_blank" rel="noopener">Plan your visit</a> for lodging nearby.`:''}</p>`;
  return h;
}
function tpwdStay(p){
  const f = p.facilities || [];
  const label = {tent:'Tent / water sites', rv:'RV & electric sites', cabin:'Cabin / yurt', shelter:'Screened shelter', lodge:'Lodge / motel', group:'Group facility'};
  let h = `<h4 style="margin-top:12px">Campsites &amp; lodging (from the park’s Fees &amp; Facilities pages)</h4>`;
  if (!f.length) return h + `<p><span class="unknown">No overnight facilities listed.</span></p>`;
  return h + `<div class="tablewrap"><table><thead><tr><th>Facility</th><th>Type</th><th>Units</th><th>Price</th><th>Details</th></tr></thead><tbody>${f.map(x=>`<tr><td data-label="Facility"><b>${esc(x.name)}</b></td><td data-label="Type">${esc(label[x.type]||'')}</td><td data-label="Units">${x.units??UNK}</td><td data-label="Price">${x.price?esc(x.price):UNK}</td><td data-label="Details">${x.description?esc(x.description.slice(0,220))+(x.description.length>220?'…':''):''}</td></tr>`).join('')}</tbody></table></div>`;
}
function hours(p){
  let h = '';
  if (p.source === 'TPWD') {
    h += `<p><b>Current status:</b> ${p.statusText?esc(p.statusText):UNK}</p>`;
    h += `<p><b>Hours:</b> ${p.hoursText?esc(p.hoursText):UNK}</p>`;
    h += `<p class="src">Texas Parks and Wildlife doesn’t publish month-by-month open/close dates; most parks are open year-round unless an alert says otherwise.</p>`;
    return h;
  }
  if (!p.hours.length) return `<p>${UNK}</p>`;
  h += p.hours.map(o=>`<p><b>${esc(o.name||'Park')}:</b> ${o.summary?esc(o.summary):UNK}${o.description?`<br><span class="src">${esc(o.description.slice(0,400))}${o.description.length>400?'…':''}</span>`:''}</p>`).join('');
  if (p.season.length) h += `<h4>Upcoming closures &amp; seasonal changes</h4><ul>${p.season.map(s=>`<li>${s.where?esc(s.where)+': ':''}<b>${esc(s.status)}</b> ${fmtDate(s.start)} – ${fmtDate(s.end)}${s.name?` (${esc(s.name)})`:''}</li>`).join('')}</ul>`;
  if (p.monthsOpen) { const closed = Object.entries(p.monthsOpen).filter(([m,v])=>!v).map(([m])=>MONTHS[m-1]); if (closed.length) h += `<p><b>Fully closed months (per NPS hours):</b> ${closed.join(', ')}</p>`; }
  return h;
}
function fees(p){
  if (p.source === 'TPWD') return p.feesText ? `<p>${esc(p.feesText)}</p>` : `<p>${UNK}</p>`;
  if (!p.fees.length) return `<p><span class="unknown">No entrance fees listed by NPS</span> (many NPS sites are free — confirm on the official page).</p>`;
  return `<ul>${p.fees.map(f=>`<li><b>${money(f.cost)}</b> — ${esc(f.title||'')}${f.description?`<br><span class="src">${esc(f.description.slice(0,200))}</span>`:''}</li>`).join('')}</ul>`;
}

// ---------- URL state ----------
function writeHash(){
  const p = new URLSearchParams();
  [['q','#q'],['cat','#cat'],['state','#state'],['act','#act'],['when','#when']].forEach(([k,s]) => { const v=$(s).value.trim(); if(v) p.set(k,v); });
  const l = [...document.querySelectorAll('input[name=lodg]:checked')].map(i=>i.value); if (l.length) p.set('stay', l.join(','));
  lastListHash = p.toString() ? '#' + p.toString() : '#';
  history.replaceState(null, '', lastListHash === '#' ? location.pathname : lastListHash);
}
function readHash(){
  if (location.hash.startsWith('#park/')) return;
  const p = new URLSearchParams(location.hash.slice(1));
  [['q','#q'],['cat','#cat'],['state','#state'],['act','#act'],['when','#when']].forEach(([k,s]) => { if (p.get(k)) $(s).value = p.get(k); });
  (p.get('stay')||'').split(',').forEach(v => { const i = document.querySelector(`input[name=lodg][value="${v}"]`); if (i) i.checked = true; });
  lastListHash = location.hash || '#';
}
window.addEventListener('hashchange', () => { if (!location.hash.startsWith('#park/')) { readHash(); apply(); } });
})();
