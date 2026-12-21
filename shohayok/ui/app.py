"""Main window: sidebar, top bar, page routing, background work, automations."""

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox

from .. import APP_NAME, VERSION
from ..core import applink as al, backend as be, scheduler, server as sv
from . import kit as ui
from .base import NavItem
from .kit import T, F

NAV = [
    (None, [("overview", "Overview", "home")]),
    ("SERVICES", [("ask", "Ask Shohayok", "phone"), ("studio", "Agent Studio", "bolt"),
                  ("porashona", "Porashona", "users"), ("prizes", "Prize Challenge", "chart"),
                  ("kagoj", "Kagoj", "shield"),
                  ("career", "Career & Reminders", "calendar"), ("riskmap", "Shotorko · Risk Map", "map"),
                  ("network", "Network Care", "signal")]),
    ("BUSINESS", [("subscribers", "Subscribers", "users"), ("payments", "Payments", "card"),
                  ("agents", "Gram Shohayok", "globe"), ("earnings", "BL Earnings", "chart")]),
    ("PLATFORM", [("ussd", "USSD Simulator", "phone"), ("automations", "Automations", "clock"),
                  ("content", "Content Studio", "list"), ("applink", "Applink & AI", "settings"),
                  ("logs", "Activity Log", "server")]),
]


class App(tk.Tk):
    logged_out = False

    def __init__(self):
        super().__init__()
        be.init_db()
        self.cfg = be.load_config()
        self.theme = self.cfg.get("theme", "dark")
        self.server = sv.CallbackServer(lambda: al.get_provider(be.load_config()))
        self.q = queue.Queue()
        self.risk, self.last_scan, self.scanning = {}, None, False
        self.current = "overview"
        self.title(f"{APP_NAME} · ek number, shob sheba · Banglalink Applink")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.compact = sh < 860
        self.geometry(f"{min(1440, sw - 40)}x{min(900, sh - 80)}+20+10")
        self.minsize(1100, 640)
        self.build()
        self.after(40, self._poll)
        self.after(1000, self._tick)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---- threads ----
    def _poll(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        self.after(40, self._poll)

    def later(self, fn):
        self.q.put(fn)

    def run_bg(self, work, done=None, title="Error", spinner=None, fail=None, friendly=None):
        if spinner:
            spinner.start()

        def target():
            try:
                res = work()
                self.later(lambda: (spinner.stop() if spinner else None, done(res) if done else None))
            except Exception as e:
                msg = friendly(e) if friendly else str(e)
                self.later(lambda: (spinner.stop() if spinner else None,
                                    self.toast.show(f"{title}: {msg}", "error", 5200), fail(msg) if fail else None))
        threading.Thread(target=target, daemon=True).start()

    def provider(self):
        try:
            return al.get_provider(self.cfg)
        except al.ProviderError as e:
            self.toast.show(str(e), "error", 5000)
            return None

    # ---- layout ----
    def build(self):
        for w in self.winfo_children():
            w.destroy()
        ui.set_theme(self.theme)
        self.configure(bg=T["bg"])
        ui.style_ttk(self)
        self.toast = ui.Toaster(self)
        self.side = tk.Frame(self, bg=T["side"], width=246)
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        tk.Frame(self, bg=T["border"], width=1).pack(side="left", fill="y")
        self._sidebar()
        main = tk.Frame(self, bg=T["bg"])
        main.pack(side="left", fill="both", expand=True)
        self.top = tk.Frame(main, bg=T["bg"])
        self.top.pack(fill="x", padx=28, pady=(18, 6))
        self._topbar()
        self.holder = tk.Frame(main, bg=T["bg"])
        self.holder.pack(fill="both", expand=True)
        self.pages = {}
        self.show(self.current, animate=False)

    def _sidebar(self):
        s = self.side
        logo = tk.Canvas(s, width=220, height=58, bg=T["side"], highlightthickness=0)
        logo.pack(pady=(18, 8), padx=16, anchor="w")
        ui.rrect(logo, 2, 5, 48, 51, 14, fill=T["orange"], outline=T["orange"])
        ui.icon(logo, "signal", 25, 28, 22, "#ffffff", w=2.4)
        logo.create_text(60, 20, text=APP_NAME, anchor="w", fill=T["text"], font=F(16, "bold"))
        logo.create_text(60, 40, text="ek number, shob sheba", anchor="w", fill=T["muted"], font=F(8))
        self.nav_items = {}
        h = 31 if self.compact else 35
        for group, items in NAV:
            if group:
                ui.label(s, group, 7, T["faint"], "bold").pack(anchor="w", padx=24, pady=(10 if not self.compact else 6, 2))
            for key, text, ic in items:
                badge = "AI" if key == "ask" else None
                item = NavItem(s, text, ic, lambda k=key: self.show(k), h, badge)
                item.pack(fill="x", padx=10, pady=0)
                self.nav_items[key] = item
        row = tk.Frame(s, bg=T["side"])
        row.pack(side="bottom", fill="x", padx=18, pady=14)
        ui.Icon(row, "moon" if self.theme == "dark" else "sun", 15, T["muted"]).pack(side="left")
        ui.label(row, "Dark mode", 9, T["muted"]).pack(side="left", padx=8)
        ui.Toggle(row, self.theme == "dark", self.set_dark).pack(side="right")

    def _topbar(self):
        t = self.top
        row1 = tk.Frame(t, bg=T["bg"])
        row1.pack(fill="x")
        self.actions = tk.Frame(row1, bg=T["bg"])
        self.actions.pack(side="right")
        self.page_title = ui.label(row1, "", 20, T["text"], "bold")
        self.page_title.pack(side="left")
        row2 = tk.Frame(t, bg=T["bg"])
        row2.pack(fill="x", pady=(2, 0))
        right = tk.Frame(row2, bg=T["bg"])
        right.pack(side="right")
        self.page_sub = ui.label(row2, "", 10, T["muted"])
        self.page_sub.pack(side="left")
        ui.Btn(right, "Log out", self.logout, "ghost", None, height=28).pack(side="right", padx=(10, 0))
        self.clock = ui.label(right, "", 9, T["muted"])
        self.clock.pack(side="right", padx=(12, 0))
        self.top_mode = ui.Chip(right, "", T["amber"], 8, dot=True)
        self.top_mode.pack(side="right", padx=3)
        self.top_ai = ui.Chip(right, "", T["muted"], 8, dot=True)
        self.top_ai.pack(side="right", padx=3)
        self.top_auto = ui.Chip(right, "", T["muted"], 8, dot=True)
        self.top_auto.pack(side="right", padx=3)
        self.update_mode()

    def show(self, key, animate=True):
        from .pages import PAGES
        old = self.pages.get(self.current)
        self.current = key
        for k, item in self.nav_items.items():
            item.set_active(k == key)
        if key not in self.pages:
            self.pages[key] = PAGES[key](self, self.holder)
        page = self.pages[key]
        if old is not None and old is not page:
            old.place_forget()
        self.page_title.configure(text=page.title)
        self.page_sub.configure(text=page.subtitle)
        for w in self.actions.winfo_children():
            w.destroy()
        page.header_actions(self.actions)
        page.place(x=0, y=0, relwidth=1, relheight=1)
        if animate:
            ui.animate(page, 260, lambda t: page.place_configure(x=int(40 * (1 - t))))
        page.on_show()
        return page

    def set_dark(self, on):
        self.theme = "dark" if on else "light"
        self.cfg["theme"] = self.theme
        be.save_config(self.cfg)
        self.after(220, self.build)

    def update_mode(self):
        if not hasattr(self, "top_mode") or not ui.alive(self.top_mode):
            return
        live = al.effective_mode(self.cfg) == "applink"
        self.top_mode.set("Applink LIVE" if live else "Demo mode", T["green"] if live else T["amber"])
        from ..core import brain
        ai = brain.ai_available(self.cfg)
        self.top_ai.set("AI agent on" if ai else "AI offline", T["purple"] if ai else T["muted"])
        on = self.cfg.get("automations_on", False)
        self.top_auto.set("Automations on" if on else "Automations off", T["teal"] if on else T["muted"])

    # ---- periodic ----
    def _tick(self):
        self.clock.configure(text=time.strftime("%a %d %b · %H:%M"))
        n = int(time.time())
        if n % 4 == 0:
            page = self.pages.get(self.current)
            if page:
                page.tick()
        if n % 60 == 0 and self.cfg.get("automations_on"):
            self.run_bg(lambda: scheduler.tick(lambda: al.get_provider(be.load_config())),
                        lambda ran: [self.toast.show(f"Automation · {name}: {res}", "info") for name, res in ran], "Automation")
        self.after(1000, self._tick)

    def scan(self, progress=None, done=None):
        if self.scanning:
            return
        self.scanning = True

        def prog(i, total, d, res):
            if not isinstance(res, Exception):
                self.risk[d] = res
            if progress:
                self.later(lambda: progress(i, total, d, res))

        def finished(_):
            self.scanning = False
            self.last_scan = time.strftime("%H:%M")
            if done:
                done()
        self.run_bg(lambda: be.scan_all(prog), finished, "Scan", fail=lambda m: setattr(self, "scanning", False))

    def run_billing(self, after=None):
        if al.effective_mode(self.cfg) != "mock":
            p = self.provider()
            if p:
                self.run_bg(lambda: be.sync_charging_info(p),
                            lambda r: (self.toast.show(f"Synced from Applink: {r['new_charges']} new charges"),
                                       after() if after else None), "Billing")
            return
        r = be.simulate_billing_day(self.cfg["pricing"]["subscription_per_day"])
        self.toast.show(f"Billing day: {r['charged']} charged, {r['failed']} low balance, "
                        f"{r['already_charged_today']} already charged today")
        if after:
            after()

    def confirm(self, title, text):
        return messagebox.askyesno(title, text)

    def on_close(self):
        self.server.stop()
        try:
            for job in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", job)
        except tk.TclError:
            pass
        self.destroy()

    def logout(self):
        """Back to the start screen (the callback server stops until the operator logs in again)."""
        if not self.confirm("Log out", "Log out of the operator panel and return to the start screen?"):
            return
        self.logged_out = True
        self.on_close()


def main():
    App().mainloop()
