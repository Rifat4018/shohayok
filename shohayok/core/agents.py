"""
Gram Shohayok: village agents (shopkeepers, teachers, UISC staff) who help
neighbours sign up and earn a commission from the developer share.
This is the growth engine for people who have never used a USSD service.
"""

import random
from datetime import datetime, timedelta

from . import backend as be


def register(sub_id, name, district):
    with be.db() as conn:
        row = conn.execute("SELECT code FROM agents WHERE sub_id=?", (sub_id,)).fetchone()
        if row:
            return row["code"]
        while True:
            code = f"GS{random.randint(1000, 9999)}"
            if not conn.execute("SELECT 1 FROM agents WHERE code=?", (code,)).fetchone():
                break
        conn.execute("INSERT INTO agents (code, sub_id, name, district, joined_at) VALUES (?,?,?,?,?)",
                     (code, sub_id, name, district, be.now_str()))
    return code


def refer(code, sub_id):
    code = (code or "").upper().strip()
    with be.db() as conn:
        if not conn.execute("SELECT 1 FROM agents WHERE code=?", (code,)).fetchone():
            raise ValueError(f"Agent code {code} not found")
        conn.execute("INSERT OR IGNORE INTO referrals (sub_id, code, ts) VALUES (?,?,?)", (sub_id, code, be.now_str()))
    return code


def table(cfg=None):
    cfg = cfg or be.load_config()
    pct = cfg["business"]["agent_commission_pct"] / 100
    dev = cfg["business"]["developer_share_pct"] / 100
    with be.db() as conn:
        rows = conn.execute(
            """SELECT a.code, a.name, a.district, a.sub_id, a.joined_at,
                      COUNT(DISTINCT r.sub_id) refs,
                      COALESCE((SELECT SUM(e.amount) FROM revenue_events e JOIN referrals rr ON rr.sub_id=e.sub_id
                                WHERE rr.code=a.code AND e.status='success'), 0) rev
               FROM agents a LEFT JOIN referrals r ON r.code=a.code GROUP BY a.code ORDER BY refs DESC""").fetchall()
    return [dict(r, commission=r["rev"] * dev * pct) for r in rows]


def stats(cfg=None):
    t = table(cfg)
    return {"agents": len(t), "referrals": sum(r["refs"] for r in t), "commission": sum(r["commission"] for r in t),
            "revenue": sum(r["rev"] for r in t)}


def seed_demo():
    rnd = random.Random(5)
    shops = [("Rafiq Store", "Kurigram"), ("Nayeem Telecom", "Sunamganj"), ("Bhola UISC", "Bhola"),
             ("Shapla Library", "Gaibandha"), ("Mitu Flexiload", "Satkhira"), ("Hasan Pharmacy", "Jashore"),
             ("Teacher Kamal", "Rangpur")]
    with be.db() as conn:
        subs = [r["sub_id"] for r in conn.execute("SELECT sub_id FROM subscribers ORDER BY RANDOM()")]
    if len(subs) < 20:
        return
    codes = []
    for (name, d), sid in zip(shops, subs[:len(shops)]):
        codes.append(register(sid, name, d))
    for sid in subs[len(shops):]:
        if rnd.random() < 0.55:
            c = rnd.choices(codes, [9, 7, 6, 4, 3, 2, 1])[0]
            ts = (datetime.now() - timedelta(days=rnd.randint(0, 30))).strftime("%Y-%m-%d %H:%M:%S")
            with be.db() as conn:
                conn.execute("INSERT OR IGNORE INTO referrals (sub_id, code, ts) VALUES (?,?,?)", (sid, c, ts))
