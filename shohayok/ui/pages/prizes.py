import tkinter as tk
from datetime import date, timedelta

from ...core import applink as al, backend as be, rewards
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T


class PrizesPage(Page):
    title = "Prize Challenge"
    subtitle = "Daily 5-question challenge, coins, streaks, weekly recharge prizes"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Players today", "users", T["orange"])
        self.k2 = KPI(row, "Players this week", "chart", T["blue"])
        self.k3 = KPI(row, "This week's prize pool", "money", T["green"], lambda v: f"৳{v:,.0f}")
        self.k4 = KPI(row, "Prizes to send", "clock", T["red"], lambda v: f"৳{v:,.0f}")
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "This week's leaderboard", "chart", T["orange"],
                       "Score = correct answers + streak bonus. Green = wins a prize.")
        f, self.tree = ui.table(c.body, ("#", "Player", "District", "Days", "Score", "Prize"),
                                (36, 170, 100, 50, 60, 110), 10)
        f.pack(fill="both", expand=True)

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Players per day", "users", T["blue"], "Daily habit = retention = revenue")
        self.area = ui.AreaChart(c.body, height=150, color=T["blue"], prefix="")
        self.area.pack(fill="x")
        ui.label(c.body, "District battle (avg score per player)", 10, T["text"], "bold").pack(anchor="w", pady=(12, 4))
        self.bars = ui.BarChart(c.body, height=150, prefix="")
        self.bars.pack(fill="x")

        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Prize payouts", "money", T["green"],
                       "Applink has no recharge API: send the recharge, then mark paid with its reference.")
        f, self.pay = ui.table(c.body, ("Week", "Rank", "Number", "Prize", "Status", "Reference"),
                               (90, 50, 120, 150, 70, 130), 7)
        f.pack(fill="both", expand=True)
        r = tk.Frame(c.body, bg=c.body.cget("bg"))
        r.pack(fill="x", pady=(10, 0))
        self.ref = ui.Field(r, 16, placeholder="Recharge / trx reference")
        self.ref.pack(side="left")
        ui.Btn(r, "Mark paid", self.mark_paid, "primary", "check", height=34).pack(side="left", padx=8)
        ui.Btn(r, "Void", self.void, "ghost", "x", height=34).pack(side="left")
        ui.Btn(r, "Close last week now", self.close_week, "secondary", "play", height=34).pack(side="right")

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        ui.card_header(b, "Prize rules", "settings", T["purple"])
        rc = rewards.cfg(self.app.cfg)
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "Pool = % of your earnings").grid(row=0, column=0, sticky="w")
        self.pct = ui.Field(g, 5, value=str(rc["prize_pool_pct"]))
        self.pct.grid(row=0, column=1, sticky="w", padx=8, pady=3)
        ui.form_label(g, "Prize ladder (Tk)").grid(row=1, column=0, sticky="w")
        self.ladder = ui.Field(g, 24, value=", ".join(str(x) for x in rc["ladder"]))
        self.ladder.grid(row=1, column=1, sticky="ew", padx=8, pady=3)
        ui.form_label(g, "Min. days played").grid(row=2, column=0, sticky="w")
        self.mind = ui.Field(g, 5, value=str(rc["min_days"]))
        self.mind.grid(row=2, column=1, sticky="w", padx=8, pady=3)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=6)
        self.need_pass = ui.Toggle(r, rc["prize_requires_pass"])
        self.need_pass.pack(side="left")
        ui.label(r, "Prizes only for Shohayok Pass users", 9, T["text"]).pack(side="left", padx=8)
        ui.Btn(b, "Save rules", self.save, "primary", "check", height=32).pack(anchor="w", pady=(4, 8))
        self.pool_txt = ui.wrap(b, "", 9, T["muted"])
        ui.wrap(b, "Players: PLAY · COINS · TOP · REDEEM MOCK / AI by SMS, or USSD menu 6. Coins buy a free mock "
                   "test or extra AI answers. No random draws: prizes go by score only.", 9, T["muted"], pady=(8, 0))

    def save(self):
        r = self.app.cfg.setdefault("rewards", {})
        try:
            r["prize_pool_pct"] = float(self.pct.get())
            r["ladder"] = [int(x) for x in self.ladder.get().replace(" ", "").split(",") if x]
            r["min_days"] = int(self.mind.get())
        except ValueError:
            return self.app.toast.show("Numbers only, ladder like 200, 100, 50", "error")
        r["prize_requires_pass"] = bool(self.need_pass.value)
        be.save_config(self.app.cfg)
        self.app.toast.show("Prize rules saved", "success")
        self.on_show()

    def _selected(self):
        sel = self.pay.selection()
        if not sel:
            self.app.toast.show("Select a payout row first", "error")
        return int(sel[0]) if sel else None

    def mark_paid(self):
        pid = self._selected()
        if pid is None:
            return
        try:
            rewards.mark_paid(pid, self.ref.get())
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        self.ref.set("")
        self.on_show()

    def void(self):
        pid = self._selected()
        if pid is not None:
            rewards.void(pid)
            self.on_show()

    def close_week(self):
        self.app.run_bg(lambda: rewards.close_week(self.app.provider(), c=self.app.cfg),
                        lambda m: (self.app.toast.show(m, "success"), self.on_show()), "Prizes")

    def on_show(self):
        st = rewards.stats()
        pool = rewards.prize_pool(c=self.app.cfg)
        rc = rewards.cfg(self.app.cfg)
        self.k1.set(st["players_today"], "finished today's challenge")
        self.k2.set(st["players_week"], f"avg streak {st['avg_streak']} days")
        self.k3.set(pool["pool"], f"{rc['prize_pool_pct']:g}% of your ৳{pool['developer']:,.0f}"
                    + (" · scaled" if pool["scaled"] else ""))
        self.k4.set(st["pending_tk"], f"৳{st['paid_tk']:,.0f} paid so far")
        self.pool_txt.config(text=f"This week: pool ৳{pool['pool']:,.0f}, prizes "
                                  f"{', '.join(str(p) for p in pool['prizes'] if p) or 'none yet (no revenue yet)'}. "
                                  "The pool grows with real subscription revenue.")
        self.tree.delete(*self.tree.get_children())
        el = [x for x in rewards.leaderboard(limit=200) if rewards.eligible(x, self.app.cfg)]
        prize_of = {x["sub_id"]: p for x, p in zip(el, pool["prizes"]) if p}
        for i, x in enumerate(rewards.leaderboard(limit=60), 1):
            p = prize_of.get(x["sub_id"])
            tag = "green" if p else ("odd" if i % 2 else "")
            self.tree.insert("", "end", values=(i, x["name"] or be.pretty(x["sub_id"]), x["district"], x["days"],
                                                x["score"], f"৳{p}" if p else ("not eligible" if not
                                                                               rewards.eligible(x, self.app.cfg) else "")),
                             tags=(tag,) if tag else ())
        days = be._days(14)
        self.area.set([d.strftime("%d %b") for d in days], rewards.players_by_day(14))
        bat = rewards.district_battle()[:6]
        self.bars.set([d[:8] for d, _, _ in bat], [("Avg score", T["orange"], [v for _, v, _ in bat])])
        self.pay.delete(*self.pay.get_children())
        for x in rewards.payouts():
            self.pay.insert("", "end", iid=str(x["id"]), values=(x["week"], x["rank"], be.pretty(x["sub_id"]),
                                                                f"৳{x['amount']:g} {x['kind']}", x["status"],
                                                                x["ref"] or ""),
                            tags=("amber",) if x["status"] == "pending" else ())
