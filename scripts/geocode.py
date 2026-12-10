"""Geocode sign-up addresses (all in Leipzig) and build a walking-distance matrix.

Usage: python scripts/geocode.py "Running Cocktails - Sheet1.csv"
Writes geo_cache.json next to the CSV. Only "street + number, Leipzig" is sent to
OpenStreetMap Nominatim; coordinates are sent to the public OSRM foot router.
"""
import csv, json, re, sys, time, math
from pathlib import Path
import requests

UA = {"User-Agent": "running-cocktails-planner/1.0"}

# Typos / spellings Nominatim doesn't resolve on its own
FIXES = {
    "Strase des 18. Oktober": "Straße des 18. Oktober",
    "Arthur-Hoffmannstr": "Arthur-Hoffmann-Straße",
    "Philipp Rosenthal Straße": "Philipp-Rosenthal-Straße",
    "Karl Liebknecht Str.": "Karl-Liebknecht-Straße",
}


def address(row):
    street = row["street"].strip()
    for bad, good in FIXES.items():
        if street.startswith(bad):
            street = good + street[len(bad):]
    if re.search(r"\d+\s*[a-zA-Z]?\s*$", street):  # number already in street field
        return street
    m = re.match(r"\s*(\d+\s*[a-zA-Z]?)\b", row["houseNo"])
    return f"{street} {m.group(1).replace(' ', '')}" if m else street


def geocode(addr):
    r = requests.get("https://nominatim.openstreetmap.org/search", headers=UA, timeout=20,
                     params={"street": addr, "city": "Leipzig", "country": "Germany",
                             "format": "json", "limit": 1})
    r.raise_for_status()
    hits = r.json()
    time.sleep(1.1)  # Nominatim usage policy: max 1 request/second
    if not hits:
        return None
    return {"lat": float(hits[0]["lat"]), "lon": float(hits[0]["lon"]), "match": hits[0]["display_name"]}


def haversine(a, b):
    R = 6371000
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def walking_matrix(points):
    coords = ";".join(f"{p['lon']},{p['lat']}" for p in points)
    try:
        r = requests.get(f"https://routing.openstreetmap.de/routed-foot/table/v1/foot/{coords}",
                         params={"annotations": "distance,duration"}, headers=UA, timeout=60)
        r.raise_for_status()
        data = r.json()
        return data["distances"], data["durations"], "osrm-foot"
    except Exception as e:  # fall back to straight line x 1.3
        print("OSRM failed, using straight-line distance x1.3:", e)
        d = [[haversine(a, b) * 1.3 for b in points] for a in points]
        return d, [[x / 1.33 for x in row] for row in d], "haversine"


def main(csv_path):
    csv_path = Path(csv_path)
    cache_path = csv_path.with_name("geo_cache.json")
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    addrs = [address(r) for r in rows]
    for a in addrs:
        if a not in cache.get("geo", {}):
            cache.setdefault("geo", {})[a] = geocode(a)
            print(f"{a:40s} -> {cache['geo'][a] and cache['geo'][a]['match']}")
    missing = [a for a in addrs if not cache["geo"].get(a)]
    if missing:
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        sys.exit(f"Could not geocode: {missing}. Add a FIXES entry and re-run.")
    uniq = list(dict.fromkeys(addrs))
    dist, dur, source = walking_matrix([cache["geo"][a] for a in uniq])
    cache["matrix"] = {"addresses": uniq, "distance_m": dist, "duration_s": dur, "source": source}
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    print("matrix source:", source, "| addresses:", len(uniq))


if __name__ == "__main__":
    main(sys.argv[1])
