"""
Career: jobs, internships, scholarships and admission deadlines, matched to each user's interests.

Every item must carry its source and publication date. Items are added by the operator
(Content Studio / Opportunities page); Shohayok never invents circulars. Demo items are flagged sample=1
and are never sent by SMS in live mode.
"""

from datetime import date, datetime, timedelta

from . import applink as al, backend as be

KINDS = ["job", "internship", "scholarship", "admission", "training"]


def add(kind, title, org, deadline, url, source, published=None, audience="", sample=False):
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if not title or not source:
        raise ValueError("title and source are required")
    datetime.strptime(deadline, "%Y-%m-%d")
    with be.db() as conn:
        cur = conn.execute("INSERT INTO opportunities (kind, title, org, audience, deadline, url, source, published, sample, "
                           "added_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (kind, title, org, audience, deadline, url, source, published or date.today().isoformat(),
                            int(sample), be.now_str()))
        return cur.lastrowid


def search(query="", kind=None, include_expired=False, limit=5):
    today = date.today().isoformat()
    sql, args = "SELECT * FROM opportunities WHERE 1=1", []
    if kind:
        sql += " AND kind=?"
        args.append(kind)
    if not include_expired:
        sql += " AND deadline >= ?"
        args.append(today)
    rows = []
    with be.db() as conn:
        rows = conn.execute(sql + " ORDER BY deadline", args).fetchall()
    words = [w for w in (query or "").lower().split() if len(w) > 2]
    if words:
        scored = [(sum(w in (r["title"] + " " + r["org"] + " " + (r["audience"] or "")).lower() for w in words), r)
                  for r in rows]
        rows = [r for s, r in sorted(scored, key=lambda x: -x[0]) if s > 0] or rows
    return rows[:limit]


def to_dict(r):
    return {"id": r["id"], "kind": r["kind"], "title": r["title"], "org": r["org"], "deadline": r["deadline"],
            "url": r["url"], "source": r["source"], "published": r["published"], "sample": bool(r["sample"])}


def sms_line(r):
    tag = " [SAMPLE]" if r["sample"] else ""
    return f"{r['title']} ({r['org']}) deadline {r['deadline']}. {r['url']} src:{r['source']}{tag}"


def follow(sub_id, kind):
    with be.db() as conn:
        conn.execute("INSERT OR IGNORE INTO interests (sub_id, kind) VALUES (?,?)", (sub_id, kind))


def all_items(limit=200):
    with be.db() as conn:
        return conn.execute("SELECT * FROM opportunities ORDER BY deadline LIMIT ?", (limit,)).fetchall()


def delete(oid):
    with be.db() as conn:
        conn.execute("DELETE FROM opportunities WHERE id=?", (oid,))


def stats():
    today = date.today().isoformat()
    with be.db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        return {"open": q("SELECT COUNT(*) FROM opportunities WHERE deadline>=?", today),
                "closing_week": q("SELECT COUNT(*) FROM opportunities WHERE deadline BETWEEN ? AND ?", today,
                                  (date.today() + timedelta(days=7)).isoformat()),
                "followers": q("SELECT COUNT(DISTINCT sub_id) FROM interests"),
                "samples": q("SELECT COUNT(*) FROM opportunities WHERE sample=1")}


def send_alerts(provider):
    """Daily job: tell followers about items closing within 7 days (never sends samples in live mode)."""
    live = al.effective_mode(be.load_config()) == "applink"
    soon = (date.today() + timedelta(days=7)).isoformat()
    sent = 0
    with be.db() as conn:
        items = conn.execute("SELECT * FROM opportunities WHERE deadline BETWEEN ? AND ?",
                             (date.today().isoformat(), soon)).fetchall()
        followers = conn.execute("SELECT sub_id, kind FROM interests").fetchall()
    for it in items:
        if live and it["sample"]:
            continue
        subs = [f["sub_id"] for f in followers if f["kind"] == it["kind"]]
        if subs:
            provider.send_sms(subs, "Shohayok Career: " + sms_line(it))
            sent += len(subs)
    return f"{sent} opportunity alert(s)"


def seed_samples():
    """Clearly-labelled SAMPLE items for the demo only. Replace with real circulars (with source + date)."""
    d = date.today()
    items = [("scholarship", "SAMPLE: Merit scholarship for HSC students", "Example Foundation", 9, "HSC"),
             ("job", "SAMPLE: Junior office assistant circular", "Example Ministry", 12, "HSC pass"),
             ("internship", "SAMPLE: Software internship (Dhaka)", "Example Tech Ltd", 5, "CSE students"),
             ("admission", "SAMPLE: University admission form deadline", "Example University", 15, "HSC"),
             ("training", "SAMPLE: Free freelancing training (Rangpur)", "Example Training Center", 20, "Youth")]
    for kind, title, org, days, aud in items:
        add(kind, title, org, (d + timedelta(days=days)).isoformat(), "https://example.org",
            "Sample data for the demo", d.isoformat(), aud, sample=True)
