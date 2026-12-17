import tkinter as tk

from ...core import applink as al, backend as be, porashona as pz, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F


class PorashonaPage(Page):
    title = "Porashona"
    subtitle = "Tk2/day study companion on any button phone"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Students", "users", T["blue"])
        self.k2 = KPI(row, "Answers today", "bolt", T["orange"])
        self.k3 = KPI(row, "Average accuracy", "check", T["green"], lambda v: f"{v:.0f}%")
        self.k4 = KPI(row, "Parents receiving reports", "users", T["purple"])
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        row = self.grid_row(3, [2, 1, 0], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row, height=360)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Accuracy by subject", "chart", T["green"], "Where students need help (30 days)")
        self.bars = ui.BarChart(c.body, height=270, prefix="")
        self.bars.pack(fill="both", expand=True)
        c = ui.Card(row, height=360)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Weekly leaderboard", "chart", T["amber"], "Top 3 win sponsored data every Saturday")
        self.lb = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.lb.pack(fill="both", expand=True)

        row = self.grid_row(3, [1, 1, 1])
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Question of the day", "bolt", T["orange"], "Sent at 7:30 to every student")
        self.qotd = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.qotd.pack(fill="x")
        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=9)
        b = c.body
        ui.card_header(b, "Enrol a student", "plus", T["blue"], "Or the student sends REG by SMS")
        ui.form_label(b, "Student's Banglalink number").pack(anchor="w")
        self.num = ui.Field(b, placeholder="019XXXXXXXX")
        self.num.pack(fill="x", pady=(4, 8))
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "Name").grid(row=0, column=0, sticky="w")
        ui.form_label(g, "Class").grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.name = ui.Field(g, 10, placeholder="Optional")
        self.name.grid(row=1, column=0, sticky="ew", pady=(4, 8))
        self.cls = ui.combo(g, ["SSC", "HSC"], "SSC", 6)
        self.cls.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(4, 8), ipady=3)
        ui.form_label(b, "Parent's number (weekly report)").pack(anchor="w")
        self.parent = ui.Field(b, placeholder="Optional")
        self.parent.pack(fill="x", pady=(4, 10))
        ui.Btn(b, "Enrol", self.enrol, "primary", "check").pack(anchor="w")
        c = ui.Card(row)
        c.grid(row=0, column=2, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Latest doubts", "list", T["purple"], "Questions students sent by SMS")
        self.doubts = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.doubts.pack(fill="x")

    def header_actions(self, f):
        ui.Btn(f, "Push today's quiz", lambda: self.job("daily_quiz"), "primary", "send").pack(side="left", padx=4)
        ui.Btn(f, "Parent reports", lambda: self.job("parent_reports"), "secondary", "users").pack(side="left", padx=4)
        ui.Btn(f, "Award prizes", lambda: self.job("weekly_rewards"), "secondary", "chart").pack(side="left", padx=4)

    def job(self, name):
        if al.effective_mode(self.app.cfg) == "applink" and not self.app.confirm(
                "Send real SMS?", "Applink LIVE is on. This sends real SMS to students or parents. Continue?"):
            return
        self.app.run_bg(lambda: scheduler.run(name, self.app.provider(), self.app.cfg),
                        lambda r: (self.app.toast.show(r), self.on_show()), "Job")

    def enrol(self):
        try:
            sid = be.normalize_msisdn(self.num.get())
            pz.register(sid, self.name.get(), self.cls.get(), self.parent.get())
            be.upsert_subscriber(sid, (be.get_subscriber(sid) or {"district": "Dhaka"})["district"], "active", "app",
                                 self.name.get())
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        self.num.set("")
        self.name.set("")
        self.parent.set("")
        self.app.toast.show(f"{be.pretty(sid)} enrolled in Porashona")
        self.on_show()

    def on_show(self):
        s = pz.stats()
        self.k1.set(s["students"], f"{s['doubts']} doubts answered by SMS")
        self.k2.set(s["answers_today"], "USSD + SMS", spark=pz.answers_by_day(14))
        self.k3.set(s["accuracy"], "All answers, all time")
        self.k4.set(s["parents"], "Every Friday 8 pm")
        acc = sorted(pz.subject_accuracy(30), key=lambda x: x[1])
        if acc:
            self.bars.set([a[0][:9] for a in acc], [("Correct %", T["green"], [a[1] for a in acc]),
                                                    ("Answers ÷ 10", T["blue"], [a[2] / 10 for a in acc])])
        self.clear(self.lb)
        bg = self.lb.cget("bg")
        medals = [T["amber"], "#b8c0cc", "#cd7f32"]
        rows = pz.leaderboard(8)
        if not rows:
            ui.label(self.lb, "Load demo data or send QUIZ from Ask Shohayok.", 10, T["muted"]).pack(pady=30)
        for i, r in enumerate(rows):
            f = tk.Frame(self.lb, bg=bg)
            f.pack(fill="x", pady=3)
            cv = tk.Canvas(f, width=26, height=26, bg=bg, highlightthickness=0)
            cv.create_oval(2, 2, 24, 24, fill=medals[i] if i < 3 else T["card2"], outline="")
            cv.create_text(13, 13, text=str(i + 1), fill="#fff" if i < 3 else T["muted"], font=F(8, "bold"))
            cv.pack(side="left")
            ui.label(f, r["name"] or be.pretty(r["sub_id"]), 10, T["text"], "bold").pack(side="left", padx=8)
            ui.label(f, f"{r['pts']} pts", 10, T["orange"], "bold").pack(side="right")
            ui.label(f, f"{r['ok']}/{r['n']}", 8, T["muted"]).pack(side="right", padx=8)
        self.clear(self.qotd)
        q = pz.question_of_the_day()
        bg = self.qotd.cget("bg")
        ui.Chip(self.qotd, q["subject"], T["orange"], 8).pack(anchor="w")
        ui.wrap(self.qotd, q["question"], 12, T["text"], "bold", pady=6)
        for i, o in enumerate(q["options"]):
            ok = i == q["answer"]
            f = tk.Frame(self.qotd, bg=ui.tint(T["green"], 0.85, bg) if ok else T["card2"])
            f.pack(fill="x", pady=2)
            tk.Label(f, text=f"{'ABCD'[i]}) {o}", bg=f.cget("bg"), fg=T["green"] if ok else T["text"],
                     font=F(10, "bold" if ok else "normal")).pack(anchor="w", padx=10, pady=4)
        ui.wrap(self.qotd, q["explanation"], 9, T["muted"], pady=(6, 0))
        self.clear(self.doubts)
        bg = self.doubts.cget("bg")
        ds = pz.recent_doubts(5)
        if not ds:
            ui.label(self.doubts, "No doubts yet. Ask one on Ask Shohayok.", 10, T["muted"]).pack(pady=20)
        for d in ds:
            f = tk.Frame(self.doubts, bg=bg)
            f.pack(fill="x", pady=4)
            top = tk.Frame(f, bg=bg)
            top.pack(fill="x")
            ui.label(top, d["question"][:44], 10, T["text"], "bold").pack(side="left")
            col = {"ai": T["purple"], "offline-kb": T["teal"]}.get(d["source"], T["muted"])
            ui.Chip(top, {"ai": "AI", "offline-kb": "Offline"}.get(d["source"], "Saved"), col, 7).pack(side="right")
            ui.wrap(f, (d["answer"] or "")[:90], 8, T["muted"])
