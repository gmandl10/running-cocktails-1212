"""Turn assignments.csv into invitations.csv: the sheet's own columns, filled the way
invitation.html shows them (Address / Doorbell Info / Your Guests).

Usage: python scripts/invitations.py "Running Cocktails - Sheet1.csv"
One row per person: each team's row is followed by its teammate's row, with firstName/teammateName
and phone/teammatePhone swapped (the teammate columns are then dropped), so every person can unlock the invitation with their own number.
"""
import csv, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from geocode import address  # noqa: E402

SHEET_COLUMNS = ["firstName", "teammateName", "phone", "teammatePhone", "street", "houseNo", "coursePref",
                 "timestamp", "assigned", "starterLocation", "starterExtra", "mainLocation", "mainExtra",
                 "hosting", "secretMission"]


def main(csv_path):
    folder = Path(csv_path).parent
    original = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    rows = list(csv.DictReader(open(folder / "assignments.csv", encoding="utf-8-sig")))
    assert [r["phone"] for r in rows] == [r["phone"] for r in original], "assignments.csv is out of sync with the sheet"
    geo = json.loads((folder / "geo_cache.json").read_text(encoding="utf-8"))["geo"]
    venues = json.loads((folder / "constraints.json").read_text(encoding="utf-8")).get("venues", {})

    name = lambda r: f"{r['firstName'].strip()} & {r['teammateName'].strip()}"
    by_name = {name(r): r for r in rows}

    def nice_address(r):
        """Official street spelling from OpenStreetMap, e.g. 'Nürnberger Str 29' -> 'Nürnberger Straße 29'."""
        a = address(r)
        parts = [p.strip() for p in geo[a]["match"].split(",")]
        for i, p in enumerate(parts[:-1]):
            if re.fullmatch(r"\d+\s*[a-zA-Z]?", p):
                return f"{parts[i + 1]} {p}"
        return a

    def doorbell(r):
        num = address(r).split()[-1]
        extra = r["houseNo"].strip()
        if extra.startswith(num):
            extra = extra[len(num):].lstrip(" ,/.")
        return extra if extra and extra != num else ""

    def host_of(text):
        return by_name[text.replace("Hosted by ", "")]

    out = []
    for r in rows:
        o = {c: r.get(c, "") for c in SHEET_COLUMNS}
        guests = r["hosting"].split(": ", 1)[1] if ": " in r["hosting"] else ""
        o["hosting"] = guests
        # Round 1
        if r["starterExtra"]:  # guest
            h = host_of(r["starterExtra"])
            venue = h["starterLocation"] if h["starterLocation"] in venues else None
            o["starterLocation"] = venue or nice_address(h)
            bell = "" if venue else doorbell(h)
            o["starterExtra"] = f"Hosts: {name(h)}" + (f" · {bell}" if bell else "")
        else:  # hosting (at home or at a venue)
            o["starterLocation"] = r["starterLocation"] if r["starterLocation"] in venues else "Your home"
            o["starterExtra"] = ""
        # Round 2
        if r["mainExtra"]:
            h = host_of(r["mainExtra"])
            o["mainLocation"] = nice_address(h)
            bell = doorbell(h)
            o["mainExtra"] = f"Hosts: {name(h)}" + (f" · {bell}" if bell else "")
        else:
            o["mainLocation"], o["mainExtra"] = "Your home", ""
        # one row per person: the registrant, then the teammate with names and phones swapped
        out.append(o)
        mate = dict(o)
        mate["firstName"], mate["teammateName"] = o["teammateName"], o["firstName"]
        mate["phone"], mate["teammatePhone"] = o["teammatePhone"], o["phone"]
        out.append(mate)

    path = folder / "invitations.csv"
    columns = [c for c in SHEET_COLUMNS if c not in ("teammateName", "teammatePhone")]  # one person per row
    out = [{c: o[c] for c in columns} for o in out]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(out)
    print("wrote", path, f"({len(out)} rows)")
    for o in out:
        print(f"{o['firstName']:12s} phone …{o['phone'][-3:]:3s} | "
              f"{o['assigned']:7s} | R1 {o['starterLocation'][:26]:26s} | R2 {o['mainLocation'][:26]:26s}")


if __name__ == "__main__":
    main(sys.argv[1])
