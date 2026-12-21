import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox

from ...core import applink as al, backend as be, scheduler
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

AUTO_ALERT_EVERY_MIN = 30

class SubscribersPage(Page):
    title = "Subscribers"
    subtitle = "Shohayok Pass: Tk2/day for every service, billed by Applink"

    def build(self):
        row = self.grid_row(4)
        self.stats = {}
        for i, (k, lbl, ic, col) in enumerate((("active", "Active", "check", T["green"]), ("pending", "Pending OTP", "clock", T["amber"]),
                                                 ("unsub", "Unsubscribed", "x", T["red"]), ("ussd", "Joined by USSD", "phone", T["teal"]))):
            c = ui.Card(row, height=92)
            c.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 9, 0 if i == 3 else 9))
            ui.Icon(c.body, ic, 16, col, circle=ui.tint(col, 0.8), pad=10).pack(side="left")
            box = tk.Frame(c.body, bg=c.body.cget("bg"))
            box.pack(side="left", padx=12)
            ui.label(box, lbl, 9, T["muted"]).pack(anchor="w")
            self.stats[k] = ui.Counter(box, size=18)
            self.stats[k].pack(anchor="w")

        row = self.grid_row(2, [1, 2], uniform=False)
        row.columnconfigure(0, weight=2)
        row.columnconfigure(1, weight=3)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        b = c.body
        ui.card_header(b, "New subscriber", "plus", T["orange"], "OTP sign-up: /otp/request → /otp/verify")
        self.stepper = ui.Stepper(b, ["Number", "Verify OTP", "Active"])
        self.stepper.pack(fill="x", pady=(0, 10))
        ui.form_label(b, "Banglalink number").pack(anchor="w")
        self.num = ui.Field(b, placeholder="019XXXXXXXX or 014XXXXXXXX")
        self.num.pack(fill="x", pady=(4, 10))
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "Name").grid(row=0, column=0, sticky="w")
        ui.form_label(g, "District").grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.name = ui.Field(g, 12, placeholder="Optional")
        self.name.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        self.district = ui.combo(g, be.DISTRICT_LIST, "Kurigram", 14)
        self.district.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 10), ipady=3)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        self.send_btn = ui.Btn(r, "Send OTP", self.send_otp, "primary", "send")
        self.send_btn.pack(side="left")
        self.spin = ui.Spinner(r)
        self.spin.pack(side="left", padx=8)
        ui.form_label(b, "OTP code").pack(anchor="w", pady=(14, 0))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(4, 0))
        self.otp = ui.Field(r, 10, placeholder="6 digits")
        self.otp.pack(side="left")
        ui.Btn(r, "Verify & subscribe", self.verify, "success", "check").pack(side="left", padx=10)
        self.hint = ui.label(b, "", 9, T["amber"], "bold")
        self.hint.pack(anchor="w", pady=(10, 0))
        self.pending = None

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        right = ui.card_header(b, "All subscribers", "users", T["blue"])
        self.filter = ui.Segmented(right, [("all", "All"), ("active", "Active"), ("pending", "Pending"),
                                           ("unsubscribed", "Stopped")], "all", lambda v: self.refresh(), 32)
        self.filter.pack(side="right")
        self.search = ui.Field(b, placeholder="Search number, name or district…")
        self.search.pack(fill="x", pady=(0, 10))
        self.search.bind_key(self.refresh)
        f, self.tree = ui.table(b, ("Number", "Name", "District", "Status", "Channel", "Joined"),
                                (125, 80, 105, 120, 70, 95), 11)
        f.pack(fill="both", expand=True)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(12, 0))
        ui.Btn(r, "Unsubscribe selected", self.unsub, "danger", "x").pack(side="left")
        ui.Btn(r, "Applink base size", self.base, "secondary", "globe").pack(side="left", padx=8)

    def header_actions(self, f):
        ui.Btn(f, "Run billing", self.bill, "primary", "bolt").pack()

    def on_show(self):
        s = be.dashboard_stats(self.app.cfg)
        self.stats["active"].set(s["active"])
        self.stats["pending"].set(s["pending"])
        self.stats["unsub"].set(s["unsub"])
        self.stats["ussd"].set(be.channel_split().get("ussd", 0))
        self.refresh()

    def refresh(self):
        q = self.search.get().lower()
        flt = self.filter.value
        self.tree.delete(*self.tree.get_children())
        col = {"active": "green", "pending": "amber", "unsubscribed": "red"}
        i = 0
        for r in be.list_subscribers():
            if flt != "all" and r["status"] != flt:
                continue
            vals = (be.pretty(r["sub_id"]), r["name"] or "—", r["district"], "● " + r["status"], r["channel"].upper(),
                    (r["created_at"] or "")[:10])
            if q and q not in " ".join(str(v) for v in vals).lower():
                continue
            self.tree.insert("", "end", iid=r["sub_id"], values=vals,
                             tags=(("odd",) if i % 2 else ()) + (col.get(r["status"], "muted"),))
            i += 1

    def send_otp(self):
        p = self.app.provider()
        if not p:
            return
        num, name, dist = self.num.get(), self.name.get(), self.district.get()

        def done(res):
            sub_id, otp = res
            self.pending = (sub_id, otp["ref"])
            self.stepper.set(1)
            self.hint.configure(text=f"Demo OTP: {otp['debug_code']}" if otp.get("debug_code") else
                                "OTP sent by Applink. Valid for 5 minutes.")
            self.app.toast.show(f"OTP sent to {be.pretty(sub_id)}", "info")
            self.on_show()
        self.app.run_bg(lambda: be.start_subscription(num, name, dist, p), done, "Subscription", self.spin)

    def verify(self):
        if not self.pending:
            return self.app.toast.show("Send an OTP first", "info")
        p = self.app.provider()
        if not p:
            return
        sub_id, ref = self.pending
        code = self.otp.get()

        def done(status):
            self.pending = None
            self.stepper.set(2)
            self.hint.configure(text="")
            self.otp.set("")
            self.num.set("")
            self.app.toast.show(f"{be.pretty(sub_id)} is now {status}. Welcome SMS sent.")
            self.on_show()
            self.after(2500, lambda: ui.alive(self.stepper) and self.stepper.set(0))
        self.app.run_bg(lambda: be.confirm_subscription(sub_id, ref, code, p), done, "OTP", self.spin)

    def unsub(self):
        sel = self.tree.selection()
        p = self.app.provider()
        if not sel or not p:
            return self.app.toast.show("Select subscribers in the table first", "info") if not sel else None
        self.app.run_bg(lambda: [be.unsubscribe(s, p) for s in sel],
                        lambda _: (self.app.toast.show(f"{len(sel)} unsubscribed"), self.on_show()), "Unsubscribe")

    def base(self):
        p = self.app.provider()
        if p:
            self.app.run_bg(p.base_size, lambda n: self.app.toast.show(f"Applink subscriber base: {n}", "info"), "Base size")

    def bill(self):
        self.app.run_billing(self.on_show)




class PaymentsPage(Page):
    title = "Payments"
    subtitle = "Mock tests and forecasts paid once from mobile balance (CaaS)"

    def build(self):
        row = self.grid_row(2, [2, 3], uniform=False)
        row.columnconfigure(0, weight=2)
        row.columnconfigure(1, weight=3)
        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        prod = ui.Card(col, fill=ui.tint(T["orange"], 0.86, T["bg"]))
        prod.pack(fill="x")
        b = prod.body
        top = tk.Frame(b, bg=b.cget("bg"))
        top.pack(fill="x")
        ui.Icon(top, "calendar", 22, "#ffffff", circle=T["orange"], pad=12).pack(side="left")
        box = tk.Frame(top, bg=b.cget("bg"))
        box.pack(side="left", padx=12)
        ui.label(box, "Pay-per-use products", 13, T["text"], "bold").pack(anchor="w")
        ui.label(box, "SSC mock test (10 Q) · 7-day premium forecast", 9, T["muted"]).pack(anchor="w")
        self.price = ui.label(top, "", 22, T["orange"], "bold")
        self.price.pack(side="right")
        for t in ("Students buy a mock test before exams (SMS MOCK)", "Farmers and fishers buy a 7-day forecast",
                  "Paid once from mobile balance via Applink CaaS"):
            r = tk.Frame(b, bg=b.cget("bg"))
            r.pack(anchor="w", pady=(8, 0))
            ui.Icon(r, "check", 14, T["green"]).pack(side="left")
            ui.label(r, t, 10, T["text"]).pack(side="left", padx=6)

        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        b = c.body
        ui.card_header(b, "Charge a customer", "card", T["orange"], "/caas/direct/debit → payment OTP → /caas/otp/verify")
        self.stepper = ui.Stepper(b, ["Charge", "Payment OTP", "Paid"])
        self.stepper.pack(fill="x", pady=(0, 8))
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "Banglalink number").grid(row=0, column=0, sticky="w")
        ui.form_label(g, "District").grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.num = ui.Field(g, 14, placeholder="019XXXXXXXX")
        self.num.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        self.district = ui.combo(g, be.DISTRICT_LIST, "Kurigram", 14)
        self.district.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(4, 10), ipady=3)
        ui.form_label(b, "Product").pack(anchor="w")
        self.product = ui.Segmented(b, [("mock_test", "Mock test"), ("premium_7day", "7-day forecast")], "mock_test")
        self.product.pack(anchor="w", pady=(4, 10))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        ui.Btn(r, "Charge", self.charge, "primary", "money").pack(side="left")
        self.otp = ui.Field(r, 12, placeholder="Payment OTP")
        self.otp.pack(side="left", padx=10)
        ui.Btn(r, "Confirm", self.confirm, "success", "check").pack(side="left")
        self.spin = ui.Spinner(r)
        self.spin.pack(side="left", padx=8)
        self.hint = ui.label(b, "", 9, T["amber"], "bold")
        self.hint.pack(anchor="w", pady=(10, 0))
        self.trx = None

        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        ui.card_header(b, "Transactions", "list", T["purple"])
        st = tk.Frame(b, bg=b.cget("bg"))
        st.pack(fill="x", pady=(0, 12))
        self.s = {}
        for i, (k, lbl) in enumerate((("paid", "Paid"), ("rev", "Premium revenue"), ("rate", "Success rate"))):
            st.columnconfigure(i, weight=1)
            box = tk.Frame(st, bg=T["card2"])
            box.grid(row=0, column=i, sticky="ew", padx=3)
            tk.Label(box, text=lbl, bg=T["card2"], fg=T["muted"], font=F(9)).pack(anchor="w", padx=12, pady=(10, 0))
            self.s[k] = tk.Label(box, text="–", bg=T["card2"], fg=T["text"], font=F(16, "bold"))
            self.s[k].pack(anchor="w", padx=12, pady=(0, 10))
        f, self.tree = ui.table(b, ("Transaction", "Number", "Product", "Amount", "Status", "Created"),
                                (140, 110, 110, 60, 90, 120), 14)
        f.pack(fill="both", expand=True)

    def on_show(self):
        self.price.configure(text=ui.fmt_money(self.app.cfg["pricing"]["premium_report"]))
        rows = be.list_payments()
        self.tree.delete(*self.tree.get_children())
        col = {"paid": "green", "otp_sent": "amber", "verifying": "blue", "failed": "red"}
        for i, r in enumerate(rows):
            self.tree.insert("", "end", values=(r["trx_id"], be.pretty(r["sub_id"]), be.PRODUCTS.get(r["product"], r["product"]),
                                                ui.fmt_money(r["amount"]),
                                                "● " + r["status"], r["created_at"]),
                             tags=(("odd",) if i % 2 else ()) + (col.get(r["status"], "muted"),))
        paid = [r for r in rows if r["status"] == "paid"]
        s = be.dashboard_stats(self.app.cfg)
        self.s["paid"].configure(text=str(len(paid)))
        self.s["rev"].configure(text=ui.fmt_money(s["rev_premium"]))
        self.s["rate"].configure(text=f"{len(paid) / len(rows) * 100:.0f}%" if rows else "–")

    def charge(self):
        p = self.app.provider()
        if not p:
            return
        num, d, price = self.num.get(), self.district.get(), float(self.app.cfg["pricing"]["premium_report"])
        product = self.product.value

        def done(res):
            self.trx, info = res
            self.stepper.set(1)
            self.hint.configure(text=f"Demo payment OTP: {info['debug_code']}" if info.get("debug_code") else
                                "Payment OTP sent to the customer.")
            self.on_show()
        self.app.run_bg(lambda: be.start_premium(num, d, p, price, product), done, "Charge", self.spin)

    def confirm(self):
        if not self.trx:
            return self.app.toast.show("Start a charge first", "info")
        p = self.app.provider()
        if not p:
            return
        trx, otp = self.trx, self.otp.get()

        def done(status):
            self.trx = None
            self.stepper.set(2)
            self.hint.configure(text="")
            self.otp.set("")
            self.app.toast.show(f"Payment {status}. Report sent by SMS." if status == "paid" else f"Payment {status}")
            self.on_show()
            self.after(2500, lambda: ui.alive(self.stepper) and self.stepper.set(0))
        self.app.run_bg(lambda: be.confirm_premium(trx, otp, p), done, "Payment", self.spin,
                        fail=lambda m: self.on_show())


