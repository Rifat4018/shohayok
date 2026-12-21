import tkinter as tk
from datetime import date, timedelta

from ...core import backend as be, career, personal
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T


class CareerPage(Page):
    title = "Career & Reminders"
    subtitle = "Jobs, scholarships and deadlines, plus personal reminders by SMS"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Open opportunities", "list", T["purple"])
        self.k2 = KPI(row, "Closing this week", "clock", T["red"])
        self.k3 = KPI(row, "Followers", "users", T["blue"])
        self.k4 = KPI(row, "Pending reminders", "calendar", T["green"])
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Opportunities", "list", T["purple"],
                       "Every item needs a source and date. SAMPLE rows are demo data and never sent live.")
        f, self.tree = ui.table(c.body, ("Kind", "Title · Organisation", "Deadline", "Source"),
                                (80, 330, 90, 120), 10)
        f.pack(fill="both", expand=True)
        r = tk.Frame(c.body, bg=c.body.cget("bg"))
        r.pack(fill="x", pady=(10, 0))
        ui.Btn(r, "Delete selected", self.delete, "ghost", "x", height=30).pack(side="left")
        ui.Btn(r, "Load samples", self.samples, "ghost", "plus", height=30).pack(side="left", padx=6)

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        ui.card_header(b, "Add from a real circular", "plus", T["green"])
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        self.f = {}
        fields = (("title", "Title", ""), ("org", "Organisation", ""), ("deadline", "Deadline (YYYY-MM-DD)",
                  (date.today() + timedelta(days=14)).isoformat()), ("url", "Link", "https://"),
                  ("source", "Source (paper / website)", ""), ("published", "Published (YYYY-MM-DD)",
                                                                date.today().isoformat()))
        for i, (k, lbl, v) in enumerate(fields):
            ui.form_label(g, lbl).grid(row=(i // 2) * 2, column=i % 2, sticky="w", padx=(0 if i % 2 == 0 else 8, 0))
            self.f[k] = ui.Field(g, 12, value=v)
            self.f[k].grid(row=(i // 2) * 2 + 1, column=i % 2, sticky="ew", pady=(4, 8),
                           padx=(0 if i % 2 == 0 else 8, 0))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        self.kind = ui.combo(r, career.KINDS, "job", 12)
        self.kind.pack(side="left", ipady=3)
        ui.Btn(r, "Add", self.add, "primary", "check", height=34).pack(side="left", padx=8)
        ui.wrap(b, "Users send JOBS, 'scholarship ache?' or ask the agent. Followers get a deadline alert "
                   "7 days before closing.", 9, T["muted"], pady=(10, 0))

        c = ui.Card(self.body)
        c.pack(fill="x", pady=(0, 18))
        ui.card_header(c.body, "Reminders", "calendar", T["green"],
                       "Set by SMS ('kal sokal 7ta remind koro…') or by study plans. Sent by the Reminders automation.")
        f, self.rem = ui.table(c.body, ("Due", "Number", "Text", "Status", "Origin"), (130, 120, 380, 80, 80), 7)
        f.pack(fill="both", expand=True)

    def add(self):
        v = {k: w.get().strip() for k, w in self.f.items()}
        try:
            career.add(self.kind.get(), v["title"], v["org"], v["deadline"], v["url"], v["source"], v["published"])
        except ValueError as e:
            return self.app.toast.show(f"Not added: {e}", "error")
        self.app.toast.show("Opportunity added", "success")
        self.on_show()

    def delete(self):
        for iid in self.tree.selection():
            career.delete(int(iid))
        self.on_show()

    def samples(self):
        career.seed_samples()
        self.on_show()

    def on_show(self):
        st = career.stats()
        pend = personal.reminders(status="pending", limit=1000)
        self.k1.set(st["open"], f"{st['samples']} sample item(s)" if st["samples"] else "all with source")
        self.k2.set(st["closing_week"], "deadline in 7 days")
        self.k3.set(st["followers"], "users following a category")
        self.k4.set(len(pend), "scheduled SMS")
        self.tree.delete(*self.tree.get_children())
        for r in career.all_items():
            tag = "amber" if r["sample"] else ("muted" if r["deadline"] < date.today().isoformat() else "")
            self.tree.insert("", "end", iid=str(r["id"]), values=(r["kind"], f"{r['title']} · {r['org']}", r["deadline"],
                                                                 f"{r['source']} ({r['published']})"), tags=(tag,) if tag else ())
        self.rem.delete(*self.rem.get_children())
        for i, r in enumerate(personal.reminders(limit=60)):
            self.rem.insert("", "end", values=(r["due"], be.pretty(r["sub_id"]), r["text"], r["status"], r["origin"]),
                            tags=("odd",) if i % 2 else ())
