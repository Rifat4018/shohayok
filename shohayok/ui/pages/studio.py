import json
import tkinter as tk

from ...core import agent, applink as al, backend as be, llm
from .. import kit as ui
from ..base import KPI, Page
from ..kit import T, F

PROV_COL = {"live": "blue", "verified": "green", "offline-kb": "teal", "local": "orange", "sourced": "purple",
            "sample": "amber", "applink": "red", "ai": "purple"}
PROV_TXT = {"live": "Live data", "verified": "Verified KB", "offline-kb": "Offline notes", "local": "Shohayok action",
            "sourced": "Sourced item", "sample": "SAMPLE data", "applink": "Applink charge", "ai": "AI wording"}
EXAMPLES = ["HSC exam 20 din por, physics e durbol. Sylhet e brishti hobe? routine baniye dao",
            "NID correction korte chai, ar Rangpur e bonna hobe?",
            "kal sokal 7ta remind koro biology porte",
            "scholarship ache? HSC",
            "net nai Chilmari bazar, call drop hoy",
            "photosynthesis kothay hoy?",
            "amar plan ki?"]


class StudioPage(Page):
    title = "Agent Studio"
    subtitle = "Watch the AI agent plan, call tools and answer"

    def build(self):
        row = self.grid_row(4)
        self.k1 = KPI(row, "Agent runs today", "bolt", T["purple"])
        self.k2 = KPI(row, "Answered by LLM today", "globe", T["blue"])
        self.k3 = KPI(row, "Tool calls (all time)", "settings", T["orange"])
        self.k4 = KPI(row, "Avg. response", "clock", T["green"], lambda v: f"{v:,.0f} ms")
        self.place_cols([self.k1, self.k2, self.k3, self.k4])

        row = self.grid_row(2, [3, 2], uniform=False)
        row.columnconfigure(0, weight=3)
        row.columnconfigure(1, weight=2)
        c = ui.Card(row)
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        b = c.body
        right = ui.card_header(b, "Ask the agent", "bolt", T["purple"],
                               "Several requests in one SMS are fine. Same tools for LLM and offline engine.")
        self.spin = ui.Spinner(right)
        self.spin.pack()
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x")
        self.msg = ui.Field(r, 40, placeholder="Type a message as a customer would…", value=EXAMPLES[0])
        self.msg.pack(side="left", fill="x", expand=True)
        self.msg.entry.bind("<Return>", lambda e: self.run())
        ui.Btn(r, "Run", self.run, "primary", "play", height=36).pack(side="left", padx=(8, 0))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(8, 4))
        ui.form_label(r, "From").pack(side="left")
        self.sender = ui.Field(r, 13, value="01912345678")
        self.sender.pack(side="left", padx=8)
        self.engine_chip = ui.Chip(r, "", T["muted"], 9, dot=True)
        self.engine_chip.pack(side="right")
        ex = tk.Frame(b, bg=b.cget("bg"))
        ex.pack(fill="x", pady=(4, 10))
        for i, e in enumerate(EXAMPLES[1:]):
            ui.Btn(ex, e[:40] + ("…" if len(e) > 40 else ""), lambda e=e: self.run(e), "secondary", height=28,
                   padx=8, size=8).grid(row=i // 2, column=i % 2, sticky="w", padx=3, pady=3)
        self.timeline = tk.Frame(b, bg=b.cget("bg"))
        self.timeline.pack(fill="x")
        ui.label(self.timeline, "Press Run to see the plan, each tool call and the final SMS.", 10, T["muted"]).pack(
            anchor="w")

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        c = ui.Card(col)
        c.pack(fill="x")
        ui.card_header(c.body, "Final SMS", "send", T["green"])
        self.phone = ui.Phone(c.body)
        self.phone.pack()
        self.prov = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.prov.pack(fill="x", pady=(10, 0))
        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        ui.card_header(c.body, "Tools the agent can use", "list", T["blue"])
        for t in agent.TOOLS:
            rr = tk.Frame(c.body, bg=c.body.cget("bg"))
            rr.pack(fill="x", pady=2)
            p = agent.PROVENANCE[t["name"]]
            ui.Chip(rr, PROV_TXT[p], T[PROV_COL[p]], 8, dot=True).pack(side="left")
            ui.label(rr, t["name"], 9, T["text"], "bold").pack(side="left", padx=6)

        c = ui.Card(self.body)
        c.pack(fill="x", pady=(0, 18))
        ui.card_header(c.body, "Recent agent runs", "server", T["orange"])
        f, self.tree = ui.table(c.body, ("Time", "From", "Message", "Engine", "Tools", "ms"),
                                (120, 110, 330, 150, 250, 60), 8)
        f.pack(fill="both", expand=True)

    def on_show(self):
        st = agent.stats()
        chain = llm.configured_chain(self.app.cfg)
        self.k1.set(st["runs_today"], "messages handled")
        self.k2.set(st["llm_today"], ", ".join(f"{p}" for p, *_ in chain) if chain else "no key: offline engine")
        self.k3.set(st["tool_calls"], "weather, govt, study, career…")
        self.k4.set(st["avg_ms"], "per message")
        self.engine_chip.set(f"LLM: {chain[0][0]} · {chain[0][2]}" if chain else "Offline planner (add a free key "
                             "in Applink & AI)", T["purple"] if chain else T["amber"])
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(agent.recent_runs(40)):
            self.tree.insert("", "end", values=(r["ts"][5:16], be.pretty(r["sub_id"]), r["text"][:70],
                                                r["model"] if r["engine"] == "llm" else "offline planner",
                                                ", ".join(json.loads(r["tools"] or "[]")), r["ms"]),
                             tags=("odd",) if i % 2 else ())

    def run(self, text=None):
        text = (text or self.msg.get()).strip()
        if not text:
            return
        self.msg.set(text)
        try:
            sub_id = be.normalize_msisdn(self.sender.get())
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        cfg = self.app.cfg
        provider = al.MockProvider(cfg)       # studio never sends real SMS
        self.clear(self.timeline)
        ui.label(self.timeline, "Thinking…", 10, T["muted"]).pack(anchor="w")
        self.app.run_bg(lambda: agent.run(sub_id, text, provider, cfg, "sms"), lambda out: self.show(text, out),
                        "Agent", self.spin)

    def _step(self, n, color, title, detail, chip=None, chip_col=None):
        bg = self.timeline.cget("bg")
        f = tk.Frame(self.timeline, bg=bg)
        f.pack(fill="x", pady=3)
        cv = tk.Canvas(f, width=26, height=26, bg=bg, highlightthickness=0)
        cv.create_oval(3, 3, 23, 23, fill=ui.tint(color, 0.75, bg), outline=color, width=1.5)
        cv.create_text(13, 13, text=str(n), fill=color, font=F(8, "bold"))
        cv.pack(side="left", anchor="n")
        box = tk.Frame(f, bg=bg)
        box.pack(side="left", fill="x", expand=True, padx=8)
        top = tk.Frame(box, bg=bg)
        top.pack(fill="x")
        ui.label(top, title, 10, T["text"], "bold").pack(side="left")
        if chip:
            ui.Chip(top, chip, chip_col, 8, dot=True).pack(side="left", padx=8)
        if detail:
            ui.wrap(box, detail, 9, T["muted"], anchor="w")

    def show(self, text, out):
        if not ui.alive(self.timeline):
            return
        self.clear(self.timeline)
        eng = f"LLM agent · {out['model']}" if out["engine"] == "llm" else "Offline planner (no API needed)"
        n = 1
        for e in out["errors"]:
            self._step(n, T["amber"], "Fallback", e, "switched", T["amber"])
            n += 1
        self._step(n, T["purple"], "Plan", f"Intents: {', '.join(out['intents']) or 'open question'}", eng,
                   T["purple"] if out["engine"] == "llm" else T["teal"])
        n += 1
        for s in out["steps"]:
            res = {k: v for k, v in s["result"].items() if k not in ("sms_text", "short_text", "plan", "steps",
                                                                      "documents", "available", "known_districts")}
            detail = (f"args {json.dumps(s['args'], ensure_ascii=False)}\n→ "
                      f"{json.dumps(res, ensure_ascii=False)[:260]}")
            title = s["tool"] + ("  (trust guard)" if s.get("guard") else "")
            self._step(n, T[PROV_COL[s["provenance"]]], title, detail, PROV_TXT[s["provenance"]],
                       T[PROV_COL[s["provenance"]]])
            n += 1
        self._step(n, T["green"], "Reply", f"{len(out['reply'])} chars · {out['ms']} ms"
                   + (f" · {out['tokens']} tokens" if out["tokens"] else ""), "done", T["green"])
        self.phone.chat([(True, text), (False, out["reply"])])
        self.clear(self.prov)
        for p in out["provenance"]:
            ui.Chip(self.prov, PROV_TXT[p], T[PROV_COL[p]], 8, dot=True).pack(side="left", padx=(0, 6))
        self.on_show()
