"""Interactive map of the plan: every team's path Round 1 -> Round 2 -> after-party.

Usage: python scripts/visualize.py "Running Cocktails - Sheet1.csv"
Reads assignments.csv, geo_cache.json and constraints.json next to the CSV; writes plan_map.html.
Walking route shapes come from the public OSRM foot router (coordinates only), cached in
routes_cache.json. The page loads Leaflet and map tiles from the web.
"""
import csv, json, sys
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
from geocode import address  # noqa: E402

UA = {"User-Agent": "running-cocktails-planner/1.0"}


def route(a, b, cache):
    key = f"{a['lat']},{a['lon']};{b['lat']},{b['lon']}"
    if key not in cache:
        try:
            r = requests.get(f"https://routing.openstreetmap.de/routed-foot/route/v1/foot/"
                             f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}",
                             params={"overview": "full", "geometries": "geojson"}, headers=UA, timeout=30)
            r.raise_for_status()
            cache[key] = [[y, x] for x, y in r.json()["routes"][0]["geometry"]["coordinates"]]
        except Exception as e:
            print("route failed, straight line:", e)
            return [[a["lat"], a["lon"]], [b["lat"], b["lon"]]]
    return cache[key]


def main(csv_path):
    csv_path = Path(csv_path)
    folder = csv_path.parent
    geo = json.loads((folder / "geo_cache.json").read_text(encoding="utf-8"))["geo"]
    cons = json.loads((folder / "constraints.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader(open(folder / "assignments.csv", encoding="utf-8-sig")))
    rc_path = folder / "routes_cache.json"
    rcache = json.loads(rc_path.read_text(encoding="utf-8")) if rc_path.exists() else {}

    name = lambda r: f"{r['firstName'].strip()} & {r['teammateName'].strip()}"
    by_name = {name(r): r for r in rows}
    pt = lambda r: geo[address(r)]
    party_row = next(r for r in rows if cons["afterparty_at"] in name(r).replace("&", " ").split())
    party = pt(party_row)
    metric = next((k.split("_")[0] for k in rows[0] if k.endswith("_R1_to_R2_min")), "walk")

    venues = cons.get("venues", {})

    def is_host1(r):  # hosts round 1 at home or at a venue
        return r["starterLocation"] == "Your home" or (r["assigned"] == "Round 1" and not r["starterExtra"])

    def spot1(h):  # where host h runs round 1
        return venues[h["starterLocation"]] if h["starterLocation"] in venues else pt(h)

    teams, hosts = [], []
    for r in rows:
        h1 = r if is_host1(r) else by_name[r["starterExtra"].replace("Hosted by ", "")]
        h2 = r if r["mainLocation"] == "Your home" else by_name[r["mainExtra"].replace("Hosted by ", "")]
        a, b = spot1(h1), pt(h2)
        teams.append({
            "name": name(r), "role": r["assigned"], "pref": r["coursePref"],
            "r1": {"host": name(h1), "addr": "home" if r["starterLocation"] == "Your home" else r["starterLocation"]},
            "r2": {"host": name(h2), "addr": h2 is r and "home" or r["mainLocation"]},
            "home": address(r),
            "leg1": route(a, b, rcache), "leg2": route(b, party, rcache),
            "min1": r.get(f"{metric}_R1_to_R2_min"), "min2": r.get(f"{metric}_R2_to_party_min"),
            "hosting": r["hosting"],
        })
        if r["assigned"] in ("Round 1", "Round 2"):
            p = spot1(r) if r["assigned"] == "Round 1" else pt(r)
            where = r["starterLocation"] if r["starterLocation"] in venues else address(r)
            hosts.append({"name": name(r), "role": r["assigned"], "lat": p["lat"], "lon": p["lon"],
                          "addr": where, "guests": r["hosting"].split(": ", 1)[-1]})
    rc_path.write_text(json.dumps(rcache), encoding="utf-8")

    data = {"teams": teams, "hosts": hosts, "metric": metric,
            "party": {"lat": party["lat"], "lon": party["lon"], "addr": address(party_row)}}
    html = TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False))
    out = folder / "plan_map.html"
    out.write_text(html, encoding="utf-8")
    print("wrote", out)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Running Cocktails - routes</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
:root{--bg:#0e0c10;--card:#17141a;--line:#2a2530;--text:#f1e9df;--sub:#a39aa6;--accent:#e0a370;
      --r1:#e0a370;--r2:#7fb3e6;--fin:#c79ae0}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--text);
  font:14px/1.4 system-ui,-apple-system,Segoe UI,sans-serif}
#app{display:flex;height:100%}
#side{width:340px;flex:none;display:flex;flex-direction:column;border-right:1px solid var(--line);background:var(--card)}
#side header{padding:16px 16px 8px}h1{font:600 18px Georgia,serif;margin:0 0 4px}
.sub{color:var(--sub);font-size:12px}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px;font-size:12px;color:var(--sub)}
.legend span{display:inline-flex;align-items:center;gap:5px}
.sw{width:18px;height:3px;border-radius:2px;display:inline-block}
.dash{background:repeating-linear-gradient(90deg,var(--sub) 0 4px,transparent 4px 7px)}
#list{overflow:auto;flex:1;padding:4px 8px 12px}
.team{padding:8px 10px;border-radius:8px;cursor:pointer;border:1px solid transparent;margin:2px 0}
.team:hover{background:#201b24}.team.on{border-color:var(--accent);background:#221c24}
.team .t{display:flex;justify-content:space-between;gap:8px;font-weight:500}
.team .m{color:var(--sub);font-size:12px;font-variant-numeric:tabular-nums}
.badge{font-size:11px;padding:1px 7px;border-radius:99px;border:1px solid currentColor;white-space:nowrap}
#detail{border-top:1px solid var(--line);padding:12px 16px;font-size:13px;min-height:120px}
#detail b{color:var(--accent);font-weight:500}#detail .row{margin:3px 0}
#map{flex:1}.leaflet-container{background:#1a171d}
.leaflet-popup-content-wrapper,.leaflet-popup-tip{background:var(--card);color:var(--text)}
@media (max-width:760px){#app{flex-direction:column-reverse}#side{width:auto;height:45%}}
</style></head><body><div id="app">
<aside id="side"><header><h1>Running Cocktails · routes</h1>
<div class="sub" id="summary"></div>
<div class="legend"><span><i class="sw" style="background:var(--r1)"></i>Round 1 host</span>
<span><i class="sw" style="background:var(--r2)"></i>Round 2 host</span>
<span><i class="sw" style="background:var(--fin)"></i>Finale</span>
<span><i class="sw dash"></i>to after-party</span></div></header>
<div id="list"></div><div id="detail" class="sub">Click a route or a team to highlight it. Click the map to reset.</div></aside>
<div id="map"></div></div>
<script>
const D = __DATA__;
const COL = {"Round 1":"#e0a370","Round 2":"#7fb3e6","Finale":"#c79ae0"};
const map = L.map('map',{zoomControl:true});
const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/';
L.tileLayer(ESRI + 'World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}',
  {attribution:'Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors', maxZoom:16}).addTo(map);
L.tileLayer(ESRI + 'World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}', {maxZoom:16, pane:'overlayPane'}).addTo(map);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const unit = D.metric === 'transit' ? 'min door-to-door (public transport)' : 'min walking';

const bounds = L.latLngBounds([[D.party.lat, D.party.lon]]);
const layers = D.teams.map((t, i) => {
  const c = COL[t.role];
  const l1 = L.polyline(t.leg1, {color:c, weight:3, opacity:.55}).addTo(map);
  const l2 = L.polyline(t.leg2, {color:c, weight:2, opacity:.35, dashArray:'4 6'}).addTo(map);
  [l1, l2].forEach(l => { l.on('click', e => { L.DomEvent.stopPropagation(e); select(i); }); bounds.extend(l.getBounds()); });
  return {l1, l2};
});
D.hosts.forEach(h => {
  L.circleMarker([h.lat, h.lon], {radius:7, color:'#0e0c10', weight:2, fillColor:COL[h.role], fillOpacity:1})
   .bindPopup(`<b>${esc(h.name)}</b><br>hosts ${esc(h.role)}<br>${esc(h.addr)}<br><span style="color:#a39aa6">${esc(h.guests)}</span>`)
   .addTo(map);
});
L.marker([D.party.lat, D.party.lon], {icon: L.divIcon({className:'', html:
  '<div style="font-size:22px;filter:drop-shadow(0 0 4px #000)">🍸</div>', iconSize:[24,24], iconAnchor:[12,12]})})
  .bindPopup(`<b>After-party</b> 22:00<br>${esc(D.party.addr)}`).addTo(map);
map.fitBounds(bounds, {padding:[30,30]});

const tot = D.teams.reduce((s,t) => s + (+t.min1||0) + (+t.min2||0), 0);
document.getElementById('summary').textContent =
  `${D.teams.length} teams · ${tot} ${unit.split(' (')[0]} in total · times in ${unit}`;

const list = document.getElementById('list');
const order = D.teams.map((t,i) => i).sort((a,b) => (+D.teams[b].min1 + +D.teams[b].min2) - (+D.teams[a].min1 + +D.teams[a].min2));
order.forEach(i => {
  const t = D.teams[i], el = document.createElement('div');
  el.className = 'team'; el.id = 'team' + i;
  el.innerHTML = `<div class="t"><span>${esc(t.name)}</span><span class="badge" style="color:${COL[t.role]}">${esc(t.role)}</span></div>
    <div class="m">${t.min1} + ${t.min2} = ${+t.min1 + +t.min2} min</div>`;
  el.onclick = () => select(i);
  list.appendChild(el);
});

let cur = null;
function select(i) {
  if (cur === i) return reset();
  cur = i;
  layers.forEach((L2, j) => {
    const on = j === i;
    L2.l1.setStyle({weight: on ? 7 : 2, opacity: on ? 1 : .12});
    L2.l2.setStyle({weight: on ? 5 : 1.5, opacity: on ? .95 : .1});
    if (on) { L2.l2.bringToFront(); L2.l1.bringToFront(); }
  });
  document.querySelectorAll('.team').forEach(e => e.classList.toggle('on', e.id === 'team' + i));
  document.getElementById('team' + i).scrollIntoView({block:'nearest'});
  const t = D.teams[i];
  const where = r => r.addr === 'home' ? 'at home (hosting)' : `${esc(r.addr)}<br><span class="sub">hosted by ${esc(r.host)}</span>`;
  document.getElementById('detail').className = '';
  document.getElementById('detail').innerHTML = `<div class="row" style="font-size:15px">${esc(t.name)}</div>
    <div class="row sub">${esc(t.role)} · signed up for: ${esc(t.pref)}</div>
    <div class="row"><b>19:30 Round 1</b> ${where(t.r1)}</div>
    <div class="row"><b>20:45 Round 2</b> ${where(t.r2)}</div>
    <div class="row"><b>Travel</b> ${t.min1} min to Round 2, ${t.min2} min to the party</div>
    ${t.hosting ? `<div class="row sub">${esc(t.hosting)}</div>` : ''}`;
  map.fitBounds(L.latLngBounds([...t.leg1, ...t.leg2]), {padding:[60,60], maxZoom:16});
}
function reset() {
  cur = null;
  layers.forEach((L2, j) => { L2.l1.setStyle({weight:3, opacity:.55}); L2.l2.setStyle({weight:2, opacity:.35}); });
  document.querySelectorAll('.team').forEach(e => e.classList.remove('on'));
  const d = document.getElementById('detail'); d.className = 'sub';
  d.textContent = 'Click a route or a team to highlight it. Click the map to reset.';
  map.fitBounds(bounds, {padding:[30,30]});
}
map.on('click', reset);
</script></body></html>
"""

if __name__ == "__main__":
    main(sys.argv[1])
