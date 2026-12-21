import time
import tkinter as tk

from ...core import applink as al, backend as be, brain
from .. import kit as ui
from ..base import Page
from ..kit import T, F

EXAMPLES = ["NID thik korte ki lage?", "QUIZ", "B", "newton er 2nd law ki?", "jomi namjari koto taka",
            "Kurigram e bonna hobe?", "net nai Chilmari bazar", "exam 15 jan, routine dao", "kal 7ta remind koro",
            "scholarship ache?", "MOCK", "NID ar Sylhet er brishti"]
SOURCE_COL = {"content": "green", "rules": "blue", "offline-kb": "teal", "ai": "purple", "ai-agent": "purple",
              "local-agent": "orange"}
SOURCE_TXT = {"content": "Verified content", "rules": "Rule / action", "offline-kb": "Offline knowledge",
              "ai": "AI tutor", "ai-agent": "AI agent (LLM + tools)", "local-agent": "Agent (offline planner)"}


class AskPage(Page):
    title = "Ask Shohayok"
    subtitle = "One SMS number that understands Bangla, Banglish and English"

    def build(self):
        row = self.grid_row(2, [0, 1], uniform=False)
        row.columnconfigure(0, weight=0)
        row.columnconfigure(1, weight=1)
        left = ui.Card(row, pad=20)
        left.grid(row=0, column=0, sticky="n", padx=(0, 18))
        b = left.body
        self.phone = ui.Phone(b)
        self.phone.pack()
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(12, 0))
        self.msg = ui.Field(r, 24, placeholder="Type like a customer would…")
        self.msg.pack(side="left", fill="x", expand=True)
        self.msg.entry.bind("<Return>", lambda e: self.send())
        ui.Btn(r, "", self.send, "primary", "send", width=44).pack(side="left", padx=(8, 0))
        r = tk.Frame(b, bg=b.cget("bg"))
        r.pack(fill="x", pady=(10, 0))
        ui.form_label(r, "From").pack(side="left")
        self.sender = ui.Field(r, 13, value="01912345678")
        self.sender.pack(side="left", padx=8)
        ui.Btn(r, "Clear", self.reset, "ghost", "refresh", height=30).pack(side="right")

        col = tk.Frame(row, bg=T["bg"])
        col.grid(row=0, column=1, sticky="nsew")
        c = ui.Card(col)
        c.pack(fill="x")
        right = ui.card_header(c.body, "Brain trace", "bolt", T["orange"], "Why Shohayok answered the way it did")
        self.spin = ui.Spinner(right)
        self.spin.pack()
        top = tk.Frame(c.body, bg=c.body.cget("bg"))
        top.pack(fill="x", pady=(0, 10))
        self.intent_chip = ui.Chip(top, "waiting", T["muted"], 10, dot=True)
        self.intent_chip.pack(side="left")
        self.source_chip = ui.Chip(top, "—", T["muted"], 10)
        self.source_chip.pack(side="left", padx=8)
        self.seg_chip = ui.Chip(top, "0 SMS", T["muted"], 10)
        self.seg_chip.pack(side="left")
        ui.label(c.body, "Confidence", 9, T["muted"]).pack(anchor="w")
        self.conf = ui.Progress(c.body, 10, T["orange"])
        self.conf.pack(fill="x", pady=(4, 12))
        self.steps = tk.Frame(c.body, bg=c.body.cget("bg"))
        self.steps.pack(fill="x")
        ui.label(self.steps, "Send a message from the phone to see each step.", 10, T["muted"]).pack(anchor="w")

        c = ui.Card(col)
        c.pack(fill="x", pady=18)
        ui.card_header(c.body, "Try these", "list", T["blue"], "Real things people ask, mixed Bangla, Banglish and English")
        grid = tk.Frame(c.body, bg=c.body.cget("bg"))
        grid.pack(fill="x")
        for i, ex in enumerate(EXAMPLES):
            ui.Btn(grid, ex, lambda e=ex: self.send(e), "secondary", height=30, padx=10, size=9).grid(
                row=i // 3, column=i % 3, sticky="w", padx=3, pady=3)

        c = ui.Card(col)
        c.pack(fill="x")
        ui.card_header(c.body, "Trust rules", "shield", T["green"])
        for col_, t1, t2 in ((T["green"], "Government facts", "Only from verified guides (Content Studio), never from AI"),
                             (T["purple"], "AI agent (optional, free)", "Plans and calls tools; facts come from tools, not the model"),
                             (T["teal"], "Offline first", "Works with no AI key and no internet on the user's side")):
            r = tk.Frame(c.body, bg=c.body.cget("bg"))
            r.pack(fill="x", pady=3)
            ui.Chip(r, t1, col_, 9, dot=True).pack(side="left")
            ui.label(r, t2, 9, T["muted"]).pack(side="left", padx=8)
        self.history = []
        self.reset()

    def reset(self):
        self.history = [(False, "Assalamu alaikum! I am Shohayok. Ask about studies, NID, birth registration, "
                                "land, allowances, weather or network. Send HELP for the menu.")]
        self.phone.chat(self.history)

    def send(self, text=None):
        text = (text or self.msg.get()).strip()
        if not text:
            return
        try:
            sub_id = be.normalize_msisdn(self.sender.get())
        except ValueError as e:
            return self.app.toast.show(str(e), "error")
        self.msg.set("")
        self.history.append((True, text))
        self.phone.chat(self.history, typing=True)
        cfg = self.app.cfg
        provider = al.MockProvider(cfg) if al.effective_mode(cfg) == "mock" else self.app.provider()
        if provider is None:
            return
        t0 = time.time()

        def done(r):
            wait = max(0, 700 - int((time.time() - t0) * 1000))
            self.after(wait, lambda: self._show(r))
        self.app.run_bg(lambda: brain.handle(sub_id, text, provider, "sms", cfg, send=al.effective_mode(cfg) != "mock"),
                        done, "Brain", self.spin, fail=lambda m: self.phone.chat(self.history))

    def _show(self, r):
        if not ui.alive(self.phone):
            return
        self.history.append((False, r["reply"]))
        self.phone.chat(self.history)
        self.intent_chip.set(r["intent"].replace("_", " "), T["orange"])
        sc = T[SOURCE_COL.get(r["source"], "blue")]
        self.source_chip.set(SOURCE_TXT.get(r["source"], r["source"]), sc)
        n = brain.segments(r["reply"])
        self.seg_chip.set(f"{n} SMS segment{'s' if n > 1 else ''}", T["blue"])
        self.conf.set(r["confidence"])
        self.clear(self.steps)
        bg = self.steps.cget("bg")
        for i, s in enumerate(r["trace"]):
            f = tk.Frame(self.steps, bg=bg)
            f.pack(fill="x", pady=2)
            cv = tk.Canvas(f, width=22, height=22, bg=bg, highlightthickness=0)
            last = i == len(r["trace"]) - 1
            colr = T["green"] if last else T["orange"]
            cv.create_oval(3, 3, 19, 19, fill=ui.tint(colr, 0.75, bg), outline=colr, width=1.5)
            cv.create_text(11, 11, text=str(i + 1), fill=colr, font=F(7, "bold"))
            cv.pack(side="left", anchor="n")
            ui.wrap(f, s, 9, T["text"] if not last else T["muted"], padx=8, side="left", expand=True)
