"""
Kagoj: verified, step-by-step government service guides by SMS/USSD,
plus a personal tracker that sends follow-up reminders.

Rule: answers come ONLY from content/gov_services.json, never from an AI model,
so fees and steps are never invented.
"""

import json
import os
import re
from datetime import date, timedelta

from . import backend as be

_DATA = None


def data(reload=False):
    global _DATA
    if _DATA is None or reload:
        with open(os.path.join(be.CONTENT_DIR, "gov_services.json"), encoding="utf-8") as f:
            _DATA = json.load(f)
    return _DATA


def services():
    return data()["services"]


def save_services(svcs):
    d = dict(data())
    d["services"] = svcs
    with open(os.path.join(be.CONTENT_DIR, "gov_services.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    data(reload=True)


def get(sid):
    return next((s for s in services() if s["id"] == sid), None)


def match(text):
    """Best service for free text (Bangla, Banglish or English)."""
    t = " " + re.sub(r"[^\wঀ-৿ ]+", " ", (text or "").lower()) + " "
    best, score = None, 0
    for s in services():
        sc = 0
        for k in s["keywords"]:
            k = k.lower()
            if (" " + k + " ") in t or (len(k) > 3 and k in t):
                sc += 2 if len(k) > 4 else 1
        if sc > score:
            best, score = s, sc
    return best


def sms_guide(s):
    steps = " ".join(f"{i + 1}) {x}." for i, x in enumerate(s["steps"]))
    docs = "; ".join(s["documents"])
    warn = "" if s.get("verified") else " (Fee not verified: confirm on the portal.)"
    return (f"{s['name']} ({s['name_bn']})\nSteps: {steps}\nPapers: {docs}\nFee: {s['fee']}.{warn}\n"
            f"Portal: {s['portal']} | Help: {s['helpline']}\nInfo only, not a government service. "
            f"Reply TRACK {s['id'].upper()} for reminders.")


def ussd_summary(s):
    txt = f"{s['name']}\n{s['summary']}"
    return re.sub(r"[^\x20-\x7E\n]", "", txt)     # USSD menus are plain ASCII


def record_request(sub_id, sid, channel):
    with be.db() as conn:
        conn.execute("INSERT INTO kagoj_requests (sub_id, service, channel, ts) VALUES (?,?,?,?)",
                     (sub_id, sid, channel, be.now_str()))


def track(sub_id, sid, days=7):
    with be.db() as conn:
        conn.execute("INSERT INTO kagoj_trackers (sub_id, service, stage, next_reminder, status, created_at) "
                     "VALUES (?,?,?,?,?,?)", (sub_id, sid, 0, (date.today() + timedelta(days=days)).isoformat(),
                                               "open", be.now_str()))


def trackers(n=50):
    with be.db() as conn:
        return conn.execute("SELECT * FROM kagoj_trackers ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def requests_by_service():
    with be.db() as conn:
        rows = conn.execute("SELECT service, COUNT(*) n FROM kagoj_requests GROUP BY service").fetchall()
    return {r["service"]: r["n"] for r in rows}


def stats(cfg=None):
    cfg = cfg or be.load_config()
    with be.db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        n = q("SELECT COUNT(*) FROM kagoj_requests")
        return {"guides": n, "trackers": q("SELECT COUNT(*) FROM kagoj_trackers WHERE status='open'"),
                "people": q("SELECT COUNT(DISTINCT sub_id) FROM kagoj_requests"),
                "saved_bdt": n * cfg["business"]["middleman_fee_bdt"] * 0.3}


def send_reminders(provider):
    """Daily job: remind people about the next step of their open applications."""
    today = date.today().isoformat()
    with be.db() as conn:
        rows = conn.execute("SELECT * FROM kagoj_trackers WHERE status='open' AND next_reminder<=?", (today,)).fetchall()
    sent = 0
    for r in rows:
        s = get(r["service"])
        if not s:
            continue
        stage = min(r["stage"] + 1, len(s["steps"]) - 1)
        provider.send_sms([r["sub_id"]], f"Shohayok Kagoj reminder ({s['name']}): next step: {s['steps'][stage]}. "
                                         f"Portal {s['portal']}. Reply DONE {s['id'].upper()} when finished.")
        with be.db() as conn:
            conn.execute("UPDATE kagoj_trackers SET stage=?, next_reminder=? WHERE id=?",
                         (stage, (date.today() + timedelta(days=7)).isoformat(), r["id"]))
        sent += 1
    return f"{sent} reminder(s) sent"


def close(sub_id, sid):
    with be.db() as conn:
        conn.execute("UPDATE kagoj_trackers SET status='done' WHERE sub_id=? AND service=? AND status='open'", (sub_id, sid))


def seed_demo():
    import random
    from datetime import datetime
    rnd = random.Random(11)
    with be.db() as conn:
        subs = [r["sub_id"] for r in conn.execute("SELECT sub_id FROM subscribers LIMIT 90")]
    weights = {"nid": 9, "birth": 6, "namjari": 5, "oldage": 4, "passport": 3}
    ids = [k for k, w in weights.items() for _ in range(w)]
    rows = []
    for _ in range(140):
        ts = (datetime.now() - timedelta(days=rnd.randint(0, 28), hours=rnd.randint(0, 12))).strftime("%Y-%m-%d %H:%M:%S")
        rows.append((rnd.choice(subs) if subs else "", rnd.choice(ids), rnd.choice(["sms", "ussd", "ussd"]), ts))
    with be.db() as conn:
        conn.executemany("INSERT INTO kagoj_requests (sub_id, service, channel, ts) VALUES (?,?,?,?)", rows)
    for sid in rnd.sample(subs, min(18, len(subs))):
        track(sid, rnd.choice(ids), rnd.randint(-2, 6))
