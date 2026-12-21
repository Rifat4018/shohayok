import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class LogsPage(Page):
    title = "Activity Log"
    subtitle = "Every request, response and callback"

    def build(self):
        c = ui.Card(self.body)
        c.pack(fill="both", expand=True)
        b = c.body
        right = ui.card_header(b, "Events", "list", T["blue"])
        ui.PulseDot(right, T["green"]).pack(side="left")
        ui.label(right, "auto-refresh", 8, T["green"], "bold").pack(side="left", padx=(4, 14))
        self.flt = ui.Segmented(right, [("all", "All"), ("applink", "Applink"), ("callback", "Callbacks"),
                                        ("mock", "Demo"), ("open-meteo", "Weather")], "all", lambda v: self.refresh(), 32)
        self.flt.pack(side="left")
        self.search = ui.Field(b, placeholder="Filter text…")
        self.search.pack(fill="x", pady=(0, 10))
        self.search.bind_key(self.refresh)
        f, self.tree = ui.table(b, ("Time", "Source", "Action", "Detail"), (150, 100, 220, 700), 20)
        f.pack(fill="both", expand=True)

    def on_show(self):
        self.refresh()

    def tick(self):
        self.refresh()

    def refresh(self):
        q = self.search.get().lower()
        flt = self.flt.value
        sel = self.tree.yview()
        self.tree.delete(*self.tree.get_children())
        col = {"applink": "orange", "callback": "purple", "mock": "amber", "open-meteo": "blue", "server": "green"}
        i = 0
        for r in be.recent_log(400):
            if flt != "all" and r["source"] != flt:
                continue
            vals = (r["ts"], r["source"], r["action"], r["detail"])
            if q and q not in " ".join(str(v) for v in vals).lower():
                continue
            tags = (("odd",) if i % 2 else ()) + (col.get(r["source"], "muted"),)
            if "error" in (r["action"] or "") or '"statusCode": "E' in (r["detail"] or ""):
                tags = tags + ("red",)
            self.tree.insert("", "end", values=vals, tags=tags)
            i += 1
        self.tree.yview_moveto(sel[0])
