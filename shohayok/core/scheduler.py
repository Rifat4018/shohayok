"""
Automations: jobs that make Shohayok run by itself (in the desktop console or on a server).
Schedules: ("daily", "HH:MM"), ("weekly", weekday 0=Mon, "HH:MM"), ("every", minutes).
"""

import time
from datetime import datetime

from . import applink as al, backend as be, career, kagoj, personal, porashona, rewards

JOBS = [
    {"name": "daily_quiz", "title": "Quiz of the day", "icon": "bolt", "color": "orange",
     "desc": "SMS one question to every student; they reply A-D and get points.", "when": ("daily", "07:30"),
     "run": lambda p, cfg: porashona.push_daily_quiz(p), "default": True},
    {"name": "parent_reports", "title": "Parent progress reports", "icon": "users", "color": "purple",
     "desc": "Every Friday evening each parent gets their child's weekly score.", "when": ("weekly", 4, "20:00"),
     "run": lambda p, cfg: porashona.send_parent_reports(p), "default": True},
    {"name": "weekly_rewards", "title": "Close the prize week", "icon": "chart", "color": "green",
     "desc": "Saturday: rank last week's Prize Challenge, queue recharge prizes, SMS winners, district bonus.",
     "when": ("weekly", 5, "09:00"), "run": lambda p, cfg: rewards.close_week(p, c=cfg), "default": True},
    {"name": "challenge_push", "title": "Prize Challenge is live", "icon": "bolt", "color": "orange",
     "desc": "08:00 daily: tell recent players today's challenge is open and the prize pool.",
     "when": ("daily", "08:00"), "run": lambda p, cfg: rewards.morning_push(p), "default": True},
    {"name": "streak_saver", "title": "Streak saver", "icon": "clock", "color": "red",
     "desc": "20:00 daily: players about to lose a 2+ day streak get one reminder.",
     "when": ("daily", "20:00"), "run": lambda p, cfg: rewards.streak_saver(p), "default": True},
    {"name": "near_miss", "title": "Near-miss nudge", "icon": "users", "color": "purple",
     "desc": "Wednesday 19:00: players just outside the prize zone see how close they are.",
     "when": ("weekly", 2, "19:00"), "run": lambda p, cfg: rewards.near_miss(p, cfg), "default": True},
    {"name": "kagoj_reminders", "title": "Kagoj next-step reminders", "icon": "calendar", "color": "blue",
     "desc": "Reminds citizens of the next step of their tracked application.", "when": ("daily", "10:00"),
     "run": lambda p, cfg: kagoj.send_reminders(p), "default": True},
    {"name": "billing_sync", "title": "Billing sync", "icon": "money", "color": "teal",
     "desc": "Demo: simulates a billing day. Live: reads charging info from Applink.", "when": ("daily", "23:30"),
     "run": lambda p, cfg: str(be.simulate_billing_day(cfg["pricing"]["subscription_per_day"])
                               if al.effective_mode(cfg) == "mock" else be.sync_charging_info(p)), "default": True},
    {"name": "reminders", "title": "Personal reminders", "icon": "calendar", "color": "purple",
     "desc": "Every 5 min: SMS reminders and study-plan nudges that are due.", "when": ("every", 5),
     "run": lambda p, cfg: personal.send_due(p), "default": True},
    {"name": "career_alerts", "title": "Career deadline alerts", "icon": "users", "color": "orange",
     "desc": "Daily: tell followers about jobs/scholarships closing within 7 days (samples never sent live).",
     "when": ("daily", "09:30"), "run": lambda p, cfg: career.send_alerts(p), "default": True},
    {"name": "weather_watch", "title": "Weather auto-alert", "icon": "rain", "color": "red",
     "desc": "Every 30 min: scan districts, alert subscribers once a day at WARNING or DANGER.",
     "when": ("every", 30), "run": lambda p, cfg: weather_watch(p), "default": False},
]


def weather_watch(provider):
    risk = be.scan_all()
    sent = 0
    for d, r in risk.items():
        if r["level"] in ("WARNING", "DANGER") and not be.alerted_today(d):
            be.send_district_alert(d, be.build_alert_text(d, r), r["level"], provider)
            sent += 1
    return f"{len(risk)} districts scanned, {sent} alert(s)"


def state():
    with be.db() as conn:
        rows = {r["name"]: r for r in conn.execute("SELECT * FROM jobs")}
    out = []
    for j in JOBS:
        r = rows.get(j["name"])
        out.append(dict(j, enabled=bool(r["enabled"]) if r else j["default"],
                        last_run=r["last_run"] if r else None, last_result=r["last_result"] if r else None))
    return out


def set_enabled(name, on):
    with be.db() as conn:
        conn.execute("INSERT INTO jobs (name, enabled) VALUES (?,?) ON CONFLICT(name) DO UPDATE SET enabled=excluded.enabled",
                     (name, int(on)))


def describe(when):
    if when[0] == "daily":
        return f"Every day {when[1]}"
    if when[0] == "weekly":
        return f"Every {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][when[1]]} {when[2]}"
    return f"Every {when[1]} min"


def due(job, now=None):
    now = now or datetime.now()
    last = job["last_run"]
    w = job["when"]
    if w[0] == "every":
        if not last:
            return True
        return (now - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).total_seconds() >= w[1] * 60
    hhmm = w[1] if w[0] == "daily" else w[2]
    if w[0] == "weekly" and now.weekday() != w[1]:
        return False
    if now.strftime("%H:%M") < hhmm:
        return False
    return not last or last[:10] != now.strftime("%Y-%m-%d")


def run(name, provider=None, cfg=None):
    cfg = cfg or be.load_config()
    provider = provider or al.get_provider(cfg)
    job = next(j for j in JOBS if j["name"] == name)
    try:
        result = job["run"](provider, cfg)
    except Exception as e:
        result = f"error: {e}"
    with be.db() as conn:
        conn.execute("INSERT INTO jobs (name, enabled, last_run, last_result) VALUES (?,?,?,?) "
                     "ON CONFLICT(name) DO UPDATE SET last_run=excluded.last_run, last_result=excluded.last_result",
                     (name, int(job["default"]), be.now_str(), str(result)[:200]))
    be.log("scheduler", name, result)
    return result


def tick(provider_factory=None):
    """Run every job that is due. Call about once a minute."""
    ran = []
    for j in state():
        if j["enabled"] and due(j):
            cfg = be.load_config()
            try:
                p = provider_factory() if provider_factory else al.get_provider(cfg)
            except Exception as e:
                be.log("scheduler", "provider-error", repr(e))
                continue
            ran.append((j["name"], run(j["name"], p, cfg)))
    return ran


def loop(provider_factory=None, every=60):
    while True:
        tick(provider_factory)
        time.sleep(every)
