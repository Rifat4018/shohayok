"""
Start screen: choose who is using Shohayok.

  Banglalink / Operator  -> the control center (needs the operator PIN)
  Customer               -> the customer app (Banglalink number + one-time login code by SMS)
"""

import hashlib
import os
import random
import secrets
import time
import tkinter as tk

from .. import APP_NAME, VERSION
from ..core import applink as al, backend as be
from . import kit as ui
from .kit import T, F


def _hash(pin, salt):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), 120000).hex()


def pin_is_set(cfg):
    return bool(cfg.get("admin", {}).get("pin_hash"))


def set_pin(cfg, pin):
    salt = secrets.token_hex(16)
    cfg["admin"] = {"salt": salt, "pin_hash": _hash(pin, salt)}
    be.save_config(cfg)


def check_pin(cfg, pin):
    a = cfg.get("admin", {})
    return bool(a.get("pin_hash")) and secrets.compare_digest(_hash(pin, a["salt"]), a["pin_hash"])


class Launcher(tk.Tk):
    """Returns self.choice = ("admin",) or ("customer", sub_id) or None."""

    def __init__(self, start=None):
        super().__init__()
        be.init_db()
        self.cfg = be.load_config()
        ui.set_theme(self.cfg.get("theme", "dark"))
        ui.style_ttk(self)
        self.configure(bg=T["bg"])
        self.title(f"{APP_NAME} · Banglalink Applink")
        w, h = 860, 560
        self.geometry(f"{w}x{h}+{max(0, (self.winfo_screenwidth() - w) // 2)}+"
                      f"{max(0, (self.winfo_screenheight() - h) // 3)}")
        self.minsize(760, 520)
        self.choice = None
        self.toast = ui.Toaster(self)
        self.attempts = 0
        self.body = tk.Frame(self, bg=T["bg"])
        self.body.pack(fill="both", expand=True, padx=36, pady=28)
        {"admin": self.admin_login, "customer": self.customer_login}.get(start, self.home)()

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def brand(self, sub=None):
        top = tk.Frame(self.body, bg=T["bg"])
        top.pack(fill="x")
        ui.Icon(top, "signal", 26, "#fff", circle=T["orange"], pad=10).pack(side="left")
        box = tk.Frame(top, bg=T["bg"])
        box.pack(side="left", padx=12)
        ui.label(box, APP_NAME, 20, T["text"], "bold").pack(anchor="w")
        ui.label(box, sub or "ek number, shob sheba · one number, every service", 10, T["muted"]).pack(anchor="w")
        live = al.effective_mode(self.cfg) == "applink"
        ui.Chip(top, "Applink LIVE" if live else "Demo mode (no real SMS)", T["green"] if live else T["amber"], 9,
                dot=True).pack(side="right")
        return top

    # ------------------------------------------------------------------
    def home(self):
        self.clear()
        self.brand()
        ui.label(self.body, "Who is using Shohayok?", 15, T["text"], "bold").pack(anchor="w", pady=(26, 12))
        row = tk.Frame(self.body, bg=T["bg"])
        row.pack(fill="both", expand=True)
        row.columnconfigure(0, weight=1, uniform="r")
        row.columnconfigure(1, weight=1, uniform="r")
        cards = [("Banglalink / Operator", "chart", T["orange"],
                  "Control center: subscribers, revenue, Prize Challenge payouts, alerts, AI agent, Applink "
                  "settings.", "Open control center", self.admin_login),
                 ("Customer", "phone", T["blue"],
                  "The Shohayok app for people: daily Prize Challenge, ask anything, government help, weather, "
                  "jobs, reminders.", "Open customer app", self.customer_login)]
        for i, (title, icon, col, desc, btn, cmd) in enumerate(cards):
            c = ui.Card(row, pad=22)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 10 if i == 0 else 0))
            ui.Icon(c.body, icon, 22, col, circle=ui.tint(col, 0.85, c.body.cget("bg")), pad=10).pack(anchor="w")
            ui.label(c.body, title, 15, T["text"], "bold").pack(anchor="w", pady=(14, 6))
            ui.wrap(c.body, desc, 10, T["muted"])
            ui.Btn(c.body, btn, cmd, "primary" if i == 0 else "secondary", "play", height=40).pack(
                anchor="w", pady=(18, 0))
        ui.label(self.body, f"Version {VERSION} · Customers normally use SMS or USSD on any phone; this app is the "
                            "smartphone view of the same service.", 9, T["muted"]).pack(anchor="w", pady=(14, 0))

    def back_btn(self, parent):
        ui.Btn(parent, "Back", self.home, "ghost", None, height=34).pack(anchor="w", pady=(18, 0))

    # ------------------------------------------------------------------
    def admin_login(self):
        self.clear()
        self.brand("Banglalink / Operator sign-in")
        c = ui.Card(self.body, pad=24)
        c.pack(fill="x", pady=(26, 0))
        b = c.body
        first = not pin_is_set(self.cfg)
        ui.label(b, "Create an operator PIN" if first else "Enter operator PIN", 14, T["text"], "bold").pack(anchor="w")
        ui.wrap(b, "First time on this PC: choose a 4-8 digit PIN. Only people with the PIN can open the control "
                   "center." if first else "The PIN protects revenue, payouts and API keys.", 10, T["muted"],
                pady=(4, 12))
        self.pin = ui.Field(b, 16, show="•", placeholder="PIN")
        self.pin.pack(anchor="w")
        self.pin2 = None
        if first:
            self.pin2 = ui.Field(b, 16, show="•", placeholder="Repeat PIN")
            self.pin2.pack(anchor="w", pady=(8, 0))
        self.pin.entry.focus_set()
        self.bind("<Return>", lambda e: self._admin_go())
        ui.Btn(b, "Create PIN and open" if first else "Open control center", self._admin_go, "primary", "check",
               height=40).pack(anchor="w", pady=(14, 0))
        self.back_btn(self.body)

    def _admin_go(self):
        pin = self.pin.get().strip()
        if self.pin2 is not None:
            if not (pin.isdigit() and 4 <= len(pin) <= 8):
                return self.toast.show("PIN must be 4-8 digits", "error")
            if pin != self.pin2.get().strip():
                return self.toast.show("The two PINs are different", "error")
            set_pin(self.cfg, pin)
        elif not check_pin(self.cfg, pin):
            self.attempts += 1
            time.sleep(min(3, 0.5 * self.attempts))
            return self.toast.show("Wrong PIN" + (". Forgot it? Delete the 'admin' part of data/config.json."
                                                  if self.attempts >= 3 else ""), "error")
        self.choice = ("admin",)
        self.destroy()

    # ------------------------------------------------------------------
    def customer_login(self):
        self.clear()
        self.unbind("<Return>")
        self.brand("Customer sign-in")
        c = ui.Card(self.body, pad=24)
        c.pack(fill="x", pady=(26, 0))
        b = c.body
        ui.label(b, "Sign in with your Banglalink number", 14, T["text"], "bold").pack(anchor="w")
        ui.wrap(b, "We send a 6-digit login code by SMS. Signing in is free; Shohayok Pass is optional.", 10,
                T["muted"], pady=(4, 12))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(anchor="w")
        self.num = ui.Field(r, 18, placeholder="019XXXXXXXX or 014XXXXXXXX")
        self.num.pack(side="left")
        ui.Btn(r, "Send code", self._send_code, "primary", "send", height=38).pack(side="left", padx=8)
        self.code_box = tk.Frame(b, bg=b.cget("bg"))
        self.code_box.pack(anchor="w", fill="x")
        self.num.entry.focus_set()
        self.back_btn(self.body)

    def _send_code(self):
        try:
            sub_id = be.normalize_msisdn(self.num.get())
        except ValueError as e:
            return self.toast.show(str(e), "error")
        code = f"{random.SystemRandom().randint(0, 999999):06d}"
        ref = f"LOGIN{int(time.time() * 1000)}"
        be.save_otp(ref, sub_id, code, "login")
        provider = al.get_provider(self.cfg)
        not_subscribed = False
        try:
            provider.send_sms([sub_id], f"Shohayok login code: {code}. Do not share it with anyone.")
        except Exception as e:
            # Applink only sends SMS to numbers subscribed to the app (E1365). Signing in stays free:
            # the code is shown on screen and the user can subscribe later from Me -> Get Pass.
            if "E1365" not in str(e) and "not registered" not in str(e).lower():
                return self.toast.show(f"Could not send SMS: {e}", "error")
            not_subscribed = True
            be.log("app", "login without SMS", f"{be.pretty(sub_id)} not subscribed on Applink (E1365)")
        self.login = (sub_id, ref)
        self.code_tries = 0
        for w in self.code_box.winfo_children():
            w.destroy()
        cb = self.code_box
        if not_subscribed:
            ui.label(cb, f"{be.pretty(sub_id)} is not subscribed to Shohayok on Applink yet", 10, T["text"], "bold").pack(anchor="w", pady=(16, 6))
            ui.wrap(cb, "Applink only sends SMS to subscribed numbers, so your free sign-in code is shown here. "
                        "You can subscribe later from Me → Get Pass (Tk2/day).", 9, T["muted"], pady=(0, 6))
            ui.Chip(cb, f"Your sign-in code: {code}", T["amber"], 9, dot=True).pack(anchor="w", pady=(0, 8))
        else:
            ui.label(cb, f"Code sent to {be.pretty(sub_id)}", 10, T["text"], "bold").pack(anchor="w", pady=(16, 6))
        if provider.name == "mock":
            ui.Chip(cb, f"Demo mode: your code is {code}", T["amber"], 9, dot=True).pack(anchor="w", pady=(0, 8))
        r = tk.Frame(cb, bg=cb.cget("bg"))
        r.pack(anchor="w")
        self.code = ui.Field(r, 10, placeholder="6-digit code")
        self.code.pack(side="left")
        ui.Btn(r, "Sign in", self._verify, "primary", "check", height=38).pack(side="left", padx=8)
        self.code.entry.focus_set()
        self.bind("<Return>", lambda e: self._verify())

    def _verify(self):
        sub_id, ref = self.login
        self.code_tries = getattr(self, "code_tries", 0) + 1
        if self.code_tries > 5:
            return self.toast.show("Too many wrong codes. Press Send code for a new one.", "error")
        try:
            be.check_otp(ref, self.code.get().strip())
        except ValueError as e:
            return self.toast.show(f"Code not accepted ({e}). Check the SMS or send a new code.", "error")
        be.log("app", "customer login", be.pretty(sub_id))
        self.choice = ("customer", sub_id)
        self.destroy()


def run(start=None):
    lw = Launcher(start)
    lw.mainloop()
    return lw.choice


def main(start=None):
    """Start screen → control center or customer app. Logging out of the customer app returns here."""
    from .app import App
    from .customer import CustomerApp
    while True:
        choice = run(start)
        start = None
        if not choice:
            return
        if choice[0] == "admin":
            admin = App()
            admin.mainloop()
            if not admin.logged_out or os.environ.get("SHOHAYOK_ONESHOT"):
                return
            continue
        app = CustomerApp(choice[1])
        app.mainloop()
        if not app.logged_out:
            return
        if os.environ.get("SHOHAYOK_ONESHOT"):
            return
