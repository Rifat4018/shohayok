"""
Personal assistant: reminders, study plans and a small profile (stored only with the user's consent).
"""

import re
from datetime import date, datetime, timedelta

from . import backend as be, porashona

SUBJECTS = ["Physics", "Chemistry", "Biology", "Math", "English", "ICT", "Bangladesh", "General"]
SUBJECT_WORDS = {"physics": "Physics", "podartho": "Physics", "chemistry": "Chemistry", "rosayon": "Chemistry",
                 "biology": "Biology", "jibbiggan": "Biology", "math": "Math", "gonit": "Math", "higher math": "Math",
                 "english": "English", "ingreji": "English", "ict": "ICT", "bangla": "General"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


# ---------------------------------------------------------------------------
def get_profile(sub_id):
    with be.db() as conn:
        r = conn.execute("SELECT * FROM profiles WHERE sub_id=?", (sub_id,)).fetchone()
    return dict(r) if r else {}


def save_profile(sub_id, **fields):
    """Only saves when the user has consented (consent=True in fields or already stored)."""
    cur = get_profile(sub_id)
    consent = fields.pop("consent", None)
    if consent is None:
        consent = cur.get("consent", 0)
    if not consent:
        return False
    row = {**{k: cur.get(k) for k in ("district", "class", "exam_date", "weak_subjects")},
           **{k: v for k, v in fields.items() if v}}
    with be.db() as conn:
        conn.execute("INSERT OR REPLACE INTO profiles (sub_id, district, class, exam_date, weak_subjects, consent, "
                     "updated_at) VALUES (?,?,?,?,?,?,?)", (sub_id, row.get("district"), row.get("class"),
                                                            row.get("exam_date"), row.get("weak_subjects"), 1,
                                                            be.now_str()))
    return True


def forget(sub_id):
    with be.db() as conn:
        conn.execute("DELETE FROM profiles WHERE sub_id=?", (sub_id,))


# ---------------------------------------------------------------------------
def parse_when(text, now=None):
    """'tomorrow 7am', 'kal sokal 8', 'in 2 hours', '2026-12-20 18:00', 'today 9pm' -> datetime or None."""
    now = now or datetime.now()
    t = (text or "").lower()
    m = re.search(r"(\d{4}-\d{2}-\d{2})(?:[ t](\d{1,2}):(\d{2}))?", t)
    if m:
        d = datetime.strptime(m.group(1), "%Y-%m-%d")
        return d.replace(hour=int(m.group(2) or 8), minute=int(m.group(3) or 0))
    m = re.search(r"(?:in|por)\s*(\d+)\s*(min|minute|ghonta|hour|hr)", t) or re.search(r"(\d+)\s*(min|minute|ghonta|hour|hr)\s*(?:por|later)", t)
    if m:
        n = int(m.group(1))
        return now + (timedelta(minutes=n) if m.group(2).startswith("min") else timedelta(hours=n))
    day = now.date()
    if any(w in t for w in ("tomorrow", "kal", "agamikal", "আগামীকাল")):
        day = day + timedelta(days=1)
    hour = None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|ta|টা)?", t)
    if m and not re.search(r"\d{3,}", m.group(0)):
        hour = int(m.group(1))
        if m.group(3) == "pm" and hour < 12:
            hour += 12
        if any(w in t for w in ("bikal", "sondha", "rat", "evening", "night")) and hour < 12:
            hour += 12
    if hour is None:
        hour = 19 if any(w in t for w in ("sondha", "evening", "rat", "night")) else 8
    if hour > 23:
        return None
    dt = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=int(m.group(2) or 0) if m and m.group(2) else 0)
    if dt <= now and day == now.date() and not any(w in t for w in ("today", "aj")):
        dt += timedelta(days=1)
    return dt


def add_reminder(sub_id, text, due, origin="user"):
    if isinstance(due, str):
        due = parse_when(due)
    if not due:
        raise ValueError("Could not understand the time. Try 'tomorrow 7am' or '2026-12-20 18:00'.")
    with be.db() as conn:
        cur = conn.execute("INSERT INTO reminders (sub_id, text, due, status, origin, created_at) VALUES (?,?,?,?,?,?)",
                           (sub_id, text[:200], due.strftime("%Y-%m-%d %H:%M"), "pending", origin, be.now_str()))
        return cur.lastrowid, due.strftime("%Y-%m-%d %H:%M")


def reminders(sub_id=None, status=None, limit=50):
    sql, a = "SELECT * FROM reminders WHERE 1=1", []
    if sub_id:
        sql += " AND sub_id=?"
        a.append(sub_id)
    if status:
        sql += " AND status=?"
        a.append(status)
    with be.db() as conn:
        return conn.execute(sql + " ORDER BY due LIMIT ?", a + [limit]).fetchall()


def send_due(provider):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rows = [r for r in reminders(status="pending", limit=500) if r["due"] <= now]
    for r in rows:
        provider.send_sms([r["sub_id"]], f"Shohayok reminder: {r['text']}")
        with be.db() as conn:
            conn.execute("UPDATE reminders SET status='sent' WHERE id=?", (r["id"],))
    return f"{len(rows)} reminder(s) sent"


# ---------------------------------------------------------------------------
def parse_exam_date(text, today=None):
    """'15 January', '20 din por', 'in 3 weeks', '2027-02-01' -> date or None."""
    today = today or date.today()
    t = (text or "").lower()
    m = re.search(r"(\d{4}-\d{2}-\d{2})", t)
    if m:
        return datetime.strptime(m.group(1), "%Y-%m-%d").date()
    m = re.search(r"(\d+)\s*(din|day|days|দিন)", t)
    if m:
        return today + timedelta(days=int(m.group(1)))
    m = re.search(r"(\d+)\s*(week|soptah|saptah)", t)
    if m:
        return today + timedelta(weeks=int(m.group(1)))
    m = re.search(r"(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", t) or \
        re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s*(\d{1,2})", t)
    if m:
        a, b = m.groups()
        day, mon = (int(a), MONTHS[b[:3]]) if a.isdigit() else (int(b), MONTHS[a[:3]])
        d = date(today.year, mon, day)
        return d if d >= today else date(today.year + 1, mon, day)
    return None


def find_subjects(text):
    t = (text or "").lower()
    out = []
    for w, s in SUBJECT_WORDS.items():
        if w in t and s not in out:
            out.append(s)
    return out


def study_plan(exam_date, weak=None, subjects=None, hours_per_day=3, sub_id=None, today=None):
    """Day-by-day plan: weak subjects get double slots, last 2 days are revision + mock test."""
    today = today or date.today()
    if isinstance(exam_date, str):
        exam_date = datetime.strptime(exam_date, "%Y-%m-%d").date()
    days = (exam_date - today).days
    if days < 1:
        raise ValueError("The exam date must be in the future.")
    weak = [w for w in (weak or []) if w in SUBJECTS]
    if sub_id and not weak:      # learn from quiz history: lowest accuracy first
        st = porashona.my_stats(sub_id, 30)
        weak = [s for s, (ok, n) in sorted(st.items(), key=lambda kv: kv[1][0] / max(1, kv[1][1]))[:2] if n]
    subjects = subjects or ["Physics", "Chemistry", "Math", "Biology", "English", "ICT"]
    rotation = []
    for s in subjects:
        rotation += [s, s] if s in weak else [s]
    plan = []
    study_days = max(1, days - 2)
    for i in range(min(days, 60)):
        d = today + timedelta(days=i)
        if i >= study_days:
            task = "Full revision + mock test (SMS MOCK)" if i == days - 1 else "Revise weak topics + past questions"
        else:
            a = rotation[(2 * i) % len(rotation)]
            b = rotation[(2 * i + 1) % len(rotation)]
            task = f"{a}" + (f" + {b}" if b != a else " (2 sessions)") + f", {hours_per_day} h, then QUIZ"
        plan.append({"date": d.isoformat(), "task": task})
    return {"exam_date": exam_date.isoformat(), "days_left": days, "weak": weak, "plan": plan}


def plan_sms(p, first=5):
    lines = [f"Study plan: {p['days_left']} days to exam ({p['exam_date']})."
             + (f" Focus: {', '.join(p['weak'])}." if p["weak"] else "")]
    for x in p["plan"][:first]:
        lines.append(f"{x['date'][5:]}: {x['task']}")
    if len(p["plan"]) > first:
        lines.append(f"...+{len(p['plan']) - first} more days. Daily reminder at 7pm.")
    return "\n".join(lines)
