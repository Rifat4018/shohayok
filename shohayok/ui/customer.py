"""
Customer app: what one Banglalink customer sees after signing in with their number.
Same engine as SMS/USSD (brain, agent, Prize Challenge), but only this customer's own data.
"""

import json
import queue
import threading
import tkinter as tk
from datetime import datetime

from .. import APP_NAME
from ..core import (agent, applink as al, backend as be, brain, career, kagoj, personal, porashona, rewards)
from . import kit as ui
from .kit import T, F

TABS = [("home", "Home", "home"), ("chat", "Ask", "send"), ("play", "Play", "play"),
        ("services", "Services", "list"), ("me", "Me", "users")]
SUGGEST = ["NID thik korte ki lage?", "exam 20 din por routine dao", "Sylhet e brishti hobe?",
           "kal 7ta remind koro physics", "scholarship ache?", "newton er 2nd law ki?"]


class CustomerApp(tk.Tk):
    def __init__(self, sub_id):
        super().__init__()
        be.init_db()
        self.sub_id = sub_id
        self.cfg = be.load_config()
        self.logged_out = False
        ui.set_theme(self.cfg.get("theme", "dark"))
        ui.style_ttk(self)
        self.configure(bg=T["bg"])
        self.title(f"{APP_NAME} · {be.pretty(sub_id)}")
        sh = self.winfo_screenheight()
        h = min(860, sh - 90)
        self.geometry(f"480x{h}+{max(0, self.winfo_screenwidth() // 2 - 240)}+10")
        self.minsize(420, 600)
        self.q = queue.Queue()
        self.toast = ui.Toaster(self)
        porashona.ensure(sub_id)
        self.build()
        self.after(40, self._poll)
        self.show("home")

    # ---- threads ----
    def _poll(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        self.after(40, self._poll)

    def bg(self, work, done, busy=None):
        if busy:
            busy.config(text="…")

        def target():
            try:
                res = work()
                self.q.put(lambda: done(res))
            except Exception as e:
                self.q.put(lambda: self.toast.show(str(e)[:160], "error"))
        threading.Thread(target=target, daemon=True).start()

    def provider(self):
        return al.get_provider(self.cfg)

    def sub(self):
        return be.get_subscriber(self.sub_id)

    def plan(self):
        s = self.sub()
        return "Shohayok Pass" if s and s["status"] == "active" else "Free"

    def district(self):
        s = self.sub()
        return (s["district"] if s and s["district"] else None) or personal.get_profile(self.sub_id).get("district") \
            or "Dhaka"

    # ---- layout ----
    def build(self):
        head = tk.Canvas(self, height=86, bg=T["orange"], highlightthickness=0)
        head.pack(fill="x")
        head.bind("<Configure>", lambda e: self._head(head))
        self.head = head
        self.page = tk.Frame(self, bg=T["bg"])
        self.page.pack(fill="both", expand=True)
        nav = tk.Frame(self, bg=T["card"], height=64)
        nav.pack(fill="x", side="bottom")
        tk.Frame(self, bg=T["border"], height=1).pack(fill="x", side="bottom")
        self.navbtns = {}
        for i, (key, label, icon) in enumerate(TABS):
            nav.columnconfigure(i, weight=1)
            f = tk.Frame(nav, bg=T["card"], cursor="hand2")
            f.grid(row=0, column=i, sticky="nsew", pady=6)
            ic = ui.Icon(f, icon, 18, T["muted"])
            ic.pack()
            lb = tk.Label(f, text=label, bg=T["card"], fg=T["muted"], font=F(8, "bold"))
            lb.pack()
            for w in (f, ic, lb):
                w.bind("<Button-1>", lambda e, k=key: self.show(k))
            self.navbtns[key] = (ic, lb)

    def _head(self, c):
        c.delete("all")
        w = c.winfo_width()
        for i in range(86):
            c.create_line(0, i, w, i, fill=ui.blend(T["orange"], "#c2410c", i / 120))
        c.create_text(20, 30, text=APP_NAME, anchor="w", fill="#fff", font=F(17, "bold"))
        c.create_text(20, 58, text=be.pretty(self.sub_id), anchor="w", fill="#ffe8d6", font=F(10))
        plan = self.plan()
        live = al.effective_mode(self.cfg) == "applink"
        txt = f"{plan} · {'LIVE' if live else 'Demo'}"
        x2 = w - 16
        x1 = x2 - ui.measure(txt, 9, "bold") - 24
        ui.rrect(c, x1, 30, x2, 56, 13, fill="#ffffff", outline="")
        c.create_text((x1 + x2) / 2, 43, text=txt, fill=T["orange"], font=F(9, "bold"))

    def show(self, key):
        self.current = key
        for k, (ic, lb) in self.navbtns.items():
            col = T["orange"] if k == key else T["muted"]
            ic.color = col
            ic.draw()
            lb.config(fg=col)
        for w in self.page.winfo_children():
            w.destroy()
        self.sf = ui.ScrollFrame(self.page, T["bg"])
        self.sf.pack(fill="both", expand=True)
        self.body = tk.Frame(self.sf.inner, bg=T["bg"])
        self.body.pack(fill="both", expand=True, padx=16, pady=14)
        getattr(self, "tab_" + key)()
        self._head(self.head)

    def card(self, title=None, icon=None, color=None, sub=None):
        c = ui.Card(self.body, pad=16)
        c.pack(fill="x", pady=(0, 12))
        if title:
            ui.card_header(c.body, title, icon or "bolt", color or T["orange"], sub)
        return c.body

    # ---- Home ----
    def tab_home(self):
        h = datetime.now().hour
        greet = "Shubho shokal" if h < 12 else "Shubho oporanho" if h < 17 else "Shubho shondha"
        st = porashona.get_student(self.sub_id)
        rank, n = rewards.week_rank(self.sub_id)
        b = self.card()
        ui.label(b, f"{greet}!", 15, T["text"], "bold").pack(anchor="w")
        ui.label(b, "What do you need today?", 10, T["muted"]).pack(anchor="w")
        row = tk.Frame(b, bg=b.cget("bg"))
        row.pack(fill="x", pady=(12, 0))
        for i, (lbl, val, col) in enumerate([("Coins", rewards.balance(self.sub_id), T["amber"]),
                                             ("Streak", f"{st['streak']} d", T["orange"]),
                                             ("Week rank", f"#{rank}" if rank else "–", T["blue"])]):
            row.columnconfigure(i, weight=1, uniform="s")
            box = tk.Frame(row, bg=T["card2"])
            box.grid(row=0, column=i, sticky="ew", padx=3)
            tk.Label(box, text=lbl, bg=T["card2"], fg=T["muted"], font=F(9)).pack(anchor="w", padx=10, pady=(8, 0))
            tk.Label(box, text=str(val), bg=T["card2"], fg=col, font=F(16, "bold")).pack(anchor="w", padx=10,
                                                                                         pady=(0, 8))
        row_ = rewards._row(self.sub_id)
        b = self.card("Today's Prize Challenge", "play", T["orange"],
                      "5 questions · 2 minutes · weekly recharge prizes")
        if row_ and row_["finished_at"]:
            ui.label(b, f"Done today: {row_['correct']}/5 · {row_['score']} pts", 11, T["green"], "bold").pack(
                anchor="w")
            ui.Btn(b, "See leaderboard", lambda: self.show("play"), "secondary", "chart", height=36).pack(
                anchor="w", pady=(10, 0))
        else:
            ui.Btn(b, "Continue challenge" if row_ else "Play now", lambda: self.show("play"), "primary", "play",
                   height=42).pack(fill="x")
        b = self.card("Quick help", "bolt", T["purple"])
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        items = [("Ask anything", "send", lambda: self.show("chat")),
                 ("Govt help", "shield", lambda: self.services("govt")),
                 ("Weather", "rain", lambda: self.services("weather")),
                 ("Network problem", "signal", lambda: self.services("network")),
                 ("Jobs & scholarships", "list", lambda: self.services("career")),
                 ("Reminders", "calendar", lambda: self.show("me"))]
        for i, (t, ic, cmd) in enumerate(items):
            g.columnconfigure(i % 2, weight=1, uniform="q")
            ui.Btn(g, t, cmd, "secondary", ic, height=40, size=9).grid(row=i // 2, column=i % 2, sticky="ew",
                                                                         padx=3, pady=3)
        if self.plan() == "Free":
            b = self.card("Get Shohayok Pass", "card", T["green"],
                          f"Tk{self.cfg['pricing']['subscription_per_day']:g}/day from your Banglalink balance")
            ui.wrap(b, "Win weekly recharge prizes, more AI answers, full study plans with daily reminders, "
                       "flood and heat alerts for your district.", 10, T["text"])
            ui.Btn(b, "Get Pass", lambda: self.show("me"), "primary", "check", height=38).pack(anchor="w",
                                                                                               pady=(10, 0))

    # ---- Chat ----
    def tab_chat(self):
        self.chat_box = tk.Frame(self.body, bg=T["bg"])
        self.chat_box.pack(fill="x")
        self.render_chat()
        sug = tk.Frame(self.body, bg=T["bg"])
        sug.pack(fill="x", pady=(8, 0))
        for i, s in enumerate(SUGGEST):
            sug.columnconfigure(i % 2, weight=1, uniform="g")
            ui.Btn(sug, s[:28], lambda s=s: self.send(s), "ghost", None, height=28, size=8).grid(
                row=i // 2, column=i % 2, sticky="ew", padx=2, pady=2)
        bar = tk.Frame(self.page, bg=T["card"])
        bar.pack(fill="x", side="bottom", before=self.sf)
        self.msg = ui.Field(bar, 24, placeholder="Type in Bangla, Banglish or English…")
        self.msg.pack(side="left", fill="x", expand=True, padx=(12, 6), pady=10)
        self.msg.entry.bind("<Return>", lambda e: self.send())
        ui.Btn(bar, "Send", self.send, "primary", "send", height=38).pack(side="left", padx=(0, 12))
        self.after(150, lambda: self.sf.canvas.yview_moveto(1.0))

    def render_chat(self):
        for w in self.chat_box.winfo_children():
            w.destroy()
        rows = brain.conversation(self.sub_id, 30)
        if not rows:
            ui.wrap(self.chat_box, "Ask anything: study questions, government services, weather, jobs, "
                                   "reminders. Several questions in one message are fine.", 10, T["muted"])
        for r in rows:
            mine = r["direction"] == "in"
            line = tk.Frame(self.chat_box, bg=T["bg"])
            line.pack(fill="x", pady=3)
            bgc = T["orange"] if mine else T["card"]
            lb = tk.Label(line, text=r["text"], bg=bgc, fg="#fff" if mine else T["text"], font=F(10),
                          justify="left", wraplength=320, padx=12, pady=8)
            lb.pack(side="right" if mine else "left")
            if not mine and r["source"] in ("ai-agent", "local-agent", "content", "offline-kb"):
                tag = {"ai-agent": "AI agent + tools", "local-agent": "Shohayok agent", "content": "Verified guide",
                       "offline-kb": "Study notes"}[r["source"]]
                tk.Label(line, text=tag, bg=T["bg"], fg=T["muted"], font=F(7)).pack(side="left", anchor="s",
                                                                                   padx=4)

    def send(self, text=None):
        text = (text or self.msg.get()).strip()
        if not text:
            return
        if self.current != "chat":
            self.show("chat")
        self.msg.set("")
        thinking = tk.Label(self.chat_box, text="Shohayok is typing…", bg=T["bg"], fg=T["muted"], font=F(9))
        thinking.pack(anchor="w")
        self.after(50, lambda: self.sf.canvas.yview_moveto(1.0))
        self.bg(lambda: brain.handle(self.sub_id, text, self.provider(), cfg=self.cfg, channel="app", send=False),
                lambda r: self._chat_done())

    def _chat_done(self):
        if self.current == "chat" and ui.alive(self.chat_box):
            self.render_chat()
            self.after(80, lambda: self.sf.canvas.yview_moveto(1.0))

    # ---- Play (Prize Challenge) ----
    def tab_play(self):
        row = rewards._row(self.sub_id)
        pool = rewards.prize_pool(c=self.cfg)
        rc = rewards.cfg(self.cfg)
        if row and not row["finished_at"]:
            self._question(row)
        elif row:
            b = self.card("Today's challenge: done", "check", T["green"])
            ui.label(b, f"{row['correct']}/5 correct · {row['score']} pts", 14, T["text"], "bold").pack(anchor="w")
            ui.wrap(b, getattr(self, "last_result", "") or "New questions tomorrow at 8am. Keep your streak!", 10,
                    T["muted"], pady=(6, 0))
        else:
            b = self.card("Shohayok Prize Challenge", "play", T["orange"])
            ui.wrap(b, f"5 questions, same for everyone today. {rc['points_correct']} pts per correct answer + "
                       "streak bonus. Top 10 each week win Banglalink recharge.", 10, T["text"])
            if pool["pool"] >= 10:
                ui.label(b, f"This week's prize pool: ৳{pool['pool']:,.0f}", 12, T["green"], "bold").pack(
                    anchor="w", pady=(8, 0))
            ui.Btn(b, "Start today's challenge", self.start_challenge, "primary", "play", height=44).pack(
                fill="x", pady=(12, 0))
        self._leaderboard(rc)
        b = self.card("My coins", "money", T["amber"])
        ui.label(b, f"{rewards.balance(self.sub_id)} coins", 14, T["text"], "bold").pack(anchor="w")
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(8, 0))
        ui.Btn(r, f"Free mock test ({rc['redeem']['mock']})", lambda: self.redeem("mock"), "secondary", None,
               height=34, size=9).pack(side="left")
        ui.Btn(r, f"+5 AI answers ({rc['redeem']['ai']})", lambda: self.redeem("ai"), "secondary", None,
               height=34, size=9).pack(side="left", padx=6)
        eligible_note = []
        if rc["prize_requires_pass"] and self.plan() == "Free":
            eligible_note.append("Shohayok Pass")
        eligible_note.append(f"play at least {rc['min_days']} days this week")
        ui.wrap(self.body, "To win prizes: " + " and ".join(eligible_note) + ". Prizes go by score only, "
                           "no lucky draw.", 9, T["muted"])

    def _question(self, row):
        qids = json.loads(row["qids"])
        q = porashona.question(qids[row["idx"]])
        b = self.card(f"Question {row['idx'] + 1} of {len(qids)}", "play", T["orange"])
        bar = ui.Progress(b, 6, T["orange"])
        bar.pack(fill="x", pady=(0, 6))
        bar.set(row["idx"] / len(qids))
        ui.Chip(b, q["subject"], T["purple"], 8).pack(anchor="w", pady=(4, 8))
        ui.wrap(b, q["question"], 13, T["text"], "bold")
        for i, opt in enumerate(q["options"]):
            ui.Btn(b, f"{'ABCD'[i]}.  {opt}", lambda i=i: self.answer(i), "secondary", None, height=42,
                   size=10).pack(fill="x", pady=(8 if i == 0 else 4, 0))

    def start_challenge(self):
        rewards.start(self.sub_id, c=self.cfg)
        self.show("play")

    def answer(self, i):
        txt, fin = rewards.answer(self.sub_id, i, "app", c=self.cfg)
        first = txt.split("\n", 1)[0]
        self.toast.show(first, "success" if first.startswith("Correct") else "warn", 1800)
        if fin:
            self.last_result = txt.split("\n", 1)[1] if "\n" in txt else txt
        self.show("play")

    def _leaderboard(self, rc):
        b = self.card("This week's top 10", "chart", T["blue"])
        rows = rewards.leaderboard(limit=10)
        if not rows:
            ui.label(b, "No players yet this week. Be the first!", 10, T["muted"]).pack(anchor="w")
        for i, x in enumerate(rows, 1):
            me = x["sub_id"] == self.sub_id
            r = tk.Frame(b, bg=ui.tint(T["orange"], 0.85, b.cget("bg")) if me else b.cget("bg"))
            r.pack(fill="x", pady=1)
            name = "You" if me else (x["name"] or ("…" + be.pretty(x["sub_id"])[-4:]))
            tk.Label(r, text=f"{i}.", bg=r.cget("bg"), fg=T["muted"], font=F(10), width=3, anchor="w").pack(side="left")
            tk.Label(r, text=name, bg=r.cget("bg"), fg=T["text"], font=F(10, "bold" if me else "normal")).pack(
                side="left")
            tk.Label(r, text=x["district"], bg=r.cget("bg"), fg=T["muted"], font=F(9)).pack(side="left", padx=8)
            tk.Label(r, text=str(x["score"]), bg=r.cget("bg"), fg=T["orange"], font=F(10, "bold")).pack(side="right")
        rank, n = rewards.week_rank(self.sub_id)
        if rank and rank > 10:
            ui.label(b, f"You: #{rank} of {n}", 10, T["text"], "bold").pack(anchor="w", pady=(6, 0))

    def redeem(self, what):
        self.toast.show(rewards.redeem(self.sub_id, what, self.cfg), "info", 4000)
        self.show("play")

    # ---- Services ----
    def services(self, section):
        self.section = section
        self.show("services")

    def tab_services(self):
        sec = getattr(self, "section", "govt")
        seg = ui.Segmented(self.body, [("govt", "Govt"), ("weather", "Weather"), ("network", "Network"),
                                       ("career", "Jobs")], sec, lambda k: self.services(k), height=34)
        seg.pack(fill="x", pady=(0, 12))
        getattr(self, "sec_" + sec)()

    def sec_govt(self):
        b = self.card("Government services", "shield", T["green"], "Verified guides · fee · documents · portal")
        self.guide_box = None
        for s in kagoj.services():
            ui.Btn(b, s["name"], lambda s=s: self._guide(s), "secondary", None, height=36, size=9).pack(
                fill="x", pady=2)
        self.guide_card = tk.Frame(self.body, bg=T["bg"])
        self.guide_card.pack(fill="x")

    def _guide(self, s):
        for w in self.guide_card.winfo_children():
            w.destroy()
        kagoj.record_request(self.sub_id, s["id"], "app")
        c = ui.Card(self.guide_card, pad=16)
        c.pack(fill="x")
        ui.card_header(c.body, s["name"], "shield", T["green"], f"Checked {s['last_checked']} · {s['source']}"[:70])
        ui.wrap(c.body, kagoj.sms_guide(s), 10, T["text"])
        if not s.get("verified", True):
            ui.Chip(c.body, "Fee not yet verified: check the portal", T["amber"], 8, dot=True).pack(anchor="w",
                                                                                                   pady=(8, 0))
        self.after(80, lambda: self.sf.canvas.yview_moveto(1.0))

    def sec_weather(self):
        b = self.card("Weather & flood risk", "rain", T["blue"], "Live forecast (Open-Meteo), 3 days")
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        self.wx_d = ui.combo(r, be.DISTRICT_LIST, self.district(), 16)
        self.wx_d.pack(side="left", ipady=4)
        out = tk.Frame(b, bg=b.cget("bg"))
        out.pack(fill="x", pady=(10, 0))
        btn = ui.Btn(r, "Check", lambda: self._wx(out), "primary", "search", height=34)
        btn.pack(side="left", padx=8)
        self._wx(out)

    def _wx(self, out):
        d = self.wx_d.get()
        for w in out.winfo_children():
            w.destroy()
        ui.label(out, "Loading…", 10, T["muted"]).pack(anchor="w")

        def done(res):
            if not ui.alive(out):
                return
            w, risk = res
            for x in out.winfo_children():
                x.destroy()
            col = T[ui.LEVEL_COLORS.get(risk["level"], "blue")]
            ui.Chip(out, risk["level"], col, 10, dot=True).pack(anchor="w")
            ui.wrap(out, be.build_alert_text(d, risk), 10, T["text"], pady=(6, 0))
        self.bg(lambda: be.district_risk(d), done)

    def sec_network(self):
        b = self.card("Report a network problem", "signal", T["red"], "Goes straight to Banglalink's fix list")
        self.nd = ui.combo(b, be.DISTRICT_LIST, self.district(), 16)
        self.nd.pack(anchor="w", ipady=4)
        self.na = ui.Field(b, 26, placeholder="Area / village / market")
        self.na.pack(anchor="w", pady=8)
        self.ni = ui.combo(b, be.ISSUES, be.ISSUES[0], 22)
        self.ni.pack(anchor="w", ipady=4)
        ui.Btn(b, "Send report", self._net, "primary", "send", height=38).pack(anchor="w", pady=(10, 0))

    def _net(self):
        rid = be.add_network_report(self.nd.get(), self.na.get().strip() or "unknown", self.ni.get(), 3,
                                    self.sub_id, "app")
        self.toast.show(f"Report #{rid} sent. Thank you!", "success")

    def sec_career(self):
        b = self.card("Jobs, scholarships, admissions", "list", T["purple"], "Every item shows its source and deadline")
        rows = career.search("", None, limit=12)
        if not rows:
            ui.label(b, "No open items right now.", 10, T["muted"]).pack(anchor="w")
        for x in rows:
            f = tk.Frame(b, bg=T["card2"])
            f.pack(fill="x", pady=3)
            top = tk.Frame(f, bg=T["card2"])
            top.pack(fill="x", padx=10, pady=(8, 0))
            ui.Chip(top, x["kind"], T["purple"], 8).pack(side="left")
            if x["sample"]:
                ui.Chip(top, "SAMPLE", T["amber"], 8).pack(side="left", padx=4)
            tk.Label(top, text=f"Deadline {x['deadline']}", bg=T["card2"], fg=T["red"], font=F(8, "bold")).pack(
                side="right")
            tk.Label(f, text=f"{x['title']} · {x['org']}", bg=T["card2"], fg=T["text"], font=F(10, "bold"),
                     wraplength=360, justify="left").pack(anchor="w", padx=10, pady=(4, 0))
            tk.Label(f, text=f"Source: {x['source']} ({x['published']})", bg=T["card2"], fg=T["muted"],
                     font=F(8)).pack(anchor="w", padx=10, pady=(0, 8))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(8, 0))
        ui.label(r, "Alert me about:", 9, T["muted"]).pack(side="left")
        for k in ("job", "scholarship", "admission"):
            ui.Btn(r, k, lambda k=k: (career.follow(self.sub_id, k),
                                      self.toast.show(f"You'll get {k} deadline alerts by SMS", "success")),
                   "ghost", "bell", height=30, size=8).pack(side="left", padx=3)

    # ---- Me ----
    def tab_me(self):
        s = self.sub()
        status = s["status"] if s else "none"
        price = self.cfg["pricing"]["subscription_per_day"]
        b = self.card("My plan", "card", T["green"])
        ui.label(b, self.plan(), 14, T["text"], "bold").pack(anchor="w")
        if status == "active":
            ui.wrap(b, f"Tk{price:g}/day. Prizes, more AI answers, full study plans and alerts are on.", 10,
                    T["muted"])
            ui.Btn(b, "Stop Pass", self.stop_pass, "ghost", "x", height=34).pack(anchor="w", pady=(10, 0))
        else:
            ui.wrap(b, f"Shohayok Pass costs Tk{price:g}/day from your Banglalink balance. Stop any time.", 10,
                    T["muted"])
            r = tk.Frame(b, bg=b.cget("bg"))
            r.pack(anchor="w", pady=(10, 0))
            ui.Btn(r, "Get Pass", self.get_pass, "primary", "check", height=38).pack(side="left")
            self.otp_box = tk.Frame(b, bg=b.cget("bg"))
            self.otp_box.pack(fill="x")
            if status == "pending" and getattr(self, "pass_ref", None):
                self._otp_field()
        b = self.card("My district", "map", T["blue"], "Used for weather alerts and the district battle")
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(anchor="w")
        self.dist = ui.combo(r, be.DISTRICT_LIST, self.district(), 16)
        self.dist.pack(side="left", ipady=4)
        ui.Btn(r, "Save", self.save_district, "secondary", "check", height=34).pack(side="left", padx=8)

        b = self.card("My reminders", "calendar", T["purple"], "Sent to you by SMS")
        rows = personal.reminders(self.sub_id, "pending", 10)
        for x in rows:
            tk.Label(b, text=f"{x['due']}  ·  {x['text']}", bg=b.cget("bg"), fg=T["text"], font=F(10),
                     anchor="w").pack(fill="x")
        if not rows:
            ui.label(b, "No reminders. Example in Ask: 'kal 7ta remind koro physics'", 9, T["muted"]).pack(anchor="w")
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(8, 0))
        self.rt = ui.Field(r, 14, placeholder="What")
        self.rt.pack(side="left")
        self.rw = ui.Field(r, 12, placeholder="tomorrow 7am")
        self.rw.pack(side="left", padx=6)
        ui.Btn(r, "Add", self.add_rem, "secondary", "plus", height=34).pack(side="left")

        b = self.card("Account", "users", T["muted"])
        st = porashona.get_student(self.sub_id)
        ui.label(b, f"{be.pretty(self.sub_id)} · {st['points']} quiz points · class {st['class'] or 'SSC'}", 10,
                 T["text"]).pack(anchor="w")
        ui.Btn(b, "Log out", self.logout, "ghost", None, height=34).pack(anchor="w", pady=(10, 0))

    def get_pass(self):
        try:
            sub_id, info = be.start_subscription(self.sub_id, "", self.district(), self.provider())
        except ValueError as e:
            return self.toast.show(str(e), "error")
        self.pass_ref = info["ref"]
        self.pass_debug = info.get("debug_code")
        self._otp_field()

    def _otp_field(self):
        for w in self.otp_box.winfo_children():
            w.destroy()
        ui.wrap(self.otp_box, "Banglalink sent a confirmation code by SMS. Entering it activates Shohayok Pass "
                              f"(Tk{self.cfg['pricing']['subscription_per_day']:g}/day).", 9, T["muted"], pady=(10, 4))
        if getattr(self, "pass_debug", None):
            ui.Chip(self.otp_box, f"Demo mode: code {self.pass_debug}", T["amber"], 9, dot=True).pack(anchor="w")
        r = tk.Frame(self.otp_box, bg=self.otp_box.cget("bg"))
        r.pack(anchor="w", pady=(6, 0))
        self.otp = ui.Field(r, 10, placeholder="Code")
        self.otp.pack(side="left")
        ui.Btn(r, "Confirm", self.confirm_pass, "primary", "check", height=36).pack(side="left", padx=8)

    def confirm_pass(self):
        try:
            st = be.confirm_subscription(self.sub_id, self.pass_ref, self.otp.get().strip(), self.provider())
        except ValueError as e:
            return self.toast.show(str(e), "error")
        self.toast.show("Shohayok Pass is active!" if st == "active" else f"Status: {st}",
                        "success" if st == "active" else "warn")
        self.show("me")

    def stop_pass(self):
        be.unsubscribe(self.sub_id, self.provider())
        self.toast.show("Pass stopped. You can still use free features.", "info")
        self.show("me")

    def save_district(self):
        d = self.dist.get()
        s = self.sub()
        if s:
            be.upsert_subscriber(self.sub_id, d, s["status"], s["channel"] or "app", s["name"] or "")
        else:
            personal.save_profile(self.sub_id, district=d, consent=True)
        self.toast.show(f"District set to {d}", "success")

    def add_rem(self):
        try:
            rid, due = personal.add_reminder(self.sub_id, self.rt.get().strip() or "Reminder",
                                             self.rw.get().strip() or "tomorrow 8am")
        except ValueError as e:
            return self.toast.show(str(e), "error")
        self.toast.show(f"Reminder set for {due}", "success")
        self.show("me")

    def logout(self):
        self.logged_out = True
        self.destroy()


def main(sub_id):
    CustomerApp(sub_id).mainloop()
