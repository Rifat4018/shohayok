import tkinter as tk

from ...core import applink as al, backend as be, kagoj
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

ICON_COL = ["blue", "green", "amber", "purple", "teal", "pink"]


class KagojPage(Page):
    title = "Kagoj"
    subtitle = "Verified government service help by SMS and USSD, no middleman"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Guides delivered", "send", T["purple"])
        self.k2 = KPI(row, "People helped", "users", T["blue"])
        self.k3 = KPI(row, "Applications tracked", "calendar", T["green"])
        self.k4 = KPI(row, "Broker fees avoided (est.)", "shield", T["orange"], ui.fmt_money)
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        self.cards_row = tk.Frame(self.body, bg=T["bg"])
        self.cards_row.pack(fill="x", pady=(0, 18))

        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        self.detail = c.body
        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        ui.card_header(c.body, "Application tracker", "calendar", T["green"], "Reminder SMS for the next step")
        f, self.tree = ui.table(c.body, ("Number", "Service", "Step", "Next reminder", "Status"), (110, 110, 45, 105, 70), 9)
        f.pack(fill="both", expand=True)
        self.selected = None

    def header_actions(self, f):
        ui.Btn(f, "Send reminders now", self.remind, "primary", "send").pack(side="left", padx=4)
        ui.Btn(f, "Edit guides", lambda: self.app.show("content"), "secondary", "list").pack(side="left", padx=4)

    def remind(self):
        p = self.app.provider()
        if p:
            self.app.run_bg(lambda: kagoj.send_reminders(p), lambda r: (self.app.toast.show(r), self.on_show()), "Reminders")

    def on_show(self):
        st = kagoj.stats(self.app.cfg)
        self.k1.set(st["guides"], "by SMS and USSD")
        self.k2.set(st["people"], "unique numbers")
        self.k3.set(st["trackers"], "open, with reminders")
        self.k4.set(st["saved_bdt"], f"assumes 30% would pay a broker ৳{self.app.cfg['business']['middleman_fee_bdt']:g}")
        self.clear(self.cards_row)
        req = kagoj.requests_by_service()
        svcs = kagoj.services()
        for i, s in enumerate(svcs):
            self.cards_row.columnconfigure(i, weight=1, uniform="k")
            col = T[ICON_COL[i % len(ICON_COL)]]
            c = ui.Card(self.cards_row, pad=16, height=168)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 7, 0 if i == len(svcs) - 1 else 7))
            b = c.body
            top = tk.Frame(b, bg=b.cget("bg"))
            top.pack(fill="x")
            ui.Icon(top, s.get("icon", "shield"), 16, col, circle=ui.tint(col, 0.8), pad=9).pack(side="left")
            ui.Chip(top, "Verified" if s.get("verified") else "Check fee", T["green"] if s.get("verified") else T["amber"],
                    7, dot=True).pack(side="right")
            ui.label(b, s["name"], 11, T["text"], "bold").pack(anchor="w", pady=(10, 0))
            ui.label(b, s["name_bn"], 10, T["muted"]).pack(anchor="w")
            ui.label(b, f"{req.get(s['id'], 0)} requests", 9, col, "bold").pack(anchor="w", pady=(6, 0))
            for w in (c, b) + tuple(b.winfo_children()) + tuple(top.winfo_children()):
                w.bind("<Button-1>", lambda e, s=s: self.show_service(s))
                try:
                    w.configure(cursor="hand2")
                except tk.TclError:
                    pass
        self.show_service(self.selected or svcs[0])
        self.tree.delete(*self.tree.get_children())
        for i, t in enumerate(kagoj.trackers(60)):
            s = kagoj.get(t["service"])
            self.tree.insert("", "end", values=(be.pretty(t["sub_id"]), s["name"] if s else t["service"], t["stage"] + 1,
                                                t["next_reminder"], t["status"]),
                             tags=(("odd",) if i % 2 else ()) + ("green" if t["status"] == "open" else "muted",))

    def show_service(self, s):
        self.selected = s
        d = self.detail
        self.clear(d)
        right = ui.card_header(d, f"{s['name']} · {s['name_bn']}", s.get("icon", "shield"), T["purple"],
                               f"Portal {s['portal']} · Helpline {s['helpline']} · checked {s.get('last_checked', '')}")
        ui.Chip(right, "Verified source" if s.get("verified") else "Fee not verified",
                T["green"] if s.get("verified") else T["amber"], 8, dot=True).pack()
        g = tk.Frame(d, bg=d.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=3)
        g.columnconfigure(1, weight=2)
        left = tk.Frame(g, bg=d.cget("bg"))
        left.grid(row=0, column=0, sticky="nsew")
        ui.form_label(left, "Steps").pack(anchor="w")
        for i, st in enumerate(s["steps"]):
            f = tk.Frame(left, bg=d.cget("bg"))
            f.pack(fill="x", pady=3)
            cv = tk.Canvas(f, width=24, height=24, bg=d.cget("bg"), highlightthickness=0)
            cv.create_oval(2, 2, 22, 22, fill=ui.tint(T["purple"], 0.75), outline="")
            cv.create_text(12, 12, text=str(i + 1), fill=T["purple"], font=F(8, "bold"))
            cv.pack(side="left", anchor="n")
            ui.wrap(f, st, 10, T["text"], padx=8, side="left", expand=True)
        rt = tk.Frame(g, bg=d.cget("bg"))
        rt.grid(row=0, column=1, sticky="nsew", padx=(16, 0))
        ui.form_label(rt, "Papers").pack(anchor="w")
        for doc in s["documents"]:
            f = tk.Frame(rt, bg=d.cget("bg"))
            f.pack(fill="x", pady=2)
            ui.Icon(f, "check", 12, T["green"]).pack(side="left", anchor="n")
            ui.wrap(f, doc, 9, T["text"], padx=6, side="left", expand=True)
        box = tk.Frame(rt, bg=ui.tint(T["orange"], 0.86, d.cget("bg")))
        box.pack(fill="x", pady=(12, 0))
        tk.Label(box, text="FEE", bg=box.cget("bg"), fg=T["orange"], font=F(8, "bold")).pack(anchor="w", padx=10, pady=(8, 0))
        ui.wrap(box, s["fee"], 10, T["text"], "bold", padx=10, pady=(0, 8))
        ui.label(d, f"Source: {s.get('source', '')}", 8, T["faint"]).pack(anchor="w", pady=(10, 0))
        r = tk.Frame(d, bg=d.cget("bg"))
        r.pack(fill="x", pady=(12, 0))
        ui.form_label(r, "Send this guide to").pack(side="left")
        num = ui.Field(r, 14, placeholder="019XXXXXXXX")
        num.pack(side="left", padx=8)
        ui.Btn(r, "Send SMS + track", lambda: self.send_to(s, num.get()), "primary", "send").pack(side="left")

    def send_to(self, s, raw):
        try:
            sid = be.normalize_msisdn(raw)
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        p = self.app.provider()
        if not p:
            return

        def work():
            p.send_sms([sid], kagoj.sms_guide(s))
            kagoj.record_request(sid, s["id"], "app")
            kagoj.track(sid, s["id"])
        self.app.run_bg(work, lambda _: (self.app.toast.show(f"Guide sent to {be.pretty(sid)}; reminders on"),
                                         self.on_show()), "Kagoj")
