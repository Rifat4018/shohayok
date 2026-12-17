import tkinter as tk

from ...core import applink as al, agents, backend as be, demo, kagoj, porashona
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T


class OverviewPage(Page):
    title = "Overview"
    subtitle = "One Banglalink number for every service, on any phone, no internet"

    def build(self):
        row = self.grid_row(4)
        self.k_subs = KPI(row, "Shohayok Pass subscribers", "users", T["blue"])
        self.k_rev = KPI(row, "Revenue this month", "money", T["orange"], ui.fmt_money)
        self.k_stu = KPI(row, "Quiz answers today", "bolt", T["green"])
        self.k_gov = KPI(row, "Govt guides delivered", "shield", T["purple"])
        self.place_cols([self.k_subs, self.k_rev, self.k_stu, self.k_gov])

        row = self.grid_row(3, [2, 1, 1])
        c = ui.Card(row, height=330)
        c.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=(0, 9))
        right = ui.card_header(c.body, "Revenue, last 14 days", "chart", T["orange"], "Pass + mock tests + premium + USSD")
        self.rev_total = ui.label(right, "", 13, T["text"], "bold")
        self.rev_total.pack()
        self.area = ui.AreaChart(c.body, height=220)
        self.area.pack(fill="both", expand=True)
        c = ui.Card(row, height=330)
        c.grid(row=0, column=2, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "What people use", "list", T["purple"], "Messages by service, 30 days")
        self.donut = ui.Donut(c.body, 170, 20, "messages")
        self.donut.pack()
        self.legend = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.legend.pack(pady=(10, 0))

        row = self.grid_row(3)
        c = ui.Card(row, height=372)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        right = ui.card_header(c.body, "Live activity", "bolt", T["teal"], "Every call and callback")
        ui.PulseDot(right, T["green"]).pack(side="left")
        ui.label(right, "LIVE", 8, T["green"], "bold").pack(side="left", padx=4)
        self.feed = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.feed.pack(fill="both", expand=True)
        c = ui.Card(row, height=372)
        c.grid(row=0, column=1, sticky="nsew", padx=9)
        right = ui.card_header(c.body, "Top students this week", "chart", T["green"], "Porashona leaderboard")
        ui.Btn(right, "Open", lambda: self.app.show("porashona"), "ghost", height=30).pack()
        self.lb = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.lb.pack(fill="both", expand=True)
        c = ui.Card(row, height=372)
        c.grid(row=0, column=2, sticky="nsew", padx=(9, 0))
        right = ui.card_header(c.body, "Impact", "shield", T["purple"], "What Shohayok replaced")
        self.impact = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.impact.pack(fill="both", expand=True)
        self._feed_last = None

    def header_actions(self, f):
        ui.Btn(f, "Load demo data", self.seed, "secondary", "plus").pack(side="left", padx=4)
        ui.Btn(f, "Run billing day", lambda: self.app.run_billing(self.on_show), "primary", "bolt").pack(side="left", padx=4)

    def seed(self):
        spin = ui.Spinner(self.app.actions)
        spin.pack(side="left")
        self.app.run_bg(demo.load_all, lambda _: (spin.destroy(), self.app.toast.show(
            "Demo data loaded: 90 subscribers, 60 students, 140 govt guides, 7 agents"), self.on_show()), "Demo", spin)

    def on_show(self):
        cfg = self.app.cfg
        s = be.dashboard_stats(cfg)
        hist = be.subscribers_by_day(14)
        rev = be.revenue_by_day(14)
        week, prev = sum(v for _, v in rev[-7:]), sum(v for _, v in rev[-14:-7])
        delta = ((week - prev) / prev * 100) if prev else 0
        new7 = hist[-1] - hist[-8] if len(hist) > 7 else 0
        self.k_subs.set(s["active"], f"▲ {new7} new this week" if new7 > 0 else "Load demo data to see growth",
                        T["green"] if new7 > 0 else T["muted"], hist)
        self.k_rev.set(be.month_revenue(), f"{'▲' if delta >= 0 else '▼'} {abs(delta):.0f}% vs last week · BL share "
                       f"{100 - cfg['business']['developer_share_pct']:.0f}%", T["green"] if delta >= 0 else T["red"],
                       [v for _, v in rev])
        ps = porashona.stats()
        self.k_stu.set(ps["answers_today"], f"{ps['students']} students · {ps['accuracy']:.0f}% correct",
                       spark=porashona.answers_by_day(14))
        ks = kagoj.stats(cfg)
        self.k_gov.set(ks["guides"], f"{ks['trackers']} applications tracked")
        self.area.set([d for d, _ in rev], [v for _, v in rev])
        self.rev_total.configure(text=ui.fmt_money(sum(v for _, v in rev)))
        groups = {"Porashona": 0, "Kagoj": 0, "Alerts & network": 0, "Account": 0}
        from ...core import brain
        for r in brain.intent_counts(30):
            i = r["intent"]
            g = ("Porashona" if i.startswith(("quiz", "study", "score", "parent", "class", "mock")) else
                 "Kagoj" if i.startswith(("gov", "track")) else
                 "Alerts & network" if i in ("weather", "network") else "Account")
            groups[g] += r["n"]
        rq = sum(kagoj.requests_by_service().values())
        groups["Kagoj"] += rq
        groups["Porashona"] += ps["answers_today"]
        cols = [T["orange"], T["purple"], T["blue"], T["teal"]]
        segs = [(k, v, c) for (k, v), c in zip(groups.items(), cols)]
        self.donut.set(segs, f"{sum(groups.values()):,}")
        self.clear(self.legend)
        tot = sum(groups.values()) or 1
        for name, v, col in segs:
            f = tk.Frame(self.legend, bg=self.legend.cget("bg"))
            f.pack(side="left", padx=4)
            ui.Chip(f, f"{v / tot * 100:.0f}%", col, 8).pack()
            ui.label(f, name.split()[0], 8, T["muted"]).pack()
        self._feed(force=True)
        self._leaders()
        self._impact(cfg, ps, ks)

    def _feed(self, force=False):
        items = be.activity(7)
        key = items[0]["id"] if items else None
        if key == self._feed_last and not force:
            return
        self._feed_last = key
        self.clear(self.feed)
        bg = self.feed.cget("bg")
        if not items:
            ui.label(self.feed, "No activity yet. Load demo data or try Ask Shohayok.", 10, T["muted"]).pack(pady=30)
        for it in items:
            r = tk.Frame(self.feed, bg=bg)
            r.pack(fill="x", pady=3)
            col = T.get(it["color"], T["muted"])
            ui.Icon(r, it["icon"], 13, col, circle=ui.tint(col, 0.82, bg), pad=7).pack(side="left")
            box = tk.Frame(r, bg=bg)
            box.pack(side="left", fill="x", expand=True, padx=8)
            ui.label(box, it["title"], 9, T["text"], "bold").pack(anchor="w")
            ui.label(box, it["detail"][:46], 8, T["muted"]).pack(anchor="w")
            ui.label(r, be.time_ago(it["ts"]), 8, T["faint"]).pack(side="right")

    def _leaders(self):
        self.clear(self.lb)
        bg = self.lb.cget("bg")
        rows = porashona.leaderboard(6)
        if not rows:
            ui.label(self.lb, "No quiz answers this week yet.", 10, T["muted"]).pack(pady=30)
        medals = [T["amber"], "#b8c0cc", "#cd7f32"]
        for i, r in enumerate(rows):
            f = tk.Frame(self.lb, bg=bg)
            f.pack(fill="x", pady=4)
            cv = tk.Canvas(f, width=28, height=28, bg=bg, highlightthickness=0)
            col = medals[i] if i < 3 else T["card2"]
            cv.create_oval(2, 2, 26, 26, fill=col, outline="")
            cv.create_text(14, 14, text=str(i + 1), fill="#ffffff" if i < 3 else T["muted"], font=ui.F(9, "bold"))
            cv.pack(side="left")
            box = tk.Frame(f, bg=bg)
            box.pack(side="left", padx=8)
            ui.label(box, r["name"] or be.pretty(r["sub_id"]), 10, T["text"], "bold").pack(anchor="w")
            ui.label(box, f"{r['class'] or 'SSC'} · {r['ok']}/{r['n']} correct · streak {r['streak'] or 0}", 8, T["muted"]).pack(anchor="w")
            ui.label(f, f"{r['pts']} pts", 10, T["orange"], "bold").pack(side="right")

    def _impact(self, cfg, ps, ks):
        self.clear(self.impact)
        bg = self.impact.cget("bg")
        ag = agents.stats(cfg)
        items = [("shield", T["purple"], ui.fmt_money(ks["saved_bdt"]), "broker fees avoided (est.)"),
                 ("users", T["green"], f"{ps['parents']}", "parents get weekly reports"),
                 ("signal", T["red"], f"{be.dashboard_stats(cfg)['reports']}", "network problems reported"),
                 ("globe", T["blue"], f"{ag['agents']} agents · {ag['referrals']} sign-ups", "Gram Shohayok network")]
        for ic, col, big, small in items:
            f = tk.Frame(self.impact, bg=bg)
            f.pack(fill="x", pady=7)
            ui.Icon(f, ic, 15, col, circle=ui.tint(col, 0.8, bg), pad=9).pack(side="left")
            box = tk.Frame(f, bg=bg)
            box.pack(side="left", padx=10)
            ui.label(box, big, 13, T["text"], "bold").pack(anchor="w")
            ui.label(box, small, 8, T["muted"]).pack(anchor="w")
        ui.label(self.impact, "Estimates use the assumptions on BL Earnings.", 7, T["faint"]).pack(anchor="w", pady=(6, 0))

    def tick(self):
        self._feed()
