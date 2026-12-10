"""Running Cocktails: assign roles and tables, minimising the walk from Round 1 to Round 2.

Usage:
  python scripts/assign.py "Running Cocktails - Sheet1.csv"            # roles chosen for shortest walks
  python scripts/assign.py "Running Cocktails - Sheet1.csv" --prefs    # roles from sign-up preference (seeded draw)

Needs geo_cache.json (from scripts/geocode.py) and, optionally, constraints.json next to the CSV:
  {"never_hosts": ["George"], "never_same_table": [["German", "Mara"]]}
Teams are named there by any member's first name, which must match exactly one team.
Writes assignments.csv next to the CSV, in the sheet's column layout.

Roles: "Round 1" (hosts round 1), "Round 2" (hosts round 2), "Finale" (no hosting).
Group sizes are as equal as possible; leftover teams go to Finale (a table of 4 rather
than a host with a single guest team). Hard rules: no two teams share a table twice, and
pairs in never_same_table never share a table. Objective: total walking distance between
each team's Round 1 and Round 2 location (tie-break: the longest single walk).
"""
import argparse, csv, json, math, random, re, sys
from collections import Counter
from itertools import combinations
from multiprocessing import Pool
from pathlib import Path

ROLES = ["Round 1", "Round 2", "Finale"]
PREF_TO_ROLE = {"Round 1": "Round 1", "Round 2": "Round 2", "Guest only": "Finale"}
PENALTY = 1e6


# ---------------------------------------------------------------- roles from preferences
def roles_from_prefs(teams, quota, never_hosts, rng):
    by_pref = {r: [t["id"] for t in teams if PREF_TO_ROLE.get(t["coursePref"].strip(), "Finale") == r] for r in ROLES}
    role, overflow, log = {}, [], []
    for t in never_hosts:  # forced to Finale whatever they picked
        role[t] = "Finale"
    for r in ROLES:
        cand = [t for t in by_pref[r] if t not in role]
        rng.shuffle(cand)
        room = quota[r] - sum(1 for v in role.values() if v == r)
        for t in cand[:room]:
            role[t] = r
        overflow += cand[room:]
        if cand[room:]:
            log.append(f"{r}: {len(cand)} wanted it, {room} spots -> drawn out: "
                       + ", ".join(teams[t]["name"] for t in cand[room:]))
    rng.shuffle(overflow)
    for t in overflow:
        free = [r for r in ROLES if sum(1 for v in role.values() if v == r) < quota[r]
                and not (r != "Finale" and t in never_hosts)]
        role[t] = rng.choice(free)
        log.append(f"  {teams[t]['name']} -> {role[t]}")
    return role, log


# ---------------------------------------------------------------- optimiser
class Problem:
    """State: l1[t] / l2[t] = id of the host whose home team t is at in round 1 / 2.
    A Round 1 host has l1[t] == t, a Round 2 host l2[t] == t, a Finale team neither."""

    def __init__(self, D, quota, never_hosts, apart, fixed_roles=None, party=None):
        self.D, self.n, self.quota = D, len(D), quota
        self.party = party  # team id whose home hosts the after-party, or None
        self.never_hosts, self.apart = set(never_hosts), {frozenset(p) for p in apart}
        self.fixed_roles = fixed_roles  # dict team -> role, or None to optimise roles

    # -- helpers
    @staticmethod
    def role(s, t):
        return "Round 1" if s["l1"][t] == t else "Round 2" if s["l2"][t] == t else "Finale"

    def tables(self, l):
        tab = {}
        for t, h in l.items():
            tab.setdefault(h, []).append(t)
        return tab

    def legs(self, s, t):
        a, b = s["l1"][t], s["l2"][t]
        return self.D[a][b], (self.D[b][self.party] if self.party is not None else 0.0)

    def walks(self, s):
        return [sum(self.legs(s, t)) for t in range(self.n)]

    def violations(self, s):
        p1 = {frozenset(p) for v in self.tables(s["l1"]).values() for p in combinations(v, 2)}
        p2 = {frozenset(p) for v in self.tables(s["l2"]).values() for p in combinations(v, 2)}
        return len(p1 & p2) + len((p1 | p2) & self.apart)

    def cost(self, s):
        w = self.walks(s)
        return PENALTY * self.violations(s) + sum(w) + 0.05 * max(w)

    def sizes_ok(self, s):
        for key in ("l1", "l2"):
            c = Counter(s[key].values())
            if any(not 3 <= size <= 4 for size in c.values()):  # host + 2 or 3 guest teams
                return False
        return True

    # -- construction
    def random_state(self, rng):
        if self.fixed_roles:
            role = dict(self.fixed_roles)
        else:
            free = [t for t in range(self.n) if t not in self.never_hosts]
            rng.shuffle(free)
            k1, k2 = self.quota["Round 1"], self.quota["Round 2"]
            role = {t: "Finale" for t in range(self.n)}
            role.update({t: "Round 1" for t in free[:k1]})
            role.update({t: "Round 2" for t in free[k1:k1 + k2]})
        R1 = [t for t in role if role[t] == "Round 1"]
        R2 = [t for t in role if role[t] == "Round 2"]

        def deal(hosts):
            guests = [t for t in range(self.n) if t not in hosts]
            rng.shuffle(guests)
            l = {h: h for h in hosts}
            l.update({g: hosts[i % len(hosts)] for i, g in enumerate(guests)})
            return l
        return {"l1": deal(R1), "l2": deal(R2)}

    def neighbour(self, s, rng):
        s = {"l1": dict(s["l1"]), "l2": dict(s["l2"])}
        if not self.fixed_roles and rng.random() < 0.25:
            # swap two teams' identities: role, table seats, everything
            a, b = rng.sample(range(self.n), 2)
            ra, rb = self.role(s, a), self.role(s, b)
            if ra == rb:
                return None
            if (a in self.never_hosts and rb != "Finale") or (b in self.never_hosts and ra != "Finale"):
                return None
            sw = lambda x: b if x == a else a if x == b else x
            return {k: {sw(t): sw(h) for t, h in s[k].items()} for k in ("l1", "l2")}
        key = rng.choice(("l1", "l2"))
        l = s[key]
        guests = [t for t in l if l[t] != t]
        a = rng.choice(guests)
        if rng.random() < 0.7:
            b = rng.choice(guests)
            l[a], l[b] = l[b], l[a]
        else:
            l[a] = rng.choice([h for h in l if l[h] == h])
        return s if self.sizes_ok(s) else None

    def anneal(self, seed, iters):
        rng = random.Random(seed)
        s = self.random_state(rng)
        c = self.cost(s)
        best, bc = s, c
        T0 = 2000.0
        for i in range(iters):
            T = T0 * (1 - i / iters) ** 2 + 1e-3
            nb = self.neighbour(s, rng)
            if nb is None:
                continue
            nc = self.cost(nb)
            if nc <= c or rng.random() < math.exp((c - nc) / T):
                s, c = nb, nc
                if c < bc:
                    best, bc = s, c
        return bc, best


def _run(args):
    prob, seed, iters = args
    return prob.anneal(seed, iters)


# ---------------------------------------------------------------- main
def find_team(teams, first_name):
    hits = [t["id"] for t in teams if first_name.lower() in
            {w.lower() for w in re.split(r"[\s&]+", t["name"]) if w}]
    if len(hits) != 1:
        sys.exit(f"constraints.json: '{first_name}' matches {len(hits)} teams, need exactly 1")
    return hits[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--prefs", action="store_true", help="use sign-up preferences for roles")
    ap.add_argument("--seed", type=int, default=1212)
    ap.add_argument("--restarts", type=int, default=48)
    ap.add_argument("--iters", type=int, default=150000)
    ap.add_argument("--metric", choices=["walk", "transit"], default="walk",
                    help="minimise walking time or public-transport door-to-door time")
    args = ap.parse_args()
    csv_path = Path(args.csv)

    sys.path.insert(0, str(Path(__file__).parent))
    from geocode import address

    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    teams = []
    for i, r in enumerate(rows):
        mate = r["teammateName"].strip()
        teams.append({"id": i, "row": r, "coursePref": r["coursePref"], "addr": address(r),
                      "name": f"{r['firstName'].strip()} & {mate}" if mate else r["firstName"].strip()})
    name = {t["id"]: t["name"] for t in teams}

    geo = json.loads(csv_path.with_name("geo_cache.json").read_text(encoding="utf-8"))
    M = geo["matrix"]
    idx = {a: i for i, a in enumerate(M["addresses"])}
    key = "duration_s" if args.metric == "walk" else "transit_s"
    if key not in M:
        sys.exit("No public-transport times yet - run scripts/transit.py first")
    D = [[M[key][idx[a["addr"]]][idx[b["addr"]]] for b in teams] for a in teams]  # seconds
    how = [[M["transit_how"][idx[a["addr"]]][idx[b["addr"]]] if args.metric == "transit" else "walk"
            for b in teams] for a in teams]
    km = [[M["distance_m"][idx[a["addr"]]][idx[b["addr"]]] / 1000 for b in teams] for a in teams]

    cpath = csv_path.with_name("constraints.json")
    cons = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else {}
    never_hosts = [find_team(teams, x) for x in cons.get("never_hosts", [])]
    apart = [(find_team(teams, a), find_team(teams, b)) for a, b in cons.get("never_same_table", [])]
    print("never host:", ", ".join(name[t] for t in never_hosts) or "-")
    print("never same table:", "; ".join(f"{name[a]} / {name[b]}" for a, b in apart) or "-")
    party = find_team(teams, cons["afterparty_at"]) if cons.get("afterparty_at") else None
    print("after-party:", teams[party]["addr"] if party is not None else "- (not counted)", "| metric:", args.metric)

    n = len(teams)
    k = n // 3
    quota = {"Round 1": k, "Round 2": k, "Finale": n - 2 * k}
    fixed = None
    if args.prefs:
        fixed, log = roles_from_prefs(teams, quota, never_hosts, random.Random(args.seed))
        print(f"\nROLES from preferences (seed {args.seed}), quotas {quota}")
        for line in log:
            print("  " + line)
    else:
        print(f"\nROLES chosen for shortest walks, quotas {quota}")

    prob = Problem(D, quota, never_hosts, apart, fixed, party)
    with Pool() as pool:
        results = pool.map(_run, [(prob, args.seed * 1000 + r, args.iters) for r in range(args.restarts)])
    results.sort(key=lambda x: x[0])
    best_c, s = results[0]
    hits = sum(1 for c, _ in results if abs(c - best_c) < 1e-6)
    assert prob.violations(s) == 0 and prob.sizes_ok(s), "no valid plan found - try more --restarts/--iters"

    role = {t: prob.role(s, t) for t in range(n)}
    w = prob.walks(s)
    leg1 = [prob.legs(s, t)[0] for t in range(n)]
    leg2 = [prob.legs(s, t)[1] for t in range(n)]
    print(f"\ntotal travel = {sum(w)/60:.0f} min (R1->R2 {sum(leg1)/60:.0f} min, R2->party {sum(leg2)/60:.0f} min); "
          f"avg per team {sum(w)/n/60:.1f} min, max {max(w)/60:.0f} min; best found in {hits}/{args.restarts} restarts")

    def where(h):
        a = teams[h]["addr"]
        num = a.split()[-1]
        extra = teams[h]["row"]["houseNo"].strip()
        if extra.startswith(num):
            extra = extra[len(num):].lstrip(" ,/.")
        return a + (f" ({extra})" if extra and extra != num else "")

    for key, label in (("l1", "ROUND 1 (19:30)"), ("l2", "ROUND 2 (20:45)")):
        print("\n" + label)
        for h, members in sorted(prob.tables(s[key]).items()):
            gs = [g for g in members if g != h]
            print(f"  @ {where(h):42s} host {name[h]:22s} <- " + ", ".join(name[g] for g in gs))
    print("\nTRAVEL PER TEAM  (role | preference | R1 -> R2 | R2 -> party)")
    for t in sorted(range(n), key=lambda t: -w[t]):
        a, b = s["l1"][t], s["l2"][t]
        p = party if party is not None else b
        print(f"  {name[t]:24s} {role[t]:8s}| {teams[t]['coursePref']:10s}| {teams[a]['addr'][:22]:22s} -> "
              f"{teams[b]['addr'][:22]:22s} {leg1[t]/60:3.0f} min {km[a][b]:4.1f} km {how[a][b]:16s}| "
              f"{leg2[t]/60:3.0f} min {km[b][p]:4.1f} km {how[b][p] if b != p else ''}")

    # Output in the sheet's column layout (what api/invitation.js reads)
    tab1, tab2 = prob.tables(s["l1"]), prob.tables(s["l2"])
    out_rows = []
    for t in teams:
        i, r = t["id"], dict(t["row"])
        h1, h2 = s["l1"][i], s["l2"][i]
        r["assigned"] = role[i]
        r["hosting"] = ""
        if h1 == i:
            r["starterLocation"], r["starterExtra"] = "Your home", ""
            r["hosting"] = "Round 1 guests: " + ", ".join(name[g] for g in tab1[i] if g != i)
        else:
            r["starterLocation"], r["starterExtra"] = where(h1), f"Hosted by {name[h1]}"
        if h2 == i:
            r["mainLocation"], r["mainExtra"] = "Your home", ""
            r["hosting"] = "Round 2 guests: " + ", ".join(name[g] for g in tab2[i] if g != i)
        else:
            r["mainLocation"], r["mainExtra"] = where(h2), f"Hosted by {name[h2]}"
        r[f"{args.metric}_R1_to_R2_min"] = round(leg1[i] / 60)
        r[f"{args.metric}_R2_to_party_min"] = round(leg2[i] / 60)
        out_rows.append(r)
    out = csv_path.with_name("assignments.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        wr.writeheader()
        wr.writerows(out_rows)
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
