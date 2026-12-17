import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class EarningsPage(Page):
    title = "Banglalink Earnings"
    subtitle = "Drag the sliders: projections from these assumptions"

    SLIDERS = [("business", "start_subscribers", "Subscribers in month 1", 100, 5000, 100, "{:,.0f}"),
               ("business", "monthly_growth_pct", "Monthly growth", 0, 100, 5, "{:.0f}%"),
               ("business", "monthly_churn_pct", "Monthly churn", 0, 40, 1, "{:.0f}%"),
               ("pricing", "subscription_per_day", "Subscription price / day", 1, 10, 0.5, "৳{:g}"),
               ("business", "charge_success_pct", "Daily charge success", 20, 100, 5, "{:.0f}%"),
               ("business", "developer_share_pct", "Developer share", 10, 90, 5, "{:.0f}%")]
    ADV = [("pricing", "premium_report", "Premium price ৳"), ("pricing", "ussd_per_menu", "USSD ৳ / menu"),
           ("business", "premium_buyers_pct", "Premium buyers %"), ("business", "ussd_menus_per_user_month", "USSD menus / user / month"),
           ("business", "customers_in_hotspots", "BL customers in problem areas"), ("business", "arpu_bdt", "BL ARPU ৳ / month"),
           ("business", "churn_reduction_pct", "Churn reduced by fixes %"),
           ("business", "sponsor_bdt_month", "Quiz sponsors ৳ / month"),
           ("business", "agent_commission_pct", "Agent commission %"),
           ("business", "middleman_fee_bdt", "Broker fee per govt task ৳")]

    def build(self):
        row = self.grid_row(3)
        self.h = {}
        for i, (k, lbl, ic, col, fmt) in enumerate((("gross", "6-month gross revenue", "money", T["orange"], ui.fmt_money),
                                                    ("bl", "Banglalink earns (6 months)", "bolt", T["green"], ui.fmt_money),
                                                    ("subs", "Subscribers by month 6", "users", T["blue"], lambda v: f"{v:,.0f}"))):
            c = ui.Card(row, height=104)
            c.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 9, 0 if i == 2 else 9))
            ui.Icon(c.body, ic, 18, col, circle=ui.tint(col, 0.8), pad=11).pack(side="left")
            box = tk.Frame(c.body, bg=c.body.cget("bg"))
            box.pack(side="left", padx=14)
            ui.label(box, lbl, 9, T["muted"]).pack(anchor="w")
            self.h[k] = ui.Counter(box, fmt, 22, col if k == "bl" else None)
            self.h[k].pack(anchor="w")

        row = self.grid_row(3, [2, 1, 0], uniform=False)
        row.columnconfigure(0, weight=2)
        row.columnconfigure(1, weight=1)
        c = ui.Card(row, height=380)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        right = ui.card_header(c.body, "Monthly revenue split", "chart", T["orange"], "Banglalink share vs developer share")
        ui.Btn(right, "Export CSV", self.export, "ghost", "download", height=30).pack()
        self.bars = ui.BarChart(c.body, height=280)
        self.bars.pack(fill="both", expand=True)
        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Assumptions", "settings", T["blue"])
        self.sliders = {}
        for sec, key, lbl, lo, hi, st, fmt in self.SLIDERS:
            s = ui.Slider(c.body, lbl, lo, hi, float(self.app.cfg[sec][key]), st, fmt,
                          command=lambda v, sec=sec, key=key: self.changed(sec, key, v))
            s.pack(fill="x", pady=4)
            self.sliders[(sec, key)] = s

        row = self.grid_row(3)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Who earns what", "money", T["green"], "Applink revenue split, 6 months")
        mid = tk.Frame(c.body, bg=c.body.cget("bg"))
        mid.pack(fill="x")
        self.donut = ui.Donut(mid, 150, 18, "6-month gross")
        self.donut.pack(side="left")
        self.dleg = tk.Frame(mid, bg=mid.cget("bg"))
        self.dleg.pack(side="left", padx=14)
        self.extra = ui.label(c.body, "", 8, T["muted"], justify="left", wraplength=330)
        self.extra.pack(anchor="w", pady=(8, 0))
        c = ui.Card(row, fill=ui.tint(T["purple"], 0.88, T["bg"]))
        c.grid(row=0, column=1, sticky="nsew", padx=9)
        ui.card_header(c.body, "Network-fix value", "signal", T["purple"], "Customers Banglalink keeps per year")
        self.ret_kept = ui.Counter(c.body, lambda v: f"{v:,.0f} customers", 18)
        self.ret_kept.pack(anchor="w")
        self.ret_bdt = ui.Counter(c.body, lambda v: f"≈ {ui.fmt_money(v)} / year", 15, T["purple"])
        self.ret_bdt.pack(anchor="w", pady=(4, 8))
        self.ret_txt = ui.label(c.body, "", 9, T["muted"], justify="left", wraplength=280)
        self.ret_txt.pack(anchor="w")
        c = ui.Card(row)
        c.grid(row=0, column=2, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Advanced", "list", T["muted"])
        g = tk.Frame(c.body, bg=c.body.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        self.adv = {}
        for i, (sec, key, lbl) in enumerate(self.ADV):
            ui.label(g, lbl, 9, T["muted"]).grid(row=i, column=0, sticky="w", pady=2)
            e = tk.Entry(g, width=8, bg=T["input"], fg=T["text"], relief="flat", insertbackground=T["text"],
                         font=F(10), justify="right", highlightthickness=1, highlightbackground=T["border"],
                         highlightcolor=T["orange"])
            e.insert(0, f"{self.app.cfg[sec][key]:g}")
            e.grid(row=i, column=1, sticky="e", pady=2, ipady=2)
            e.bind("<Return>", lambda ev: self.apply_adv())
            e.bind("<FocusOut>", lambda ev: self.apply_adv())
            self.adv[(sec, key)] = e
        self._save_job = None

    def header_actions(self, f):
        ui.Btn(f, "Reset defaults", self.reset, "secondary", "refresh").pack()

    def changed(self, sec, key, v):
        self.app.cfg[sec][key] = v
        self.recalc()
        if self._save_job:
            self.after_cancel(self._save_job)
        self._save_job = self.after(600, lambda: be.save_config(self.app.cfg))

    def apply_adv(self):
        try:
            for (sec, key), e in self.adv.items():
                self.app.cfg[sec][key] = float(e.get())
        except ValueError:
            return self.app.toast.show("Advanced values must be numbers", "error")
        be.save_config(self.app.cfg)
        self.recalc()

    def reset(self):
        for sec in ("pricing", "business"):
            self.app.cfg[sec] = dict(be.DEFAULT_CONFIG[sec])
        be.save_config(self.app.cfg)
        for k in list(self.app.pages):
            if k == "earnings":
                del self.app.pages[k]
        self.destroy()
        self.app.show("earnings")
        self.app.toast.show("Assumptions reset to defaults", "info")

    def on_show(self):
        self.recalc()

    def recalc(self):
        cfg = self.app.cfg
        rows = be.project_revenue(cfg)
        gross = sum(r["gross"] for r in rows)
        bl = sum(r["banglalink"] for r in rows)
        dev = sum(r["developer"] for r in rows)
        self.h["gross"].set(gross)
        self.h["bl"].set(bl)
        self.h["subs"].set(rows[-1]["subscribers"])
        self.bars.set([f"M{r['month']}" for r in rows],
                      [("Banglalink", T["orange"], [r["banglalink"] for r in rows]),
                       ("Developer", T["blue"], [r["developer"] for r in rows])])
        self.donut.set([("Banglalink", bl, T["orange"]), ("Developer", dev, T["blue"])], ui.fmt_money(gross))
        for w in self.dleg.winfo_children():
            w.destroy()
        for name, v, col in (("Banglalink", bl, T["orange"]), ("Developer", dev, T["blue"])):
            r = tk.Frame(self.dleg, bg=self.dleg.cget("bg"))
            r.pack(anchor="w", pady=6)
            ui.Chip(r, f"{v / (gross or 1) * 100:.0f}%", col).pack(side="left")
            box = tk.Frame(r, bg=r.cget("bg"))
            box.pack(side="left", padx=8)
            ui.label(box, name, 9, T["muted"]).pack(anchor="w")
            ui.label(box, ui.fmt_money(v), 11, T["text"], "bold").pack(anchor="w")
        rv = be.retention_value(cfg)
        b = cfg["business"]
        self.ret_kept.set(rv["customers_kept"])
        self.ret_bdt.set(rv["yearly_bdt"])
        sp = sum(r["sponsor"] for r in rows)
        ag = sum(r["agents"] for r in rows)
        self.extra.configure(text=f"Outside Applink: quiz sponsors {ui.fmt_money(sp)} · agent commissions −{ui.fmt_money(ag)} "
                                  f"→ developer net {ui.fmt_money(sum(r['developer_net'] for r in rows))}")
        self.ret_txt.configure(text=f"If fixing reported areas keeps {b['churn_reduction_pct']:g}% of "
                                    f"{b['customers_in_hotspots']:,.0f} customers at ARPU ৳{b['arpu_bdt']:g}/month. "
                                    "Replace with real figures in the proposal.")

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="shohayok_business_plan.csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            be.export_business_csv(path, self.app.cfg)
            self.app.toast.show("Business plan exported")


