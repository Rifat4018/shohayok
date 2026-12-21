"""
Shohayok Brain: one SMS number that understands Bangla, Banglish and English
and routes every message to the right service.

    message ──► normalise ──► intent rules ──► action ──► reply (+ trace for the console)

Answer sources, in order of trust:
    "content"     verified JSON (government guides, quiz bank)   ← government facts ONLY come from here
    "rules"       deterministic actions (subscribe, quiz, score, reports)
    "offline-kb"  best match from the quiz explanations (no internet, no cost)
    "ai"          optional LLM (Gemini or any OpenAI-compatible API) for student doubts only,
                  capped per user per day so cost stays below subscription revenue
"""

import json
import re
import urllib.error
import urllib.request
from datetime import date

from . import agent, agents, backend as be, kagoj, porashona, rewards

HELP = ("Shohayok: ask anything in Bangla/Banglish. QUIZ = practice, 'exam 20 din por routine' = study plan, "
        "NID/JONMO/NAMJARI = govt help, WX <district> = weather, JOBS = opportunities, 'kal 7ta remind' = reminder, "
        "NET <area> = network problem, REG = Pass Tk2/day, STOP = stop")

BANGLISH = {   # Banglish/Bangla study words -> English terms used in the quiz bank
    "bol": "force", "shokti": "energy power", "kaj": "work", "gotibeg": "velocity", "tvoron": "acceleration",
    "alo": "light", "shobdo": "sound", "rodh": "resistance", "kosh": "cell", "kosher": "cell",
    "shaloksongshleshon": "photosynthesis", "salok": "photosynthesis", "hridpindo": "heart", "rokto": "blood",
    "lohito": "red blood haemoglobin", "lobon": "salt", "pani": "water", "jong": "rust iron", "ostro": "lens",
    "trivuj": "triangle angles", "britto": "circle area", "borgomul": "square root", "lsagu": "lcm",
    "binary": "binary", "golpo": "", "bhasha": "language", "shadhinota": "independence", "bijoy": "victory",
    "ভর": "mass", "বল": "force", "আলো": "light", "কোষ": "cell", "হৃৎপিণ্ড": "heart", "সালোকসংশ্লেষণ": "photosynthesis",
}
STOP_WORDS = set("ki keno kivabe ke koto er ar o the a an is are of to in what why how which who when".split())


def normalise(text):
    t = (text or "").strip()
    t = re.sub(r"\s+", " ", t)
    return t


def segments(text):
    unicode = any(ord(c) > 127 for c in text)
    per = 67 if unicode else 153
    single = 70 if unicode else 160
    return 1 if len(text) <= single else -(-len(text) // per)


# ---------------------------------------------------------------------------
# AI
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = ("You are Shohayok, a patient tutor for Bangladeshi SSC/HSC students who reach you by SMS on "
                 "basic phones. Answer in the student's language (Bangla, Banglish or English), in at most {n} "
                 "characters, plain text, no markdown. Explain simply, give the formula or key fact. If the question "
                 "is about government services, law, medicine or money, say: 'Please ask a trusted official or doctor.'")


def ai_available(cfg):
    from . import llm
    return bool(llm.configured_chain(cfg))


def ai_used_today(sub_id):
    from . import agent
    return agent.llm_used_today(sub_id)


def ai_answer(question, cfg):
    """Single test call to the first configured model (used by the AI settings 'Test' button)."""
    from . import llm
    provider, key, model, base = llm.configured_chain(cfg)[0]
    res = llm.chat(provider, key, model, SYSTEM_PROMPT.format(n=cfg["ai"].get("max_chars", 480)),
                   [{"role": "user", "text": question}], None, base_url=base, max_tokens=200)
    return f"{provider}:{model} ({res['ms']} ms): " + re.sub(r"[*#`_]+", "", res["text"]).strip()


_FAQ = None


def faq():
    global _FAQ
    if _FAQ is None:
        import os
        with open(os.path.join(be.CONTENT_DIR, "study_faq.json"), encoding="utf-8") as f:
            _FAQ = json.load(f)["faq"]
    return _FAQ


def offline_answer(question):
    """Curated FAQ first, then the best-matching quiz explanation (no internet, no key)."""
    low = question.lower()
    best, score = None, 0
    for item in faq():
        sc = sum(len(k) for k in item["keywords"] if k in low)
        if sc > score:
            best, score = item, sc
    if best and score >= 3:
        return best["answer"], {"id": "FAQ", "subject": "Concept"}
    words =re.findall(r"[\wঀ-৿]+", question.lower())
    terms = []
    for w in words:
        terms += BANGLISH.get(w, w).split()
    terms = [t for t in terms if t not in STOP_WORDS and len(t) > 1]
    best, score = None, 0
    for q in porashona.bank():
        hay = (q["question"] + " " + q["explanation"] + " " + " ".join(q["options"]) + " " + q["subject"]).lower()
        sc = sum(2 if len(t) > 4 else 1 for t in terms if t in hay)
        if sc > score:
            best, score = q, sc
    if best and score >= 2:
        return best["explanation"], best
    return None, None


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
NET_WORDS = ("net nai", "network nai", "signal nai", "net nei", "network nei", "signal nei", "call drop",
             "নেটওয়ার্ক নাই", "নেট নাই", "নেটওয়ার্ক নেই")
WX_WORDS = ("weather", "wx", "brishti", "bristi", "bonna", "flood", "jhor", "storm", "gorom", "aboha", "আবহাওয়া",
            "বন্যা", "বৃষ্টি", "ঝড়")
STUDY_WORDS = ("ki", "keno", "kivabe", "formula", "define", "what", "why", "how", "?", "ব্যাখ্যা", "কী", "কেন")


class Result(dict):
    pass


def _agent_result(sub_id, msg, provider, cfg, channel, trace):
    from . import agent
    out = agent.run(sub_id, msg, provider, cfg, channel)
    for e in out["errors"]:
        trace.append(f"AI fallback: {e}")
    trace.append(f"Agent engine: {out['engine']} ({out['model']}), intents {out['intents'] or ['open question']}")
    for st in out["steps"]:
        trace.append(f"  tool {st['tool']}({json.dumps(st['args'], ensure_ascii=False)[:70]}) → "
                     f"{st['provenance']}{' [guard]' if st.get('guard') else ''}, {st['ms']} ms")
    trace.append(f"Provenance: {', '.join(out['provenance']) or 'none'} · {out['ms']} ms")
    src = "ai-agent" if out["engine"] == "llm" else ("offline-kb" if out["provenance"] == ["offline-kb"] else "local-agent")
    return {"intent": "agent", "reply": out["reply"], "source": src, "confidence": 0.85 if out["steps"] else 0.4,
            "entities": {"intents": out["intents"], "tools": [s["tool"] for s in out["steps"]],
                         "provenance": out["provenance"], "engine": out["engine"], "model": out["model"]},
            "agent": out}


def strip_keyword(msg, cfg):
    """Customers send '<KEYWORD> PLAY' to the shared short code; Applink may pass the keyword on. Remove it."""
    kws = [k.strip().lower() for k in str(cfg.get("applink", {}).get("sms_keyword", "")).split(",") if k.strip()]
    low = msg.lower()
    for kw in kws:
        if low == kw:
            return "help"
        if low.startswith(kw + " "):
            return msg[len(kw) + 1:].strip()
    return msg


def handle(sub_id, text, provider, channel="sms", cfg=None, send=True):
    """Route one incoming message. Returns Result(reply, intent, source, confidence, entities, trace)."""
    cfg = cfg or be.load_config()
    msg = strip_keyword(normalise(text), cfg)
    low = msg.lower()
    words = low.split()
    first = words[0] if words else ""
    trace = [f"Received from {be.pretty(sub_id)} via {channel.upper()}: \"{msg[:60]}\""]
    r = Result(intent="help", source="rules", confidence=0.5, entities={}, reply=HELP)
    log_in(sub_id, msg)

    def done(intent, reply, source="rules", conf=0.95, **ent):  # noqa
        r.update(intent=intent, reply=reply, source=source, confidence=conf, entities=ent)

    try:
        pend = porashona.pending(sub_id)
        choice = porashona.parse_choice(msg)
        if pend and choice is not None and rewards.active(sub_id):
            trace.append(f"Prize Challenge in progress; '{msg}' answers question {pend}")
            txt, fin = rewards.answer(sub_id, choice, channel, c=cfg)
            trace.append("Challenge finished: score, streak bonus and coins saved" if fin else "Next challenge question")
            done("challenge_answer", txt, qid=pend, finished=fin)
        elif pend and choice is not None:
            trace.append(f"Student has an open question {pend}; '{msg}' is an answer")
            res = porashona.answer(sub_id, pend, choice, channel)
            trace.append(f"Graded: {'correct' if res['correct'] else 'wrong'}, +{res['points_added']} points")
            done("quiz_answer", porashona.feedback_text(res) + " Reply QUIZ for the next one.", qid=pend)
        elif first in ("stop", "unsub", "unreg") or "বন্ধ" in low or low in ("bondho", "bondho koro"):
            trace.append("Keyword STOP → Applink /subscription/send action 0")
            be.unsubscribe(sub_id, provider)
            done("unsubscribe", "Shohayok: service stopped. You will not be charged. Send REG to start again.")
        elif first in ("reg", "start", "sub", "chalu") or "চালু" in low:
            district = be.match_district(" ".join(words[1:])) or (be.get_subscriber(sub_id) or {"district": "Dhaka"})["district"]
            trace.append(f"Keyword REG, district = {district} → Applink /subscription/send action 1")
            be.subscribe_direct(sub_id, district, channel, provider)
            porashona.ensure(sub_id)
            done("subscribe", f"Shohayok Pass active ({district}), Tk{cfg['pricing']['subscription_per_day']:g}/day: "
                              f"quizzes, study help, govt guides, alerts. STOP to end.", district=district)
        elif first in ("join",) and len(words) > 1:
            code = agents.refer(words[1], sub_id)
            trace.append(f"Referral code {code} attached → Gram Shohayok commission")
            be.subscribe_direct(sub_id, (be.get_subscriber(sub_id) or {"district": "Dhaka"})["district"], channel, provider)
            done("join_agent", f"Welcome! Your Gram Shohayok agent {code} helped you join. Shohayok Pass is active. "
                               "Send QUIZ or HELP.", code=code)
        elif first in ("agent", "shohayok") and ("agent" in low or "hobo" in low):
            s = be.get_subscriber(sub_id)
            code = agents.register(sub_id, " ".join(words[1:])[:30] or "Agent", s["district"] if s else "Dhaka")
            trace.append(f"New Gram Shohayok agent {code}")
            done("agent_register", f"You are now Gram Shohayok agent {code}. Ask neighbours to send JOIN {code} to "
                                   f"this number. You earn {cfg['business']['agent_commission_pct']:g}% of their fees.",
                 code=code)
        elif first in ("play", "challenge", "khelbo", "khela", "prize") or low in ("খেলবো", "খেলা"):
            trace.append("Prize Challenge: today's 5 questions (same for everyone), coins + weekly prizes")
            done("challenge", rewards.start(sub_id, c=cfg), source="content")
        elif first in ("coins", "coin", "wallet"):
            r_ = rewards.cfg(cfg)
            done("coins", f"Shohayok coins: {rewards.balance(sub_id)}. Redeem: REDEEM MOCK ({r_['redeem']['mock']}) "
                          f"or REDEEM AI ({r_['redeem']['ai']}). Earn more: send PLAY daily.")
        elif first == "redeem":
            trace.append("Coin redemption (perks Shohayok controls: mock test, AI answers)")
            done("redeem", rewards.redeem(sub_id, words[1] if len(words) > 1 else "", cfg))
        elif first in ("top", "leaderboard"):
            rows = rewards.leaderboard(limit=5)
            pool = rewards.prize_pool(c=cfg)
            lines = [f"{i}. {(r_['name'] or be.pretty(r_['sub_id'])[-4:])} {r_['score']}" for i, r_ in enumerate(rows, 1)]
            rank, n = rewards.week_rank(sub_id)
            done("leaderboard", f"Top this week (pool Tk{pool['pool']:g}):\n" + "\n".join(lines or ["No players yet"])
                 + (f"\nYou: #{rank} of {n}" if rank else "\nSend PLAY to join."))
        elif first in ("quiz", "kuiz", "mcq", "practice") or "কুইজ" in low:
            porashona.ensure(sub_id)
            q = porashona.pick_questions(sub_id, 1)[0]
            porashona.set_pending(sub_id, q["id"])
            trace.append(f"Quiz request → picked unseen question {q['id']} ({q['subject']})")
            done("quiz", porashona.format_question(q) + "\nReply A, B, C or D.", source="content", qid=q["id"])
        elif first in ("score", "rank", "result", "point", "points"):
            s = porashona.ensure(sub_id)
            rank, total = porashona.rank_of(sub_id)
            trace.append("Score request → weekly leaderboard")
            done("score", f"Shohayok: {s['points']} points, streak {s['streak']} day(s)" +
                 (f", rank {rank} of {total} this week." if rank else ". Send QUIZ to get on the leaderboard."))
        elif first in ("parent", "baba", "ma", "abbu", "ammu") and re.search(r"\d{10}", low):
            p = porashona.set_parent(sub_id, words[1])
            trace.append(f"Parent number saved {be.pretty(p)}; weekly report every Friday")
            done("parent", f"Saved. Every Friday {be.pretty(p)} gets a progress report.", parent=p)
        elif first in ("class", "ssc", "hsc") and len(words) <= 2:
            cls = "HSC" if "hsc" in low else "SSC"
            porashona.register(sub_id, cls=cls)
            done("class", f"Class set to {cls}. Send QUIZ to practise.", cls=cls)
        elif first in ("mock", "mocktest", "exam"):
            price = cfg["pricing"]["premium_report"]
            trx, info = be.start_premium(sub_id, "", provider, price, product="mock_test")
            trace.append(f"Mock test → Applink CaaS /caas/direct/debit Tk{price:g}, payment OTP sent (trx {trx})")
            extra = f" (demo OTP {info['debug_code']})" if info.get("debug_code") else ""
            done("mock_buy", f"A payment OTP was sent for the Tk{price:g} mock test. Reply OTP <code> to confirm.{extra}",
                 trx=trx)
        elif first in ("otp", "pay") and len(words) > 1:
            trx = be.latest_pending_payment(sub_id)
            if not trx:
                done("otp", "No payment is waiting. Send MOCK to buy a mock test.")
            else:
                status = be.confirm_premium(trx, words[1], provider)
                trace.append(f"Payment OTP → /caas/otp/verify → {status}")
                done("otp", "Payment received. Thank you!" if status == "paid" else "Payment is being verified.", trx=trx)
        elif first in ("track", "done") and len(words) > 1:
            s = kagoj.get(words[1].lower()) or kagoj.match(" ".join(words[1:]))
            if not s:
                done("track", "Unknown service. Try TRACK NID, TRACK BIRTH, TRACK NAMJARI.")
            elif first == "track":
                kagoj.track(sub_id, s["id"])
                trace.append(f"Kagoj tracker opened for {s['id']}; reminder in 7 days")
                done("track", f"Tracking your {s['name']} application. We will remind you of the next step.",
                     service=s["id"])
            else:
                kagoj.close(sub_id, s["id"])
                done("track_done", f"Great! {s['name']} marked as done.", service=s["id"])
        elif agent.needs_agent(msg):
            r.update(_agent_result(sub_id, msg, provider, cfg, channel, trace))
        elif first in ("net", "network") or any(w in low for w in NET_WORDS):
            area = re.sub(r"(?i)\b(net|network|signal|nai|nei|call drop|problem|somossa)\b", " ", msg).strip(" ,.-") or "unknown"
            s = be.get_subscriber(sub_id)
            district = be.match_district(area) or (s["district"] if s else "Dhaka")
            rid = be.add_network_report(district, area[:40], "Weak signal", 3, sub_id, channel)
            trace.append(f"Network complaint → report #{rid} ({district}, '{area[:30]}') for Banglalink's fix list")
            done("network", f"Thanks! Network report #{rid} sent to the Banglalink team.", area=area, district=district)
        elif first in ("wx", "weather") or any(w in low for w in WX_WORDS):
            d = be.match_district(" ".join(words[1:]) if first in ("wx", "weather") else low)
            s = be.get_subscriber(sub_id)
            d = d or (s["district"] if s else "Dhaka")
            trace.append(f"Weather intent, district = {d} → Open-Meteo forecast + river discharge")
            try:
                _, risk = be.district_risk(d)
                done("weather", be.build_alert_text(d, risk), source="content", district=d)
            except Exception as e:
                trace.append(f"Weather service unreachable: {e}")
                done("weather", "Weather service is busy now. Please try again later.", district=d)
        elif first in ("help", "menu", "?", "hi", "hello", "salam", "assalamualaikum"):
            done("help", HELP, conf=0.9)
        else:
            svc = kagoj.match(low)
            if svc:
                trace.append(f"Matched government service '{svc['id']}' from keywords → verified guide (no AI)")
                kagoj.record_request(sub_id, svc["id"], channel)
                done("gov_guide", kagoj.sms_guide(svc), source="content", conf=0.9, service=svc["id"])
            else:
                trace.append("No keyword route → Shohayok Agent")
                r.update(_agent_result(sub_id, msg, provider, cfg, channel, trace))
                if r["intent"] == "agent" and not r["entities"].get("intents"):
                    porashona.ensure(sub_id)
                    porashona.save_doubt(sub_id, msg, r["reply"], r["source"])
    except ValueError as e:
        trace.append(f"Input problem: {e}")
        done("error", f"Shohayok: {e}", conf=0.3)

    trace.append(f"Intent '{r['intent']}' · source {r['source']} · {segments(r['reply'])} SMS segment(s)")
    r["trace"] = trace
    if send:
        provider.send_sms([sub_id], r["reply"])
    log_out(sub_id, r["reply"], r["intent"], r["source"])
    return r


def log_in(sub_id, text):
    with be.db() as conn:
        conn.execute("INSERT INTO inbox (sub_id, direction, text, intent, source, ts) VALUES (?,?,?,?,?,?)",
                     (sub_id, "in", text, "", "", be.now_str()))


def log_out(sub_id, text, intent, source):
    with be.db() as conn:
        conn.execute("INSERT INTO inbox (sub_id, direction, text, intent, source, ts) VALUES (?,?,?,?,?,?)",
                     (sub_id, "out", text, intent, source, be.now_str()))


def conversation(sub_id, n=30):
    with be.db() as conn:
        rows = conn.execute("SELECT * FROM inbox WHERE sub_id=? ORDER BY id DESC LIMIT ?", (sub_id, n)).fetchall()
    return list(reversed(rows))


def intent_counts(days=30):
    with be.db() as conn:
        return conn.execute("SELECT intent, COUNT(*) n FROM inbox WHERE direction='out' AND ts >= date('now', ?) "
                            "GROUP BY intent ORDER BY n DESC", (f"-{days} days",)).fetchall()
