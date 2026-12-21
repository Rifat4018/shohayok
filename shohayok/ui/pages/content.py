import json
import tkinter as tk

from ...core import kagoj, porashona as pz
from .. import kit as ui
from ..base import Page
from ..kit import T, F


class ContentPage(Page):
    title = "Content Studio"
    subtitle = "Edit the quiz bank and the government guides without touching code"

    def build(self):
        self.tab = ui.Segmented(self.body, [("quiz", "Quiz bank"), ("gov", "Government guides")], "quiz",
                                lambda v: self.render())
        self.tab.pack(anchor="w", pady=(0, 14))
        self.area = tk.Frame(self.body, bg=T["bg"])
        self.area.pack(fill="both", expand=True)

    def on_show(self):
        self.render()

    def render(self):
        self.clear(self.area)
        (self._quiz if self.tab.value == "quiz" else self._gov)()

    # ---- quiz ----
    def _quiz(self):
        row = tk.Frame(self.area, bg=T["bg"])
        row.pack(fill="both", expand=True)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        right = ui.card_header(c.body, f"{len(pz.bank())} questions", "list", T["orange"],
                               f"{len(pz.subjects())} subjects · SSC level · used by SMS quiz, USSD rounds and mock tests")
        ui.Btn(right, "Delete selected", self.delete_q, "danger", "x", height=30).pack()
        f, self.qtree = ui.table(c.body, ("ID", "Subject", "Question", "Answer"), (60, 90, 360, 160), 16)
        f.pack(fill="both", expand=True)
        for i, q in enumerate(pz.bank()):
            self.qtree.insert("", "end", iid=q["id"], values=(q["id"], q["subject"], q["question"],
                                                              q["options"][q["answer"]]), tags=("odd",) if i % 2 else ())
        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        ui.card_header(b, "Add a question", "plus", T["green"], "Goes live in the next quiz")
        ui.form_label(b, "Subject").pack(anchor="w")
        self.q_sub = ui.combo(b, pz.subjects() + ["New…"], pz.subjects()[0], 16)
        self.q_sub.pack(anchor="w", pady=(4, 8), ipady=3)
        ui.form_label(b, "Question").pack(anchor="w")
        self.q_text = ui.Field(b)
        self.q_text.pack(fill="x", pady=(4, 8))
        self.q_opts = []
        for L in "ABCD":
            r = tk.Frame(b, bg=b.cget("bg"))
            r.pack(fill="x", pady=2)
            ui.label(r, L, 10, T["muted"], "bold").pack(side="left", padx=(0, 8))
            fld = ui.Field(r, placeholder=f"Option {L}")
            fld.pack(side="left", fill="x", expand=True)
            self.q_opts.append(fld)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(8, 8))
        ui.form_label(r, "Correct").pack(side="left")
        self.q_ans = ui.Segmented(r, [(i, L) for i, L in enumerate("ABCD")], 0, height=30)
        self.q_ans.pack(side="left", padx=8)
        ui.form_label(b, "Explanation (sent after answering)").pack(anchor="w")
        self.q_exp = ui.Field(b)
        self.q_exp.pack(fill="x", pady=(4, 10))
        ui.Btn(b, "Add question", self.add_q, "primary", "check").pack(anchor="w")

    def add_q(self):
        opts = [f.get() for f in self.q_opts]
        if not self.q_text.get() or not all(opts):
            return self.app.toast.show("Write the question and all four options", "error")
        bank = list(pz.bank())
        nid = f"Q{max(int(q['id'][1:]) for q in bank) + 1:03d}"
        subj = self.q_sub.get() if self.q_sub.get() != "New…" else "General"
        bank.append({"id": nid, "subject": subj, "question": self.q_text.get(), "options": opts,
                     "answer": self.q_ans.value, "explanation": self.q_exp.get() or "", "level": "SSC"})
        pz.save_bank(bank)
        self.app.toast.show(f"{nid} added to the quiz bank")
        self.render()

    def delete_q(self):
        sel = set(self.qtree.selection())
        if not sel:
            return self.app.toast.show("Select questions first", "info")
        pz.save_bank([q for q in pz.bank() if q["id"] not in sel])
        self.app.toast.show(f"{len(sel)} question(s) deleted", "info")
        self.render()

    # ---- government guides ----
    def _gov(self):
        row = tk.Frame(self.area, bg=T["bg"])
        row.pack(fill="both", expand=True)
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=3)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        ui.card_header(c.body, "Services", "shield", T["purple"])
        self.svc_list = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.svc_list.pack(fill="x")
        for s in kagoj.services():
            r = tk.Frame(self.svc_list, bg=c.body.cget("bg"), cursor="hand2")
            r.pack(fill="x", pady=4)
            ui.Chip(r, "✓" if s.get("verified") else "!", T["green"] if s.get("verified") else T["amber"], 8).pack(side="left")
            lb = ui.label(r, s["name"], 10, T["text"], "bold")
            lb.pack(side="left", padx=8)
            for w in (r, lb):
                w.bind("<Button-1>", lambda e, s=s: self.edit(s))
        c = ui.Card(row)
        c.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        b = c.body
        self.ed_title = ui.card_header(b, "Edit guide (JSON)", "list", T["orange"],
                                       "Keep fees exact and set verified=true only after checking the official portal")
        self.ed = tk.Text(b, height=24, font=(ui.MONO, 10), bg=T["input"], fg=T["text"], relief="flat",
                          insertbackground=T["text"], padx=12, pady=10, wrap="word")
        self.ed.pack(fill="both", expand=True)
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(10, 0))
        ui.Btn(r, "Save guide", self.save_gov, "primary", "check").pack(side="left")
        self.ed_msg = ui.label(r, "", 9, T["muted"])
        self.ed_msg.pack(side="left", padx=10)
        self.cur = None
        self.edit(kagoj.services()[0])

    def edit(self, s):
        self.cur = s["id"]
        self.ed.delete("1.0", "end")
        self.ed.insert("1.0", json.dumps(s, ensure_ascii=False, indent=2))
        self.ed_msg.configure(text=f"Editing {s['id']}", fg=T["muted"])

    def save_gov(self):
        try:
            new = json.loads(self.ed.get("1.0", "end"))
            for k in ("id", "name", "name_bn", "keywords", "summary", "steps", "documents", "fee", "portal", "helpline"):
                if k not in new:
                    raise ValueError(f"missing field '{k}'")
        except (ValueError, json.JSONDecodeError) as e:
            self.ed_msg.configure(text=f"Not saved: {e}", fg=T["red"])
            return
        svcs = [new if s["id"] == self.cur else s for s in kagoj.services()]
        if self.cur not in [s["id"] for s in kagoj.services()]:
            svcs.append(new)
        kagoj.save_services(svcs)
        self.ed_msg.configure(text="Saved. SMS and USSD use it immediately.", fg=T["green"])
        self.app.toast.show(f"Guide '{new['name']}' saved")
