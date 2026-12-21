import tkinter as tk

from ...core import agents, backend as be
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F


class AgentsPage(Page):
    title = "Gram Shohayok"
    subtitle = "Village agents sign up neighbours and earn commission"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Agents", "globe", T["blue"])
        self.k2 = KPI(row, "Customers brought in", "users", T["green"])
        self.k3 = KPI(row, "Revenue from referrals", "money", T["orange"], ui.fmt_money)
        self.k4 = KPI(row, "Commission earned", "bolt", T["purple"], ui.fmt_money)
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        row = self.grid_row(2, [2, 1], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Agent network", "globe", T["blue"], "Ranked by sign-ups")
        f, self.tree = ui.table(c.body, ("Code", "Agent", "District", "Sign-ups", "Revenue", "Commission"),
                                (70, 150, 100, 70, 90, 90), 12)
        f.pack(fill="both", expand=True)
        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        c = ui.Card(col, fill=ui.tint(T["blue"], 0.88, T["bg"]))
        c.pack(fill="x")
        b = c.body
        ui.card_header(b, "How it grows", "bolt", T["blue"])
        for n, t in (("1", "A shopkeeper sends AGENT <name> by SMS and gets a code, e.g. GS4821"),
                     ("2", "Neighbours send JOIN GS4821 to subscribe (no smartphone needed)"),
                     ("3", "The agent earns a % of what their customers pay, every month"),
                     ("4", "Banglalink gets new paying users from villages that apps never reach")):
            r = tk.Frame(b, bg=b.cget("bg"))
            r.pack(fill="x", pady=4)
            cv = tk.Canvas(r, width=24, height=24, bg=r.cget("bg"), highlightthickness=0)
            cv.create_oval(2, 2, 22, 22, fill=T["blue"], outline="")
            cv.create_text(12, 12, text=n, fill="#fff", font=F(8, "bold"))
            cv.pack(side="left", anchor="n")
            ui.wrap(r, t, 9, T["text"], padx=8, side="left", expand=True)
        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        b = c.body
        ui.card_header(b, "Register an agent", "plus", T["green"])
        ui.form_label(b, "Agent's Banglalink number").pack(anchor="w")
        self.num = ui.Field(b, placeholder="019XXXXXXXX")
        self.num.pack(fill="x", pady=(4, 8))
        g = tk.Frame(b, bg=b.cget("bg"))
        g.pack(fill="x")
        g.columnconfigure(0, weight=1)
        g.columnconfigure(1, weight=1)
        ui.form_label(g, "Shop / name").grid(row=0, column=0, sticky="w")
        ui.form_label(g, "District").grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.name = ui.Field(g, 12, placeholder="e.g. Rafiq Store")
        self.name.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        self.district = ui.combo(g, be.DISTRICT_LIST, "Kurigram", 12)
        self.district.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(4, 10), ipady=3)
        ui.Btn(b, "Create agent code", self.register, "primary", "check").pack(anchor="w")
        self.result = ui.label(b, "", 11, T["green"], "bold")
        self.result.pack(anchor="w", pady=(8, 0))

    def register(self):
        try:
            sid = be.normalize_msisdn(self.num.get())
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        code = agents.register(sid, self.name.get() or "Agent", self.district.get())
        self.result.configure(text=f"Agent code: {code}   (customers send JOIN {code})")
        self.app.toast.show(f"Agent {code} created")
        self.on_show()

    def on_show(self):
        st = agents.stats(self.app.cfg)
        self.k1.set(st["agents"], "active in villages")
        self.k2.set(st["referrals"], "via JOIN code")
        self.k3.set(st["revenue"], "paid by referred customers")
        self.k4.set(st["commission"], f"{self.app.cfg['business']['agent_commission_pct']:g}% of developer share")
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(agents.table(self.app.cfg)):
            self.tree.insert("", "end", values=(r["code"], r["name"], r["district"], r["refs"], ui.fmt_money(r["rev"]),
                                                ui.fmt_money(r["commission"])), tags=("odd",) if i % 2 else ())
