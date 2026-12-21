import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler, ussd as ussd_core
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class UssdPage(Page):
    title = "USSD Simulator"
    subtitle = "What a customer sees after dialling your code"

    def build(self):
        row = self.grid_row(2, [0, 1], uniform=False)
        row.columnconfigure(0, weight=0)
        row.columnconfigure(1, weight=1)
        holder = ui.Card(row, pad=20)
        holder.grid(row=0, column=0, sticky="n", padx=(0, 18))
        self.phone = ui.Phone(holder.body)
        self.phone.pack()
        r = tk.Frame(holder.body, bg=holder.body.cget("bg"))
        r.pack(fill="x", pady=(12, 0))
        ui.form_label(r, "Caller").pack(side="left")
        self.caller = ui.Field(r, 13, value="01912345678")
        self.caller.pack(side="left", padx=8)

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew")
        c = ui.Card(col)
        c.pack(fill="x")
        right = ui.card_header(c.body, "This session", "money", T["green"], "Every menu screen is billed at the USSD rate")
        self.live_push = ui.Toggle(right, False)
        self.live_push.pack(side="right")
        ui.label(right, "Push via Applink", 9, T["muted"]).pack(side="right", padx=8)
        st = tk.Frame(c.body, bg=c.body.cget("bg"))
        st.pack(fill="x")
        self.sess = {}
        for i, (k, lbl, colr) in enumerate((("menus", "Menus shown", T["blue"]), ("cost", "Customer pays", T["orange"]),
                                             ("bl", "Banglalink earns", T["green"]))):
            st.columnconfigure(i, weight=1)
            box = tk.Frame(st, bg=T["card2"])
            box.grid(row=0, column=i, sticky="ew", padx=3)
            tk.Label(box, text=lbl, bg=T["card2"], fg=T["muted"], font=F(9)).pack(anchor="w", padx=12, pady=(10, 0))
            self.sess[k] = tk.Label(box, text="0", bg=T["card2"], fg=colr, font=F(18, "bold"))
            self.sess[k].pack(anchor="w", padx=12, pady=(0, 10))

        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        ui.card_header(c.body, "Menu flow", "list", T["purple"])
        flows = [("1", "Porashona", "5-question quiz, rank, paid mock test, class", T["orange"]),
                 ("2", "Kagoj", "Govt service summary + full guide by SMS + reminders", T["purple"]),
                 ("3", "Shotorko", "District → weather / flood risk now", T["blue"]),
                 ("4", "Network problem", "District → problem → area → Banglalink fix list", T["red"]),
                 ("5", "My Pass", "Subscribe ৳2/day (Applink), stop, become a Gram Shohayok agent", T["green"])]
        for n, t1, t2, colr in flows:
            r = tk.Frame(c.body, bg=c.body.cget("bg"))
            r.pack(fill="x", pady=5)
            cv = tk.Canvas(r, width=30, height=30, bg=r.cget("bg"), highlightthickness=0)
            cv.create_oval(1, 1, 29, 29, fill=ui.tint(colr, 0.78), outline="")
            cv.create_text(15, 15, text=n, fill=colr, font=F(11, "bold"))
            cv.pack(side="left")
            box = tk.Frame(r, bg=r.cget("bg"))
            box.pack(side="left", padx=10)
            ui.label(box, t1, 10, T["text"], "bold").pack(anchor="w")
            ui.label(box, t2, 9, T["muted"]).pack(anchor="w")

        c = ui.Card(col)
        c.pack(fill="both", expand=True)
        ui.card_header(c.body, "Transcript", "phone", T["teal"])
        self.log = tk.Text(c.body, height=11, font=(ui.MONO, 10), bg=T["input"], fg=T["text"], relief="flat",
                           highlightthickness=0, padx=12, pady=10, wrap="word")
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("me", foreground=T["orange"])
        self.log.tag_configure("end", foreground=T["muted"])
        self.session, self.menus = None, 0
        self.idle()

    def header_actions(self, f):
        ui.Btn(f, "New session", self.idle, "secondary", "refresh").pack()

    def idle(self):
        self.session = None
        self.phone.dialer(self.app.cfg.get("ussd_code", "*213*000#"), self.dial)

    def _update_cost(self):
        price = self.app.cfg["pricing"]["ussd_per_menu"]
        bl = price * self.menus * (1 - self.app.cfg["business"]["developer_share_pct"] / 100)
        self.sess["menus"].configure(text=str(self.menus))
        self.sess["cost"].configure(text=ui.fmt_money(price * self.menus) if self.menus else "৳0")
        self.sess["bl"].configure(text=f"৳{bl:,.1f}")

    def dial(self):
        self.session = uuid.uuid4().hex[:13]
        self.menus = 0
        self._update_cost()
        self.log.insert("end", f"\n── new session {self.session} ──\n", "end")
        self._call(self.app.cfg.get("ussd_code", "*213*000#"), "mo-init")

    def _call(self, msg, op):
        try:
            sub_id = be.normalize_msisdn(self.caller.get())
        except ValueError as e:
            self.app.toast.show(str(e), "error")
            return self.idle()
        push = self.live_push.value
        provider = self.app.provider() if push else al.MockProvider(self.app.cfg)
        if provider is None:
            return
        sid = self.session
        self.log.insert("end", f"> {msg}\n", "me")
        self.log.see("end")
        self.phone.running()
        t0 = time.time()

        def done(res):
            text, final = res
            wait = max(0, 650 - int((time.time() - t0) * 1000))
            self.after(wait, lambda: self._show(text, final))
        self.app.run_bg(lambda: ussd_core.handle(sid, sub_id, msg, op, provider, send=push, cfg=self.app.cfg),
                        done, "USSD", fail=lambda m: self.idle())

    def _show(self, text, final):
        if not ui.alive(self.phone):
            return
        self.menus += 1
        self._update_cost()
        self.log.insert("end", text + "\n" + ("[session ended]\n" if final else "\n"), "end" if final else ())
        self.log.see("end")
        if final:
            self.session = None
        self.phone.dialog(text, final, self._send, self.idle)

    def _send(self):
        msg = self.phone.input.get().strip()
        if msg and self.session:
            self._call(msg, "mo-cont")


