"""Credit card spending from the card issuer's alert emails, for banks that Plaid can't reach.

Turn on the issuer's purchase, merchant-credit and statement alerts and send them to a mailbox
used only for that. This reads those emails (read-only), keeps a local record in
data/card.json, and summarises the current billing cycle for the Kindle spending screen.
The parser looks for the usual phrasing ("charged $X at MERCHANT", "Merchant: X",
"statement balance ... $X"); it was built against Fidelity Rewards Visa (Elan) alerts.

Gmail access, either one (set in .env):
  * Gmail API, read-only scope (recommended): GMAIL_TOKEN=.gmail_token.json
    made once on the laptop with:  .venv/bin/python card.py auth client_secret.json
  * IMAP with a Google app password: GMAIL_USER=... GMAIL_APP_PASSWORD=...

Settings in config.json, "card" (see config.example.json):
  alert_senders   sender domains or addresses of the alert emails
  monthly_target  spending target per billing cycle, in dollars
  closing_day     day of the month the statement closes

    .venv/bin/python card.py sync      # fetch new emails, then print the summary
    .venv/bin/python card.py show      # print the summary only
    .venv/bin/python card.py import FILE.csv   # transaction history exported from the card site
    .venv/bin/python card.py reparse   # re-read recorded alert emails after a parser fix
"""
import base64
import email
import email.utils
import html
import imaplib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import config
from config import ROOT, TZ

DATA = ROOT / "data" / "card.json"
UNPARSED = ROOT / "data" / "unparsed"

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://gmail.googleapis.com/gmail/v1/users/me"

MONEY = r"\$\s?([\d,]+\.\d{2})"


# ---------------------------------------------------------------- storage

def load():
    if DATA.exists():
        return json.loads(DATA.read_text())
    return {"seen": [], "records": []}


def save(db):
    DATA.parent.mkdir(mode=0o700, exist_ok=True)
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(db, indent=1))
    tmp.chmod(0o600)
    tmp.replace(DATA)


def settings():
    c = config.load()["card"]
    senders = c["alert_senders"]
    return {"target": c["monthly_target"], "closing_day": c["closing_day"],
            "senders": [senders] if isinstance(senders, str) else senders}


# ---------------------------------------------------------------- parsing

def body_text(msg):
    """Plain text of an email (HTML stripped), whitespace collapsed."""
    parts = []
    for part in msg.walk():
        ctype = part.get_content_type()
        if ctype in ("text/plain", "text/html"):
            raw = part.get_payload(decode=True) or b""
            txt = raw.decode(part.get_content_charset() or "utf-8", "replace")
            if ctype == "text/html":
                txt = re.sub(r"(?is)<(style|script).*?</\1>", " ", txt)
                txt = re.sub(r"<[^>]+>", " ", txt)
            # unescape both: the plain-text part can carry entities too ("ANDRONICO&apos;S")
            parts.append((ctype, html.unescape(txt)))
    # prefer plain text when there is one
    parts.sort(key=lambda p: p[0] != "text/plain")
    return re.sub(r"\s+", " ", parts[0][1]).strip() if parts else ""


SUFFIXES = {"LTD": "Ltd", "INC": "Inc", "MKT": "Mkt", "CTR": "Ctr", "ST": "St", "DR": "Dr"}


def tidy_case(m):
    """'ANDRONICO'S' -> "Andronico's"; words without vowels stay capitals (CVS, BP, TJ)."""
    if not m.isupper():
        return m
    words = [SUFFIXES.get(w) or (w if not re.search(r"[AEIOUY]", w) else re.sub(r"'S\b", "'s", w.title()))
             for w in m.split()]
    return " ".join(words)


def clean_merchant(m):
    """Card-network merchant string -> readable name."""
    m = re.sub(r"^(SQ|TST|PAYPAL|SP|PY|DD|IC|SMK|BT)\s?\*\s?", "", m.strip(), flags=re.I)
    m = re.sub(r"^SP\s+(?=\S)", "", m)          # Shopify sometimes drops the '*': "SP POCKET"
    m = re.sub(r"#\s?\d+|\b\d{3,}\b|\*", " ", m)
    m = re.sub(r"\s+", " ", m).strip(" .,-")
    m = re.sub(r"\s+[A-Z]{2}$", "", m)          # trailing state code
    site = re.fullmatch(r"(?:WWW\.)?([\w&-]+)\.(COM|NET|ORG|IO|CO|US)", m, re.I)
    if site:                                    # "WWW.CVS.COM" -> "CVS.com"
        return tidy_case(site.group(1)) + "." + site.group(2).lower()
    return tidy_case(m)


def parse(msg_id, raw):
    """One email -> record dict, or None if it isn't something we track."""
    msg = email.message_from_bytes(raw)
    subject = str(email.header.make_header(email.header.decode_header(msg.get("Subject", ""))))
    when = email.utils.parsedate_to_datetime(msg["Date"]).astimezone(TZ)
    text = body_text(msg)
    low = (subject + " " + text).lower()
    rec = {"id": msg_id, "date": when.date().isoformat(), "time": when.strftime("%H:%M"), "subject": subject}

    if "statement" in subject.lower():
        m = re.search(r"statement balance.*?" + MONEY, text, re.I)
        if not m:
            return None
        return dict(rec, kind="statement", amount=float(m.group(1).replace(",", "")))

    m = re.search(MONEY, text)
    if not m:
        return None
    amount = float(m.group(1).replace(",", ""))
    if "credit" in low and ("merchant" in low or "posted" in low or "refund" in low):
        kind = "credit"
    elif re.search(r"transaction|purchase|charge|authoriz|exceed", low):
        kind = "purchase"
    else:
        return None
    merchant = None
    for pat in (r"merchant(?: name)?\s*:\s*(.+?)(?:\s+(?:amount|date|card|on|transaction)\b|$)",
                # the name ends at a sentence-ending '.', not at one inside it ("WWW.CVS.COM.")
                r"\bat\s+(.+?)(?:\s+(?:on|was|for|has)\b|\.(?=\s|$)|$)",
                r"\bfrom\s+(.+?)(?:\s+(?:on|was|for|has)\b|\.(?=\s|$)|$)"):
        mm = re.search(pat, text, re.I)
        if mm and 2 <= len(mm.group(1)) <= 60:
            merchant = clean_merchant(mm.group(1))
            break
    return dict(rec, kind=kind, amount=amount, merchant=merchant or "Card purchase")


# ---------------------------------------------------------------- Gmail access

def _post(url, fields):
    data = urllib.parse.urlencode(fields).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=30) as r:
        return json.load(r)


def api_token():
    tok = json.loads((ROOT / os.environ["GMAIL_TOKEN"]).read_text())
    return _post(TOKEN_URL, {"client_id": tok["client_id"], "client_secret": tok["client_secret"],
                             "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"})["access_token"]


def api_get(path, token, **q):
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def fetch_api(seen, after):
    token = api_token()
    ids, page = [], None
    senders = " OR ".join(settings()["senders"])
    while True:
        q = {"q": f"from:({senders}) after:{after:%Y/%m/%d}", "maxResults": 100}
        if page:
            q["pageToken"] = page
        res = api_get("messages", token, **q)
        ids += [m["id"] for m in res.get("messages", [])]
        page = res.get("nextPageToken")
        if not page:
            break
    for i in ids:
        if i not in seen:
            raw = api_get(f"messages/{i}", token, format="raw")["raw"]
            yield i, base64.urlsafe_b64decode(raw)


def fetch_imap(seen, after):
    im = imaplib.IMAP4_SSL("imap.gmail.com")
    im.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"])
    im.select('"[Gmail]/All Mail"', readonly=True)
    uids = []
    for sender in settings()["senders"]:
        _, data = im.uid("search", None, f'(FROM "{sender}" SINCE {after:%d-%b-%Y})')
        uids += [u for u in data[0].split() if u not in uids]
    for uid in uids:
        key = "imap:" + uid.decode()
        if key not in seen:
            _, msg = im.uid("fetch", uid, "(BODY.PEEK[])")
            yield key, msg[0][1]
    im.logout()


def sync():
    db = load()
    seen = set(db["seen"])
    first = not db.get("synced")          # first email sync: also pick up old statements
    after = date.today() - timedelta(days=200 if first else 10)
    fetch = fetch_api if os.environ.get("GMAIL_TOKEN") else fetch_imap
    new = 0
    for msg_id, raw in fetch(seen, after):
        try:
            rec = parse(msg_id, raw)
        except Exception as e:  # one odd email mustn't stop every later sync
            print(f"card: couldn't parse {msg_id}: {e!r}", flush=True)
            rec = None
        if rec:
            db["records"].append(rec)
            new += 1
        elif not first:  # keep unrecognised alerts so the parser can be taught them
            UNPARSED.mkdir(parents=True, mode=0o700, exist_ok=True)
            p = UNPARSED / f"{msg_id.replace(':', '_')}.eml"
            p.write_bytes(raw)
            p.chmod(0o600)
        db["seen"].append(msg_id)
    db["records"].sort(key=lambda r: (r["date"], r["time"]))
    db["synced"] = True
    save(db)
    return new


def reparse():
    """Fetch the alert emails already recorded again and re-parse them with the current parser
    (after a parser fix). Gmail API only. Returns how many records changed."""
    db = load()
    token, changed = api_token(), 0
    for r in db["records"]:
        if ":" in r["id"]:                    # csv:/imap: records aren't Gmail API messages
            continue
        raw = base64.urlsafe_b64decode(api_get(f"messages/{r['id']}", token, format="raw")["raw"])
        new = parse(r["id"], raw)
        if new and any(new.get(k) != r.get(k) for k in ("kind", "amount", "merchant")):
            print(f"  {r['date']} {r.get('merchant')!r} -> {new.get('merchant')!r}")
            r.update(new)
            changed += 1
    save(db)
    return changed


# ---------------------------------------------------------------- summary

def cycle_bounds(today, closing_day):
    """(first day, last day) of the billing cycle containing today; closes on closing_day."""
    def close_in(y, m):
        last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
        return date(y, m, min(closing_day, last))
    c = close_in(today.year, today.month)
    if today > c:
        c = close_in(today.year + (today.month == 12), today.month % 12 + 1)
    pm, py = (c.month - 2) % 12 + 1, c.year - (c.month == 1)
    return close_in(py, pm) + timedelta(days=1), c


def spend(recs, a, b):
    """Purchases minus merchant credits dated a..b (inclusive)."""
    return sum((r["amount"] if r["kind"] == "purchase" else -r["amount"]) for r in recs
               if r["kind"] in ("purchase", "credit") and a.isoformat() <= r["date"] <= b.isoformat())


def summary(today=None):
    today = today or datetime.now(TZ).date()
    db, cfg = load(), settings()
    recs = db["records"]
    start, end = cycle_bounds(today, cfg["closing_day"])
    days, day = (end - start).days + 1, (today - start).days + 1
    first = min((r["date"] for r in recs if r["kind"] in ("purchase", "credit")), default=None)
    complete = first is not None and first <= start.isoformat()

    # same point in the previous cycle, for "vs last cycle"
    pstart, pend = cycle_bounds(start - timedelta(days=1), cfg["closing_day"])
    prev_same = spend(recs, pstart, min(pend, pstart + timedelta(days=day - 1)))
    prev_ok = first is not None and first <= pstart.isoformat()

    cyc_days = {r["date"] for r in recs if r["kind"] == "purchase" and r["date"] >= start.isoformat()}
    counted_from = max(start, date.fromisoformat(first)) if first else today
    no_spend = sum(1 for k in range((today - counted_from).days)
                   if (counted_from + timedelta(days=k)).isoformat() not in cyc_days)

    def when(d):
        d = date.fromisoformat(d)
        return "Today" if d == today else d.strftime("%a") if (today - d).days < 7 else d.strftime("%b %-d")

    txns = [r for r in recs if r["kind"] in ("purchase", "credit")]
    recent = [(when(r["date"]), r["merchant"], r["amount"] if r["kind"] == "purchase" else -r["amount"])
              for r in reversed(txns)][:5]
    stmts = [r for r in recs if r["kind"] == "statement"]
    return {
        "cycle_start": start, "cycle_end": end, "day": day, "days": days,
        "spent": spend(recs, start, today), "target": cfg["target"], "complete": complete,
        "tracking_since": date.fromisoformat(first) if first else today,
        "prev_same": prev_same if prev_ok else None,
        "history": history(recs, start, cfg["closing_day"], first, stmts),
        "recent": recent, "no_spend": no_spend,
    }


def history(recs, start, closing_day, first, stmts, n=6):
    """Last n full cycles: from transactions where they cover the cycle (same basis as the
    current bar), otherwise from statement balances."""
    out, s = [], start
    for _ in range(n):
        ps, pe = cycle_bounds(s - timedelta(days=1), closing_day)
        if first and first <= ps.isoformat():
            out.append((pe.strftime("%b"), spend(recs, ps, pe)))
        else:
            st = [r for r in stmts if pe.isoformat() <= r["date"] <= (pe + timedelta(days=5)).isoformat()]
            if not st:
                break
            out.append((pe.strftime("%b"), st[-1]["amount"]))
        s = ps
    return out[::-1]


def import_csv(path):
    """Card-site export: Date, Transaction (DEBIT/CREDIT), Name, Memo, Amount (negative = charge)."""
    import csv
    db = load()
    have = {r["id"] for r in db["records"]}
    n = 0
    for row in csv.DictReader(open(path, newline="")):
        name = row["Name"]
        if row["Transaction"] == "CREDIT" and "PAYMENT" in name.upper():
            continue  # paying the card isn't spending
        memo = [m.strip() for m in row["Memo"].split(";")]
        rid = "csv:" + (memo[0] or f"{row['Date']}:{name}:{row['Amount']}")
        if rid in have:
            continue
        who = memo[3] if len(memo) > 3 else ""
        db["records"].append({
            "id": rid, "date": row["Date"], "time": "00:00", "subject": "csv",
            "kind": "purchase" if row["Transaction"] == "DEBIT" else "credit",
            "amount": abs(float(row["Amount"])),
            "merchant": clean_merchant(name[:23]) or name.strip(),
            "mcc": memo[1] if len(memo) > 1 else "",
            "who": (re.sub(r"^\d+", "", who).split() or [""])[0].title() or None,   # first name
        })
        have.add(rid)
        n += 1
    # The export is the authority for the days it covers: drop alert-email copies of them.
    upto = max((r["date"] for r in db["records"] if r["id"].startswith("csv:")), default="")
    db["records"] = [r for r in db["records"] if r["id"].startswith("csv:") or r["kind"] == "statement"
                     or r["date"] > upto]
    db["records"].sort(key=lambda r: (r["date"], r["time"]))
    save(db)
    return n


# ---------------------------------------------------------------- one-time OAuth (laptop)

def auth(client_file):
    """Browser sign-in for the read-only Gmail scope; writes .gmail_token.json."""
    import http.server
    import webbrowser
    c = json.loads(Path(client_file).read_text())
    c = c.get("installed") or c.get("web")
    port, code = 8765, {}
    redirect = f"http://127.0.0.1:{port}/"

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code["v"] = q.get("code", [None])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done - you can close this tab.")

        def log_message(self, *a):
            pass

    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent"})
    print("Opening your browser to sign in (read-only Gmail access)...")
    webbrowser.open(url)
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    while "v" not in code:
        srv.handle_request()
    tok = _post(TOKEN_URL, {"code": code["v"], "client_id": c["client_id"], "client_secret": c["client_secret"],
                            "redirect_uri": redirect, "grant_type": "authorization_code"})
    out = ROOT / ".gmail_token.json"
    out.write_text(json.dumps({"client_id": c["client_id"], "client_secret": c["client_secret"],
                               "refresh_token": tok["refresh_token"]}))
    out.chmod(0o600)
    print(f"wrote {out.name}; add GMAIL_TOKEN=.gmail_token.json to .env")


if __name__ == "__main__":
    config.load_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    if cmd == "auth":
        auth(sys.argv[2])
        sys.exit()
    if cmd == "sync":
        print(f"{sync()} new records")
    if cmd == "import":
        print(f"imported {import_csv(sys.argv[2])} transactions")
    if cmd == "reparse":
        print(f"{reparse()} records updated")
    s = summary()
    print(f"cycle from {s['cycle_start']} day {s['day']}/{s['days']}: spent ${s['spent']:,.2f}"
          f" of ${s['target']:,} ({'complete' if s['complete'] else 'since ' + str(s['tracking_since'])})")
    print("history:", ", ".join(f"{m} ${v:,.0f}" for m, v in s["history"]))
    for r in s["recent"]:
        print("  ", r)
