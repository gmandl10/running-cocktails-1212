"""Give every person a secret invitation code and build a sending list.

Usage: python scripts/codes.py invitations.csv [--base-url URL]
- Adds a `code` column to invitations.csv (existing codes are kept, so re-running is safe;
  every other column and row is left exactly as it is).
- Writes invitation_links.csv: name, phone, personal links (EN/DE) and a WhatsApp link that
  opens a chat with the message already typed, so sending is one tap per person.
"""
import argparse, csv, re, secrets
from pathlib import Path
from urllib.parse import quote

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: easy to read out loud
CODE_LEN = 8  # 31^8 ~ 850 billion combinations


def new_code(taken):
    while True:
        c = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))
        if c not in taken:
            return c


def whatsapp_number(phone):
    """Digits in international format for wa.me; German numbers starting with 0 get +49."""
    d = re.sub(r"\D", "", phone or "")
    if d.startswith("00"):
        d = d[2:]
    elif d.startswith("0"):
        d = "49" + d[1:]
    return d if len(d) >= 10 else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--base-url", default="https://gmandl10.github.io/running-cocktails-1212/")
    args = ap.parse_args()
    path = Path(args.csv)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames)
        rows = list(reader)
    if "code" not in columns:
        columns.append("code")
    taken = {r.get("code", "") for r in rows if r.get("code")}
    for r in rows:
        if not (r.get("code") or "").strip():
            r["code"] = new_code(taken)
            taken.add(r["code"])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)

    base = args.base_url.rstrip("/") + "/"
    links, problems = [], []
    for r in rows:
        en = f"{base}invitation.html?code={r['code']}"
        de = f"{base}invitation-de.html?code={r['code']}"
        msg = (f"Hi {r['firstName']}! Here's your personal Running Cocktails invitation 🍸\n{en}\n"
               f"(Deutsch: {de})\n"
               "Please don't share the link: your secret mission is in there 🤫")
        num = whatsapp_number(r["phone"])
        if not num:
            problems.append(r["firstName"])
        links.append({"firstName": r["firstName"], "phone": r["phone"], "code": r["code"],
                      "link_en": en, "link_de": de, "message": msg,
                      "whatsapp": f"https://wa.me/{num}?text={quote(msg)}" if num else ""})
    out = path.with_name("invitation_links.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(links[0]))
        w.writeheader()
        w.writerows(links)
    print(f"{len(rows)} codes in {path.name}; links in {out.name}")
    if problems:
        print("no usable phone number (no WhatsApp link):", ", ".join(problems))


if __name__ == "__main__":
    main()
