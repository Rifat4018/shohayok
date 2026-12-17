"""
Shohayok Agent: one supervisor that plans, calls tools and writes a short SMS reply.

Engines (tried in order, automatically):
  1. LLM agent   - a real model with tool (function) calling: Gemini free tier and/or Groq free tier.
  2. Local agent - a deterministic multi-intent planner that runs the same tools without any API key.

Trust rules enforced in code, not only in the prompt:
  * Government facts come only from the verified knowledge base (gov_service_guide). If a message is
    about a government service and the model did not call that tool, the agent calls it and uses its text.
  * Weather comes only from the forecast tool (Open-Meteo); the agent never makes up a warning.
  * Opportunities always carry source and date; demo samples are labelled [SAMPLE].
  * When something required is missing (e.g. exam date) the agent asks instead of guessing.
  * Charging (mock test) only happens when the user explicitly asks, and still needs the payment OTP.
"""

import json
import re
import time
from datetime import date

from . import backend as be, career, kagoj, llm, personal, porashona

SYSTEM = """You are Shohayok, a helpful assistant for Banglalink users in Bangladesh, many on basic phones.
Today is {today}. The user is {who}. Their plan: {plan}.
Rules:
- Reply in the user's language (Bangla, Banglish or English). Plain text, no markdown, at most {n} characters.
- Use tools for facts. Weather ONLY from get_weather. Government procedures, fees and documents ONLY from
  gov_service_guide; if it returns found=false, say you have no verified guide and give the helpline 333.
- Never invent jobs, circulars, scholarships, fees, dates or warnings. Opportunities only from find_opportunities;
  mention the deadline and say items marked SAMPLE are demo data.
- If required information is missing (exam date, reminder time, district) ask ONE short question.
- For study questions you may explain in your own words; keep it short and correct; call explain_concept first.
- Medical, legal or money decisions: give general info and suggest a qualified person.
- Only call buy_mock_test if the user clearly asks to buy it.
- Several requests in one message: handle all of them, in one short combined reply."""

TOOLS = [
    {"name": "get_weather", "description": "3-day weather and flood/heat/rain risk for a Bangladesh district "
                                            "(live Open-Meteo data).",
     "parameters": {"type": "object", "properties": {
         "district": {"type": "string", "description": "District name, e.g. Sylhet, Rangpur, Dhaka"}},
         "required": ["district"]}},
    {"name": "gov_service_guide", "description": "Verified step-by-step guide for a Bangladesh government service "
                                                  "(NID correction, birth registration, land namjari, old-age "
                                                  "allowance, e-passport): steps, documents, official fee, portal.",
     "parameters": {"type": "object", "properties": {
         "query": {"type": "string", "description": "What the user needs, in their words"}}, "required": ["query"]}},
    {"name": "explain_concept", "description": "Look up a curated SSC/HSC explanation for a study question.",
     "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}},
    {"name": "quiz_question", "description": "Send the user one practice MCQ (they answer A/B/C/D by SMS).",
     "parameters": {"type": "object", "properties": {
         "subject": {"type": "string", "enum": personal.SUBJECTS}}}},
    {"name": "make_study_plan", "description": "Build a day-by-day study routine until the exam. Weak subjects get "
                                                "more time. Also schedules a daily 7pm study reminder.",
     "parameters": {"type": "object", "properties": {
         "exam_date": {"type": "string", "description": "YYYY-MM-DD"},
         "weak_subjects": {"type": "array", "items": {"type": "string", "enum": personal.SUBJECTS}},
         "hours_per_day": {"type": "integer"}}, "required": ["exam_date"]}},
    {"name": "set_reminder", "description": "Schedule an SMS reminder for the user.",
     "parameters": {"type": "object", "properties": {
         "text": {"type": "string"},
         "when": {"type": "string", "description": "YYYY-MM-DD HH:MM in Bangladesh time"}},
         "required": ["text", "when"]}},
    {"name": "find_opportunities", "description": "Search jobs, internships, scholarships, admissions and trainings "
                                                   "added by the operator, each with source and deadline.",
     "parameters": {"type": "object", "properties": {
         "query": {"type": "string"},
         "kind": {"type": "string", "enum": career.KINDS}}}},
    {"name": "report_network_problem", "description": "Send a network complaint (no signal, call drop, slow "
                                                       "internet) to Banglalink's fix list.",
     "parameters": {"type": "object", "properties": {
         "area": {"type": "string"}, "issue": {"type": "string", "enum": be.ISSUES}}, "required": ["area"]}},
    {"name": "my_account", "description": "The user's plan, quiz points, streak and upcoming reminders.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "buy_mock_test", "description": "Start buying a full mock test (charged to mobile balance after a "
                                              "payment OTP). Only when the user explicitly asks to buy.",
     "parameters": {"type": "object", "properties": {}}},
]

PROVENANCE = {"get_weather": "live", "gov_service_guide": "verified", "explain_concept": "offline-kb",
              "quiz_question": "local", "make_study_plan": "local", "set_reminder": "local",
              "find_opportunities": "sourced", "report_network_problem": "local", "my_account": "local",
              "buy_mock_test": "applink"}


# ---------------------------------------------------------------------------
# Plans (freemium)
# ---------------------------------------------------------------------------
def plan_of(sub_id):
    s = be.get_subscriber(sub_id)
    return "Shohayok Pass" if s and s["status"] == "active" else "Free"


def llm_used_today(sub_id):
    with be.db() as conn:
        return conn.execute("SELECT COUNT(*) FROM agent_runs WHERE sub_id=? AND engine='llm' AND ts LIKE ?",
                            (sub_id, date.today().isoformat() + "%")).fetchone()[0]


def llm_quota(sub_id, cfg):
    from . import rewards
    a = cfg.get("ai", {})
    base = a.get("daily_limit_per_user", 10) if plan_of(sub_id) != "Free" else a.get("free_daily_limit", 3)
    return base + rewards.ai_bonus_today(sub_id)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
class Ctx:
    def __init__(self, sub_id, provider, cfg, channel):
        self.sub_id, self.provider, self.cfg, self.channel = sub_id, provider, cfg, channel
        self.steps = []


def _district(name, ctx):
    d = be.match_district(name or "")
    if not d:
        s = be.get_subscriber(ctx.sub_id)
        d = s["district"] if s and not name else None
    return d


def t_get_weather(ctx, district=""):
    d = _district(district, ctx)
    if not d:
        return {"ok": False, "ask": "Which district? (e.g. Sylhet, Rangpur, Khulna)",
                "known_districts": be.DISTRICT_LIST}
    try:
        w, risk = be.district_risk(d)
    except Exception as e:
        return {"ok": False, "error": f"weather service unreachable: {str(e)[:80]}"}
    day = w.get("daily", {})
    days = [{"date": t, "rain_mm": day["precipitation_sum"][i], "tmax_c": day["temperature_2m_max"][i],
             "wind_kmh": day["wind_speed_10m_max"][i]} for i, t in enumerate(day.get("time", [])[:3])]
    return {"ok": True, "district": d, "level": risk["level"], "reasons": risk["reasons_en"], "days": days,
            "sms_text": be.build_alert_text(d, risk).split("\n-Shohayok")[0], "source": "Open-Meteo (live)"}


def t_gov_service_guide(ctx, query=""):
    s = kagoj.get((query or "").lower().strip()) or kagoj.match((query or "").lower())
    if not s:
        return {"found": False, "helpline": kagoj.data().get("general_helpline", "333"),
                "available": [x["name"] for x in kagoj.services()]}
    kagoj.record_request(ctx.sub_id, s["id"], ctx.channel)
    return {"found": True, "id": s["id"], "name": s["name"], "steps": s["steps"], "documents": s["documents"],
            "fee": s["fee"], "fee_verified": bool(s.get("verified")), "portal": s["portal"],
            "helpline": s["helpline"], "source": s["source"], "last_checked": s["last_checked"],
            "sms_text": kagoj.sms_guide(s),
            "short_text": f"{s['name']}: {s['summary']} Send {s['id'].upper()} for full steps. "
                          f"(verified, checked {s['last_checked']})"}


def t_explain_concept(ctx, question=""):
    from . import brain
    ans, q = brain.offline_answer(question)
    if not ans:
        return {"found": False}
    return {"found": True, "answer": ans, "topic": q.get("subject")}


def t_quiz_question(ctx, subject=None):
    porashona.ensure(ctx.sub_id)
    qs = porashona.pick_questions(ctx.sub_id, 10)
    q = next((x for x in qs if not subject or x["subject"] == subject), qs[0])
    porashona.set_pending(ctx.sub_id, q["id"])
    return {"ok": True, "sms_text": porashona.format_question(q) + "\nReply A, B, C or D.", "qid": q["id"]}


def t_make_study_plan(ctx, exam_date="", weak_subjects=None, hours_per_day=3):
    d = personal.parse_exam_date(exam_date or "")
    if not d:
        return {"ok": False, "ask": "When is your exam? (e.g. 2027-02-01, '15 Jan' or '20 din por')"}
    try:
        p = personal.study_plan(d, weak_subjects or [], hours_per_day=int(hours_per_day or 3), sub_id=ctx.sub_id)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    pass_user = plan_of(ctx.sub_id) != "Free"
    shown = 5 if pass_user else 3
    if pass_user:
        rid, due = personal.add_reminder(ctx.sub_id, f"Study time: {p['plan'][min(1, len(p['plan'])-1)]['task']}",
                                         "tomorrow 7pm", origin="agent")
        p["reminder"] = due
    p["sms_text"] = personal.plan_sms(p, first=shown) + ("" if pass_user else
                                                          "\nFull plan + daily reminders: send REG (Shohayok Pass).")
    p["plan"] = p["plan"][:7]
    return {"ok": True, **p}


def t_set_reminder(ctx, text="", when=""):
    if not text:
        return {"ok": False, "ask": "What should I remind you about?"}
    if not when:
        return {"ok": False, "ask": "When should I remind you? (e.g. 'kal sokal 7ta')"}
    try:
        rid, due = personal.add_reminder(ctx.sub_id, text, when, origin="agent")
    except ValueError as e:
        return {"ok": False, "ask": str(e)}
    return {"ok": True, "id": rid, "due": due, "sms_text": f"Reminder set for {due}: {text}"}


def t_find_opportunities(ctx, query="", kind=None):
    rows = career.search(query, kind)
    if kind:
        career.follow(ctx.sub_id, kind)
    items = [career.to_dict(r) for r in rows]
    return {"ok": True, "count": len(items), "items": items,
            "note": "Items marked sample=true are demo data, not real circulars.",
            "sms_text": "\n".join(career.sms_line(r) for r in rows[:3]) or "No open items right now."}


def t_report_network_problem(ctx, area="", issue="Weak signal"):
    d = _district(area, ctx) or "Dhaka"
    issue = issue if issue in be.ISSUES else "Weak signal"
    rid = be.add_network_report(d, (area or "unknown")[:40], issue, 3, ctx.sub_id, ctx.channel)
    return {"ok": True, "report_id": rid, "district": d,
            "sms_text": f"Network report #{rid} ({issue}, {area or d}) sent to Banglalink."}


def t_my_account(ctx):
    s = porashona.ensure(ctx.sub_id)
    rem = [dict(text=r["text"], due=r["due"]) for r in personal.reminders(ctx.sub_id, "pending", 3)]
    plan = plan_of(ctx.sub_id)
    from . import rewards
    rank, n = rewards.week_rank(ctx.sub_id)
    return {"plan": plan, "points": s["points"], "streak": s["streak"], "reminders": rem,
            "coins": rewards.balance(ctx.sub_id), "challenge_rank_this_week": rank, "players_this_week": n,
            "ai_answers_left_today": max(0, llm_quota(ctx.sub_id, ctx.cfg) - llm_used_today(ctx.sub_id)),
            "sms_text": f"Plan: {plan}. Coins {rewards.balance(ctx.sub_id)}, streak {s['streak']}."
                        + (f" Challenge rank #{rank}/{n}." if rank else " Send PLAY for the Prize Challenge.")
                        + (f" Next reminder {rem[0]['due']}." if rem else "")}


def t_buy_mock_test(ctx):
    price = ctx.cfg["pricing"]["premium_report"]
    trx, info = be.start_premium(ctx.sub_id, "", ctx.provider, price, product="mock_test")
    extra = f" (demo OTP {info['debug_code']})" if info.get("debug_code") else ""
    return {"ok": True, "trx": trx, "price_bdt": price,
            "sms_text": f"Payment OTP sent for the Tk{price:g} mock test. Reply OTP <code> to confirm.{extra}"}


IMPL = {"get_weather": t_get_weather, "gov_service_guide": t_gov_service_guide, "explain_concept": t_explain_concept,
        "quiz_question": t_quiz_question, "make_study_plan": t_make_study_plan, "set_reminder": t_set_reminder,
        "find_opportunities": t_find_opportunities, "report_network_problem": t_report_network_problem,
        "my_account": t_my_account, "buy_mock_test": t_buy_mock_test}


def call_tool(ctx, name, args):
    t0 = time.time()
    fn = IMPL.get(name)
    if not fn:
        result = {"ok": False, "error": f"unknown tool {name}"}
    else:
        try:
            clean = {k: v for k, v in (args or {}).items() if k in fn.__code__.co_varnames}
            result = fn(ctx, **clean)
        except Exception as e:                     # a tool must never crash the agent
            result = {"ok": False, "error": str(e)[:120]}
    prov = PROVENANCE.get(name, "local")
    if name == "find_opportunities" and any(i.get("sample") for i in result.get("items", [])):
        prov = "sample"
    ctx.steps.append({"tool": name, "args": args or {}, "result": result, "provenance": prov,
                      "ms": int((time.time() - t0) * 1000)})
    return result


# ---------------------------------------------------------------------------
# Intent detection (used by the router and the local planner)
# ---------------------------------------------------------------------------
WX = ("weather", "brishti", "bristi", "bonna", "flood", "jhor", "storm", "gorom", "aboha", "rain", "আবহাওয়া",
      "বন্যা", "বৃষ্টি", "ঝড়", "heat", "cyclone", "toofan")
PLAN = ("routine", "rutin", "study plan", "plan banao", "plan baniye", "schedule", "porar plan", "রুটিন")
EXAM = ("exam", "porikkha", "pariksha", "পরীক্ষা", "test")
REMIND = ("remind", "reminder", "mone koriye", "mone koraye", "alarm", "মনে করিয়ে")
JOB = ("job", "chakri", "chakuri", "চাকরি", "scholarship", "britti", "বৃত্তি", "internship", "admission",
       "vorti", "training", "circular", "career")
NET = ("net nai", "network nai", "signal nai", "net nei", "network nei", "signal nei", "call drop", "slow net",
       "নেটওয়ার্ক নাই", "নেট নাই")
ACCOUNT = ("my plan", "amar plan", "account", "balance koto", "amar point")
BUY = ("mock kinbo", "buy mock", "mock test kinte", "mock chai")


def detect_intents(text):
    low = (text or "").lower()
    found = []
    if any(w in low for w in WX):
        found.append("weather")
    if any(w in low for w in PLAN) or (any(w in low for w in EXAM) and personal.parse_exam_date(low)):
        found.append("study_plan")
    if any(w in low for w in REMIND):
        found.append("reminder")
    if kagoj.match(low):
        found.append("gov")
    if any(w in low for w in JOB):
        found.append("career")
    if any(w in low for w in NET):
        found.append("network")
    if any(w in low for w in ACCOUNT):
        found.append("account")
    if any(w in low for w in BUY):
        found.append("buy_mock")
    return found


def needs_agent(text):
    """New-capability or multi-request messages go to the agent instead of a single keyword route."""
    it = detect_intents(text)
    return len(it) >= 2 or bool(set(it) & {"study_plan", "reminder", "career", "account", "buy_mock"})


# ---------------------------------------------------------------------------
# Local planner (no API key needed)
# ---------------------------------------------------------------------------
def _kind(low):
    for k, words in (("scholarship", ("scholarship", "britti", "বৃত্তি")), ("internship", ("internship",)),
                     ("admission", ("admission", "vorti")), ("training", ("training",)),
                     ("job", ("job", "chakri", "chakuri", "চাকরি", "circular"))):
        if any(w in low for w in words):
            return k
    return None


def local_plan(text, ctx):
    low = text.lower()
    intents = detect_intents(text)
    parts, asks = [], []

    def add(res):
        if res.get("ask"):
            asks.append(res["ask"])
        elif len(intents) > 1 and res.get("short_text"):
            parts.append(res["short_text"])
        elif res.get("sms_text"):
            parts.append(res["sms_text"])
        elif res.get("error"):
            parts.append("Sorry: " + res["error"])

    order = ["weather", "network", "reminder", "account", "buy_mock", "study_plan", "career", "gov"]
    for it in sorted(intents, key=order.index):
        if it == "study_plan":
            d = personal.parse_exam_date(low)
            add(call_tool(ctx, "make_study_plan", {"exam_date": d.isoformat() if d else "",
                                                   "weak_subjects": personal.find_subjects(low)}))
        elif it == "weather":
            add(call_tool(ctx, "get_weather", {"district": be.match_district(low) or ""}))
        elif it == "reminder" and "study_plan" not in intents:
            what = re.sub(r"(?i)\b(remind\w*|me|set|koro|korben|dio|dao|mone|koriye|koraye|alarm|please|plz)\b", "", text)
            what = re.sub(r"(?i)\b(tomorrow|kal|today|aj|sokal|bikal|sondha|rat|\d{1,2}(:\d{2})?\s*(am|pm|ta)?)\b",
                          "", what).strip(" ,.-") or "Your reminder"
            when = personal.parse_when(low)
            add(call_tool(ctx, "set_reminder", {"text": what[:80], "when": when.strftime("%Y-%m-%d %H:%M")
                                                if when else ""}))
        elif it == "gov":
            add(call_tool(ctx, "gov_service_guide", {"query": low}))
        elif it == "career":
            add(call_tool(ctx, "find_opportunities", {"query": low, "kind": _kind(low)}))
        elif it == "network":
            area = re.sub(r"(?i)\b(net|network|signal|nai|nei|call drop|slow|problem|somossa)\b", " ", text).strip(" ,.-")
            add(call_tool(ctx, "report_network_problem", {"area": area or "", "issue": "Call drop" if "drop" in low
                                                          else "Slow internet" if "slow" in low else "Weak signal"}))
        elif it == "account":
            add(call_tool(ctx, "my_account", {}))
        elif it == "buy_mock":
            add(call_tool(ctx, "buy_mock_test", {}))
    if not intents:
        res = call_tool(ctx, "explain_concept", {"question": text})
        if res.get("found"):
            parts.append(res["answer"])
        else:
            asks.append("I could not find that in my offline notes. Please add a keyword (e.g. 'photosynthesis "
                        "kothay hoy') or send QUIZ / HELP.")
    reply = "\n".join(parts + asks)
    return reply, intents


# ---------------------------------------------------------------------------
# LLM agent
# ---------------------------------------------------------------------------
def _history(sub_id, n=4):
    try:
        with be.db() as conn:
            rows = conn.execute("SELECT direction, text FROM inbox WHERE sub_id=? ORDER BY id DESC LIMIT ?",
                                (sub_id, n + 1)).fetchall()[1:]
    except Exception:
        return []
    msgs = []
    for r in reversed(rows):
        role = "user" if r["direction"] == "in" else "assistant"
        if msgs and msgs[-1]["role"] == role:
            continue
        msgs.append({"role": role, "text": r["text"][:300]})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    while msgs and msgs[-1]["role"] != "assistant":
        msgs.pop()
    return msgs


def llm_agent(text, ctx, chain, cfg):
    a = cfg.get("ai", {})
    s = be.get_subscriber(ctx.sub_id)
    system = SYSTEM.format(today=date.today().isoformat(), n=a.get("max_chars", 480), plan=plan_of(ctx.sub_id),
                           who=f"a Banglalink user in {s['district']}" if s else "a Banglalink user")
    errors = []
    for provider, key, model, base in chain:
        msgs = _history(ctx.sub_id) + [{"role": "user", "text": text}]
        ctx.steps = []
        tokens = 0
        try:
            for _ in range(a.get("max_steps", 5)):
                res = llm.chat(provider, key, model, system, msgs, TOOLS, base_url=base)
                tokens += res.get("tokens") or 0
                if not res["tool_calls"]:
                    if not res["text"]:
                        raise llm.LLMError("empty reply")
                    return res["text"], {"provider": provider, "model": model, "tokens": tokens, "errors": errors}
                msgs.append({"role": "assistant", "text": res["text"], "tool_calls": res["tool_calls"],
                             "raw": res["raw"], "provider": res["provider"]})
                for c in res["tool_calls"]:
                    out = call_tool(ctx, c["name"], c["args"])
                    out = {k: v for k, v in out.items() if k != "sms_text"} if c["name"] != "gov_service_guide" else out
                    msgs.append({"role": "tool", "id": c["id"], "name": c["name"], "result": out})
            raise llm.LLMError("too many tool rounds")
        except Exception as e:
            errors.append(f"{provider}:{model}: {llm.friendly(e)}")
            be.log("ai", "fallback", errors[-1])
    return None, {"errors": errors}


# ---------------------------------------------------------------------------
def _clean(text, n):
    text = re.sub(r"[*#`_]+", "", text or "").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def run(sub_id, text, provider, cfg=None, channel="sms"):
    """Returns dict(reply, engine, model, steps, provenance, ms, tokens, intents, errors)."""
    cfg = cfg or be.load_config()
    t0 = time.time()
    ctx = Ctx(sub_id, provider, cfg, channel)
    intents = detect_intents(text)
    chain = llm.configured_chain(cfg)
    engine, model, tokens, errors, reply = "local", "planner", 0, [], None
    if chain:
        if llm_used_today(sub_id) < llm_quota(sub_id, cfg):
            reply, info = llm_agent(text, ctx, chain, cfg)
            errors = info.get("errors", [])
            if reply:
                engine, model, tokens = "llm", f"{info['provider']}:{info['model']}", info["tokens"]
        else:
            errors.append(f"daily AI limit reached for the {plan_of(sub_id)} plan")
    if reply is None:
        ctx.steps = []
        reply, intents = local_plan(text, ctx)

    # Trust guard: government answers must come from the verified knowledge base.
    if "gov" in intents and not any(s["tool"] == "gov_service_guide" and s["result"].get("found")
                                    for s in ctx.steps):
        g = call_tool(ctx, "gov_service_guide", {"query": text})
        if g.get("found"):
            reply = (g["short_text"] + "\n" + reply) if reply else g["sms_text"]
            ctx.steps[-1]["guard"] = True
    if engine == "llm":
        gov = next((s["result"] for s in ctx.steps if s["tool"] == "gov_service_guide" and s["result"].get("found")),
                   None)
        if gov and gov["fee"] not in reply:                # model paraphrased the fee away: append the verified one
            reply += f"\nVerified fee: {gov['fee']} ({gov['portal']})"

    prov = sorted({s["provenance"] for s in ctx.steps} | ({"ai"} if engine == "llm" else set()))
    reply = _clean(reply, cfg.get("ai", {}).get("max_chars", 480) + 220)
    ms = int((time.time() - t0) * 1000)
    with be.db() as conn:
        conn.execute("INSERT INTO agent_runs (sub_id, text, engine, model, tools, reply, ms, tokens, ts) "
                     "VALUES (?,?,?,?,?,?,?,?,?)",
                     (sub_id, text[:300], engine, model, json.dumps([s["tool"] for s in ctx.steps]), reply, ms, tokens,
                      be.now_str()))
    return {"reply": reply, "engine": engine, "model": model, "steps": ctx.steps, "provenance": prov, "ms": ms,
            "tokens": tokens, "intents": intents, "errors": errors}


def recent_runs(n=30):
    with be.db() as conn:
        return conn.execute("SELECT * FROM agent_runs ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def stats():
    today = date.today().isoformat() + "%"
    with be.db() as conn:
        q = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        return {"runs_today": q("SELECT COUNT(*) FROM agent_runs WHERE ts LIKE ?", today),
                "llm_today": q("SELECT COUNT(*) FROM agent_runs WHERE engine='llm' AND ts LIKE ?", today),
                "avg_ms": int(q("SELECT COALESCE(AVG(ms),0) FROM agent_runs") or 0),
                "tool_calls": q("SELECT COALESCE(SUM(LENGTH(tools)-LENGTH(REPLACE(tools, ',', ''))+"
                                "(tools!='[]')),0) FROM agent_runs")}
