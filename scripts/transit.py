"""Door-to-door public-transport times between all sign-up addresses, via Transitous (MOTIS).

Usage: python scripts/transit.py "Running Cocktails - Sheet1.csv" [--depart 2026-12-12T20:25]
Run scripts/geocode.py first. Adds matrix.transit_s to geo_cache.json:
  time from leaving the door at --depart (Berlin time) until arriving, waiting included,
  or the walking time if that is shorter. Only coordinates are sent to the API.
"""
import argparse, json, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

API = "https://api.transitous.org/api/v1/plan"
UA = {"User-Agent": "running-cocktails-planner/1.0"}


def journey_seconds(a, b, depart_utc):
    r = requests.get(API, headers=UA, timeout=30, params={
        "fromPlace": f"{a['lat']},{a['lon']}", "toPlace": f"{b['lat']},{b['lon']}",
        "time": depart_utc.strftime("%Y-%m-%dT%H:%M:%SZ"), "arriveBy": "false"})
    r.raise_for_status()
    d = r.json()
    best, summary = None, "walk"
    for it in d.get("itineraries", []):
        arr = datetime.fromisoformat(it["endTime"].replace("Z", "+00:00"))
        secs = (arr - depart_utc).total_seconds()
        if best is None or secs < best:
            best = secs
            summary = " + ".join(l["mode"].lower() + (" " + l["routeShortName"] if l.get("routeShortName") else "")
                                 for l in it["legs"] if l["mode"] != "WALK") or "walk"
    return best, summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--depart", default="2026-12-12T20:25")
    args = ap.parse_args()
    cache_path = Path(args.csv).with_name("geo_cache.json")
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    M = cache["matrix"]
    pts = [cache["geo"][a] for a in M["addresses"]]
    depart = datetime.fromisoformat(args.depart).replace(tzinfo=ZoneInfo("Europe/Berlin")).astimezone(ZoneInfo("UTC"))

    n = len(pts)
    T = [[0.0] * n for _ in range(n)]
    how = [[""] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            walk = M["duration_s"][i][j]
            for attempt in range(3):
                try:
                    pt, summary = journey_seconds(pts[i], pts[j], depart)
                    break
                except Exception as e:
                    print("retry", i, j, e)
                    time.sleep(5)
            else:
                pt, summary = None, "walk"
            if pt is None or walk <= pt:
                T[i][j], how[i][j] = walk, "walk"
            else:
                T[i][j], how[i][j] = pt, summary
            time.sleep(0.4)
        print(f"{i + 1}/{n} {M['addresses'][i]}")
    M["transit_s"], M["transit_how"], M["transit_depart"] = T, how, args.depart
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
