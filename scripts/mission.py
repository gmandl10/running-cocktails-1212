"""Secret mission: split everyone into Team Blue and Team Red and write their missions.

Usage: python scripts/mission.py invitations.csv [--game-master George] [--reshuffle]
- Everyone is drawn individually (cooking partners can end up on different teams); the two teams are balanced in size.
- Adds the columns team, scanId and secretMissionDe and fills secretMission (English).
  Existing teams and scan ids are kept, so re-running only rewrites the mission texts.
  --reshuffle draws all teams again (scan ids, and so the QR codes, stay the same).
- scanId is what the QR code on the invitation contains: it is NOT the invitation code,
  so scanning someone's QR never opens their invitation or shows their team.
- The game master (default: George) is on no team: hands Team Blue the camera and counts points.
Afterwards import invitations.csv into the sheet's `invitations` tab, as before.
"""
import argparse, csv, random, secrets, sys
from pathlib import Path

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_WORD = {"blue": "Flamingo", "red": "Mango"}  # same word in English and German

MISSION_EN = {
    "blue": (
        "You're on TEAM BLUE 🔵\n\n"
        "Tonight every guest is secretly on Team Blue or Team Red, and nobody knows who is on which team. "
        "Your team's code word is \"{word}\". Slip it into your conversations and listen for who else uses it: "
        "that's how you find your teammates.\n\n"
        "Your challenge: at the after-party Team Blue gets a digital camera (ask {gm} for it). "
        "By midnight, get your teammates onto the camera roll. Every Team Blue player in a photo earns a point; "
        "every Team Red player in a photo costs a point. So be sure who's who before you take a picture.\n\n"
        "Keep your team, your code word and this mission to yourself 🤫"
    ),
    "red": (
        "You're on TEAM RED 🔴\n\n"
        "Tonight every guest is secretly on Team Blue or Team Red, and nobody knows who is on which team. "
        "Your team's code word is \"{word}\". Slip it into your conversations and listen for who else uses it: "
        "that's how you find your teammates.\n\n"
        "Your challenge: every invitation has a QR code labelled \"guest pass\". The guest pass story is just a cover: "
        "scanning those codes is your mission. Scan them with the \"Scan a guest pass\" button below this mission; "
        "scans with your normal camera app don't count. "
        "Every Team Red player whose code has been scanned by midnight earns a point; "
        "every Team Blue player whose code gets scanned costs a point. Each person counts once, whichever Red player scans them. "
        "So be sure who's who before you scan.\n\n"
        "Keep your team, your code word and this mission to yourself 🤫"
    ),
    "gm": "You're the game master: you're on no team. Hand Team Blue the camera at the after-party and count the points at midnight.",
}
MISSION_DE = {
    "blue": (
        "Du bist im TEAM BLAU 🔵\n\n"
        "Heute Abend ist jeder Gast heimlich im Team Blau oder im Team Rot, und niemand weiß, wer in welchem Team ist. "
        "Das Codewort deines Teams ist „{word}“. Bau es in deine Gespräche ein und achte darauf, wer es sonst noch benutzt: "
        "so findest du deine Teammitglieder.\n\n"
        "Deine Aufgabe: Auf der After-Party bekommt Team Blau eine Digitalkamera (frag {gm} danach). "
        "Bringt bis Mitternacht eure Teammitglieder auf die Kamera. Jede Person aus Team Blau auf einem Foto bringt einen Punkt, "
        "jede Person aus Team Rot auf einem Foto kostet einen Punkt. Also sei dir sicher, wer zu wem gehört, bevor du abdrückst.\n\n"
        "Behalte dein Team, dein Codewort und diese Mission für dich 🤫"
    ),
    "red": (
        "Du bist im TEAM ROT 🔴\n\n"
        "Heute Abend ist jeder Gast heimlich im Team Blau oder im Team Rot, und niemand weiß, wer in welchem Team ist. "
        "Das Codewort deines Teams ist „{word}“. Bau es in deine Gespräche ein und achte darauf, wer es sonst noch benutzt: "
        "so findest du deine Teammitglieder.\n\n"
        "Deine Aufgabe: Auf jeder Einladung ist ein QR-Code, der „Gästepass“ heißt. Die Geschichte mit dem Gästepass ist nur Tarnung: "
        "Diese Codes zu scannen ist deine Mission. Scanne sie mit dem Button „Gästepass scannen“ unter dieser Mission; "
        "Scans mit der normalen Kamera-App zählen nicht. "
        "Jede Person aus Team Rot, deren Code bis Mitternacht gescannt wurde, bringt einen Punkt; "
        "jede Person aus Team Blau, deren Code gescannt wird, kostet einen Punkt. Jede Person zählt einmal, egal wer aus Team Rot scannt. "
        "Also sei dir sicher, wer zu wem gehört, bevor du scannst.\n\n"
        "Behalte dein Team, dein Codewort und diese Mission für dich 🤫"
    ),
    "gm": "Du bist die Spielleitung und in keinem Team. Gib Team Blau auf der After-Party die Kamera und zähl um Mitternacht die Punkte.",
}


def new_id(taken):
    while True:
        c = "".join(secrets.choice(ALPHABET) for _ in range(8))
        if c not in taken:
            return c


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--game-master", default="George", help="first name of the person on no team ('' for none)")
    ap.add_argument("--reshuffle", action="store_true", help="draw all teams again")
    args = ap.parse_args()
    path = Path(args.csv)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames)
        rows = list(reader)
    for c in ("team", "scanId", "secretMissionDe"):
        if c not in columns:
            columns.append(c)

    gm = args.game_master.strip()
    size = {"blue": 0, "red": 0}
    unassigned = []
    for r in rows:
        if gm and r["firstName"].strip() == gm:
            r["team"] = "gm"
        elif r.get("team") in size and not args.reshuffle:
            size[r["team"]] += 1
        else:
            unassigned.append(r)
    # Each person is drawn on their own: shuffle, then fill whichever team is smaller
    rng = random.SystemRandom()
    rng.shuffle(unassigned)
    for r in unassigned:
        side = min(size, key=lambda t: (size[t], rng.random()))
        r["team"] = side
        size[side] += 1

    taken = {r.get("scanId") for r in rows if r.get("scanId")}
    for r in rows:
        if not (r.get("scanId") or "").strip():
            r["scanId"] = new_id(taken)
            taken.add(r["scanId"])
        t = r["team"]
        r["secretMission"] = MISSION_EN[t].format(word=CODE_WORD.get(t, ""), gm=gm)
        r["secretMissionDe"] = MISSION_DE[t].format(word=CODE_WORD.get(t, ""), gm=gm)

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)
    print(f"Team Blue: {size['blue']}  Team Red: {size['red']}" + (f"  (game master: {gm})" if gm else ""))
    for t in ("blue", "red"):
        print(f"{t:5s}:", ", ".join(r["firstName"] for r in rows if r["team"] == t))


if __name__ == "__main__":
    main()
