import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class NetworkPage(Page):
    title = "Network Care"
    subtitle = "Customers report coverage problems; Banglalink gets a ranked fix list"

    def build(self):
        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        mc = ui.Card(row, pad=14)
        mc.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(mc.body, "Report density", "signal", T["red"], "Bigger dot = more reports · colour = average severity")
        self.map = ui.MapView(mc.body, height=540)
        self.map.pack(fill="both", expand=True)

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        c = ui.Card(col)
        c.pack(fill="x")
        b = c.body
        ui.card_header(b, "New report", "plus", T["orange"])
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "District").grid(row=0, column=0, sticky="w")
        ui.form_label(g, "Problem").grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.district = ui.combo(g, be.DISTRICT_LIST, "Kurigram", 12)
        self.district.grid(row=1, column=0, sticky="ew", pady=(4, 10), ipady=3)
        self.issue = ui.combo(g, be.ISSUES, be.ISSUES[1], 12)
        self.issue.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 10), ipady=3)
        ui.form_label(b, "Area / union / road").pack(anchor="w")
        self.area = ui.Field(b, placeholder="e.g. Chilmari char")
        self.area.pack(fill="x", pady=(4, 10))
        self.sev = ui.Slider(b, "Severity", 1, 5, 3, 1, "{:.0f} / 5", color=T["red"])
        self.sev.pack(fill="x", pady=(0, 12))
        ui.Btn(b, "Submit report", self.submit, "primary", "send").pack(anchor="w")

        c = ui.Card(col)
        c.pack(fill="both", expand=True, pady=(18, 0))
        right = ui.card_header(c.body, "Fix list", "alert", T["red"], "Ranked by reports × severity")
        ui.Btn(right, "CSV", self.export, "ghost", "download", height=30).pack()
        self.hot = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.hot.pack(fill="both", expand=True)

    def on_show(self):
        reps = be.reports_by_district()
        pts = []
        for d, (lat, lon) in be.DISTRICTS.items():
            n, s = reps.get(d, (0, 0))
            if n:
                col = T["amber"] if s < 3.2 else (ui.blend(T["amber"], T["red"], 0.5) if s < 3.8 else T["red"])
            else:
                col = T["faint"]
            pts.append({"name": d, "lat": lat, "lon": lon, "color": col, "r": 5 + min(14, n * 1.2),
                        "pulse": n >= 8, "info": [f"{n} reports", f"Average severity {s or 0:.1f} / 5"]})
        self.map.set_points(pts)
        for w in self.hot.winfo_children():
            w.destroy()
        bg = self.hot.cget("bg")
        for i, r in enumerate(be.hotspots(7)):
            f = tk.Frame(self.hot, bg=bg)
            f.pack(fill="x", pady=5)
            ui.label(f, f"{i + 1:02d}", 10, T["faint"], "bold").pack(side="left")
            box = tk.Frame(f, bg=bg)
            box.pack(side="left", padx=10)
            ui.label(box, r["area"], 10, T["text"], "bold").pack(anchor="w")
            ui.label(box, f"{r['district']} · {r['reports']} reports", 8, T["muted"]).pack(anchor="w")
            ui.SeverityBar(f, r["avg_sev"], 5, 90).pack(side="right", pady=8)

    def submit(self):
        try:
            be.add_network_report(self.district.get(), self.area.get(), self.issue.get(), int(self.sev.value), channel="app")
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        self.area.set("")
        self.app.toast.show("Report saved and added to the fix list")
        self.on_show()

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="network_hotspots.csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            self.app.toast.show(f"Saved {be.export_hotspots_csv(path)} hotspots to CSV")


