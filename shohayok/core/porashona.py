"""
Porashona: SSC/HSC study companion over SMS and USSD.

- daily quiz question (SMS) or 5-question USSD round
- points, day streaks, weekly leaderboard, sponsored weekly rewards
- weekly progress SMS to a parent's number
- paid mock tests (Applink CaaS) unlock 10-question rounds
"""

import json
import os
import random
from datetime import date, datetime, timedelta

from . import backend as be

_BANK = None
LETTERS = "ABCD"


def bank(reload=False):
    global _BANK
    if _BANK is None or reload:
        with open(os.path.join(be.CONTENT_DIR, "quiz_bank.json"), encoding="utf-8") as f:
            _BANK = json.load(f)["questions"]
    return _BANK


def save_bank(questions):
    path = os.path.join(be.CONTENT_DIR, "quiz_bank.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "note": "SSC-level practice questions. Edit in Content Studio.",
                   "questions": questions}, f, ensure_ascii=False, indent=1)
    bank(reload=True)


def question(qid):
    return next((q for q in bank() if q["id"] == qid), None)


def subjects():
    return sorted({q["subject"] for q in bank()})


# ---------------------------------------------------------------------------
def get_student(sub_id):
    with be.db() as conn:
        return conn.execute("SELECT * FROM students WHERE sub_id=?", (sub_id,)).fetchone()


def register(sub_id, name="", cls="SSC", parent=""):
    if parent:
        parent = be.normalize_msisdn(parent) if parent[:1].isdigit() and not parent.startswith("8801") else parent
    with be.db() as conn:
        if conn.execute("SELECT 1 FROM students WHERE sub_id=?", (sub_id,)).fetchone():
            conn.execute("UPDATE students SET name=COALESCE(NULLIF(?,''),name), class=?, "
                         "parent=COALESCE(NULLIF(?,''),parent) WHERE sub_id=?", (name, cls, parent, sub_id))
        else:
            conn.execute("INSERT INTO students (sub_id, name, class, parent, joined_at) VALUES (?,?,?,?,?)",
                         (sub_id, name, cls, parent, be.now_str()))
    return get_student(sub_id)


def ensure(sub_id):
    return get_student(sub_id) or register(sub_id)


def set_parent(sub_id, parent_raw):
    parent = be.normalize_msisdn(parent_raw) if not parent_raw.startswith("8801") else parent_raw
    ensure(sub_id)
    with be.db() as conn:
        conn.execute("UPDATE students SET parent=? WHERE sub_id=?", (parent, sub_id))
    return parent


def grant_mock(sub_id, n=1):
    ensure(sub_id)
    with be.db() as conn:
        conn.execute("UPDATE students SET mock_credits = mock_credits + ? WHERE sub_id=?", (n, sub_id))


def use_mock(sub_id):
    s = ensure(sub_id)
    if (s["mock_credits"] or 0) <= 0:
        return False
    with be.db() as conn:
        conn.execute("UPDATE students SET mock_credits = mock_credits - 1 WHERE sub_id=?", (sub_id,))
    return True


# ---------------------------------------------------------------------------
def pick_questions(sub_id, n=5, seed=None):
    """Prefer questions this student has not answered yet."""
    with be.db() as conn:
        done = {r["qid"] for r in conn.execute("SELECT qid FROM quiz_attempts WHERE sub_id=?", (sub_id,))}
    rnd = random.Random(seed)
    fresh = [q for q in bank() if q["id"] not in done]
    pool = fresh if len(fresh) >= n else bank()
    return rnd.sample(pool, min(n, len(pool)))


def question_of_the_day(day=None):
    day = day or date.today()
    b = bank()
    return b[day.toordinal() % len(b)]


ASCII_MAP = {"×": "x", "²": "^2", "³": "^3", "π": "pi", "₁₀": "10", "√": "sqrt", "°": " deg", "·": ".",
             "→": "->", "−": "-", "Ω": "ohm", "’": "'", "‘": "'", "–": "-", "—": "-", "½": "1/2"}


def to_ascii(text):
    for k, v in ASCII_MAP.items():
        text = text.replace(k, v)
    return "".join(c for c in text if c == "\n" or 32 <= ord(c) < 127)


def format_question(q, ascii_only=False, number=None):
    head = f"Q{number}. " if number else ""
    opts = "\n".join(f"{i + 1} {o}" if ascii_only else f"{LETTERS[i]}) {o}" for i, o in enumerate(q["options"]))
    text = f"{head}[{q['subject']}] {q['question']}\n{opts}"
    return to_ascii(text) if ascii_only else text


def set_pending(sub_id, qid):
    with be.db() as conn:
        conn.execute("INSERT OR REPLACE INTO student_state VALUES (?,?,?)", (sub_id, qid, be.now_str()))


def pending(sub_id):
    with be.db() as conn:
        r = conn.execute("SELECT pending_qid FROM student_state WHERE sub_id=?", (sub_id,)).fetchone()
    return r["pending_qid"] if r and r["pending_qid"] else None


def parse_choice(text):
    t = (text or "").strip().upper().rstrip(".)")
    if t in ("A", "B", "C", "D"):
        return "ABCD".index(t)
    if t in ("1", "2", "3", "4"):
        return int(t) - 1
    return None


def answer(sub_id, qid, choice, channel="sms"):
    """Record an answer. Returns dict(correct, points_added, streak, explanation, right)."""
    q = question(qid)
    if q is None:
        raise ValueError("Unknown question")
    cfg = be.load_config()["porashona"]
    st = ensure(sub_id)
    ok = int(choice) == int(q["answer"])
    today = date.today().isoformat()
    streak = st["streak"] or 0
    if st["last_day"] != today:
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        streak = streak + 1 if st["last_day"] == yesterday else 1
    pts = (cfg["points_correct"] + (cfg["streak_bonus"] if streak >= 3 else 0)) if ok else 1
    with be.db() as conn:
        conn.execute("INSERT INTO quiz_attempts (sub_id, qid, subject, correct, channel, ts) VALUES (?,?,?,?,?,?)",
                     (sub_id, qid, q["subject"], int(ok), channel, be.now_str()))
        conn.execute("UPDATE students SET points = points + ?, streak=?, last_day=? WHERE sub_id=?",
                     (pts, streak, today, sub_id))
        conn.execute("UPDATE student_state SET pending_qid=NULL WHERE sub_id=?", (sub_id,))
    return {"correct": ok, "points_added": pts, "streak": streak, "explanation": q["explanation"],
            "right": f"{LETTERS[q['answer']]}) {q['options'][q['answer']]}"}


def feedback_text(res, ascii_only=False):
    tick = "Correct" if res["correct"] else "Not quite"
    right = "" if res["correct"] else f" Answer: {res['right']}."
    flame = f" Streak {res['streak']} day(s)." if res["streak"] > 1 else ""
    return f"{tick}! +{res['points_added']} pts.{right} {res['explanation']}{flame}"


# ---------------------------------------------------------------------------
def week_start():
    d = date.today()
    return (d - timedelta(days=(d.weekday() + 2) % 7)).isoformat()   # week starts Saturday


def leaderboard(limit=10, since=None):
    since = since or week_start()
    with be.db() as conn:
        return conn.execute(
            """SELECT a.sub_id, COALESCE(s.name,'') name, s.class, s.streak,
                      SUM(CASE WHEN a.correct=1 THEN 10 ELSE 1 END) pts, COUNT(*) n, SUM(a.correct) ok
               FROM quiz_attempts a LEFT JOIN students s ON s.sub_id=a.sub_id
               WHERE a.ts >= ? GROUP BY a.sub_id ORDER BY pts DESC, ok DESC LIMIT ?""", (since, limit)).fetchall()


def rank_of(sub_id):
    rows = leaderboard(10000)
    for i, r in enumerate(rows, 1):
        if r["sub_id"] == sub_id:
            return i, len(rows)
    return None, len(rows)


def my_stats(sub_id, days=7):
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    with be.db() as conn:
        rows = conn.execute("SELECT subject, COUNT(*) n, SUM(correct) ok FROM quiz_attempts WHERE sub_id=? AND ts>=? "
                            "GROUP BY subject", (sub_id, since)).fetchall()
    return {r["subject"]: (r["ok"] or 0, r["n"]) for r in rows}


def parent_report_text(sub_id):
    s = ensure(sub_id)
    st = my_stats(sub_id)
    n = sum(v[1] for v in st.values())
    ok = sum(v[0] for v in st.values())
    name = s["name"] or be.pretty(sub_id)
    if not n:
        return f"Shohayok Porashona: {name} did not practise this week. A few minutes a day helps!"
    weak = min(st.items(), key=lambda kv: kv[1][0] / max(1, kv[1][1]))[0]
    rank, total = rank_of(sub_id)
    rk = f" Rank {rank}/{total} this week." if rank else ""
    return (f"Shohayok Porashona weekly report: {name} answered {n} questions, {ok} correct "
            f"({ok * 100 // n}%). Needs practice: {weak}. Streak: {s['streak']} day(s).{rk}")


def subject_accuracy(days=30):
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    with be.db() as conn:
        rows = conn.execute("SELECT subject, COUNT(*) n, SUM(correct) ok FROM quiz_attempts WHERE ts>=? GROUP BY subject",
                            (since,)).fetchall()
    return [(r["subject"], (r["ok"] or 0) * 100.0 / r["n"], r["n"]) for r in rows]


def stats():
    today = date.today().isoformat()
    with be.db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        return {
            "students": q("SELECT COUNT(*) FROM students"),
            "answers_today": q("SELECT COUNT(*) FROM quiz_attempts WHERE ts LIKE ?", today + "%"),
            "accuracy": (q("SELECT AVG(correct) FROM quiz_attempts") or 0) * 100,
            "doubts": q("SELECT COUNT(*) FROM doubts"),
            "parents": q("SELECT COUNT(*) FROM students WHERE parent IS NOT NULL AND parent!=''"),
            "mock_credits": q("SELECT COALESCE(SUM(mock_credits),0) FROM students"),
        }


def answers_by_day(n=14):
    out = []
    with be.db() as conn:
        for d in be._days(n):
            out.append(conn.execute("SELECT COUNT(*) FROM quiz_attempts WHERE ts LIKE ?", (d.isoformat() + "%",)).fetchone()[0])
    return out


def recent_doubts(n=20):
    with be.db() as conn:
        return conn.execute("SELECT * FROM doubts ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def save_doubt(sub_id, question_text, answer_text, source):
    with be.db() as conn:
        conn.execute("INSERT INTO doubts (sub_id, question, answer, source, ts) VALUES (?,?,?,?,?)",
                     (sub_id, question_text, answer_text, source, be.now_str()))


# ---------------------------------------------------------------------------
# Scheduled jobs
# ---------------------------------------------------------------------------
def push_daily_quiz(provider):
    """Send today's question by SMS to every active student subscriber."""
    q = question_of_the_day()
    with be.db() as conn:
        subs = [r["sub_id"] for r in conn.execute(
            "SELECT s.sub_id FROM students s JOIN subscribers u ON u.sub_id=s.sub_id WHERE u.status='active'")]
    for sid in subs:
        set_pending(sid, q["id"])
    if subs:
        provider.send_sms(subs, "Shohayok quiz of the day:\n" + format_question(q) + "\nReply A, B, C or D.")
    return f"quiz {q['id']} sent to {len(subs)} student(s)"


def send_parent_reports(provider):
    with be.db() as conn:
        rows = conn.execute("SELECT sub_id, parent FROM students WHERE parent IS NOT NULL AND parent!=''").fetchall()
    for r in rows:
        provider.send_sms([r["parent"]], parent_report_text(r["sub_id"]))
    return f"{len(rows)} parent report(s) sent"


def award_weekly(provider, top=3):
    rows = leaderboard(top, since=(date.today() - timedelta(days=7)).isoformat())
    prizes = ["1 GB data (sponsored)", "500 MB data (sponsored)", "50 minutes (sponsored)"]
    for r, prize in zip(rows, prizes):
        with be.db() as conn:
            conn.execute("INSERT INTO rewards (sub_id, reason, reward, ts) VALUES (?,?,?,?)",
                         (r["sub_id"], "Weekly quiz top 3", prize, be.now_str()))
        provider.send_sms([r["sub_id"]], f"Shohayok: congratulations! You are in this week's top {top}. "
                                         f"Prize: {prize}.")
    return f"{len(rows)} winner(s) rewarded"


def seed_demo(days=21):
    """Students, attempts and doubts for the demo charts."""
    first = ["Rahim", "Nusrat", "Sadia", "Tanvir", "Mitu", "Arif", "Lima", "Sohel", "Rupa", "Jamal", "Shirin",
             "Hasan", "Moni", "Kamrul", "Rina", "Faria", "Imran", "Tania", "Rakib", "Joya", "Nayeem", "Sumaiya"]
    rnd = random.Random(7)
    with be.db() as conn:
        subs = [r["sub_id"] for r in conn.execute("SELECT sub_id FROM subscribers WHERE status='active' LIMIT 60")]
    for i, sid in enumerate(subs):
        parent = "880" + rnd.choice(["19", "14"]) + f"{rnd.randint(10000000, 99999999)}" if rnd.random() < 0.6 else ""
        register(sid, rnd.choice(first), rnd.choice(["SSC", "SSC", "HSC"]), parent)
        skill = rnd.uniform(0.45, 0.92)
        streak_days = rnd.randint(0, days)
        rows = []
        for d in range(days, -1, -1):
            if rnd.random() < 0.55 or d < streak_days // 3:
                for q in rnd.sample(bank(), rnd.randint(1, 5)):
                    ts = (datetime.now() - timedelta(days=d, hours=rnd.randint(0, 10))).strftime("%Y-%m-%d %H:%M:%S")
                    rows.append((sid, q["id"], q["subject"], int(rnd.random() < skill), rnd.choice(["ussd", "sms"]), ts))
        with be.db() as conn:
            conn.executemany("INSERT INTO quiz_attempts (sub_id, qid, subject, correct, channel, ts) VALUES (?,?,?,?,?,?)", rows)
            pts = sum(10 if r[3] else 1 for r in rows)
            conn.execute("UPDATE students SET points=?, streak=?, last_day=? WHERE sub_id=?",
                         (pts, rnd.randint(0, 12), date.today().isoformat(), sid))
    samples = [("newton er 2nd law ki?", "F = ma: force equals mass times acceleration.", "offline-kb"),
               ("photosynthesis kothay hoy", "In the chloroplast, using light, CO2 and water.", "offline-kb"),
               ("(a+b)^2 er formula", "(a+b)² = a² + 2ab + b².", "offline-kb"),
               ("acid ar base er parthokko ki", "Acids have pH below 7, bases above 7; acids turn blue litmus red.", "ai")]
    for sid, (qq, aa, src) in zip(subs[:8], samples * 2):
        save_doubt(sid, qq, aa, src)
    be.log("app", "seed", f"{len(subs)} students with quiz history")
