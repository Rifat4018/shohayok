"""
Shohayok backend: config, database, public weather/flood APIs, business logic
and the Banglalink revenue model. Standard library only.
"""

import copy
import csv
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, date

PKG_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(PKG_DIR)
CONTENT_DIR = os.path.join(PKG_DIR, "content")
DATA_DIR = os.environ.get("SHOHAYOK_DATA", os.path.join(ROOT_DIR, "data"))
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "shohayok.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "provider_mode": "auto",            # "auto", "mock" or "applink"
    "ussd_code": "*213*000#",           # replace with the code Applink assigns
    "pricing": {                        # Applink ranges: subscription 1-70 Tk/cycle,
        "subscription_per_day": 2.0,    # CaaS 2-10 Tk/charge, USSD 2 Tk/menu (+ taxes)
        "premium_report": 5.0,
        "ussd_per_menu": 2.0,
    },
    "business": {                       # ASSUMPTIONS for the earnings projection: edit them
        "developer_share_pct": 50.0,    # your share from the Applink agreement
        "charge_success_pct": 70.0,     # share of daily charges that succeed (balance)
        "start_subscribers": 500,
        "monthly_growth_pct": 40.0,
        "monthly_churn_pct": 10.0,
        "ussd_menus_per_user_month": 4.0,
        "premium_buyers_pct": 5.0,      # subscribers buying one premium report a month
        "customers_in_hotspots": 20000, # Banglalink customers living in reported problem areas
        "arpu_bdt": 150.0,              # monthly revenue per Banglalink customer
        "churn_reduction_pct": 2.0,     # extra customers kept per year after fixes
        "sponsor_bdt_month": 20000,     # brands sponsoring the weekly quiz prizes (B2B, outside Applink)
        "agent_commission_pct": 10.0,   # paid to Gram Shohayok agents from the developer share
        "middleman_fee_bdt": 500,       # what a broker typically charges per government task (assumption)
    },
    "rewards": {                        # Prize Challenge (see core/rewards.py)
        "prize_pool_pct": 15, "ladder": [100, 50, 30, 20, 20, 10, 10, 10, 10, 10], "min_days": 4,
        "prize_requires_pass": True, "prize_kind": "Banglalink recharge",
    },
    "ai": {                             # optional real LLM agent; works offline without keys
        "chain": [                      # tried in order; the next one is used if one fails
            {"provider": "gemini", "api_key": "", "model": "", "base_url": "", "enabled": True},
            {"provider": "groq", "api_key": "", "model": "", "base_url": "", "enabled": True},
        ],
        "max_chars": 480,               # replies are SMS: keep them short
        "daily_limit_per_user": 10,     # LLM answers per Pass subscriber per day
        "free_daily_limit": 3,          # LLM answers per free user per day
        "max_steps": 5,                 # tool-calling rounds per message
    },
    "porashona": {"quiz_time": "07:30", "points_correct": 10, "streak_bonus": 5, "default_class": "SSC"},
    "agents": {"commission_pct": 10.0},
    "theme": "dark",
    "applink": {
        "base_url": "https://api.applink.com.bd",
        "app_id": "",
        "password": "",
        "source_address": "",
        "sms_keyword": "",              # keyword registered on the shared short code, e.g. SHO
        "timeout_sec": 20,
    },
    "server": {"host": "0.0.0.0", "port": 8080},
}


def _merge(base, extra):
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_config():
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            _merge(cfg, json.load(f))
    else:
        save_config(cfg)
    a = cfg["ai"]
    if a.get("provider") in ("gemini", "openai") and a.get("api_key"):      # migrate a v3 single-provider setup
        prov = a.pop("provider")
        if not any(e.get("api_key") for e in a["chain"]):
            a["chain"].insert(0, {"provider": prov, "api_key": a.pop("api_key"), "model": a.pop("model", ""),
                                  "base_url": a.pop("base_url", ""), "enabled": True})
    if not isinstance(a.get("chain"), list):
        a["chain"] = copy.deepcopy(DEFAULT_CONFIG["ai"]["chain"])
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS subscribers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sub_id TEXT UNIQUE NOT NULL,        -- 8801XXXXXXXXX, or a masked Applink id
    name TEXT, district TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending / active / unsubscribed
    channel TEXT NOT NULL DEFAULT 'app',      -- app / ussd / sms
    created_at TEXT NOT NULL, last_charged TEXT
);
CREATE TABLE IF NOT EXISTS revenue_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- subscription / premium / ussd
    sub_id TEXT, amount REAL NOT NULL, status TEXT NOT NULL, ref TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    trx_id TEXT PRIMARY KEY, sub_id TEXT NOT NULL, district TEXT, amount REAL NOT NULL,
    product TEXT NOT NULL, ref TEXT, status TEXT NOT NULL, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, district TEXT NOT NULL, level TEXT NOT NULL,
    message TEXT NOT NULL, recipients INTEGER NOT NULL, sent_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS network_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, district TEXT NOT NULL, area TEXT NOT NULL,
    issue TEXT NOT NULL, severity INTEGER NOT NULL, sub_id TEXT, channel TEXT,
    note TEXT, reported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ussd_sessions (
    session_id TEXT PRIMARY KEY, sub_id TEXT, state TEXT, data TEXT,
    menus INTEGER DEFAULT 0, started_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS otp_sessions (
    ref TEXT PRIMARY KEY, sub_id TEXT NOT NULL, code TEXT, kind TEXT, created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS students (
    sub_id TEXT PRIMARY KEY, name TEXT, class TEXT, parent TEXT, points INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 0, last_day TEXT, mock_credits INTEGER DEFAULT 0, joined_at TEXT
);
CREATE TABLE IF NOT EXISTS quiz_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, qid TEXT, subject TEXT, correct INTEGER,
    channel TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS student_state (sub_id TEXT PRIMARY KEY, pending_qid TEXT, pending_ts TEXT);
CREATE TABLE IF NOT EXISTS doubts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, question TEXT, answer TEXT, source TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS kagoj_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, service TEXT, channel TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS kagoj_trackers (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, service TEXT, stage INTEGER DEFAULT 0,
    next_reminder TEXT, status TEXT DEFAULT 'open', created_at TEXT
);
CREATE TABLE IF NOT EXISTS agents (
    code TEXT PRIMARY KEY, sub_id TEXT UNIQUE, name TEXT, district TEXT, joined_at TEXT
);
CREATE TABLE IF NOT EXISTS referrals (sub_id TEXT PRIMARY KEY, code TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS rewards (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, reason TEXT, reward TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, direction TEXT, text TEXT, intent TEXT, source TEXT, ts TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    name TEXT PRIMARY KEY, enabled INTEGER DEFAULT 1, last_run TEXT, last_result TEXT
);
CREATE TABLE IF NOT EXISTS opportunities (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, title TEXT, org TEXT, audience TEXT, deadline TEXT,
    url TEXT, source TEXT, published TEXT, sample INTEGER DEFAULT 0, added_at TEXT
);
CREATE TABLE IF NOT EXISTS interests (sub_id TEXT, kind TEXT, PRIMARY KEY (sub_id, kind));
CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, text TEXT, due TEXT, status TEXT DEFAULT 'pending',
    origin TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS profiles (
    sub_id TEXT PRIMARY KEY, district TEXT, class TEXT, exam_date TEXT, weak_subjects TEXT,
    consent INTEGER DEFAULT 0, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS agent_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, text TEXT, engine TEXT, model TEXT, tools TEXT,
    reply TEXT, ms INTEGER, tokens INTEGER, ts TEXT
);
CREATE TABLE IF NOT EXISTS challenges (
    sub_id TEXT, day TEXT, qids TEXT, idx INTEGER DEFAULT 0, correct INTEGER DEFAULT 0, score INTEGER DEFAULT 0,
    started_at TEXT, finished_at TEXT, PRIMARY KEY (sub_id, day)
);
CREATE TABLE IF NOT EXISTS coins (id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, delta INTEGER, reason TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS perks (sub_id TEXT, day TEXT, ai_extra INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS payouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sub_id TEXT, week TEXT, rank INTEGER, amount REAL, kind TEXT,
    status TEXT DEFAULT 'pending', ref TEXT, created_at TEXT, paid_at TEXT
);
CREATE TABLE IF NOT EXISTS api_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, source TEXT NOT NULL,
    action TEXT NOT NULL, detail TEXT
);
"""


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class _DB:
    """`with db() as conn:` commits (or rolls back) and always closes the connection."""
    def __enter__(self):
        self.conn = sqlite3.connect(DB_PATH, timeout=10)
        self.conn.row_factory = sqlite3.Row
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        try:
            self.conn.rollback() if exc_type else self.conn.commit()
        finally:
            self.conn.close()
        return False


def db():
    return _DB()


def init_db():
    with db() as conn:
        conn.executescript(SCHEMA)


def log(source, action, detail=""):
    try:
        with db() as conn:
            conn.execute("INSERT INTO api_log (ts, source, action, detail) VALUES (?,?,?,?)",
                         (now_str(), source, action, str(detail)[:2000]))
    except sqlite3.Error:
        pass


def recent_log(n=300):
    with db() as conn:
        return conn.execute("SELECT * FROM api_log ORDER BY id DESC LIMIT ?", (n,)).fetchall()


# ---------------------------------------------------------------------------
# Numbers and Applink addresses
# ---------------------------------------------------------------------------
BANGLALINK_PREFIXES = ("019", "014")


def normalize_msisdn(raw):
    """Typed number -> 8801XXXXXXXXX (Banglalink only)."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("880"):
        digits = digits[2:]
    elif digits.startswith("1") and len(digits) == 10:
        digits = "0" + digits
    if not re.fullmatch(r"01[3-9]\d{8}", digits):
        raise ValueError("Enter a valid Bangladeshi mobile number (11 digits, starts with 01).")
    if not digits.startswith(BANGLALINK_PREFIXES):
        raise ValueError("Applink services are for Banglalink numbers (019 / 014).")
    return "88" + digits


def from_tel(addr):
    """Applink address ('tel:8801...', 'tel: +8801...', or masked 'tel:abc..') -> sub_id."""
    s = (addr or "").strip()
    if s.lower().startswith("tel:"):
        s = s[4:]
    s = s.strip().lstrip("+").strip()
    return s


def to_tel(sub_id):
    s = (sub_id or "").strip()
    return s if s.lower().startswith("tel:") else "tel:" + s


def pretty(sub_id):
    if re.fullmatch(r"8801\d{9}", sub_id or ""):
        return "0" + sub_id[3:]
    return (sub_id or "")[:10] + ("…" if len(sub_id or "") > 10 else "")


# ---------------------------------------------------------------------------
# OTP bookkeeping for the mock provider
# ---------------------------------------------------------------------------
def save_otp(ref, sub_id, code, kind):
    with db() as conn:
        conn.execute("INSERT OR REPLACE INTO otp_sessions VALUES (?,?,?,?,?)",
                     (ref, sub_id, code, kind, time.time()))


def check_otp(ref, code):
    with db() as conn:
        row = conn.execute("SELECT * FROM otp_sessions WHERE ref=?", (ref,)).fetchone()
        if not row:
            raise ValueError("E1855: invalid reference number")
        if time.time() - row["created_at"] > 300:
            raise ValueError("E1851: OTP expired (valid 5 minutes)")
        if row["code"] != (code or "").strip():
            raise ValueError("E1850: invalid OTP")
        conn.execute("DELETE FROM otp_sessions WHERE ref=?", (ref,))
    return row["sub_id"]


# ---------------------------------------------------------------------------
# Districts
# ---------------------------------------------------------------------------
DISTRICTS = {
    "Dhaka": (23.8103, 90.4125), "Chattogram": (22.3569, 91.7832),
    "Khulna": (22.8456, 89.5403), "Rajshahi": (24.3745, 88.6042),
    "Sylhet": (24.8949, 91.8687), "Barishal": (22.7010, 90.3535),
    "Rangpur": (25.7439, 89.2752), "Mymensingh": (24.7471, 90.4203),
    "Jashore": (23.1664, 89.2081), "Cox's Bazar": (21.4272, 92.0058),
    "Sunamganj": (25.0658, 91.3950), "Kurigram": (25.8054, 89.6361),
    "Bogura": (24.8466, 89.3773), "Satkhira": (22.7185, 89.0705),
    "Gaibandha": (25.3288, 89.5286), "Bhola": (22.6859, 90.6482),
}
DISTRICT_LIST = list(DISTRICTS)


def match_district(text):
    t = (text or "").strip().lower().replace("'", "")
    if not t:
        return None
    for d in DISTRICT_LIST:
        if d.lower().replace("'", "").startswith(t[:4]):
            return d
    for tok in re.findall(r"[a-z]{5,}", t):          # district mentioned inside a sentence
        for d in DISTRICT_LIST:
            if d.lower()[:5] == tok[:5]:
                return d
    for alias, d in DISTRICT_ALIASES.items():
        if alias in t and d in DISTRICTS:
            return d
    return None


DISTRICT_ALIASES = {"chittagong": "Chattogram", "ctg": "Chattogram", "comilla": "Cumilla", "barisal": "Barishal",
                    "bogra": "Bogura", "jessore": "Jashore", "ঢাকা": "Dhaka", "সিলেট": "Sylhet", "রংপুর": "Rangpur",
                    "খুলনা": "Khulna", "রাজশাহী": "Rajshahi", "চট্টগ্রাম": "Chattogram", "বরিশাল": "Barishal",
                    "ময়মনসিংহ": "Mymensingh", "সুনামগঞ্জ": "Sunamganj", "কুড়িগ্রাম": "Kurigram"}


# ---------------------------------------------------------------------------
# Public APIs: Open-Meteo (free, no key)
# ---------------------------------------------------------------------------
_cache, _cache_lock = {}, threading.Lock()


def http_get_json(url, params, timeout=20):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "Shohayok/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _cached(key, fn, ttl=1800):
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _cache_lock:
        _cache[key] = (time.time(), val)
    return val


def geocode(place):
    data = http_get_json("https://geocoding-api.open-meteo.com/v1/search",
                         {"name": place, "count": 1, "language": "en", "format": "json", "countryCode": "BD"})
    log("open-meteo", "geocode", place)
    res = data.get("results") or []
    return (res[0].get("name", place), res[0]["latitude"], res[0]["longitude"]) if res else None


def fetch_weather(lat, lon, days=3):
    def go():
        log("open-meteo", "forecast", f"{lat},{lon} {days}d")
        return http_get_json("https://api.open-meteo.com/v1/forecast", {
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
            "timezone": "Asia/Dhaka", "forecast_days": days})
    return _cached(("wx", lat, lon, days), go)


def fetch_flood(lat, lon):
    def go():
        log("open-meteo", "flood", f"{lat},{lon}")
        return http_get_json("https://flood-api.open-meteo.com/v1/flood",
                             {"latitude": lat, "longitude": lon, "daily": "river_discharge", "forecast_days": 7})
    try:
        return _cached(("fl", lat, lon), go)
    except Exception:
        return None     # some points have no river data


def assess_risk(weather, flood):
    """Indicative risk level. Heavy rain >= 44 mm/day, very heavy >= 89; heatwave
    from 36 C (severe >= 40); storm wind >= 62 km/h; river rise = 7-day max / today."""
    d = weather.get("daily", {})
    rain = max([x or 0 for x in d.get("precipitation_sum", [0])] or [0])
    tmax = max([x or 0 for x in d.get("temperature_2m_max", [0])] or [0])
    wind = max([x or 0 for x in d.get("wind_speed_10m_max", [0])] or [0])
    ratio = None
    q = [x for x in (flood or {}).get("daily", {}).get("river_discharge", []) if x is not None]
    if len(q) >= 2 and q[0] > 0:
        ratio = max(q) / q[0]
    en, bn, score = [], [], 0
    if rain >= 89:
        score = max(score, 3); en.append(f"very heavy rain {rain:.0f}mm"); bn.append("অতি ভারী বৃষ্টি")
    elif rain >= 44:
        score = max(score, 2); en.append(f"heavy rain {rain:.0f}mm"); bn.append("ভারী বৃষ্টি")
    if tmax >= 40:
        score = max(score, 3); en.append(f"severe heat {tmax:.0f}C"); bn.append("তীব্র তাপপ্রবাহ")
    elif tmax >= 36:
        score = max(score, 2); en.append(f"heatwave {tmax:.0f}C"); bn.append("তাপপ্রবাহ")
    if wind >= 62:
        score = max(score, 3); en.append(f"storm wind {wind:.0f}km/h"); bn.append("ঝড়ো হাওয়া")
    elif wind >= 40:
        score = max(score, 1); en.append(f"strong wind {wind:.0f}km/h"); bn.append("দমকা হাওয়া")
    if ratio is not None and ratio >= 1.5:
        score = max(score, 3 if ratio >= 2 else 2); en.append(f"river rising x{ratio:.1f}"); bn.append("নদীর পানি বাড়ছে")
    return {"level": ["NORMAL", "WATCH", "WARNING", "DANGER"][score], "rain_mm": rain, "tmax_c": tmax,
            "wind_kmh": wind, "river_ratio": ratio, "reasons_en": en, "reasons_bn": bn}


def district_risk(district):
    lat, lon = DISTRICTS[district]
    w = fetch_weather(lat, lon)
    return w, assess_risk(w, fetch_flood(lat, lon))


def build_alert_text(district, risk):
    if risk["level"] == "NORMAL":
        bn = f"{district}: আগামী ৩ দিনে বড় আবহাওয়া ঝুঁকি নেই।"
        en = f"{district}: no major weather risk in the next 3 days."
    else:
        bn = f"সতর্কতা {district}: " + ", ".join(risk["reasons_bn"]) + "। নিরাপদে থাকুন।"
        en = f"{risk['level']} {district}: " + ", ".join(risk["reasons_en"]) + ". Stay safe."
    return f"{bn}\n{en}\n-Shohayok. Stop: send STOP"


def short_ascii_alert(district, risk):
    """USSD menus use plain ASCII (encoding 440), so no Bangla here."""
    if risk["level"] == "NORMAL":
        return f"{district}: No major weather risk next 3 days.\nShohayok"
    return f"{risk['level']} {district}:\n" + "\n".join(risk["reasons_en"][:3]) + "\nStay safe. Shohayok"


def build_premium_report(district):
    lat, lon = DISTRICTS[district]
    w = fetch_weather(lat, lon, days=7)
    d = w.get("daily", {})
    lines = [f"Shohayok 7-day report: {district}"]
    for i, day in enumerate(d.get("time", [])[:7]):
        lines.append(f"{day[5:]}: {d['temperature_2m_min'][i]:.0f}-{d['temperature_2m_max'][i]:.0f}C, "
                     f"rain {d['precipitation_sum'][i]:.0f}mm, wind {d['wind_speed_10m_max'][i]:.0f}")
    risk = assess_risk(w, fetch_flood(lat, lon))
    lines.append(f"Overall: {risk['level']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Subscribers
# ---------------------------------------------------------------------------
def upsert_subscriber(sub_id, district, status, channel, name=""):
    with db() as conn:
        row = conn.execute("SELECT id FROM subscribers WHERE sub_id=?", (sub_id,)).fetchone()
        if row:
            conn.execute("UPDATE subscribers SET district=?, status=?, channel=?, "
                         "name=COALESCE(NULLIF(?,''), name) WHERE sub_id=?",
                         (district, status, channel, name, sub_id))
        else:
            conn.execute("INSERT INTO subscribers (sub_id, name, district, status, channel, created_at) "
                         "VALUES (?,?,?,?,?,?)", (sub_id, name, district, status, channel, now_str()))


def get_subscriber(sub_id):
    with db() as conn:
        return conn.execute("SELECT * FROM subscribers WHERE sub_id=?", (sub_id,)).fetchone()


def start_subscription(raw, name, district, provider):
    sub_id = normalize_msisdn(raw)
    s = get_subscriber(sub_id)
    if s and s["status"] == "active":
        raise ValueError("This number is already subscribed.")
    upsert_subscriber(sub_id, district, "pending", "app", name)
    return sub_id, provider.request_otp(sub_id)


def confirm_subscription(sub_id, ref, code, provider):
    res = provider.verify_otp(ref, code)
    status = "active" if res.get("subscriptionStatus") == "REGISTERED" else "pending"
    with db() as conn:
        conn.execute("UPDATE subscribers SET status=? WHERE sub_id=?", (status, sub_id))
    if status == "active":
        provider.send_sms([sub_id], "Shohayok-e shagotom! Weather, flood & heat alerts chalu holo. "
                                    "Bondho korte STOP likhe pathan.")
    return status


def subscribe_direct(sub_id, district, channel, provider):
    """Subscription started from USSD or SMS: Applink /subscription/send action 1."""
    status = provider.subscribe(sub_id)
    upsert_subscriber(sub_id, district, "active" if status in ("REGISTERED", "") else "pending", channel)
    return status


def unsubscribe(sub_id, provider):
    try:
        provider.unsubscribe(sub_id)
    finally:
        with db() as conn:
            conn.execute("UPDATE subscribers SET status='unsubscribed' WHERE sub_id=?", (sub_id,))


def handle_subscription_notification(p):
    """Applink /subscription/notify: status REGISTERED / UNREGISTERED."""
    sub_id = from_tel(p.get("subscriberId", ""))
    status = str(p.get("status", "")).upper()
    new = "active" if status == "REGISTERED" else "unsubscribed"
    s = get_subscriber(sub_id)
    upsert_subscriber(sub_id, s["district"] if s else "Dhaka", new, s["channel"] if s else "sms")
    log("callback", "subscription/notify", f"{sub_id} {status}")


def list_subscribers():
    with db() as conn:
        return conn.execute("SELECT * FROM subscribers ORDER BY id DESC").fetchall()


def active_in_district(district):
    with db() as conn:
        return [r["sub_id"] for r in conn.execute(
            "SELECT sub_id FROM subscribers WHERE status='active' AND district=?", (district,))]


def add_revenue(kind, sub_id, amount, status="success", ref=""):
    with db() as conn:
        conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status, ref) VALUES (?,?,?,?,?,?)",
                     (now_str(), kind, sub_id, amount, status, ref))


def simulate_billing_day(price, success_pct=90):
    """Mock only. On Applink the platform charges subscribers itself every cycle."""
    import random
    today = date.today().isoformat()
    ok = fail = skipped = 0
    with db() as conn:
        subs = conn.execute("SELECT sub_id, last_charged FROM subscribers WHERE status='active'").fetchall()
    for s in subs:
        if s["last_charged"] == today:
            skipped += 1
            continue
        if random.random() * 100 < success_pct:
            add_revenue("subscription", s["sub_id"], price)
            with db() as conn:
                conn.execute("UPDATE subscribers SET last_charged=? WHERE sub_id=?", (today, s["sub_id"]))
            ok += 1
        else:
            add_revenue("subscription", s["sub_id"], 0, "failed")
            fail += 1
    log("mock", "billing-day", f"charged {ok}, failed {fail}")
    return {"charged": ok, "failed": fail, "already_charged_today": skipped}


def sync_charging_info(provider):
    """Live: read lastChargedDate/Amount from Applink and record new charges."""
    with db() as conn:
        subs = [r["sub_id"] for r in conn.execute("SELECT sub_id FROM subscribers WHERE status!='pending'")]
    new = 0
    for d in provider.charging_info(subs):
        sub_id = from_tel(d.get("subscriberId", ""))
        last = d.get("lastChargedDate") or ""
        amount = float(re.sub(r"[^\d.]", "", str(d.get("lastChargedAmount", "0"))) or 0)
        s = get_subscriber(sub_id)
        if s and last and last != (s["last_charged"] or ""):
            add_revenue("subscription", sub_id, amount, "success", last)
            new += 1
        status = "active" if d.get("subscriptionStatus") == "REGISTERED" else "unsubscribed"
        with db() as conn:
            conn.execute("UPDATE subscribers SET last_charged=?, status=? WHERE sub_id=?", (last, status, sub_id))
    return {"new_charges": new, "checked": len(subs)}


# ---------------------------------------------------------------------------
# Premium 7-day report via CaaS (one-time charge with OTP)
# ---------------------------------------------------------------------------
PRODUCTS = {"premium_7day": "7-day premium forecast", "mock_test": "SSC mock test"}


def start_premium(raw_or_sub, district, provider, price, product="premium_7day"):
    sub_id = raw_or_sub if raw_or_sub.startswith("8801") or not raw_or_sub[:1].isdigit() else normalize_msisdn(raw_or_sub)
    trx = f"SH{int(time.time() * 1000)}"
    res = provider.caas_debit(sub_id, price, trx)
    with db() as conn:
        conn.execute("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?)",
                     (trx, sub_id, district, price, product, res["ref"], "otp_sent", now_str(), now_str()))
    return trx, res


def latest_pending_payment(sub_id):
    with db() as conn:
        row = conn.execute("SELECT trx_id FROM payments WHERE sub_id=? AND status='otp_sent' "
                           "ORDER BY created_at DESC LIMIT 1", (sub_id,)).fetchone()
    return row["trx_id"] if row else None


def _mark_paid(trx, provider):
    with db() as conn:
        p = conn.execute("SELECT * FROM payments WHERE trx_id=?", (trx,)).fetchone()
        if not p or p["status"] == "paid":
            return False
        conn.execute("UPDATE payments SET status='paid', updated_at=? WHERE trx_id=?", (now_str(), trx))
    add_revenue("premium", p["sub_id"], p["amount"], "success", trx)
    if p["product"] == "mock_test":
        from . import porashona
        porashona.grant_mock(p["sub_id"])
        provider.send_sms([p["sub_id"]], "Shohayok: mock test unlocked! Dial the Shohayok code, choose 1 Porashona, "
                                         "then 3 Mock test. Best of luck!")
        return True
    try:
        provider.send_sms([p["sub_id"]], build_premium_report(p["district"]))
    except Exception as e:      # report text needs internet; payment is still recorded
        log("app", "premium-report-error", repr(e))
    return True


def confirm_premium(trx, otp, provider):
    with db() as conn:
        p = conn.execute("SELECT * FROM payments WHERE trx_id=?", (trx,)).fetchone()
    if not p:
        raise ValueError("Payment not found.")
    code = provider.caas_verify(p["ref"], otp, p["sub_id"])
    if code.startswith("S"):
        _mark_paid(trx, provider)
        return "paid"
    with db() as conn:
        conn.execute("UPDATE payments SET status='verifying', updated_at=? WHERE trx_id=?", (now_str(), trx))
    return "verifying"      # Applink will confirm through /caas/chargingNotification


def handle_charging_notification(p, provider):
    trx = str(p.get("externalTrxId", ""))
    if str(p.get("statusCode", "")).startswith("S"):
        _mark_paid(trx, provider)
    else:
        with db() as conn:
            conn.execute("UPDATE payments SET status='failed', updated_at=? WHERE trx_id=?", (now_str(), trx))
    log("callback", "caas/chargingNotification", f"{trx} {p.get('statusCode')}")


def list_payments():
    with db() as conn:
        return conn.execute("SELECT * FROM payments ORDER BY created_at DESC").fetchall()


# ---------------------------------------------------------------------------
# Alerts and network reports
# ---------------------------------------------------------------------------
def send_district_alert(district, message, level, provider):
    recipients = active_in_district(district)
    result = provider.send_sms(recipients, message) if recipients else {"sent": 0, "failed": 0}
    with db() as conn:
        conn.execute("INSERT INTO alerts (district, level, message, recipients, sent_at) VALUES (?,?,?,?,?)",
                     (district, level, message, result["sent"], now_str()))
    return result


ISSUES = ["No signal", "Weak signal", "Call drop", "Slow internet", "No 4G", "SMS not delivered"]


def add_network_report(district, area, issue, severity, sub_id="", channel="app", note=""):
    if not (area or "").strip():
        raise ValueError("Write the area / union / road name.")
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO network_reports (district, area, issue, severity, sub_id, channel, note, reported_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (district, area.strip()[:60], issue, int(severity), sub_id, channel, (note or "").strip(), now_str()))
        return cur.lastrowid


def list_reports():
    with db() as conn:
        return conn.execute("SELECT * FROM network_reports ORDER BY id DESC").fetchall()


def hotspots(limit=20):
    with db() as conn:
        return conn.execute(
            """SELECT district, area, COUNT(*) AS reports, ROUND(AVG(severity),1) AS avg_sev,
                      GROUP_CONCAT(DISTINCT issue) AS issues, COUNT(*)*AVG(severity) AS score,
                      MAX(reported_at) AS last_seen
               FROM network_reports GROUP BY district, LOWER(area) ORDER BY score DESC LIMIT ?""",
            (limit,)).fetchall()


def export_hotspots_csv(path):
    rows = hotspots(1000)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["District", "Area", "Reports", "Avg severity", "Issues", "Priority score", "Last report"])
        for r in rows:
            w.writerow([r["district"], r["area"], r["reports"], r["avg_sev"], r["issues"],
                        round(r["score"], 1), r["last_seen"]])
    return len(rows)


# ---------------------------------------------------------------------------
# Dashboard and Banglalink revenue model
# ---------------------------------------------------------------------------
def dashboard_stats(cfg=None):
    cfg = cfg or load_config()
    share = cfg["business"]["developer_share_pct"] / 100.0
    with db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        total = q("SELECT COALESCE(SUM(amount),0) FROM revenue_events WHERE status='success'")
        by = {k: q("SELECT COALESCE(SUM(amount),0) FROM revenue_events WHERE status='success' AND kind=?", k)
              for k in ("subscription", "premium", "ussd")}
        return {
            "active": q("SELECT COUNT(*) FROM subscribers WHERE status='active'"),
            "pending": q("SELECT COUNT(*) FROM subscribers WHERE status='pending'"),
            "unsub": q("SELECT COUNT(*) FROM subscribers WHERE status='unsubscribed'"),
            "revenue": total, "rev_sub": by["subscription"], "rev_premium": by["premium"], "rev_ussd": by["ussd"],
            "bl_share": total * (1 - share), "dev_share": total * share,
            "alerts": q("SELECT COUNT(*) FROM alerts"),
            "sms_sent": q("SELECT COALESCE(SUM(recipients),0) FROM alerts"),
            "reports": q("SELECT COUNT(*) FROM network_reports"),
            "ussd_sessions": q("SELECT COUNT(*) FROM ussd_sessions"),
        }


def project_revenue(cfg, months=6):
    """Six-month projection from the editable assumptions in cfg['business']."""
    b, p = cfg["business"], cfg["pricing"]
    subs = float(b["start_subscribers"])
    rows = []
    for m in range(1, months + 1):
        sub_rev = subs * p["subscription_per_day"] * 30 * b["charge_success_pct"] / 100
        premium_rev = subs * b["premium_buyers_pct"] / 100 * p["premium_report"]
        ussd_rev = subs * b["ussd_menus_per_user_month"] * p["ussd_per_menu"]
        gross = sub_rev + premium_rev + ussd_rev
        dev = gross * b["developer_share_pct"] / 100
        agent_cost = dev * b.get("agent_commission_pct", 0) / 100
        sponsor = b.get("sponsor_bdt_month", 0) if m >= 2 else 0
        rows.append({"month": m, "subscribers": int(subs), "subscription": sub_rev, "premium": premium_rev,
                     "ussd": ussd_rev, "gross": gross, "banglalink": gross - dev, "developer": dev,
                     "agents": agent_cost, "sponsor": sponsor, "developer_net": dev - agent_cost + sponsor})
        subs = subs * (1 + b["monthly_growth_pct"] / 100) * (1 - b["monthly_churn_pct"] / 100)
    return rows


def retention_value(cfg):
    """Yearly revenue Banglalink keeps if fixing reported hotspots reduces churn."""
    b = cfg["business"]
    kept = b["customers_in_hotspots"] * b["churn_reduction_pct"] / 100
    return {"customers_kept": kept, "yearly_bdt": kept * b["arpu_bdt"] * 12}


def export_business_csv(path, cfg):
    rows = project_revenue(cfg)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Month", "Subscribers", "Subscription BDT", "Premium BDT", "USSD BDT",
                    "Gross BDT", "Banglalink share BDT", "Developer share BDT"])
        for r in rows:
            w.writerow([r["month"], r["subscribers"], round(r["subscription"]), round(r["premium"]),
                        round(r["ussd"]), round(r["gross"]), round(r["banglalink"]), round(r["developer"])])
        rv = retention_value(cfg)
        w.writerow([])
        w.writerow(["Network-fix retention (yearly)", f"{rv['customers_kept']:.0f} customers kept",
                    f"{rv['yearly_bdt']:.0f} BDT"])
        w.writerow(["All figures are projections from the assumptions in config.json"])
    return len(rows)


def seed_demo_data():
    import random
    names = ["Rahim", "Karim", "Nusrat", "Sadia", "Tanvir", "Mitu", "Arif", "Lima", "Sohel", "Rupa"]
    for n in names:
        sub_id = "880" + random.choice(["19", "14"]) + f"{random.randint(10000000, 99999999)}"
        upsert_subscriber(sub_id, random.choice(DISTRICT_LIST), "active",
                          random.choice(["app", "ussd", "ussd", "sms"]), n)
    for d, a in [("Kurigram", "Chilmari char"), ("Sunamganj", "Tahirpur haor"), ("Bhola", "Char Fasson"),
                 ("Dhaka", "Mirpur 12"), ("Satkhira", "Shyamnagar"), ("Kurigram", "Chilmari char"),
                 ("Sunamganj", "Tahirpur haor"), ("Cox's Bazar", "Teknaf"), ("Kurigram", "Chilmari char")]:
        add_network_report(d, a, random.choice(ISSUES), random.randint(2, 5), channel=random.choice(["app", "ussd"]))
    log("app", "seed_demo_data", "demo subscribers and reports added")


# ---------------------------------------------------------------------------
# History, scans and activity (for the dashboard)
# ---------------------------------------------------------------------------
def _days(n):
    from datetime import timedelta
    today = date.today()
    return [(today - timedelta(days=i)) for i in range(n - 1, -1, -1)]


def revenue_by_day(n=14):
    out = []
    with db() as conn:
        for d in _days(n):
            v = conn.execute("SELECT COALESCE(SUM(amount),0) FROM revenue_events WHERE status='success' AND ts LIKE ?",
                             (d.isoformat() + "%",)).fetchone()[0]
            out.append((d.strftime("%d %b"), v))
    return out


def subscribers_by_day(n=14):
    out = []
    with db() as conn:
        for d in _days(n):
            v = conn.execute("SELECT COUNT(*) FROM subscribers WHERE status!='pending' AND created_at <= ?",
                             (d.isoformat() + " 23:59:59",)).fetchone()[0]
            out.append(v)
    return out


def month_revenue():
    with db() as conn:
        return conn.execute("SELECT COALESCE(SUM(amount),0) FROM revenue_events WHERE status='success' AND ts LIKE ?",
                            (date.today().strftime("%Y-%m") + "%",)).fetchone()[0]


def channel_split():
    with db() as conn:
        rows = conn.execute("SELECT channel, COUNT(*) n FROM subscribers WHERE status='active' GROUP BY channel").fetchall()
    return {r["channel"]: r["n"] for r in rows}


def reports_by_district():
    with db() as conn:
        rows = conn.execute("SELECT district, COUNT(*) n, AVG(severity) s FROM network_reports GROUP BY district").fetchall()
    return {r["district"]: (r["n"], r["s"]) for r in rows}


def alerted_today(district):
    with db() as conn:
        return conn.execute("SELECT COUNT(*) FROM alerts WHERE district=? AND sent_at LIKE ?",
                            (district, date.today().isoformat() + "%")).fetchone()[0] > 0


def list_alerts(n=20):
    with db() as conn:
        return conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def scan_all(progress=None):
    """Risk for every district (parallel). progress(done, total, district, result_or_error)."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    out = {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(district_risk, d): d for d in DISTRICT_LIST}
        for i, f in enumerate(as_completed(futs), 1):
            d = futs[f]
            try:
                w, risk = f.result()
                risk["now_temp"] = (w.get("current") or {}).get("temperature_2m")
                out[d] = risk
                res = risk
            except Exception as e:
                res = e
            if progress:
                progress(i, len(DISTRICT_LIST), d, res)
    return out


ACTIVITY_MAP = [
    ("sms/send", "send", "blue", "SMS sent"), ("otp/verify", "check", "green", "OTP verified"),
    ("otp/request", "shield", "teal", "OTP requested"), ("subscription", "users", "purple", "Subscription"),
    ("caas", "money", "orange", "Payment"), ("ussd", "phone", "teal", "USSD"),
    ("forecast", "cloud", "blue", "Forecast fetched"), ("flood", "drop", "blue", "River data"),
    ("billing", "bolt", "amber", "Billing run"), ("seed", "plus", "muted", "Demo data"),
    ("start", "server", "green", "Server"), ("error", "alert", "red", "Error"), ("auto-alert", "bell", "red", "Auto-alert"),
]


def activity(n=8):
    rows = recent_log(80)
    out = []
    for r in rows:
        act = (r["action"] or "").lower()
        for key, ic, col, title in ACTIVITY_MAP:
            if key in act:
                if r["source"] == "callback":
                    title = "Callback " + title.lower()
                det = re.sub(r"\s+", " ", r["detail"] or "")
                det = re.sub(r'"password": "\*\*\*",? ?', "", det)
                out.append({"icon": ic, "color": col, "title": title, "detail": det[:70], "ts": r["ts"], "id": r["id"]})
                break
        if len(out) >= n:
            break
    return out


def time_ago(ts):
    try:
        d = datetime.now() - datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return ""
    s = int(d.total_seconds())
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{s // 60}m ago"
    if s < 86400:
        return f"{s // 3600}h ago"
    return f"{s // 86400}d ago"


def seed_history(days=30):
    """Demo data with 30 days of history so the charts have something to show."""
    import random
    from datetime import timedelta
    names = ["Rahim", "Karim", "Nusrat", "Sadia", "Tanvir", "Mitu", "Arif", "Lima", "Sohel", "Rupa", "Jamal",
             "Shirin", "Babul", "Taslima", "Masud", "Popy", "Hasan", "Moni", "Kamrul", "Rina"]
    weights = {"Kurigram": 5, "Sunamganj": 5, "Gaibandha": 4, "Bhola": 4, "Satkhira": 3, "Cox's Bazar": 3,
               "Sylhet": 3, "Dhaka": 3, "Chattogram": 2}
    dlist = [d for d in DISTRICT_LIST for _ in range(weights.get(d, 1))]
    today = datetime.now()
    created = []
    with db() as conn:
        for k in range(90):
            day = int(days * (k / 90) ** 0.8)
            ts = (today - timedelta(days=days - day, hours=random.randint(0, 12))).strftime("%Y-%m-%d %H:%M:%S")
            sub_id = "880" + random.choice(["19", "14"]) + f"{random.randint(10000000, 99999999)}"
            status = "active" if random.random() > 0.1 else "unsubscribed"
            ch = random.choices(["ussd", "app", "sms"], [6, 3, 1])[0]
            conn.execute("INSERT OR IGNORE INTO subscribers (sub_id, name, district, status, channel, created_at, last_charged) "
                         "VALUES (?,?,?,?,?,?,?)", (sub_id, random.choice(names), random.choice(dlist), status, ch, ts,
                                                    date.today().isoformat()))
            created.append((ts, sub_id))
        price = load_config()["pricing"]
        for i in range(days, -1, -1):
            d = today - timedelta(days=i)
            dstr = d.strftime("%Y-%m-%d")
            base = [s for ts, s in created if ts[:10] <= dstr]
            for s in base:
                ok = random.random() < 0.75
                conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status, ref) VALUES (?,?,?,?,?,?)",
                             (dstr + " 06:00:00", "subscription", s, price["subscription_per_day"] if ok else 0,
                              "success" if ok else "failed", "demo"))
            for _ in range(random.randint(4, 10) + len(base) // 6):
                conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status, ref) VALUES (?,?,?,?,?,?)",
                             (dstr + f" {random.randint(8, 22):02d}:{random.randint(0, 59):02d}:00", "ussd",
                              random.choice(base) if base else "", price["ussd_per_menu"], "success", "demo"))
            for _ in range(random.randint(0, 2 + len(base) // 30)):
                conn.execute("INSERT INTO revenue_events (ts, kind, sub_id, amount, status, ref) VALUES (?,?,?,?,?,?)",
                             (dstr + " 12:00:00", "premium", random.choice(base) if base else "",
                              price["premium_report"], "success", "demo"))
        spots = [("Kurigram", "Chilmari char"), ("Kurigram", "Rowmari"), ("Sunamganj", "Tahirpur haor"),
                 ("Sunamganj", "Dharmapasha"), ("Bhola", "Char Fasson"), ("Bhola", "Monpura"), ("Satkhira", "Shyamnagar"),
                 ("Cox's Bazar", "Teknaf"), ("Gaibandha", "Fulchhari char"), ("Dhaka", "Mirpur 12"), ("Sylhet", "Companiganj")]
        for _ in range(46):
            d, a = random.choices(spots, [6, 3, 6, 3, 5, 2, 4, 3, 4, 2, 2])[0]
            ts = (today - timedelta(days=random.randint(0, days), hours=random.randint(0, 20))).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("INSERT INTO network_reports (district, area, issue, severity, sub_id, channel, note, reported_at) "
                         "VALUES (?,?,?,?,?,?,?,?)", (d, a, random.choice(ISSUES), random.choice([2, 3, 3, 4, 4, 5]), "",
                                                      random.choice(["ussd", "ussd", "app", "sms"]), "", ts))
        for d, lvl in [("Kurigram", "WARNING"), ("Sunamganj", "DANGER"), ("Bhola", "WATCH")]:
            ts = (today - timedelta(days=random.randint(1, 9))).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("INSERT INTO alerts (district, level, message, recipients, sent_at) VALUES (?,?,?,?,?)",
                         (d, lvl, f"{lvl} {d}: demo alert", random.randint(8, 20), ts))
        for k in range(25):
            ts = (today - timedelta(days=random.randint(0, days))).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("INSERT OR IGNORE INTO ussd_sessions (session_id, sub_id, state, data, menus, started_at, updated_at) "
                         "VALUES (?,?,?,?,?,?,?)", (f"demo{k}{random.randint(1000, 9999)}", "", "done", "{}",
                                                    random.randint(2, 5), ts, ts))
    for msg in [("mock", "otp/request", "8801912345678 -> code ******"), ("mock", "subscription/send", "8801411223344 action=1"),
                ("callback", "/ussd/receive", "session demo: *213*000#"), ("mock", "sms/send", "12 recipient(s): WARNING Kurigram"),
                ("mock", "caas/direct/debit", "8801977665544 5.00 BDT"), ("open-meteo", "forecast", "Kurigram 3d")]:
        log(*msg)
    log("app", "seed", "30 days of demo history added")
