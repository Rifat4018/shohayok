"""
USSD menu (plain ASCII, works on every phone):

  Shohayok
  1 Porashona (quiz, rank, mock test)
  2 Kagoj (govt service help)
  3 Shotorko (weather & flood)
  4 Report network problem
  5 My Pass (subscribe / stop / agent)
  0 Exit
"""

import json

from . import backend as be, kagoj, porashona, rewards

PAGE = 8


def main_menu(cfg):
    p = cfg["pricing"]["subscription_per_day"]
    return ("Shohayok - ek number, shob sheba\n1 Porashona (quiz)\n2 Kagoj (govt help)\n3 Shotorko (weather)\n"
            f"4 Network problem\n5 My Pass (Tk{p:g}/day)\n6 Prize Challenge\n0 Exit")


def _district_page(page):
    items = be.DISTRICT_LIST[page * PAGE:(page + 1) * PAGE]
    lines = [f"{i + 1} {d}" for i, d in enumerate(items)]
    if (page + 1) * PAGE < len(be.DISTRICT_LIST):
        lines.append("9 More")
    return "Choose district\n" + "\n".join(lines)


def _pick_district(choice, page):
    if choice == "9" and (page + 1) * PAGE < len(be.DISTRICT_LIST):
        return None, page + 1
    if choice.isdigit() and 1 <= int(choice) <= PAGE:
        i = page * PAGE + int(choice) - 1
        if i < len(be.DISTRICT_LIST):
            return be.DISTRICT_LIST[i], page
    return None, page


def _load(session_id):
    with be.db() as conn:
        row = conn.execute("SELECT * FROM ussd_sessions WHERE session_id=?", (session_id,)).fetchone()
    return (row["state"], json.loads(row["data"] or "{}"), row["menus"]) if row else ("menu", {}, 0)


def _save(session_id, sub_id, state, data, menus):
    with be.db() as conn:
        conn.execute("""INSERT INTO ussd_sessions (session_id, sub_id, state, data, menus, started_at, updated_at)
                        VALUES (?,?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET state=excluded.state,
                        data=excluded.data, menus=excluded.menus, updated_at=excluded.updated_at""",
                     (session_id, sub_id, state, json.dumps(data), menus, be.now_str(), be.now_str()))


def _quiz_screen(data):
    q = porashona.question(data["qs"][data["i"]])
    return porashona.format_question(q, ascii_only=True, number=data["i"] + 1)


def handle(session_id, sub_id, message, operation, provider=None, send=True, cfg=None):
    """Returns (text, final). With send=True the reply is pushed through Applink /ussd/send."""
    cfg = cfg or be.load_config()
    msg = (message or "").strip()
    state, data, menus = _load(session_id)
    if operation in ("mo-init", "mt-init") or msg.startswith("*"):
        state, data = "menu", {}
        text, final = main_menu(cfg), False
    else:
        text, final, state, data = _step(state, data, msg, sub_id, provider, cfg)
    menus += 1
    _save(session_id, sub_id, "done" if final else state, data, menus)
    be.add_revenue("ussd", sub_id, cfg["pricing"]["ussd_per_menu"], "success", session_id)
    if send and provider:
        try:
            provider.ussd_send(session_id, sub_id, text, final)
        except Exception as e:
            be.log("ussd", "send-error", repr(e))
    return text, final


def _step(state, data, msg, sub_id, provider, cfg):
    M = main_menu(cfg)
    if state == "menu":
        if msg == "1":
            porashona.ensure(sub_id)
            s = porashona.get_student(sub_id)
            return (f"Porashona  ({s['points']} pts, streak {s['streak']})\n1 Today's quiz (5 Q)\n2 My rank\n"
                    f"3 Mock test (credits {s['mock_credits']})\n4 Set class SSC/HSC\n0 Back"), False, "por", {}
        if msg == "2":
            lines = [f"{i + 1} {s['name']}" for i, s in enumerate(kagoj.services()[:8])]
            return "Kagoj - govt help\n" + "\n".join(lines) + "\n0 Back", False, "kag", {}
        if msg == "3":
            return _district_page(0), False, "wx", {"page": 0}
        if msg == "4":
            return _district_page(0), False, "net_d", {"page": 0}
        if msg == "5":
            s = be.get_subscriber(sub_id)
            st = s["status"] if s else "not subscribed"
            return (f"My Pass: {st}\n1 Subscribe Tk{cfg['pricing']['subscription_per_day']:g}/day\n2 Stop\n"
                    "3 Become Gram Shohayok agent\n0 Back"), False, "pass", {}
        if msg == "6":
            txt = rewards.start(sub_id, ascii_only=True, c=cfg)
            if not rewards.active(sub_id):
                return porashona.to_ascii(txt), True, "menu", {}
            return porashona.to_ascii(txt.split("\n", 1)[1] if txt.startswith("Shohayok Prize") else txt), False, \
                "chal", {}
        if msg == "0":
            return "Dhonnobad! Thank you for using Shohayok.", True, "menu", {}
        return "Invalid choice\n" + M, False, "menu", {}

    if state == "chal":
        ch = porashona.parse_choice(msg)
        if ch is None or not rewards.active(sub_id):
            return "Reply 1-4", False, "chal", data
        txt, fin = rewards.answer(sub_id, ch, "ussd", ascii_only=True, c=cfg)
        return porashona.to_ascii(txt), fin, ("menu" if fin else "chal"), data

    if state == "por":
        if msg == "1":
            qs = [q["id"] for q in porashona.pick_questions(sub_id, 5)]
            d = {"qs": qs, "i": 0, "ok": 0, "mode": "daily"}
            return _quiz_screen(d), False, "quiz", d
        if msg == "2":
            rank, total = porashona.rank_of(sub_id)
            s = porashona.get_student(sub_id)
            txt = f"Rank {rank} of {total} this week" if rank else "Not ranked yet - play today's quiz!"
            return f"{txt}\nPoints {s['points']}, streak {s['streak']} day(s).", True, "menu", {}
        if msg == "3":
            if porashona.use_mock(sub_id):
                qs = [q["id"] for q in porashona.pick_questions(sub_id, 10)]
                d = {"qs": qs, "i": 0, "ok": 0, "mode": "mock"}
                return "Mock test: 10 questions\n" + _quiz_screen(d), False, "quiz", d
            p = cfg["pricing"]["premium_report"]
            return f"No mock credit. SMS MOCK to buy one for Tk{p:g} (pay with OTP).", True, "menu", {}
        if msg == "4":
            return "1 SSC\n2 HSC", False, "cls", {}
        if msg == "0":
            return M, False, "menu", {}
        return "Invalid choice", False, "por", {}

    if state == "cls":
        cls = "HSC" if msg == "2" else "SSC"
        porashona.register(sub_id, cls=cls)
        return f"Class set to {cls}.", True, "menu", {}

    if state == "quiz":
        ch = porashona.parse_choice(msg)
        if ch is None:
            return "Reply 1-4\n" + _quiz_screen(data), False, "quiz", data
        res = porashona.answer(sub_id, data["qs"][data["i"]], ch, "ussd")
        data["ok"] += int(res["correct"])
        data["i"] += 1
        head = ("Correct! " if res["correct"] else f"Wrong. Ans: {res['right']}. ")
        head = porashona.to_ascii(head)
        if data["i"] >= len(data["qs"]):
            s = porashona.get_student(sub_id)
            return (f"{head}\nDone: {data['ok']}/{len(data['qs'])} correct. Points {s['points']}, "
                    f"streak {s['streak']}. Come back tomorrow!"), True, "menu", {}
        return head + "\n" + _quiz_screen(data), False, "quiz", data

    if state == "kag":
        if msg == "0":
            return M, False, "menu", {}
        svcs = kagoj.services()
        if msg.isdigit() and 1 <= int(msg) <= min(8, len(svcs)):
            s = svcs[int(msg) - 1]
            kagoj.record_request(sub_id, s["id"], "ussd")
            if provider:
                try:
                    provider.send_sms([sub_id], kagoj.sms_guide(s))
                except Exception as e:
                    be.log("ussd", "sms-error", repr(e))
            return (kagoj.ussd_summary(s) + "\nFull steps sent by SMS.\n1 Remind me of next steps\n0 Exit"), \
                False, "kag_t", {"sid": s["id"]}
        return "Invalid choice", False, "kag", {}

    if state == "kag_t":
        if msg == "1":
            kagoj.track(sub_id, data["sid"])
            return "Done. We will SMS you the next step in 7 days.", True, "menu", {}
        return "Dhonnobad!", True, "menu", {}

    if state in ("wx", "net_d"):
        d, page = _pick_district(msg, data.get("page", 0))
        if d is None:
            data["page"] = page
            return _district_page(page), False, state, data
        if state == "wx":
            try:
                _, risk = be.district_risk(d)
                txt = be.short_ascii_alert(d, risk)
            except Exception as e:
                be.log("ussd", "weather-error", repr(e))
                txt = "Weather service busy. Please try again later."
            return txt, True, "menu", {}
        return "Problem type\n" + "\n".join(f"{i + 1} {x}" for i, x in enumerate(be.ISSUES)), False, "net_i", {"d": d}

    if state == "net_i":
        if msg.isdigit() and 1 <= int(msg) <= len(be.ISSUES):
            data["issue"] = be.ISSUES[int(msg) - 1]
            return "Type your area/union/road name", False, "net_a", data
        return "Reply 1-6", False, "net_i", data

    if state == "net_a":
        rid = be.add_network_report(data["d"], msg or "unknown", data["issue"],
                                    4 if data["issue"] == "No signal" else 3, sub_id, "ussd")
        return f"Thanks! Report #{rid} sent to the Banglalink network team.", True, "menu", {}

    if state == "pass":
        if msg == "1":
            return _district_page(0), False, "sub_d", {"page": 0}
        if msg == "2":
            if provider:
                be.unsubscribe(sub_id, provider)
            return "Stopped. You will not be charged.", True, "menu", {}
        if msg == "3":
            from . import agents
            s = be.get_subscriber(sub_id)
            code = agents.register(sub_id, "Agent", s["district"] if s else "Dhaka")
            return f"You are agent {code}. Neighbours send JOIN {code} by SMS. You earn commission.", True, "menu", {}
        return M, False, "menu", {}

    if state == "sub_d":
        d, page = _pick_district(msg, data.get("page", 0))
        if d is None:
            data["page"] = page
            return _district_page(page), False, "sub_d", data
        try:
            if provider:
                be.subscribe_direct(sub_id, d, "ussd", provider)
            else:
                be.upsert_subscriber(sub_id, d, "active", "ussd")
            porashona.ensure(sub_id)
            return (f"Shohayok Pass active ({d}). Tk{cfg['pricing']['subscription_per_day']:g}/day. "
                    "Quiz, govt help, alerts included."), True, "menu", {}
        except Exception as e:
            be.log("ussd", "subscribe-error", repr(e))
            return "Could not subscribe now. Try later.", True, "menu", {}

    return M, False, "menu", {}
