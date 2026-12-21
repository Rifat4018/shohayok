"""
Shohayok Prize Challenge: a daily 5-question skill challenge with coins, streaks, a weekly leaderboard,
district battles and real prizes (Banglalink recharge) paid from a fixed share of Shohayok's own earnings.

Why people come back every day
  * One new challenge per day (same questions for everyone, so it is fair) - 2 minutes by SMS or USSD.
  * Streak bonus coins that grow (3, 7, 30 days). Missing a day resets the streak; Pass users get one
    "streak shield" per week.
  * Weekly prizes for the top players, and a "near-miss" SMS mid-week ("you are 30 points from the prize zone").
  * District battle: the best district's players get bonus coins (local pride).
  * Coins buy things Shohayok controls: a free mock test, extra AI answers.

Honesty rules
  * Prizes are skill-based (score = correct answers), never a random draw.
  * The prize pool is a % of Shohayok's developer earnings for the week, shown to players. If the ladder is
    bigger than the pool, every prize is scaled down: the app never promises money it has not earned.
  * Applink has no airtime top-up API, so prizes are queued as payouts. The operator sends the recharge
    (or Banglalink credits bonus data/minutes in a campaign) and enters the reference. Nothing is faked.
"""

import json
import random
from datetime import date, datetime, timedelta

from . import backend as be, porashona

DEFAULTS = {
    "questions": 5,
    "points_correct": 20,
    "streak_bonus": {"3": 10, "7": 30, "30": 100},
    "prize_pool_pct": 15,                         # % of the developer's weekly earnings
    "ladder": [100, 50, 30, 20, 20, 10, 10, 10, 10, 10],
    "min_days": 4,                                # days played in the week to be eligible
    "prize_requires_pass": True,
    "prize_kind": "Banglalink recharge",
    "district_bonus_coins": 50,
    "redeem": {"mock": 300, "ai": 100},
}


def cfg(c=None):
    c = c or be.load_config()
    out = json.loads(json.dumps(DEFAULTS))
    out.update(c.get("rewards", {}))
    return out


def plan_status(sub_id):
    s = be.get_subscriber(sub_id)
    return s["status"] if s else "none"


def week_start(d=None):
    d = d or date.today()
    if isinstance(d, str):
        d = datetime.strptime(d[:10], "%Y-%m-%d").date()
    return d - timedelta(days=(d.weekday() + 2) % 7)          # Saturday


# ---------------------------------------------------------------------------
# Coins
# ---------------------------------------------------------------------------
def add_coins(sub_id, delta, reason):
    with be.db() as conn:
        conn.execute("INSERT INTO coins (sub_id, delta, reason, ts) VALUES (?,?,?,?)",
                     (sub_id, int(delta), reason, be.now_str()))


def balance(sub_id):
    with be.db() as conn:
        return conn.execute("SELECT COALESCE(SUM(delta),0) FROM coins WHERE sub_id=?", (sub_id,)).fetchone()[0]


def ai_bonus_today(sub_id):
    with be.db() as conn:
        r = conn.execute("SELECT COALESCE(SUM(ai_extra),0) FROM perks WHERE sub_id=? AND day=?",
                         (sub_id, date.today().isoformat())).fetchone()
    return r[0]


def redeem(sub_id, what, c=None):
    r = cfg(c)
    what = (what or "").lower()
    if what not in r["redeem"]:
        return f"Redeem: MOCK ({r['redeem']['mock']} coins = free mock test), AI ({r['redeem']['ai']} coins = " \
               f"5 extra AI answers today). You have {balance(sub_id)} coins."
    cost = r["redeem"][what]
    have = balance(sub_id)
    if have < cost:
        return f"You have {have} coins; {what.upper()} needs {cost}. Play the daily challenge: send PLAY."
    add_coins(sub_id, -cost, f"redeem {what}")
    if what == "mock":
        porashona.grant_mock(sub_id, 1)
        return f"Done: 1 free mock test added (-{cost} coins). Send MOCK START when ready."
    with be.db() as conn:
        conn.execute("INSERT INTO perks (sub_id, day, ai_extra) VALUES (?,?,?)", (sub_id, date.today().isoformat(), 5))
    return f"Done: 5 extra AI answers for today (-{cost} coins)."


# ---------------------------------------------------------------------------
# Daily challenge
# ---------------------------------------------------------------------------
def todays_questions(day=None, n=5):
    day = day or date.today()
    bank = porashona.bank()
    rnd = random.Random(day.toordinal())          # same questions for everyone today
    return [q["id"] for q in rnd.sample(bank, min(n, len(bank)))]


def _row(sub_id, day=None):
    with be.db() as conn:
        return conn.execute("SELECT * FROM challenges WHERE sub_id=? AND day=?",
                            (sub_id, (day or date.today()).isoformat())).fetchone()


def active(sub_id):
    r = _row(sub_id)
    return bool(r and not r["finished_at"])


def _ask(sub_id, qids, idx, ascii_only=False):
    q = porashona.question(qids[idx])
    porashona.set_pending(sub_id, q["id"])
    hint = "Reply 1-4" if ascii_only else "Reply A, B, C or D."
    return f"Challenge Q{idx + 1}/{len(qids)}\n" + porashona.format_question(q, ascii_only) + "\n" + hint


def start(sub_id, ascii_only=False, c=None):
    r = cfg(c)
    porashona.ensure(sub_id)
    row = _row(sub_id)
    if row and row["finished_at"]:
        rank, n = week_rank(sub_id)
        return (f"Today's challenge done: {row['correct']}/{len(json.loads(row['qids']))}, {row['score']} pts. "
                f"Week rank #{rank} of {n}. New challenge tomorrow 8am. Send TOP for the leaderboard.")
    if row:
        return _ask(sub_id, json.loads(row["qids"]), row["idx"], ascii_only)
    qids = todays_questions(n=r["questions"])
    with be.db() as conn:
        conn.execute("INSERT INTO challenges (sub_id, day, qids, idx, correct, score, started_at) VALUES "
                     "(?,?,?,?,?,?,?)", (sub_id, date.today().isoformat(), json.dumps(qids), 0, 0, 0, be.now_str()))
    pool = prize_pool()
    pool_txt = f"Week prize pool Tk{pool['pool']:g}." if pool["pool"] >= 10 else "Weekly prizes for top players."
    head = f"Shohayok Prize Challenge! {len(qids)} questions. {pool_txt}\n"
    return head + _ask(sub_id, qids, 0, ascii_only)


def streak_bonus(streak, c=None):
    best = 0
    for k, v in cfg(c)["streak_bonus"].items():
        if streak >= int(k):
            best = max(best, v)
    return best


def answer(sub_id, choice, channel="sms", ascii_only=False, c=None):
    """Grade one challenge answer. Returns (reply_text, finished)."""
    r = cfg(c)
    row = _row(sub_id)
    qids = json.loads(row["qids"])
    qid = qids[row["idx"]]
    res = porashona.answer(sub_id, qid, choice, channel)             # also updates daily streak and attempts
    correct = row["correct"] + int(res["correct"])
    score = row["score"] + (r["points_correct"] if res["correct"] else 0)
    idx = row["idx"] + 1
    mark = "Correct!" if res["correct"] else f"Wrong. Answer {res['right']}."
    with be.db() as conn:
        conn.execute("UPDATE challenges SET idx=?, correct=?, score=? WHERE sub_id=? AND day=?",
                     (idx, correct, score, sub_id, row["day"]))
    if idx < len(qids):
        return mark + "\n" + _ask(sub_id, qids, idx, ascii_only), False
    bonus = streak_bonus(res["streak"], c)
    with be.db() as conn:
        conn.execute("UPDATE challenges SET finished_at=?, score=? WHERE sub_id=? AND day=?",
                     (be.now_str(), score + bonus, sub_id, row["day"]))
    add_coins(sub_id, score + bonus, f"challenge {row['day']}")
    rank, n = week_rank(sub_id)
    zone = len(r["ladder"])
    me = next((x for x in leaderboard(None, 100000) if x["sub_id"] == sub_id), None)
    need = []
    if me and me["days"] < r["min_days"]:
        need.append(f"play {r['min_days'] - me['days']} more day(s) this week")
    if r["prize_requires_pass"] and plan_status(sub_id) != "active":
        need.append("send REG for Shohayok Pass")
    tail = (f" Prize zone (top {zone})!" if rank and rank <= zone else f" Prize zone is top {zone}." if rank else "")
    if need:
        tail += " To win prizes: " + " and ".join(need) + "."
    return (f"{mark}\nDone: {correct}/{len(qids)}. +{score} pts" + (f" +{bonus} streak bonus ({res['streak']} days)"
                                                                     if bonus else "")
            + f". Coins: {balance(sub_id)}. Week rank #{rank} of {n}.{tail} Come back tomorrow!"), True


# ---------------------------------------------------------------------------
# Leaderboards and prize pool
# ---------------------------------------------------------------------------
def leaderboard(week=None, limit=50, district=None):
    ws = week_start(week)
    we = ws + timedelta(days=6)
    sql = ("""SELECT c.sub_id, COALESCE(s.name,'') name, COALESCE(u.district,'') district,
                     COALESCE(u.status,'') status, SUM(c.score) score, COUNT(*) days, SUM(c.correct) ok
              FROM challenges c LEFT JOIN students s ON s.sub_id=c.sub_id
              LEFT JOIN subscribers u ON u.sub_id=c.sub_id
              WHERE c.day BETWEEN ? AND ? AND c.finished_at IS NOT NULL""")
    args = [ws.isoformat(), we.isoformat()]
    if district:
        sql += " AND u.district=?"
        args.append(district)
    sql += " GROUP BY c.sub_id ORDER BY score DESC, ok DESC, MIN(c.finished_at) LIMIT ?"
    with be.db() as conn:
        return conn.execute(sql, args + [limit]).fetchall()


def week_rank(sub_id, week=None):
    rows = leaderboard(week, 100000)
    for i, r in enumerate(rows, 1):
        if r["sub_id"] == sub_id:
            return i, len(rows)
    return None, len(rows)


def eligible(row, c=None):
    r = cfg(c)
    return row["days"] >= r["min_days"] and (not r["prize_requires_pass"] or row["status"] == "active")


def prize_pool(week=None, c=None):
    """Pool = prize_pool_pct of the developer's earnings in the 7 days before the week closes."""
    full = be.load_config() if c is None else c
    r = cfg(full)
    ws = week_start(week)
    we = ws + timedelta(days=7)
    with be.db() as conn:
        gross = conn.execute("SELECT COALESCE(SUM(amount),0) FROM revenue_events WHERE status='success' "
                             "AND ts >= ? AND ts < ?",
                             (ws.isoformat(), we.isoformat())).fetchone()[0]
    dev = gross * full["business"]["developer_share_pct"] / 100
    pool = round(dev * r["prize_pool_pct"] / 100, 2)
    ladder = r["ladder"]
    total = sum(ladder)
    scale = min(1.0, pool / total) if total else 0
    prizes = [int(p * scale // 5 * 5) for p in ladder]
    prizes = [p if p >= 10 else 0 for p in prizes]        # no crumbs: below Tk10 is not worth a recharge
    while sum(prizes) > pool and any(prizes):              # rounding safety: never exceed the pool
        prizes[max(i for i, p in enumerate(prizes) if p)] = 0
    return {"gross": gross, "developer": dev, "pool": pool, "ladder": ladder, "prizes": prizes,
            "scaled": scale < 1, "paid_total": sum(prizes)}


def district_battle(week=None):
    rows = leaderboard(week, 100000)
    agg = {}
    for r in rows:
        if r["district"]:
            a = agg.setdefault(r["district"], [0, 0])
            a[0] += r["score"]
            a[1] += 1
    out = [(d, round(s / n, 1), n) for d, (s, n) in agg.items() if n >= 1]
    return sorted(out, key=lambda x: -x[1])


# ---------------------------------------------------------------------------
# Payouts (operator sends the recharge, then marks paid with a reference)
# ---------------------------------------------------------------------------
def close_week(provider, week=None, c=None):
    """Run on Saturday morning for the week that just ended. Idempotent per week."""
    r = cfg(c)
    ws = week_start(week or (date.today() - timedelta(days=7)))
    with be.db() as conn:
        if conn.execute("SELECT COUNT(*) FROM payouts WHERE week=?", (ws.isoformat(),)).fetchone()[0]:
            return f"week {ws} already closed"
    pool = prize_pool(ws, c)
    rows = [x for x in leaderboard(ws, 500) if eligible(x, c)]
    winners = 0
    for rank, (row, amount) in enumerate(zip(rows, pool["prizes"]), 1):
        if amount <= 0:
            continue
        with be.db() as conn:
            conn.execute("INSERT INTO payouts (sub_id, week, rank, amount, kind, status, created_at) VALUES "
                         "(?,?,?,?,?,?,?)", (row["sub_id"], ws.isoformat(), rank, amount, r["prize_kind"], "pending",
                                             be.now_str()))
        provider.send_sms([row["sub_id"]], f"Shohayok: you finished #{rank} this week with {row['score']} pts! "
                                           f"Prize: Tk{amount} {r['prize_kind']}, sent to this number within 48 hours.")
        winners += 1
    battle = district_battle(ws)
    bonus_n = 0
    if battle:
        top = battle[0][0]
        players = [x["sub_id"] for x in leaderboard(ws, 100000, district=top)]
        for sid in players:
            add_coins(sid, r["district_bonus_coins"], f"district battle {ws}: {top}")
        if players:
            provider.send_sms(players, f"Shohayok: {top} won this week's District Battle! +{r['district_bonus_coins']} "
                                       "coins for you. Keep playing: send PLAY.")
        bonus_n = len(players)
    return f"week {ws}: {winners} prize(s), Tk{sum(pool['prizes'][:winners])}; district bonus to {bonus_n}"


def payouts(status=None, limit=200):
    sql, a = "SELECT * FROM payouts", []
    if status:
        sql += " WHERE status=?"
        a.append(status)
    with be.db() as conn:
        return conn.execute(sql + " ORDER BY id DESC LIMIT ?", a + [limit]).fetchall()


def mark_paid(pid, ref):
    if not (ref or "").strip():
        raise ValueError("Enter the recharge/transaction reference")
    with be.db() as conn:
        conn.execute("UPDATE payouts SET status='paid', ref=?, paid_at=? WHERE id=?", (ref.strip(), be.now_str(), pid))


def void(pid):
    with be.db() as conn:
        conn.execute("UPDATE payouts SET status='void' WHERE id=?", (pid,))


# ---------------------------------------------------------------------------
# Retention nudges (scheduled)
# ---------------------------------------------------------------------------
def morning_push(provider):
    since = (date.today() - timedelta(days=14)).isoformat()
    with be.db() as conn:
        subs = [x[0] for x in conn.execute(
            "SELECT DISTINCT c.sub_id FROM challenges c JOIN subscribers u ON u.sub_id=c.sub_id "
            "WHERE c.day>=? AND u.status='active'", (since,))]
    if subs:
        pool = prize_pool()["pool"]
        provider.send_sms(subs, "Shohayok: today's Prize Challenge is live (5 questions, 2 min). "
                                + (f"Week prize pool Tk{pool:g}. " if pool >= 10 else "") + "Send PLAY.")
    return f"challenge push to {len(subs)} player(s)"


def streak_saver(provider):
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    with be.db() as conn:
        rows = conn.execute(
            "SELECT s.sub_id, s.streak FROM students s WHERE s.streak>=2 AND s.last_day=? AND s.sub_id NOT IN "
            "(SELECT sub_id FROM challenges WHERE day=?)", (yesterday, today)).fetchall()
    for x in rows:
        provider.send_sms([x["sub_id"]], f"Shohayok: your {x['streak']}-day streak ends at midnight! "
                                         "Send PLAY (2 minutes) to keep it.")
    return f"{len(rows)} streak reminder(s)"


def near_miss(provider, c=None):
    r = cfg(c)
    zone = len(r["ladder"])
    rows = leaderboard(None, zone + 15)
    if len(rows) <= zone:
        return "no near-miss players"
    cut = rows[zone - 1]["score"]
    sent = 0
    for i, x in enumerate(rows[zone:], zone + 1):
        gap = cut - x["score"] + 1
        provider.send_sms([x["sub_id"]], f"Shohayok: you are #{i} this week, only {gap} pts from the prize zone "
                                         f"(top {zone}). Play every day: send PLAY.")
        sent += 1
    return f"{sent} near-miss nudge(s)"


# ---------------------------------------------------------------------------
def stats():
    today = date.today().isoformat()
    ws = week_start().isoformat()
    with be.db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        return {"players_today": q("SELECT COUNT(*) FROM challenges WHERE day=? AND finished_at IS NOT NULL", today),
                "players_week": q("SELECT COUNT(DISTINCT sub_id) FROM challenges WHERE day>=?", ws),
                "avg_streak": round(q("SELECT COALESCE(AVG(streak),0) FROM students WHERE streak>0") or 0, 1),
                "pending_tk": q("SELECT COALESCE(SUM(amount),0) FROM payouts WHERE status='pending'"),
                "paid_tk": q("SELECT COALESCE(SUM(amount),0) FROM payouts WHERE status='paid'"),
                "coins_out": q("SELECT COALESCE(SUM(delta),0) FROM coins WHERE delta>0")}


def players_by_day(n=14):
    out = []
    with be.db() as conn:
        for d in be._days(n):
            out.append(conn.execute("SELECT COUNT(*) FROM challenges WHERE day=? AND finished_at IS NOT NULL",
                                    (d.isoformat(),)).fetchone()[0])
    return out


def seed_demo(days=13):
    """Challenge history for demo students (clearly demo data)."""
    rnd = random.Random(11)
    with be.db() as conn:
        subs = [x[0] for x in conn.execute("SELECT sub_id FROM students LIMIT 60")]
        if conn.execute("SELECT COUNT(*) FROM challenges").fetchone()[0]:
            return
    rows, coin_rows = [], []
    for sid in subs:
        habit = rnd.uniform(0.25, 0.95)
        skill = rnd.uniform(0.4, 0.95)
        for d in range(days, 0, -1):
            if rnd.random() < habit:
                day = (date.today() - timedelta(days=d)).isoformat()
                ok = sum(rnd.random() < skill for _ in range(5))
                score = ok * 20 + (10 if habit > 0.7 and d < days - 3 else 0)
                rows.append((sid, day, "[]", 5, ok, score, day + " 08:10:00", day + " 08:14:00"))
                coin_rows.append((sid, score, f"challenge {day}", day + " 08:14:00"))
    with be.db() as conn:
        conn.executemany("INSERT OR IGNORE INTO challenges (sub_id, day, qids, idx, correct, score, started_at, "
                         "finished_at) VALUES (?,?,?,?,?,?,?,?)", rows)
        conn.executemany("INSERT INTO coins (sub_id, delta, reason, ts) VALUES (?,?,?,?)", coin_rows)
    be.log("app", "seed", f"{len(rows)} demo challenge plays")
