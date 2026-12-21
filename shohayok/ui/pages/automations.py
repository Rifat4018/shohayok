import tkinter as tk

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import Page
from ..kit import T, F


class AutomationsPage(Page):
    title = "Automations"
    subtitle = "Jobs that run the service by themselves (run_server.py runs them 24/7)"

    def build(self):
        c = ui.Card(self.body, fill=ui.tint(T["teal"], 0.88, T["bg"]))
        c.pack(fill="x", pady=(0, 18))
        b = c.body
        right = ui.card_header(b, "Automation engine", "clock", T["teal"],
                               "Checks every minute and runs jobs that are due. Off by default so nothing is sent by surprise.")
        self.master_toggle = ui.Toggle(right, self.app.cfg.get("automations_on", False), self.set_master)
        self.master_toggle.pack()
        self.jobs = tk.Frame(self.body, bg=T["bg"])
        self.jobs.pack(fill="x")
        c = ui.Card(self.body)
        c.pack(fill="x", pady=18)
        ui.card_header(c.body, "Run history", "list", T["blue"])
        f, self.tree = ui.table(c.body, ("Time", "Job", "Result"), (160, 180, 600), 8)
        f.pack(fill="x")

    def set_master(self, on):
        if on and al.effective_mode(self.app.cfg) == "applink" and not self.app.confirm(
                "Automations", "Applink LIVE is on: jobs will send real SMS to subscribers. Turn on?"):
            return False
        self.app.cfg["automations_on"] = on
        be.save_config(self.app.cfg)
        self.app.update_mode()
        self.app.toast.show("Automations on" if on else "Automations off", "info")

    def on_show(self):
        self.clear(self.jobs)
        jobs = scheduler.state()
        for i, j in enumerate(jobs):
            self.jobs.columnconfigure(i % 3, weight=1, uniform="j")
            col = T[j["color"]]
            c = ui.Card(self.jobs, height=196)
            c.grid(row=i // 3, column=i % 3, sticky="nsew", padx=(0 if i % 3 == 0 else 7, 0 if i % 3 == 2 else 7),
                   pady=(0, 14))
            b = c.body
            top = tk.Frame(b, bg=b.cget("bg"))
            top.pack(fill="x")
            ui.Icon(top, j["icon"], 16, col, circle=ui.tint(col, 0.8), pad=9).pack(side="left")
            ui.Toggle(top, j["enabled"], lambda on, n=j["name"]: scheduler.set_enabled(n, on)).pack(side="right")
            ui.label(b, j["title"], 11, T["text"], "bold").pack(anchor="w", pady=(10, 0))
            ui.wrap(b, j["desc"], 9, T["muted"])
            bot = tk.Frame(b, bg=b.cget("bg"))
            bot.pack(fill="x", side="bottom")
            ui.Chip(bot, scheduler.describe(j["when"]), col, 8).pack(side="left")
            ui.Btn(bot, "Run now", lambda n=j["name"]: self.run(n), "ghost", "play", height=28, padx=8).pack(side="right")
            ui.label(b, f"Last: {j['last_run'] or 'never'}", 8, T["faint"]).pack(side="bottom", anchor="w", pady=(0, 6))
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate([r for r in be.recent_log(300) if r["source"] == "scheduler"][:30]):
            self.tree.insert("", "end", values=(r["ts"], r["action"], r["detail"]), tags=("odd",) if i % 2 else ())

    def run(self, name):
        if al.effective_mode(self.app.cfg) == "applink" and not self.app.confirm(
                "Run job", "Applink LIVE is on. This job may send real SMS. Run now?"):
            return
        p = self.app.provider()
        if p:
            self.app.run_bg(lambda: scheduler.run(name, p, self.app.cfg),
                            lambda r: (self.app.toast.show(f"{name}: {r}"), self.on_show()), "Job")
