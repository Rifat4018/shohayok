import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class RiskMapPage(Page):
    title = "Risk Map"
    subtitle = "Shotorko: weather and river risk for every district"

    def build(self):
        row = self.grid_row(3, [2, 1, 0], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        mc = ui.Card(row, pad=14)
        mc.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(mc.body, "Bangladesh", "map", T["orange"], "Click a district for details · pulsing = WARNING or DANGER")
        self.map = ui.MapView(mc.body, height=540, on_click=self.select)
        self.map.pack(fill="both", expand=True)
        leg = tk.Frame(mc.body, bg=mc.body.cget("bg"))
        leg.pack(fill="x")
        for lvl in ("NORMAL", "WATCH", "WARNING", "DANGER"):
            ui.Chip(leg, lvl.title(), T[ui.LEVEL_COLORS[lvl]], 8, dot=True).pack(side="left", padx=(0, 6))
        self.detail = tk.Frame(mc.body, bg=mc.body.cget("bg"))
        self.detail.pack(fill="x", pady=(8, 0))

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        c = ui.Card(col)
        c.pack(fill="x")
        right = ui.card_header(c.body, "District scan", "refresh", T["blue"], "16 districts · 3-day forecast + 7-day river")
        self.spin = ui.Spinner(right)
        self.spin.pack()
        self.prog = ui.Progress(c.body, 8, T["blue"])
        self.prog.pack(fill="x", pady=(0, 8))
        self.scan_lbl = ui.label(c.body, "Not scanned yet", 9, T["muted"])
        self.scan_lbl.pack(anchor="w")
        counts = tk.Frame(c.body, bg=c.body.cget("bg"))
        counts.pack(fill="x", pady=10)
        self.count_lbls = {}
        for i, lvl in enumerate(("NORMAL", "WATCH", "WARNING", "DANGER")):
            counts.columnconfigure(i, weight=1)
            box = tk.Frame(counts, bg=ui.tint(T[ui.LEVEL_COLORS[lvl]], 0.86, c.body.cget("bg")))
            box.grid(row=0, column=i, sticky="ew", padx=3)
            n = tk.Label(box, text="–", bg=box.cget("bg"), fg=T[ui.LEVEL_COLORS[lvl]], font=F(16, "bold"))
            n.pack(pady=(6, 0))
            tk.Label(box, text=lvl.title(), bg=box.cget("bg"), fg=T["muted"], font=F(8)).pack(pady=(0, 6))
            self.count_lbls[lvl] = n
        bb = tk.Frame(c.body, bg=c.body.cget("bg"))
        bb.pack(fill="x")
        ui.Btn(bb, "Scan all districts", self.do_scan, "primary", "refresh").pack(side="left")
        self.bulk_btn = ui.Btn(bb, "Alert risky districts", self.bulk_alert, "danger", "send")
        self.bulk_btn.pack(side="left", padx=8)

        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        right = ui.card_header(c.body, "Auto-alert", "bell", T["red"], f"Scan every {AUTO_ALERT_EVERY_MIN} min, alert once a day")
        on = next(j for j in scheduler.state() if j["name"] == "weather_watch")["enabled"]
        self.auto_t = ui.Toggle(right, on, self.set_auto)
        self.auto_t.pack()
        ui.label(c.body, "When a district reaches WARNING or DANGER, every active subscriber there gets the Bangla + "
                         "English SMS automatically. Keep the app open.", 9, T["muted"], justify="left",
                 wraplength=330).pack(anchor="w")

        c = ui.Card(col)
        c.pack(fill="both", expand=True)
        ui.card_header(c.body, "Districts by risk", "alert", T["amber"])
        self.list = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.list.pack(fill="x")

    def header_actions(self, f):
        ui.Btn(f, "Scan now", self.do_scan, "primary", "refresh").pack()

    def on_show(self):
        self.render()
        if not self.app.risk and not self.app.scanning:
            self.do_scan()

    def set_auto(self, on):
        if on and al.effective_mode(self.app.cfg) == "applink":
            if not messagebox.askyesno("Auto-alert", "Applink LIVE is on. Auto-alert will send real SMS to subscribers "
                                                     "when a district reaches WARNING or DANGER. Turn it on?"):
                return False
        scheduler.set_enabled("weather_watch", on)
        if on and not self.app.cfg.get("automations_on"):
            self.app.toast.show("Auto-alert enabled. Also switch on Automations (Automations page) to run it.", "warn", 5000)
        else:
            self.app.toast.show("Auto-alert on: checking every 30 minutes" if on else "Auto-alert off", "info")

    def do_scan(self):
        if self.app.scanning:
            return
        self.spin.start()
        self.prog.set(0.02)
        self.scan_lbl.configure(text="Scanning…")

        def progress(i, total, d, res):
            if ui.alive(self.prog):
                self.prog.set(i / total)
                self.scan_lbl.configure(text=f"{i}/{total} · {d}" + (" (failed)" if isinstance(res, Exception) else ""))
                self.render()

        def done():
            if ui.alive(self.spin):
                self.spin.stop()
                self.scan_lbl.configure(text=f"Last scan {self.app.last_scan} · {len(self.app.risk)}/16 districts")
                self.render()
                if not self.app.risk:
                    return self.app.toast.show("Could not reach the weather service. Check your internet.", "error", 5000)
                bad = [d for d, r in self.app.risk.items() if r["level"] in ("WARNING", "DANGER")]
                self.app.toast.show(f"Scan done: {len(bad)} district(s) at WARNING or DANGER" if bad else
                                    "Scan done: no district above WATCH", "warn" if bad else "success")
        self.app.scan(progress=progress, done=done)
        self.app.after(25000, lambda: ui.alive(self.spin) and not self.app.scanning and self.spin.stop())

    def render(self):
        risk = self.app.risk
        reps = be.reports_by_district()
        pts = []
        for d, (lat, lon) in be.DISTRICTS.items():
            r = risk.get(d)
            lvl = r["level"] if r else None
            col = T[ui.LEVEL_COLORS[lvl]] if lvl else T["faint"]
            info = ([f"{lvl} · now {r.get('now_temp', '?')}°C", f"Rain {r['rain_mm']:.0f} mm · Wind {r['wind_kmh']:.0f} km/h",
                     f"Max {r['tmax_c']:.0f}°C" + (f" · River x{r['river_ratio']:.1f}" if r.get('river_ratio') else "")]
                    if r else ["Not scanned"])
            info.append(f"{len(be.active_in_district(d))} subscribers · {reps.get(d, (0, 0))[0]} network reports")
            pts.append({"name": d, "lat": lat, "lon": lon, "color": col, "r": 7, "info": info,
                        "pulse": lvl in ("WARNING", "DANGER")})
        self.map.set_points(pts)
        counts = {k: 0 for k in self.count_lbls}
        for r in risk.values():
            counts[r["level"]] += 1
        for k, lbl in self.count_lbls.items():
            lbl.configure(text=str(counts[k]) if risk else "–")
        for w in self.list.winfo_children():
            w.destroy()
        order = {"DANGER": 0, "WARNING": 1, "WATCH": 2, "NORMAL": 3}
        bg = self.list.cget("bg")
        for d, r in sorted(risk.items(), key=lambda kv: (order[kv[1]["level"]], kv[0]))[:9]:
            f = tk.Frame(self.list, bg=bg, cursor="hand2")
            f.pack(fill="x", pady=3)
            ui.Chip(f, r["level"].title(), T[ui.LEVEL_COLORS[r["level"]]], 8, dot=True).pack(side="left")
            ui.label(f, d, 10, T["text"], "bold").pack(side="left", padx=8)
            ui.label(f, f"{r['rain_mm']:.0f}mm · {r['tmax_c']:.0f}°C", 9, T["muted"]).pack(side="right")
            for w in (f,) + tuple(f.winfo_children()):
                w.bind("<Button-1>", lambda e, d=d: self.select(d))
        if not risk:
            ui.label(self.list, "Press Scan to load all districts.", 9, T["muted"]).pack(anchor="w")

    def select(self, d):
        self.map.selected = d
        self.map._draw()
        for w in self.detail.winfo_children():
            w.destroy()
        bg = self.detail.cget("bg")
        r = self.app.risk.get(d)
        ui.label(self.detail, d, 14, T["text"], "bold").pack(side="left")
        if r:
            ui.Chip(self.detail, r["level"], T[ui.LEVEL_COLORS[r["level"]]], dot=True).pack(side="left", padx=10)
            for ic, txt in (("rain", f"{r['rain_mm']:.0f} mm"), ("thermo", f"{r['tmax_c']:.0f}°C"),
                            ("wind", f"{r['wind_kmh']:.0f} km/h")):
                ui.Icon(self.detail, ic, 16, T["muted"]).pack(side="left", padx=(10, 2))
                ui.label(self.detail, txt, 10, T["muted"]).pack(side="left")
        def compose():
            self.app.show("alerts")
            self.app.pages["alerts"].load(d)
        ui.Btn(self.detail, "Alert", compose, "primary", "send", height=34).pack(side="right")

    def bulk_alert(self):
        targets = [(d, r) for d, r in self.app.risk.items() if r["level"] in ("WARNING", "DANGER")]
        if not targets:
            return self.app.toast.show("No district is at WARNING or DANGER right now", "info")
        p = self.app.provider()
        if not p:
            return
        names = ", ".join(d for d, _ in targets)
        if not messagebox.askyesno("Alert risky districts", f"Send alerts to subscribers in: {names}?"):
            return
        for d, r in targets:
            self.app.run_bg(lambda d=d, r=r: be.send_district_alert(d, be.build_alert_text(d, r), r["level"], p),
                            lambda res, d=d: self.app.toast.show(f"{d}: alert sent to {res['sent']} subscriber(s)"), "Alert")




class AlertsPage(Page):
    title = "Alerts"
    subtitle = "Turn a forecast into a Bangla + English SMS for one district"

    def build(self):
        row = self.grid_row(3, [2, 1, 0], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        b = c.body
        bar = tk.Frame(b, bg=b.cget("bg"))
        bar.pack(fill="x")
        ui.form_label(bar, "District").pack(anchor="w")
        r = tk.Frame(bar, bg=b.cget("bg"))
        r.pack(fill="x", pady=(4, 14))
        self.district = ui.combo(r, be.DISTRICT_LIST, "Kurigram", 18)
        self.district.pack(side="left", ipady=3)
        ui.Btn(r, "Check forecast", self.check, "primary", "cloud").pack(side="left", padx=10)
        self.spin = ui.Spinner(r)
        self.spin.pack(side="left")
        self.banner = tk.Canvas(b, height=64, bg=b.cget("bg"), highlightthickness=0)
        self.banner.pack(fill="x")
        self.banner.bind("<Configure>", lambda e: self._banner())
        self.days = tk.Frame(b, bg=b.cget("bg"))
        self.days.pack(fill="x", pady=14)
        ui.form_label(b, "Message (you can edit)").pack(anchor="w")
        self.msg = tk.Text(b, height=5, wrap="word", font=F(11), bg=T["input"], fg=T["text"], relief="flat",
                           insertbackground=T["text"], highlightthickness=1, highlightbackground=T["border"],
                           highlightcolor=T["orange"], padx=12, pady=10)
        self.msg.pack(fill="x", pady=(4, 12))
        self.msg.bind("<KeyRelease>", lambda e: self._preview())
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        self.recip = ui.Chip(r, "0 subscribers", T["blue"], dot=True)
        self.recip.pack(side="left")
        ui.Btn(r, "Send via Applink SMS", self.send, "primary", "send").pack(side="right")
        self.risk = None
        self._banner()

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Phone preview", "phone", T["teal"], "How the subscriber sees it")
        self.phone = ui.Phone(c.body)
        self.phone.pack()
        self.phone.sms("Shohayok", "Check a forecast to create an alert.")

        c = ui.Card(self.body)
        c.pack(fill="x")
        ui.card_header(c.body, "Alert history", "clock", T["purple"])
        f, self.tree = ui.table(c.body, ("Sent", "District", "Level", "Recipients", "Message"), (150, 110, 100, 90, 520), 6)
        f.pack(fill="x")

    def load(self, d):
        self.district.set(d)
        self.check()

    def on_show(self):
        self.tree.delete(*self.tree.get_children())
        lv = {"NORMAL": "green", "WATCH": "blue", "WARNING": "amber", "DANGER": "red"}
        for i, r in enumerate(be.list_alerts(30)):
            self.tree.insert("", "end", values=(r["sent_at"], r["district"], r["level"], r["recipients"],
                                                r["message"].replace("\n", "  ")[:110]),
                             tags=(("odd",) if i % 2 else ()) + (lv.get(r["level"], "muted"),))

    def _banner(self):
        c = self.banner
        c.delete("all")
        w = c.winfo_width()
        if self.risk:
            lvl = self.risk["level"]
            col = T[ui.LEVEL_COLORS[lvl]]
            reasons = ", ".join(self.risk["reasons_en"]) or "No major weather risk in the next 3 days"
        else:
            col, lvl, reasons = T["muted"], "NO DATA", "Pick a district and check the forecast"
        ui.rrect(c, 0, 0, w, 62, 14, fill=ui.tint(col, 0.84, c.cget("bg")), outline=ui.tint(col, 0.6, c.cget("bg")))
        c.create_oval(14, 13, 50, 49, fill=col, outline="")
        ui.icon(c, "alert" if lvl in ("WARNING", "DANGER") else "shield", 32, 31, 18, "#ffffff", bg=col)
        c.create_text(64, 20, text=lvl, anchor="w", fill=col, font=F(13, "bold"))
        c.create_text(64, 42, text=reasons, anchor="w", fill=T["text"], font=F(10))

    def check(self):
        d = self.district.get()

        def done(res):
            w, risk = res
            self.risk = risk
            self._banner()
            for x in self.days.winfo_children():
                x.destroy()
            dd = w.get("daily", {})
            for i, day in enumerate(dd.get("time", [])[:3]):
                self.days.columnconfigure(i, weight=1)
                tile = ui.Card(self.days, pad=14, fill=T["card2"], height=136)
                tile.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 2 else 6))
                tb = tile.body
                rain = dd["precipitation_sum"][i] or 0
                ic = "rain" if rain >= 5 else ("cloud" if rain > 0.5 else "sun")
                top = tk.Frame(tb, bg=tb.cget("bg"))
                top.pack(fill="x")
                ui.label(top, time.strftime("%a %d", time.strptime(day, "%Y-%m-%d")), 10, T["muted"], "bold").pack(side="left")
                ui.Icon(top, ic, 22, T["blue"] if ic != "sun" else T["amber"]).pack(side="right")
                ui.label(tb, f"{dd['temperature_2m_max'][i]:.0f}° / {dd['temperature_2m_min'][i]:.0f}°", 17, T["text"], "bold").pack(anchor="w")
                ui.label(tb, f"Rain {rain:.0f} mm", 9, T["muted"]).pack(anchor="w")
                ui.label(tb, f"Wind {dd['wind_speed_10m_max'][i]:.0f} km/h", 9, T["muted"]).pack(anchor="w")
            self.msg.delete("1.0", "end")
            self.msg.insert("1.0", be.build_alert_text(d, risk))
            self._preview()
            self.recip.set(f"{len(be.active_in_district(d))} subscribers in {d}", T["blue"])
        self.app.run_bg(lambda: be.district_risk(d), done, "Forecast", self.spin)

    def _preview(self):
        self.phone.sms("Shohayok", self.msg.get("1.0", "end").strip() or "…")

    def send(self):
        if not self.risk:
            return self.app.toast.show("Check a forecast first", "info")
        p = self.app.provider()
        if not p:
            return
        d, text = self.district.get(), self.msg.get("1.0", "end").strip()
        self.app.run_bg(lambda: be.send_district_alert(d, text, self.risk["level"], p),
                        lambda r: (self.app.toast.show(f"Alert sent to {r['sent']} subscriber(s) in {d}"), self.on_show()),
                        "Send")


