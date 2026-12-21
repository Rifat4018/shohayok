import time
import tkinter as tk
from tkinter import ttk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class ApplinkPage(Page):
    title = "Applink & AI"
    subtitle = "Connect Banglalink Applink and the free AI agent"

    def build(self):
        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        b = c.body
        ui.card_header(b, "Connection", "globe", T["orange"], "Values from the Applink portal after your app is approved")
        ui.form_label(b, "Mode").pack(anchor="w")
        self.mode = ui.Segmented(b, [("auto", "Auto"), ("mock", "Demo only"), ("applink", "Live only")],
                                 self.app.cfg.get("provider_mode", "auto"))
        self.mode.pack(anchor="w", pady=(4, 4))
        ui.label(b, "Auto = live Applink when App ID and API key are saved, otherwise demo. "
                    "A failed live call shows an error; it never silently switches to demo.", 9, T["muted"],
                 justify="left", wraplength=560).pack(anchor="w", pady=(0, 12))
        a = self.app.cfg["applink"]
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        self.f = {}
        specs = [("app_id", "Application ID", "APP_xxxxxx", None, 0, 0), ("password", "API key", "From the approval email", "•", 0, 1),
                 ("base_url", "API base URL", "", None, 2, 0), ("source_address", "SMS source address (optional)", "", None, 2, 1),
                 ("sms_keyword", "SMS keyword (from the portal)", "e.g. SHO", None, 4, 0)]
        for key, lbl, ph, show, r, cidx in specs:
            ui.form_label(g, lbl).grid(row=r, column=cidx, sticky="w", padx=(0 if cidx == 0 else 10, 0))
            fld = ui.Field(g, 20, show=show, placeholder=ph, value=str(a.get(key, "")))
            fld.grid(row=r + 1, column=cidx, sticky="ew", pady=(4, 12), padx=(0 if cidx == 0 else 10, 0))
            self.f[key] = fld
        ui.form_label(g, "USSD code").grid(row=6, column=0, sticky="w")
        ui.form_label(g, "Timeout (seconds)").grid(row=6, column=1, sticky="w", padx=(10, 0))
        self.ussd = ui.Field(g, 12, value=self.app.cfg.get("ussd_code", ""))
        self.ussd.grid(row=7, column=0, sticky="ew", pady=(4, 12))
        self.timeout = ui.Field(g, 6, value=f"{a.get('timeout_sec', 20):g}")
        self.timeout.grid(row=7, column=1, sticky="ew", pady=(4, 12), padx=(10, 0))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(6, 0))
        ui.Btn(r, "Save", self.save, "primary", "check").pack(side="left")
        ui.Btn(r, "Test connection", self.test, "secondary", "bolt").pack(side="left", padx=10)
        self.spin = ui.Spinner(r)
        self.spin.pack(side="left")
        self.result = ui.Chip(r, "Not tested", T["muted"], dot=True)
        self.result.pack(side="left", padx=10)

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        c = ui.Card(col)
        c.pack(fill="x")
        b = c.body
        right = ui.card_header(b, "Callback server", "server", T["green"], "Applink sends USSD, SMS and payment events here")
        self.srv_t = ui.Toggle(right, self.app.server.running, self.toggle_server)
        self.srv_t.pack()
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(0, 10))
        ui.form_label(r, "Port").pack(side="left")
        self.port = ui.Field(r, 6, value=str(self.app.cfg["server"]["port"]))
        self.port.pack(side="left", padx=8)
        self.srv_state = ui.Chip(r, "", T["muted"], dot=True)
        self.srv_state.pack(side="left", padx=6)
        ui.label(b, "Public address (VPS, or `ngrok http 8080` for testing) + these paths:", 9, T["muted"]).pack(anchor="w", pady=(0, 6))
        for path in ("/ussd/receive", "/sms/receive", "/subscription/notify", "/caas/chargingNotification", "/sms/report"):
            rr = tk.Frame(b, bg=T["card2"])
            rr.pack(fill="x", pady=2)
            tk.Label(rr, text="https://YOUR-HOST" + path, bg=T["card2"], fg=T["text"], font=(ui.MONO, 9)).pack(side="left", padx=10, pady=6)
            ui.Btn(rr, "", lambda p=path: self.copy(p), "ghost", "copy", height=26, padx=8).pack(side="right", padx=4)
        self._srv_label()

        self._ai_card(col)

        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        ui.card_header(c.body, "API coverage", "shield", T["blue"])
        self.cov = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.cov.pack(fill="x")
        self._coverage()

    AI_HELP = {"gemini": ("Google Gemini (free tier)", "Key: aistudio.google.com → Get API key. Use a Flash or "
                                                        "Flash-Lite model."),
               "groq": ("Groq (free tier)", "Key: console.groq.com → API Keys. Tool calling on all models.")}

    def _ai_card(self, col):
        c = ui.Card(col)
        c.pack(fill="x", pady=(18, 0))
        b = c.body
        right = ui.card_header(b, "AI agent (free LLMs)", "bolt", T["purple"],
                               "Tried top to bottom; if one fails or hits its limit the next is used, then offline.")
        self.ai_spin = ui.Spinner(right)
        self.ai_spin.pack()
        a = self.app.cfg["ai"]
        self.ai_rows = []
        for entry in a.get("chain", []):
            prov = entry["provider"]
            box = tk.Frame(b, bg=ui.tint(T["purple"], 0.93, b.cget("bg")), padx=12, pady=10)
            box.pack(fill="x", pady=(0, 10))
            top = tk.Frame(box, bg=box.cget("bg"))
            top.pack(fill="x")
            title, hint = self.AI_HELP.get(prov, (prov, "OpenAI-compatible endpoint"))
            ui.label(top, title, 10, T["text"], "bold").pack(side="left")
            tog = ui.Toggle(top, entry.get("enabled", True))
            tog.pack(side="right")
            chip = ui.Chip(top, "Ready" if entry.get("api_key") and entry.get("model") else "Not set",
                           T["green"] if entry.get("api_key") and entry.get("model") else T["muted"], 8, dot=True)
            chip.pack(side="right", padx=8)
            ui.wrap(box, hint, 8, T["muted"], anchor="w")
            g = tk.Frame(box, bg=box.cget("bg"))
            g.pack(fill="x", pady=(6, 0))
            g.columnconfigure(0, weight=1)
            g.columnconfigure(1, weight=1)
            key = ui.Field(g, 14, show="•", placeholder="Paste API key", value=entry.get("api_key", ""))
            key.grid(row=0, column=0, sticky="ew")
            model = ttk.Combobox(g, values=[entry.get("model")] if entry.get("model") else [], width=18,
                                 style="M.TCombobox", font=F(10))
            model.set(entry.get("model", ""))
            model.grid(row=0, column=1, sticky="ew", padx=(8, 0))
            r = tk.Frame(box, bg=box.cget("bg"))
            r.pack(fill="x", pady=(8, 0))
            row = {"entry": entry, "tog": tog, "key": key, "model": model, "chip": chip}
            ui.Btn(r, "Find models", lambda row=row: self.find_models(row), "secondary", "search", height=30,
                   size=9).pack(side="left")
            ui.Btn(r, "Test", lambda row=row: self.test_ai(row), "secondary", "bolt", height=30, size=9).pack(
                side="left", padx=6)
            self.ai_rows.append(row)
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        ui.form_label(g, "AI answers/day · Pass").pack(side="left")
        self.ai_limit = ui.Field(g, 4, value=str(a.get("daily_limit_per_user", 10)))
        self.ai_limit.pack(side="left", padx=6)
        ui.form_label(g, "· Free").pack(side="left")
        self.ai_free = ui.Field(g, 4, value=str(a.get("free_daily_limit", 3)))
        self.ai_free.pack(side="left", padx=6)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(10, 0))
        ui.Btn(r, "Save AI", self.save_ai, "primary", "check", height=34).pack(side="left")
        ui.wrap(r, "Keys stay in data/config.json on this PC. Never commit or share them.", 8, T["muted"],
                side="left", padx=10)

    def save_ai(self, quiet=False):
        a = self.app.cfg["ai"]
        for row in self.ai_rows:
            e = row["entry"]
            e["enabled"] = bool(row["tog"].value)
            e["api_key"] = row["key"].get().strip()
            e["model"] = row["model"].get().strip()
            ok = e["api_key"] and e["model"]
            row["chip"].set("Ready" if ok else "Not set", T["green"] if ok else T["muted"])
        for k, f, d in (("daily_limit_per_user", self.ai_limit, 10), ("free_daily_limit", self.ai_free, 3)):
            try:
                a[k] = int(f.get() or d)
            except ValueError:
                pass
        be.save_config(self.app.cfg)
        self.app.update_mode()
        if not quiet:
            self.app.toast.show("AI settings saved", "success")

    def find_models(self, row):
        from ...core import llm
        key = row["key"].get().strip()
        if not key:
            return self.app.toast.show("Paste the API key first", "error")
        prov = row["entry"]["provider"]

        def got(models):
            row["model"]["values"] = models
            if models and (not row["model"].get() or row["model"].get() not in models[:1]):
                row["model"].set(models[0])                    # best free-tier model first
            row["chip"].set(f"{len(models)} models", T["blue"])
            self.app.toast.show(f"{len(models)} models available for this key. Pick one, then Save.")
        self.app.run_bg(lambda: llm.list_models(prov, key, row["entry"].get("base_url")), got, "Models", self.ai_spin,
                        fail=lambda m: row["chip"].set("Key error", T["red"]), friendly=llm.friendly)

    def test_ai(self, row):
        from ...core import llm
        self.save_ai(True)
        e = row["entry"]
        if not (e["api_key"] and e["model"]):
            return row["chip"].set("Add key + model", T["amber"])
        tools = [{"name": "get_weather", "description": "Weather for a district",
                  "parameters": {"type": "object", "properties": {"district": {"type": "string"}},
                                 "required": ["district"]}}]

        def run():
            res = llm.chat(e["provider"], e["api_key"], e["model"], "Use tools for weather.",
                           [{"role": "user", "text": "Sylhet weather?"}], tools, base_url=e.get("base_url"),
                           max_tokens=100)
            return res
        self.app.run_bg(run, lambda r: (row["chip"].set(f"Tools OK · {r['ms']} ms" if r["tool_calls"] else
                                                        f"Replied · {r['ms']} ms", T["green"]),
                                        self.app.toast.show("Tool call: " + (r["tool_calls"][0]["name"] + str(
                                            r["tool_calls"][0]["args"]) if r["tool_calls"] else r["text"][:80]),
                                                            "success")),
                        "AI", self.ai_spin, fail=lambda m: row["chip"].set("Error", T["red"]), friendly=llm.friendly)

    def _coverage(self):
        for w in self.cov.winfo_children():
            w.destroy()
        live = al.effective_mode(self.app.cfg) == "applink"
        bg = self.cov.cget("bg")
        for name, ep, ic, col in (("OTP", "/otp/request · /otp/verify", "shield", T["teal"]),
                                   ("Subscription", "/subscription/send · query-base", "users", T["purple"]),
                                   ("SMS", "/sms/send", "send", T["blue"]),
                                   ("CaaS", "/caas/direct/debit · /otp/verify", "money", T["orange"]),
                                   ("USSD", "/ussd/send · /ussd/receive", "phone", T["green"])):
            r = tk.Frame(self.cov, bg=bg)
            r.pack(fill="x", pady=4)
            ui.Icon(r, ic, 14, col, circle=ui.tint(col, 0.8, bg), pad=7).pack(side="left")
            box = tk.Frame(r, bg=bg)
            box.pack(side="left", padx=10)
            ui.label(box, name, 10, T["text"], "bold").pack(anchor="w")
            ui.label(box, ep, 8, T["muted"]).pack(anchor="w")
            ui.Chip(r, "Live" if live else "Demo", T["green"] if live else T["amber"], 8, dot=True).pack(side="right")

    def _srv_label(self):
        on = self.app.server.running
        self.srv_state.set(f"Running on :{self.app.cfg['server']['port']}" if on else "Stopped",
                           T["green"] if on else T["muted"])

    def copy(self, path):
        self.clipboard_clear()
        self.clipboard_append("https://YOUR-HOST" + path)
        self.app.toast.show(f"Copied {path}", "info", 1800)

    def save(self, quiet=False):
        cfg = self.app.cfg
        try:
            cfg["applink"]["timeout_sec"] = float(self.timeout.get() or 20)
            cfg["server"]["port"] = int(self.port.get() or 8080)
        except ValueError:
            self.app.toast.show("Timeout and port must be numbers", "error")
            return False
        cfg["provider_mode"] = self.mode.value
        for k, fld in self.f.items():
            cfg["applink"][k] = fld.get()
        if not cfg["applink"]["base_url"]:
            cfg["applink"]["base_url"] = "https://api.applink.com.bd"
        cfg["ussd_code"] = self.ussd.get() or "*213*000#"
        be.save_config(cfg)
        self.app.update_mode()
        self._coverage()
        if not quiet:
            live = al.effective_mode(cfg) == "applink"
            self.app.toast.show("Saved. Applink LIVE is active." if live else "Saved. Running in demo mode.",
                                "success" if live else "info")
        return True

    def test(self):
        if not self.save(quiet=True):
            return
        p = self.app.provider()
        if not p:
            return self.result.set("Missing key", T["red"])

        def done(msg):
            ok = msg.startswith("Connected") or msg.startswith("Mock")
            self.result.set("Connected" if msg.startswith("Connected") else ("Demo OK" if ok else "Error"),
                            T["green"] if ok else T["red"])
            self.app.toast.show(msg, "success" if ok else "error", 5000)
        self.app.run_bg(p.test_connection, done, "Connection", self.spin,
                        fail=lambda m: self.result.set("Error", T["red"]))

    def toggle_server(self, on):
        if not self.save(quiet=True):
            return False
        if on:
            try:
                self.app.server.start(self.app.cfg["server"]["host"], self.app.cfg["server"]["port"])
            except OSError as e:
                self.app.toast.show(f"Could not start server: {e}", "error")
                return False
            self.app.toast.show(f"Callback server running on port {self.app.cfg['server']['port']}")
        else:
            self.app.server.stop()
            self.app.toast.show("Callback server stopped", "info")
        self.after(50, lambda: (self._srv_label(), self.app.update_mode()))


