"""Shared UI pieces: Page base class, KPI card, sidebar item."""

import tkinter as tk

from . import kit as ui
from .kit import T, F


class NavItem(tk.Canvas):
    def __init__(self, parent, text, ic, command, height=36, badge=None):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0, cursor="hand2")
        self.text, self.ic, self.command, self.hh, self.badge = text, ic, command, height, badge
        self.active, self.h = False, 0.0
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<Button-1>", lambda e: self.command())

    def _hover(self, on):
        start = self.h
        ui.animate(self, 150, lambda t: (setattr(self, "h", start + ((1.0 if on else 0.0) - start) * t), self._draw()))

    def set_active(self, on):
        self.active = on
        self._draw()

    def _draw(self):
        self.delete("all")
        w, H = self.winfo_width(), self.hh
        bg = self.cget("bg")
        if self.active:
            ui.rrect(self, 2, 2, w - 2, H - 2, 9, fill=ui.tint(T["orange"], 0.84, bg), outline="")
            ui.rrect(self, 2, 9, 6, H - 9, 2, fill=T["orange"], outline=T["orange"])
        elif self.h > 0.01:
            c = ui.blend(bg, T["hover"], self.h)
            ui.rrect(self, 2, 2, w - 2, H - 2, 9, fill=c, outline=c)
        col = T["orange"] if self.active else ui.blend(T["muted"], T["text"], self.h)
        ui.icon(self, self.ic, 28 + self.h * 2, H / 2, 16, col)
        self.create_text(50 + self.h * 2, H / 2, text=self.text, anchor="w", fill=T["text"] if self.active else col,
                         font=F(10, "bold" if self.active else "normal"))
        if self.badge:
            bw = ui.measure(self.badge, 7, "bold") + 12
            ui.rrect(self, w - bw - 10, H / 2 - 8, w - 10, H / 2 + 8, 8, fill=T["orange"], outline=T["orange"])
            self.create_text(w - 10 - bw / 2, H / 2, text=self.badge, fill="#ffffff", font=F(7, "bold"))


class Page(tk.Frame):
    title, subtitle = "", ""

    def __init__(self, app, holder):
        super().__init__(holder, bg=T["bg"])
        self.app = app
        self.sf = ui.ScrollFrame(self, T["bg"])
        self.sf.pack(fill="both", expand=True)
        self.body = tk.Frame(self.sf.inner, bg=T["bg"])
        self.body.pack(fill="both", expand=True, padx=28, pady=(8, 28))
        self.build()

    def build(self):
        pass

    def header_actions(self, frame):
        pass

    def on_show(self):
        pass

    def tick(self):
        pass

    def grid_row(self, cols, weights=None, pady=(0, 18), uniform=True):
        row = tk.Frame(self.body, bg=T["bg"])
        row.pack(fill="x", pady=pady)
        for i in range(cols):
            row.columnconfigure(i, weight=(weights[i] if weights else 1), uniform="u" if uniform else None)
        return row

    @staticmethod
    def place_cols(widgets, gap=9):
        n = len(widgets)
        for i, w in enumerate(widgets):
            w.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else gap, 0 if i == n - 1 else gap))

    def stat_boxes(self, parent, items):
        """Small stat tiles inside a card. items = [(key, label, color)] → dict of value labels."""
        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x", pady=(0, 12))
        out = {}
        for i, (k, lbl, col) in enumerate(items):
            row.columnconfigure(i, weight=1)
            box = tk.Frame(row, bg=T["card2"])
            box.grid(row=0, column=i, sticky="ew", padx=3)
            tk.Label(box, text=lbl, bg=T["card2"], fg=T["muted"], font=F(9)).pack(anchor="w", padx=12, pady=(10, 0))
            out[k] = tk.Label(box, text="–", bg=T["card2"], fg=col or T["text"], font=F(16, "bold"))
            out[k].pack(anchor="w", padx=12, pady=(0, 10))
        return out

    @staticmethod
    def clear(frame):
        for w in frame.winfo_children():
            w.destroy()


class KPI(ui.Card):
    def __init__(self, parent, label, ic, color, fmt=lambda v: f"{v:,.0f}"):
        super().__init__(parent, pad=18, height=128)
        b = self.body
        b.columnconfigure(1, weight=1)
        ui.Icon(b, ic, 14, color, circle=ui.tint(color, 0.8), pad=7).grid(row=0, column=0, sticky="w")
        ui.label(b, label, 9, T["muted"]).grid(row=0, column=1, columnspan=2, sticky="w", padx=8)
        self.val = ui.Counter(b, fmt, 21)
        self.val.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.sub = ui.label(b, "", 9, T["muted"])
        self.sub.grid(row=2, column=0, columnspan=3, sticky="w")
        self.spark = ui.Sparkline(b, 96, 34, color)
        self.spark.grid(row=1, column=2, sticky="e")

    def set(self, v, sub="", sub_color=None, spark=None):
        self.val.set(v)
        self.sub.configure(text=sub, fg=sub_color or T["muted"])
        if spark:
            self.spark.set(spark)
