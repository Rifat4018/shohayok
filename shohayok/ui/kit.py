"""
Shohayok UI kit: themes, vector icons, rounded cards, buttons, toggles, sliders,
toasts, animated charts, risk map and phone mock-up. Pure Tkinter (standard library).
"""

import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
THEMES = {
    "dark": dict(bg="#0e1016", side="#12151d", card="#181c26", card2="#1f2431", border="#272d3b",
                 text="#e9ecf3", muted="#8a93a8", faint="#5b6478", input="#10131a", hover="#232939",
                 grid="#232837", shadow="#0a0c11"),
    "light": dict(bg="#f2f3f7", side="#ffffff", card="#ffffff", card2="#f5f6fa", border="#e3e6ee",
                  text="#151a26", muted="#667085", faint="#98a2b3", input="#ffffff", hover="#eef0f5",
                  grid="#eceef3", shadow="#e6e8ee"),
}
ACCENTS = dict(orange="#F26522", orange2="#ff8a4c", green="#22c55e", amber="#f59e0b", red="#ef4444",
               blue="#3b82f6", purple="#a855f7", teal="#14b8a6", pink="#ec4899")
T = {}
FONT = "Segoe UI"
MONO = "Consolas"


def set_theme(name):
    T.clear()
    T.update(THEMES[name])
    T.update(ACCENTS)
    T["name"] = name


def F(size, weight="normal"):
    return (FONT, size, weight)


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def blend(c1, c2, t):
    a, b = hex2rgb(c1), hex2rgb(c2)
    t = max(0.0, min(1.0, t))
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def tint(color, amount=0.82, base=None):
    """Soft background version of an accent color (like 15% opacity)."""
    return blend(color, base or T["card"], amount)


def ease(t):
    return 1 - (1 - t) ** 3


def alive(w):
    try:
        return bool(w.winfo_exists())
    except tk.TclError:
        return False


def animate(widget, ms, step, done=None):
    start = time.time()

    def tick():
        if not alive(widget):
            return
        t = min(1.0, (time.time() - start) / (ms / 1000.0))
        try:
            step(ease(t))
        except tk.TclError:
            return
        if t < 1:
            widget.after(16, tick)
        elif done:
            done()
    tick()


def rrect(c, x1, y1, x2, y2, r=12, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


def measure(text, size=10, weight="normal"):
    return tkfont.Font(family=FONT, size=size, weight=weight).measure(text)


def fmt_money(v):
    return f"৳{v:,.0f}"


def fmt_short(v):
    v = float(v)
    if abs(v) >= 1e6:
        return f"{v / 1e6:.1f}M"
    if abs(v) >= 1e3:
        return f"{v / 1e3:.1f}k"
    return f"{v:,.0f}"


# ---------------------------------------------------------------------------
# ttk styles (tables, combobox, scrollbars)
# ---------------------------------------------------------------------------
def style_ttk(root):
    s = ttk.Style(root)
    try:
        s.theme_use("clam")
    except tk.TclError:
        pass
    s.configure("M.Treeview", background=T["card"], fieldbackground=T["card"], foreground=T["text"],
                rowheight=32, borderwidth=0, font=F(10))
    s.map("M.Treeview", background=[("selected", tint(T["orange"], 0.65))],
          foreground=[("selected", T["text"])])
    s.configure("M.Treeview.Heading", background=T["card2"], foreground=T["muted"], relief="flat",
                font=F(9, "bold"), borderwidth=0, padding=(8, 8))
    s.map("M.Treeview.Heading", background=[("active", T["hover"])])
    s.layout("M.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.configure("M.Vertical.TScrollbar", background=T["card2"], troughcolor=T["card"], bordercolor=T["card"],
                arrowcolor=T["muted"], lightcolor=T["card2"], darkcolor=T["card2"], gripcount=0, arrowsize=10)
    s.map("M.Vertical.TScrollbar", background=[("active", T["hover"])])
    s.configure("M.TCombobox", fieldbackground=T["input"], background=T["card2"], foreground=T["text"],
                arrowcolor=T["muted"], bordercolor=T["border"], lightcolor=T["input"], darkcolor=T["input"],
                selectbackground=T["input"], selectforeground=T["text"], padding=(8, 6))
    s.map("M.TCombobox", fieldbackground=[("readonly", T["input"])], foreground=[("readonly", T["text"])],
          selectbackground=[("readonly", T["input"])], selectforeground=[("readonly", T["text"])],
          bordercolor=[("focus", T["orange"])])
    root.option_add("*TCombobox*Listbox.background", T["card2"])
    root.option_add("*TCombobox*Listbox.foreground", T["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", T["orange"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.font", F(10))
    root.option_add("*TCombobox*Listbox.borderWidth", 0)


# ---------------------------------------------------------------------------
# Icons (drawn in a 24x24 grid, scaled)
# ---------------------------------------------------------------------------
def icon(c, name, x, y, s=18, color="#ffffff", w=2.0, bg=None):
    k = s / 24.0
    lw = max(1.0, w * k * 1.15)

    def P(*pts):
        out = []
        for px, py in pts:
            out += [x + (px - 12) * k, y + (py - 12) * k]
        return out

    def L(*pts, smooth=False, width=None):
        c.create_line(*P(*pts), fill=color, width=width or lw, capstyle="round", joinstyle="round", smooth=smooth)

    def O(cx, cy, r, fill=""):
        c.create_oval(*P((cx - r, cy - r), (cx + r, cy + r)), outline=color, width=lw, fill=fill)

    def G(*pts, fill="", smooth=False):
        c.create_polygon(*P(*pts), outline=color, fill=fill, width=lw, smooth=smooth, joinstyle="round")

    if name == "home":
        L((3, 11), (12, 3.5), (21, 11)); L((5.5, 9.5), (5.5, 20.5), (18.5, 20.5), (18.5, 9.5)); L((10, 20.5), (10, 14.5), (14, 14.5), (14, 20.5))
    elif name == "map":
        G((12, 22), (5, 13), (5, 9), (8, 4.5), (12, 3), (16, 4.5), (19, 9), (19, 13), smooth=True); O(12, 9.5, 2.8)
    elif name == "bell":
        L((6, 17), (6, 10.5), (8, 6), (12, 4.5), (16, 6), (18, 10.5), (18, 17), smooth=True); L((4, 17), (20, 17)); L((10, 20.5), (14, 20.5))
    elif name == "users":
        O(9, 8, 3.6); L((2.5, 20.5), (3.5, 15.5), (9, 13.5), (14.5, 15.5), (15.5, 20.5), smooth=True)
        O(17, 9, 2.6); L((16.5, 13.3), (19.5, 14), (21.5, 18), smooth=True)
    elif name == "card":
        G((3, 6), (21, 6), (21, 18), (3, 18)); L((3, 10), (21, 10)); L((6.5, 14.5), (10.5, 14.5))
    elif name == "phone":
        G((7, 2.5), (17, 2.5), (17, 21.5), (7, 21.5)); L((10.5, 18.5), (13.5, 18.5))
    elif name == "signal":
        for i, h in enumerate((4, 7, 11, 16)):
            L((4.5 + i * 5, 20.5), (4.5 + i * 5, 20.5 - h), width=lw * 1.5)
    elif name == "chart":
        L((3, 21), (21, 21)); L((4, 16), (9, 11), (13, 14), (20, 6)); L((15, 6), (20, 6), (20, 11))
    elif name == "settings":
        O(12, 12, 3.2)
        for i in range(8):
            a = i * math.pi / 4
            L((12 + 6.2 * math.cos(a), 12 + 6.2 * math.sin(a)), (12 + 9 * math.cos(a), 12 + 9 * math.sin(a)), width=lw * 1.4)
        O(12, 12, 6.2)
    elif name == "list":
        for yy in (6, 12, 18):
            L((9, yy), (21, yy)); L((4, yy), (4.2, yy), width=lw * 1.6)
    elif name == "bolt":
        G((13, 2.5), (4.5, 13.5), (11, 13.5), (10, 21.5), (19.5, 9.5), (13, 9.5))
    elif name == "money":
        O(12, 12, 9)
        c.create_text(x, y + 0.5 * k, text="৳", fill=color, font=(FONT, max(7, int(s * 0.45)), "bold"))
    elif name == "send":
        G((3, 11), (21, 3), (14, 21), (11, 13)); L((11, 13), (21, 3))
    elif name == "refresh":
        c.create_arc(*P((5, 5), (19, 19)), start=60, extent=270, style="arc", outline=color, width=lw)
        L((18.5, 3.5), (18.5, 8.5), (13.5, 8.5))
    elif name == "check":
        L((5, 12.5), (10, 17.5), (19.5, 7))
    elif name == "x":
        L((6, 6), (18, 18)); L((18, 6), (6, 18))
    elif name == "alert":
        G((12, 3), (22, 20), (2, 20)); L((12, 9.5), (12, 14)); L((12, 17), (12, 17.2), width=lw * 1.5)
    elif name == "sun":
        O(12, 12, 4)
        for i in range(8):
            a = i * math.pi / 4
            L((12 + 7 * math.cos(a), 12 + 7 * math.sin(a)), (12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
    elif name == "moon":
        c.create_oval(*P((4, 4), (20, 20)), fill=color, outline="")
        c.create_oval(*P((8.5, 1.5), (23.5, 16.5)), fill=bg or c.cget("bg"), outline="")
    elif name == "cloud":
        G((6, 18), (3.5, 15), (5, 11), (9, 10.5), (11, 6.5), (16, 6), (18.5, 10), (21, 13), (19.5, 18), smooth=True)
    elif name == "rain":
        G((6, 14), (3.5, 11.5), (5, 8), (9, 7.5), (11, 4), (16, 3.5), (18.5, 7), (21, 10), (19.5, 14), smooth=True)
        for xx in (8, 12, 16):
            L((xx, 17), (xx - 1.5, 21))
    elif name == "wind":
        L((3, 9), (15, 9), (17.5, 7), (16, 4.5), (13.5, 5.5), smooth=True); L((3, 14), (19, 14), (21.5, 16.5), (19, 19.5), (16.5, 18), smooth=True)
    elif name == "thermo":
        L((12, 4), (12, 14)); O(12, 17.5, 3.5)
    elif name == "drop":
        G((12, 3), (18, 11.5), (18.5, 15), (15.5, 20), (12, 21), (8.5, 20), (5.5, 15), (6, 11.5), smooth=True)
    elif name == "plus":
        L((12, 5), (12, 19)); L((5, 12), (19, 12))
    elif name == "download":
        L((12, 4), (12, 15)); L((7, 10.5), (12, 15.5), (17, 10.5)); L((5, 20), (19, 20))
    elif name == "search":
        O(10.5, 10.5, 6); L((15, 15), (20.5, 20.5))
    elif name == "copy":
        G((8, 8), (20, 8), (20, 20), (8, 20)); L((4, 16), (4, 4), (16, 4))
    elif name == "eye":
        G((2, 12), (7, 6.5), (12, 5), (17, 6.5), (22, 12), (17, 17.5), (12, 19), (7, 17.5), smooth=True); O(12, 12, 3)
    elif name == "play":
        G((8, 5), (19, 12), (8, 19))
    elif name == "server":
        G((4, 4), (20, 4), (20, 10.5), (4, 10.5)); G((4, 13.5), (20, 13.5), (20, 20), (4, 20))
        L((7.5, 7.2), (7.6, 7.2), width=lw * 1.6); L((7.5, 16.8), (7.6, 16.8), width=lw * 1.6)
    elif name == "globe":
        O(12, 12, 9); L((3, 12), (21, 12)); c.create_oval(*P((8, 3), (16, 21)), outline=color, width=lw)
    elif name == "calendar":
        G((4, 6), (20, 6), (20, 20), (4, 20)); L((4, 10), (20, 10)); L((8, 3.5), (8, 7.5)); L((16, 3.5), (16, 7.5))
    elif name == "shield":
        G((12, 3), (19.5, 6), (19, 13), (12, 21), (5, 13), (4.5, 6), smooth=False); L((8.5, 12), (11, 14.5), (15.5, 9.5))
    elif name == "clock":
        O(12, 12, 9); L((12, 7), (12, 12), (15.5, 14))
    else:
        O(12, 12, 8)


class Icon(tk.Canvas):
    def __init__(self, parent, name, size=18, color=None, circle=None, pad=0):
        d = size + 2 * pad
        super().__init__(parent, width=d, height=d, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.name, self.size, self.color, self.circle, self.d = name, size, color or T["text"], circle, d
        self.draw()

    def draw(self, color=None):
        self.delete("all")
        if color:
            self.color = color
        if self.circle:
            self.create_oval(1, 1, self.d - 1, self.d - 1, fill=self.circle, outline="")
        icon(self, self.name, self.d / 2, self.d / 2, self.size, self.color, bg=self.circle or self.cget("bg"))


# ---------------------------------------------------------------------------
# Containers
# ---------------------------------------------------------------------------
class Card(tk.Canvas):
    """Rounded card. Put children in .body. Auto-height unless height is given."""

    def __init__(self, parent, pad=18, radius=16, fill=None, height=None, border=True):
        super().__init__(parent, bg=parent.cget("bg"), highlightthickness=0, bd=0, height=height or 20)
        self.fill = fill or T["card"]
        self.pad, self.radius, self.border = pad, radius, border
        self.auto = height is None
        self.body = tk.Frame(self, bg=self.fill)
        self.win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._redraw)
        if self.auto:
            self.body.bind("<Configure>", self._fit)
            self.after_idle(self._fit)

    def _fit(self, _e=None):
        if not alive(self):
            return
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(float(self.cget("height"))) != h:
            self.configure(height=h)

    def _redraw(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("shape")
        if self.auto:
            self._fit()
        if w < 6 or h < 6:
            return
        rrect(self, 1, 1, w - 2, h - 2, self.radius, fill=self.fill,
              outline=T["border"] if self.border else self.fill, tags="shape")
        self.tag_lower("shape")
        if self.auto:
            self.itemconfigure(self.win, width=max(1, w - 2 * self.pad))
        else:
            self.itemconfigure(self.win, width=max(1, w - 2 * self.pad), height=max(1, h - 2 * self.pad))


def card_header(body, title, icon_name=None, color=None, sub=None):
    row = tk.Frame(body, bg=body.cget("bg"))
    row.pack(fill="x", pady=(0, 12))
    if icon_name:
        col = color or T["orange"]
        Icon(row, icon_name, 16, col, circle=tint(col, 0.8, body.cget("bg")), pad=8).pack(side="left", padx=(0, 10))
    box = tk.Frame(row, bg=body.cget("bg"))
    box.pack(side="left")
    tk.Label(box, text=title, bg=body.cget("bg"), fg=T["text"], font=F(12, "bold")).pack(anchor="w")
    if sub:
        tk.Label(box, text=sub, bg=body.cget("bg"), fg=T["muted"], font=F(9)).pack(anchor="w")
    right = tk.Frame(row, bg=body.cget("bg"))
    right.pack(side="right")
    return right


class ScrollFrame(tk.Frame):
    """Vertical scroll container; put children in .inner."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style="M.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=bg)
        self.win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        self.bind_all("<MouseWheel>", self._wheel, add="+")
        self.bind_all("<Button-4>", lambda e: self._wheel(e, -1), add="+")
        self.bind_all("<Button-5>", lambda e: self._wheel(e, 1), add="+")

    def _on_scroll(self, a, b):
        self.vsb.set(a, b)
        if float(a) <= 0 and float(b) >= 1:
            self.vsb.pack_forget()
        elif not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y")

    def _wheel(self, e, direction=None):
        if not alive(self) or not self.winfo_ismapped():
            return
        w = self.winfo_containing(e.x_root, e.y_root)
        while w is not None and w is not self:
            if isinstance(w, ttk.Treeview) or isinstance(w, tk.Text):
                return
            w = w.master
        if w is None:
            return
        if self.canvas.yview() == (0.0, 1.0):
            return
        d = direction if direction is not None else (-1 if e.delta > 0 else 1)
        self.canvas.yview_scroll(d * 3, "units")


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------
class Btn(tk.Canvas):
    def __init__(self, parent, text="", command=None, kind="primary", icon_name=None, height=38,
                 padx=16, width=None, size=10):
        self.bgp = parent.cget("bg")
        self.text, self.command, self.icon_name, self.size = text, command, icon_name, size
        tw = measure(text, size, "bold") if text else 0
        iw = 16 if icon_name else 0
        W = width or (tw + iw + (8 if icon_name and text else 0) + 2 * padx)
        super().__init__(parent, width=W, height=height, bg=self.bgp, highlightthickness=0, bd=0, cursor="hand2")
        self.W, self.H = W, height
        o = T["orange"]
        kinds = {
            "primary": (o, blend(o, "#ffffff", 0.14), "#ffffff", None),
            "secondary": (T["card2"], T["hover"], T["text"], T["border"]),
            "ghost": (self.bgp, tint(o, 0.85, self.bgp), o, None),
            "danger": (tint(T["red"], 0.8, self.bgp), tint(T["red"], 0.65, self.bgp), T["red"], None),
            "success": (T["green"], blend(T["green"], "#ffffff", 0.14), "#ffffff", None),
        }
        self.base, self.hov, self.fg, self.bd = kinds[kind]
        self.cur = self.base
        self.enabled = True
        self._draw(self.base)
        self.bind("<Enter>", lambda e: self._fade(self.hov))
        self.bind("<Leave>", lambda e: self._fade(self.base))
        self.bind("<ButtonPress-1>", lambda e: self._draw(blend(self.hov, "#000000", 0.12)))
        self.bind("<ButtonRelease-1>", self._release)

    def _draw(self, fill):
        self.cur = fill
        self.delete("all")
        rrect(self, 1, 1, self.W - 1, self.H - 1, min(10, self.H / 2), fill=fill, outline=self.bd or fill)
        fg = self.fg if self.enabled else T["faint"]
        tw = measure(self.text, self.size, "bold") if self.text else 0
        iw = 16 if self.icon_name else 0
        gap = 8 if self.icon_name and self.text else 0
        x0 = (self.W - (tw + iw + gap)) / 2
        if self.icon_name:
            icon(self, self.icon_name, x0 + 8, self.H / 2, 15, fg, bg=fill)
        if self.text:
            self.create_text(x0 + iw + gap, self.H / 2, text=self.text, anchor="w", fill=fg, font=F(self.size, "bold"))

    def _fade(self, target):
        if not self.enabled:
            return
        start = self.cur
        animate(self, 140, lambda t: self._draw(blend(start, target, t)))

    def _release(self, e):
        self._draw(self.hov)
        if self.enabled and self.command and 0 <= e.x <= self.W and 0 <= e.y <= self.H:
            self.command()

    def set_enabled(self, on):
        self.enabled = on
        self.configure(cursor="hand2" if on else "arrow")
        self._draw(self.base)


class Toggle(tk.Canvas):
    def __init__(self, parent, value=False, command=None):
        super().__init__(parent, width=48, height=26, bg=parent.cget("bg"), highlightthickness=0, cursor="hand2")
        self.value, self.command = value, command
        self.pos = 1.0 if value else 0.0
        self._draw()
        self.bind("<Button-1>", lambda e: self.toggle())

    def _draw(self):
        self.delete("all")
        col = blend(T["border"], T["green"], self.pos)
        rrect(self, 1, 1, 47, 25, 12, fill=col, outline=col)
        kx = 13 + self.pos * 22
        self.create_oval(kx - 10, 3, kx + 10, 23, fill="#ffffff", outline="")

    def set(self, v):
        self.value = v
        start = self.pos
        animate(self, 180, lambda t: (setattr(self, "pos", start + ((1.0 if v else 0.0) - start) * t), self._draw()))

    def toggle(self):
        new = not self.value
        if self.command and self.command(new) is False:
            return
        self.set(new)


class Segmented(tk.Canvas):
    """Segmented control with a sliding highlight."""

    def __init__(self, parent, options, value, command=None, height=36):
        self.opts = options          # list of (value, label)
        self.widths = [measure(lbl, 10, "bold") + 32 for _, lbl in options]
        W = sum(self.widths) + 8
        super().__init__(parent, width=W, height=height, bg=parent.cget("bg"), highlightthickness=0, cursor="hand2")
        self.W, self.H, self.command = W, height, command
        self.value = value
        self.x = self._x_of(value)
        self._draw()
        self.bind("<Button-1>", self._click)

    def _x_of(self, v):
        x = 4
        for (val, _), w in zip(self.opts, self.widths):
            if val == v:
                return x
            x += w
        return 4

    def _draw(self):
        self.delete("all")
        rrect(self, 1, 1, self.W - 1, self.H - 1, 10, fill=T["input"], outline=T["border"])
        i = [v for v, _ in self.opts].index(self.value)
        rrect(self, self.x, 4, self.x + self.widths[i], self.H - 4, 8, fill=T["orange"], outline=T["orange"])
        x = 4
        for (val, lbl), w in zip(self.opts, self.widths):
            self.create_text(x + w / 2, self.H / 2, text=lbl, font=F(10, "bold"),
                             fill="#ffffff" if val == self.value else T["muted"])
            x += w

    def _click(self, e):
        x = 4
        for (val, _), w in zip(self.opts, self.widths):
            if x <= e.x < x + w:
                self.set(val)
                if self.command:
                    self.command(val)
                return
            x += w

    def set(self, v):
        start, end = self.x, self._x_of(v)
        self.value = v
        animate(self, 200, lambda t: (setattr(self, "x", start + (end - start) * t), self._draw()))


class Field(tk.Frame):
    """Text input with rounded focus border."""

    def __init__(self, parent, width=24, show=None, placeholder="", value=""):
        super().__init__(parent, bg=T["input"], highlightthickness=1, highlightbackground=T["border"],
                         highlightcolor=T["orange"])
        self.entry = tk.Entry(self, width=width, bg=T["input"], fg=T["text"], insertbackground=T["text"],
                              relief="flat", bd=0, font=F(10), show=show or "",
                              highlightthickness=0)
        self.entry.pack(fill="x", padx=10, pady=8)
        self.placeholder = placeholder
        self._ph = False
        if value:
            self.entry.insert(0, value)
        else:
            self._show_ph()
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", lambda e: (self.configure(highlightbackground=T["border"]), self._show_ph()))

    def _show_ph(self):
        if not self.entry.get() and self.placeholder:
            self._ph = True
            self._show = self.entry.cget("show")
            self.entry.configure(fg=T["faint"], show="")
            self.entry.insert(0, self.placeholder)

    def _focus_in(self, _e):
        self.configure(highlightbackground=T["orange"])
        if self._ph:
            self.entry.delete(0, "end")
            self.entry.configure(fg=T["text"], show=self._show)
            self._ph = False

    def get(self):
        return "" if self._ph else self.entry.get().strip()

    def set(self, v):
        self._ph = False
        self.entry.configure(fg=T["text"])
        self.entry.delete(0, "end")
        self.entry.insert(0, v)
        if not v:
            self._show_ph()

    def bind_key(self, fn):
        self.entry.bind("<KeyRelease>", lambda e: fn())


def combo(parent, values, value, width=16, command=None):
    cb = ttk.Combobox(parent, values=values, state="readonly", width=width, style="M.TCombobox", font=F(10))
    cb.set(value)
    if command:
        cb.bind("<<ComboboxSelected>>", lambda e: command(cb.get()))
    return cb


def label(parent, text, size=10, color=None, weight="normal", **kw):
    return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color or T["text"], font=F(size, weight), **kw)


def wrap(parent, text, size=10, color=None, weight="normal", pad=4, **pack):
    """Label that re-wraps to the width it is given (never clips)."""
    lb = tk.Label(parent, text=text, bg=parent.cget("bg"), fg=color or T["text"], font=F(size, weight),
                  justify="left", anchor="w")
    state = {"w": 0}

    def on_conf(e):
        if abs(e.width - state["w"]) > 6:          # react to real width changes only (no resize loops)
            state["w"] = e.width
            lb.configure(wraplength=max(40, e.width - pad))
    lb.bind("<Configure>", on_conf)
    lb.pack(fill="x", **pack)
    return lb


def form_label(parent, text):
    return tk.Label(parent, text=text.upper(), bg=parent.cget("bg"), fg=T["muted"], font=F(8, "bold"))


class Chip(tk.Canvas):
    def __init__(self, parent, text, color=None, size=9, dot=False):
        super().__init__(parent, height=24, bg=parent.cget("bg"), highlightthickness=0, bd=0)
        self.size, self.dot = size, dot
        self.set(text, color or T["muted"])

    def set(self, text, color):
        self.delete("all")
        w = measure(text, self.size, "bold") + 20 + (12 if self.dot else 0)
        self.configure(width=w)
        bgc = tint(color, 0.82, self.cget("bg"))
        rrect(self, 1, 1, w - 1, 23, 11, fill=bgc, outline=bgc)
        x = 10
        if self.dot:
            self.create_oval(x, 9, x + 6, 15, fill=color, outline="")
            x += 12
        self.create_text(x, 12, text=text, anchor="w", fill=color, font=F(self.size, "bold"))


class PulseDot(tk.Canvas):
    def __init__(self, parent, color, size=14):
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0)
        self.color, self.s, self.phase = color, size, 0.0
        self._loop()

    def set_color(self, c):
        self.color = c

    def _loop(self):
        if not alive(self):
            return
        self.phase = (self.phase + 0.04) % 1.0
        self.delete("all")
        c = self.s / 2
        r = 3 + self.phase * (self.s / 2 - 3)
        self.create_oval(c - r, c - r, c + r, c + r, outline=blend(self.color, self.cget("bg"), self.phase), width=2)
        self.create_oval(c - 3, c - 3, c + 3, c + 3, fill=self.color, outline="")
        self.after(40, self._loop)


class Spinner(tk.Canvas):
    def __init__(self, parent, size=20, color=None):
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0)
        self.s, self.color, self.a, self.on = size, color or T["orange"], 0, False

    def start(self):
        if not self.on:
            self.on = True
            self._loop()

    def stop(self):
        self.on = False
        if alive(self):
            self.delete("all")

    def _loop(self):
        if not self.on or not alive(self):
            return
        self.delete("all")
        s = self.s
        self.create_oval(2, 2, s - 2, s - 2, outline=T["border"], width=2.5)
        self.create_arc(2, 2, s - 2, s - 2, start=self.a, extent=100, style="arc", outline=self.color, width=2.5)
        self.a = (self.a - 14) % 360
        self.after(30, self._loop)


class Progress(tk.Canvas):
    def __init__(self, parent, height=8, color=None):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.h, self.color, self.v = height, color or T["orange"], 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        rrect(self, 0, 0, w, self.h, self.h / 2, fill=T["input"], outline=T["border"])
        if self.v > 0.005:
            rrect(self, 0, 0, max(self.h, w * self.v), self.h, self.h / 2, fill=self.color, outline=self.color)

    def set(self, v):
        start = self.v
        animate(self, 250, lambda t: (setattr(self, "v", start + (v - start) * t), self._draw()))


class Slider(tk.Frame):
    """Labelled slider with live value and filled track."""

    def __init__(self, parent, text, lo, hi, value, step=1.0, fmt="{:g}", command=None, color=None):
        super().__init__(parent, bg=parent.cget("bg"))
        self.lo, self.hi, self.step, self.fmt, self.command = lo, hi, step, fmt, command
        self.color = color or T["orange"]
        self.value = value
        top = tk.Frame(self, bg=self.cget("bg"))
        top.pack(fill="x")
        label(top, text, 9, T["muted"]).pack(side="left")
        self.val_lbl = label(top, fmt.format(value), 10, T["text"], "bold")
        self.val_lbl.pack(side="right")
        self.c = tk.Canvas(self, height=22, bg=self.cget("bg"), highlightthickness=0, cursor="hand2")
        self.c.pack(fill="x", pady=(2, 0))
        self.c.bind("<Configure>", lambda e: self._draw())
        self.c.bind("<Button-1>", self._drag)
        self.c.bind("<B1-Motion>", self._drag)

    def _frac(self):
        return (self.value - self.lo) / (self.hi - self.lo)

    def _draw(self):
        c = self.c
        c.delete("all")
        w = c.winfo_width()
        x = 9 + (w - 18) * self._frac()
        rrect(c, 9, 9, w - 9, 14, 3, fill=T["input"], outline=T["border"])
        rrect(c, 9, 9, max(14, x), 14, 3, fill=self.color, outline=self.color)
        c.create_oval(x - 9, 2.5, x + 9, 20.5, fill="#ffffff", outline=self.color, width=3)

    def _drag(self, e):
        w = self.c.winfo_width()
        f = max(0.0, min(1.0, (e.x - 9) / max(1, w - 18)))
        v = self.lo + f * (self.hi - self.lo)
        v = round(v / self.step) * self.step
        if v != self.value:
            self.value = v
            self.val_lbl.configure(text=self.fmt.format(v))
            self._draw()
            if self.command:
                self.command(v)


class Stepper(tk.Canvas):
    def __init__(self, parent, steps, current=0):
        super().__init__(parent, height=54, bg=parent.cget("bg"), highlightthickness=0)
        self.steps, self.cur, self.prog = steps, current, float(current)
        self.bind("<Configure>", lambda e: self._draw())

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        n = len(self.steps)
        xs = [24 + i * (w - 48) / (n - 1) for i in range(n)]
        self.create_line(xs[0], 16, xs[-1], 16, fill=T["border"], width=3)
        px = xs[0] + (xs[-1] - xs[0]) * min(self.prog, n - 1) / (n - 1)
        self.create_line(xs[0], 16, px, 16, fill=T["green"], width=3)
        for i, (x, s) in enumerate(zip(xs, self.steps)):
            done, active = i < self.cur, i == self.cur
            col = T["green"] if done else (T["orange"] if active else T["card2"])
            self.create_oval(x - 13, 3, x + 13, 29, fill=col, outline=T["border"] if not (done or active) else col, width=2)
            if done:
                icon(self, "check", x, 16, 14, "#ffffff")
            else:
                self.create_text(x, 16, text=str(i + 1), fill="#ffffff" if active else T["muted"], font=F(9, "bold"))
            self.create_text(x, 44, text=s, fill=T["text"] if (done or active) else T["muted"], font=F(9, "bold" if active else "normal"))

    def set(self, i):
        start = self.prog
        self.cur = i
        animate(self, 350, lambda t: (setattr(self, "prog", start + (i - start) * t), self._draw()))


# ---------------------------------------------------------------------------
# Toasts
# ---------------------------------------------------------------------------
class Toaster:
    def __init__(self, root):
        self.root, self.items = root, []

    def show(self, text, kind="success", ms=3400):
        color = {"success": T["green"], "error": T["red"], "info": T["blue"], "warn": T["amber"]}[kind]
        ic = {"success": "check", "error": "x", "info": "bolt", "warn": "alert"}[kind]
        W = 380
        lines = max(1, math.ceil(measure(text, 10) / (W - 80)))
        H = 34 + 18 * lines
        c = tk.Canvas(self.root, width=W, height=H, bg=T["bg"], highlightthickness=0, bd=0)
        rrect(c, 2, 2, W - 2, H - 2, 12, fill=T["card"], outline=T["border"])
        rrect(c, 2, 2, 8, H - 2, 3, fill=color, outline=color)
        c.create_oval(20, H / 2 - 14, 48, H / 2 + 14, fill=tint(color, 0.78), outline="")
        icon(c, ic, 34, H / 2, 14, color)
        c.create_text(60, H / 2, text=text, anchor="w", fill=T["text"], font=F(10), width=W - 78)
        self.items.append(c)
        c.place(relx=1.0, rely=1.0, x=W + 30, y=-20, anchor="se")
        self._restack()
        animate(c, 300, lambda t: c.place_configure(x=int((W + 30) * (1 - t)) - 24))
        self.root.after(ms, lambda: self._close(c, W))

    def _restack(self):
        y = -20
        for c in reversed(self.items):
            if alive(c):
                c.place_configure(y=y)
                y -= int(float(c.cget("height"))) + 10

    def _close(self, c, W):
        if not alive(c):
            return

        def done():
            if c in self.items:
                self.items.remove(c)
            c.destroy()
            self._restack()
        animate(c, 260, lambda t: c.place_configure(x=-24 + int((W + 40) * t)), done)


class Tooltip:
    def __init__(self, canvas):
        self.c = canvas

    def show(self, x, y, lines, color=None):
        c = self.c
        c.delete("tip")
        w = max(measure(l, 9, "bold" if i == 0 else "normal") for i, l in enumerate(lines)) + 24
        h = 14 + 17 * len(lines)
        cw = c.winfo_width()
        tx = x + 14 if x + 14 + w < cw else x - 14 - w
        ty = max(4, y - h - 8)
        rrect(c, tx, ty, tx + w, ty + h, 8, fill=T["card2"], outline=color or T["border"], tags="tip")
        for i, l in enumerate(lines):
            c.create_text(tx + 12, ty + 15 + 17 * i, text=l, anchor="w", tags="tip",
                          fill=T["text"] if i == 0 else T["muted"], font=F(9, "bold" if i == 0 else "normal"))

    def hide(self):
        self.c.delete("tip")


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
def nice_max(v):
    if v <= 0:
        return 1
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * e:
            return m * e
    return 10 * e


class AreaChart(tk.Canvas):
    def __init__(self, parent, height=220, color=None, prefix="৳"):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.color, self.prefix = color or T["orange"], prefix
        self.labels, self.values, self.p = [], [], 1.0
        self.tip = Tooltip(self)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: (self.delete("hover"), self.tip.hide()))

    def set(self, labels, values):
        self.labels, self.values = labels, values
        animate(self, 700, lambda t: (setattr(self, "p", t), self._draw()))

    def _geom(self):
        w, h = self.winfo_width(), self.winfo_height()
        return 46, 12, w - 12, h - 26

    def _pts(self):
        x0, y0, x1, y1 = self._geom()
        n = len(self.values)
        top = nice_max(max(self.values) if self.values else 1)
        pts = []
        for i, v in enumerate(self.values):
            x = x0 + (x1 - x0) * (i / max(1, n - 1))
            y = y1 - (y1 - y0) * (v * self.p) / top
            pts.append((x, y))
        return pts, top

    def _draw(self):
        self.delete("all")
        if not self.values or self.winfo_width() < 50:
            return
        x0, y0, x1, y1 = self._geom()
        pts, top = self._pts()
        for i in range(5):
            y = y1 - (y1 - y0) * i / 4
            self.create_line(x0, y, x1, y, fill=T["grid"], dash=(2, 4) if i else ())
            self.create_text(x0 - 8, y, text=fmt_short(top * i / 4), anchor="e", fill=T["faint"], font=F(8))
        step = max(1, len(self.labels) // 7)
        for i, (x, _) in enumerate(pts):
            if i % step == 0 or i == len(pts) - 1:
                self.create_text(x, y1 + 14, text=self.labels[i], fill=T["faint"], font=F(8))
        bg = self.cget("bg")
        for k, amt in ((0, 0.9), (1, 0.82)):     # two-layer soft fill
            body = [(p[0], p[1] + (1 - k) * 18) for p in pts]
            body = [body[0]] + body + [body[-1]]
            poly = [x0, y1, x0, y1] + [v for p in body for v in p] + [x1, y1, x1, y1]
            self.create_polygon(poly, fill=blend(self.color, bg, amt), outline="", smooth=True)
        self.create_line(*[v for p in pts for v in p], fill=self.color, width=3, smooth=True, capstyle="round")
        lx, ly = pts[-1]
        self.create_oval(lx - 9, ly - 9, lx + 9, ly + 9, fill=blend(self.color, bg, 0.75), outline="")
        self.create_oval(lx - 4.5, ly - 4.5, lx + 4.5, ly + 4.5, fill=self.color, outline="#ffffff", width=2)

    def _hover(self, e):
        if not self.values:
            return
        pts, _ = self._pts()
        i = min(range(len(pts)), key=lambda j: abs(pts[j][0] - e.x))
        x, y = pts[i]
        x0, y0, x1, y1 = self._geom()
        self.delete("hover")
        self.create_line(x, y0, x, y1, fill=T["border"], dash=(3, 3), tags="hover")
        self.create_oval(x - 5, y - 5, x + 5, y + 5, fill=self.color, outline="#ffffff", width=2, tags="hover")
        self.tip.show(x, y, [f"{self.prefix}{self.values[i]:,.0f}", self.labels[i]], self.color)


class BarChart(tk.Canvas):
    """Grouped bars; animates from the previous values to new ones."""

    def __init__(self, parent, height=240, prefix="৳"):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.labels, self.series, self.shown, self.prefix = [], [], [], prefix
        self.tip = Tooltip(self)
        self.rects = []
        self.bind("<Configure>", lambda e: self._draw(self.shown))
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.tip.hide())

    def set(self, labels, series):
        old = self.shown if self.shown and len(self.shown) == len(series) and \
            all(len(o) == len(s[2]) for o, s in zip(self.shown, series)) else [[0] * len(s[2]) for s in series]
        self.labels, self.series = labels, series
        target = [list(s[2]) for s in series]

        def step(t):
            self.shown = [[a + (b - a) * t for a, b in zip(o, n)] for o, n in zip(old, target)]
            self._draw(self.shown)
        animate(self, 450, step)

    def _draw(self, vals):
        self.delete("all")
        self.rects = []
        w, h = self.winfo_width(), self.winfo_height()
        if not vals or w < 60:
            return
        x0, y0, x1, y1 = 52, 30, w - 12, h - 26
        top = nice_max(max(max(v) for v in [s[2] for s in self.series]) or 1)
        for i in range(5):
            y = y1 - (y1 - y0) * i / 4
            self.create_line(x0, y, x1, y, fill=T["grid"], dash=(2, 4) if i else ())
            self.create_text(x0 - 8, y, text=fmt_short(top * i / 4), anchor="e", fill=T["faint"], font=F(8))
        n, m = len(self.labels), len(self.series)
        slot = (x1 - x0) / max(1, n)
        bw = min(26, slot * 0.7 / m)
        for i, lab in enumerate(self.labels):
            cx = x0 + slot * (i + 0.5)
            for j, (name, color, _) in enumerate(self.series):
                v = vals[j][i]
                bx = cx - m * bw / 2 + j * bw + 2
                by = y1 - (y1 - y0) * v / top
                if y1 - by > 1:
                    rrect(self, bx, by, bx + bw - 4, y1, 5, fill=color, outline=color)
                self.rects.append((bx, by, bx + bw - 4, y1, name, self.series[j][2][i], lab, color))
            self.create_text(cx, y1 + 14, text=lab, fill=T["faint"], font=F(8))
        x = x0
        for name, color, _ in self.series:
            rrect(self, x, 6, x + 12, 18, 3, fill=color, outline=color)
            self.create_text(x + 18, 12, text=name, anchor="w", fill=T["muted"], font=F(9))
            x += measure(name, 9) + 40

    def _hover(self, e):
        for bx, by, bx2, by2, name, v, lab, color in self.rects:
            if bx <= e.x <= bx2 and min(by, by2 - 6) <= e.y <= by2:
                self.tip.show(e.x, e.y, [f"{self.prefix}{v:,.0f}", f"{name} · {lab}"], color)
                return
        self.tip.hide()


class Donut(tk.Canvas):
    def __init__(self, parent, size=180, thickness=22, center_label=""):
        super().__init__(parent, width=size, height=size, bg=parent.cget("bg"), highlightthickness=0)
        self.s, self.th, self.center_label = size, thickness, center_label
        self.segs, self.p, self.center = [], 1.0, ""

    def set(self, segs, center):
        self.segs, self.center = segs, center
        animate(self, 800, lambda t: (setattr(self, "p", t), self._draw()))

    def _draw(self):
        self.delete("all")
        s, th = self.s, self.th
        box = (th / 2 + 2, th / 2 + 2, s - th / 2 - 2, s - th / 2 - 2)
        self.create_oval(*box, outline=T["card2"], width=th)
        total = sum(v for _, v, _ in self.segs) or 1
        start = 90
        for _, v, color in self.segs:
            ext = -360 * v / total * self.p
            if abs(ext) > 1.5:
                self.create_arc(*box, start=start, extent=ext + (1.2 if abs(ext) > 4 else 0), style="arc",
                                outline=color, width=th)
            start += ext
        self.create_text(s / 2, s / 2 - 8, text=self.center, fill=T["text"], font=F(15, "bold"))
        self.create_text(s / 2, s / 2 + 15, text=self.center_label, fill=T["muted"], font=F(9))


class Sparkline(tk.Canvas):
    def __init__(self, parent, width=110, height=40, color=None):
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"), highlightthickness=0)
        self.color, self.vals = color or T["orange"], []

    def set(self, vals):
        self.vals = vals
        self.delete("all")
        if len(vals) < 2:
            return
        w, h = int(self.cget("width")), int(self.cget("height"))
        lo, hi = min(vals), max(vals)
        rng = (hi - lo) or 1
        pts = [(2 + (w - 4) * i / (len(vals) - 1), h - 4 - (h - 8) * (v - lo) / rng) for i, v in enumerate(vals)]
        self.create_polygon([2, h] + [c for p in pts for c in p] + [w - 2, h],
                            fill=blend(self.color, self.cget("bg"), 0.82), outline="", smooth=True)
        self.create_line(*[c for p in pts for c in p], fill=self.color, width=2, smooth=True)


class Counter(tk.Label):
    """Label that counts up/down to a new number."""

    def __init__(self, parent, fmt=lambda v: f"{v:,.0f}", size=22, color=None):
        super().__init__(parent, text=fmt(0), bg=parent.cget("bg"), fg=color or T["text"], font=F(size, "bold"))
        self.fmt, self.v = fmt, 0.0

    def set(self, v):
        if abs(v - self.v) < 1e-9:
            self.configure(text=self.fmt(v))
            return
        start = self.v
        self.v = v
        animate(self, 700, lambda t: self.configure(text=self.fmt(start + (v - start) * t)))


class SeverityBar(tk.Canvas):
    def __init__(self, parent, value, max_value=5, width=110):
        super().__init__(parent, width=width, height=8, bg=parent.cget("bg"), highlightthickness=0)
        f = value / max_value
        col = T["green"] if f < 0.45 else (T["amber"] if f < 0.75 else T["red"])
        rrect(self, 0, 0, width, 8, 4, fill=T["input"], outline=T["input"])
        self.after(50, lambda: alive(self) and animate(self, 500, lambda t: (
            self.delete("fill"), rrect(self, 0, 0, max(8, width * f * t), 8, 4, fill=col, outline=col, tags="fill"))))


# ---------------------------------------------------------------------------
# Bangladesh map (stylised outline, districts as dots)
# ---------------------------------------------------------------------------
BD_OUTLINE = [  # approximate, for illustration only (lon, lat)
    (88.45, 26.45), (88.75, 26.30), (89.05, 26.40), (89.40, 26.20), (89.85, 25.95), (89.85, 25.30),
    (90.40, 25.15), (91.00, 25.20), (91.70, 25.15), (92.05, 25.05), (92.45, 24.85), (92.25, 24.40),
    (91.85, 24.20), (91.60, 24.10), (91.35, 24.10), (91.15, 23.65), (91.35, 23.10), (91.55, 22.95),
    (91.75, 23.30), (92.00, 23.60), (92.30, 23.40), (92.55, 22.70), (92.65, 22.00), (92.35, 21.40),
    (92.30, 20.75), (92.05, 21.15), (91.95, 21.65), (91.80, 22.25), (91.45, 22.55), (91.05, 22.45),
    (90.75, 22.10), (90.55, 21.95), (90.20, 21.85), (89.80, 21.80), (89.40, 21.75), (89.05, 21.70),
    (88.90, 22.20), (88.95, 22.80), (88.80, 23.30), (88.65, 23.80), (88.75, 24.20), (88.25, 24.40),
    (88.05, 24.65), (88.25, 25.10), (88.55, 25.20), (88.10, 25.70), (88.25, 26.05), (88.45, 26.45),
]
LABEL_SIDE = {"Rangpur": "w", "Satkhira": "w", "Barishal": "n", "Bhola": "s", "Khulna": "e", "Sunamganj": "n",
              "Sylhet": "s", "Jashore": "w", "Rajshahi": "w", "Bogura": "w", "Gaibandha": "e"}
LEVEL_COLORS = {"NORMAL": "green", "WATCH": "blue", "WARNING": "amber", "DANGER": "red"}


class MapView(tk.Canvas):
    LON0, LON1, LAT0, LAT1 = 87.85, 92.85, 20.45, 26.75

    def __init__(self, parent, height=520, on_click=None):
        super().__init__(parent, height=height, bg=parent.cget("bg"), highlightthickness=0, cursor="crosshair")
        self.points, self.on_click, self.phase, self.selected = [], on_click, 0.0, None
        self.tip = Tooltip(self)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self.tip.hide())
        self.bind("<Button-1>", self._click)
        self._pulse()

    def _proj(self, lat, lon):
        w, h = self.winfo_width(), self.winfo_height()
        kx = math.cos(math.radians(23.7))
        dw, dh = (self.LON1 - self.LON0) * kx, (self.LAT1 - self.LAT0)
        sc = min((w - 40) / dw, (h - 30) / dh)
        ox, oy = (w - dw * sc) / 2, (h - dh * sc) / 2
        return ox + (lon - self.LON0) * kx * sc, oy + (self.LAT1 - lat) * sc

    def set_points(self, points):
        self.points = points
        self._draw()

    def _draw(self):
        self.delete("base")
        self.delete("dots")
        if self.winfo_width() < 50:
            return
        bg = self.cget("bg")
        for lat in range(21, 27):
            x1, y = self._proj(lat, self.LON0)
            x2, _ = self._proj(lat, self.LON1)
            self.create_line(x1, y, x2, y, fill=blend(T["grid"], bg, 0.3), dash=(1, 5), tags="base")
        for lon in range(88, 93):
            x, y1 = self._proj(self.LAT1, lon)
            _, y2 = self._proj(self.LAT0, lon)
            self.create_line(x, y1, x, y2, fill=blend(T["grid"], bg, 0.3), dash=(1, 5), tags="base")
        pts = [v for lon, lat in BD_OUTLINE for v in self._proj(lat, lon)]
        sh = [v + (4 if i % 2 else 3) for i, v in enumerate(pts)]
        self.create_polygon(sh, fill=T["shadow"], outline="", smooth=True, tags="base")
        self.create_polygon(pts, fill=T["card2"], outline=blend(T["orange"], T["card2"], 0.55), width=2,
                            smooth=True, tags="base")
        self.create_text(12, self.winfo_height() - 10, text="Outline approximate · Bay of Bengal ↓", anchor="w",
                         fill=T["faint"], font=F(8), tags="base")
        for p in self.points:
            x, y = self._proj(p["lat"], p["lon"])
            r = p.get("r", 7)
            col = p["color"]
            self.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, fill=blend(col, T["card2"], 0.75), outline="", tags="dots")
            self.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="#ffffff" if p["name"] == self.selected else col,
                             width=2.5, tags="dots")
            side = LABEL_SIDE.get(p["name"], "e")
            lx = x - r - 6 if side == "w" else x + r + 6
            ly = y - r - 7 if side == "n" else (y + r + 7 if side == "s" else y)
            if side in ("n", "s"):
                lx = x
            self.create_text(lx, ly, text=p["name"], anchor={"e": "w", "w": "e", "n": "s", "s": "n"}[side],
                             fill=T["muted"], font=F(8, "bold"), tags="dots")
        self.tag_raise("tip")

    def _pulse(self):
        if not alive(self):
            return
        self.phase = (self.phase + 0.025) % 1.0
        self.delete("pulse")
        for p in self.points:
            if p.get("pulse"):
                x, y = self._proj(p["lat"], p["lon"])
                r = p.get("r", 7) + 3 + self.phase * 20
                self.create_oval(x - r, y - r, x + r, y + r, outline=blend(p["color"], T["card2"], self.phase),
                                 width=2, tags="pulse")
        self.tag_lower("pulse", "dots") if self.find_withtag("dots") else None
        self.after(45, self._pulse)

    def _nearest(self, e):
        best, bd = None, 18
        for p in self.points:
            x, y = self._proj(p["lat"], p["lon"])
            d = math.hypot(x - e.x, y - e.y)
            if d < bd:
                best, bd = p, d
        return best

    def _hover(self, e):
        p = self._nearest(e)
        if p:
            self.configure(cursor="hand2")
            self.tip.show(e.x, e.y, [p["name"]] + p.get("info", []), p["color"])
        else:
            self.configure(cursor="crosshair")
            self.tip.hide()

    def _click(self, e):
        p = self._nearest(e)
        if p:
            self.selected = p["name"]
            self._draw()
            if self.on_click:
                self.on_click(p["name"])


# ---------------------------------------------------------------------------
# Phone mock-up (for USSD and SMS previews)
# ---------------------------------------------------------------------------
class Phone(tk.Canvas):
    W, H = 300, 600

    def __init__(self, parent):
        super().__init__(parent, width=self.W, height=self.H, bg=parent.cget("bg"), highlightthickness=0)
        self.sx0, self.sy0, self.sx1, self.sy1 = 18, 18, self.W - 18, self.H - 18
        self.input = tk.Entry(self, font=F(12), relief="flat", bd=0, bg="#e3e6ee", fg="#111", insertbackground="#111",
                              justify="left", highlightthickness=0)
        self.input_win = None
        self.handlers = {}
        self.bind("<Button-1>", self._click)

    def frame(self, carrier="Banglalink"):
        self.delete("all")
        self.input_win = None
        W, H = self.W, self.H
        rrect(self, 4, 4, W - 4, H - 4, 46, fill="#07080b", outline="#2c2f38", width=3)
        rrect(self, self.sx0, self.sy0, self.sx1, self.sy1, 34, fill="#151a2b", outline="#151a2b")
        # wallpaper
        self.create_oval(30, 330, 230, 560, fill="#24192a", outline="")
        self.create_oval(110, 70, 270, 320, fill="#1c2340", outline="")
        self.create_oval(150, 400, 268, 560, fill=blend(T["orange"], "#151a2b", 0.6), outline="")
        rrect(self, W / 2 - 42, 26, W / 2 + 42, 44, 9, fill="#07080b", outline="#07080b")
        t = time.strftime("%H:%M")
        self.create_text(44, 36, text=t, fill="#ffffff", font=F(10, "bold"))
        for i, hh in enumerate((4, 7, 10, 13)):
            x = W - 92 + i * 5
            self.create_line(x, 41, x, 41 - hh, fill="#ffffff", width=3)
        rrect(self, W - 62, 30, W - 38, 42, 3, fill="", outline="#ffffff", width=1.5)
        self.create_rectangle(W - 60, 32, W - 44, 40, fill="#ffffff", outline="")
        self.create_text(W / 2, 62, text=carrier, fill="#c9cede", font=F(8))

    def dialer(self, code, on_call):
        self.frame()
        W = self.W
        self.create_text(W / 2, 140, text=code, fill="#ffffff", font=F(24, "bold"))
        keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"]
        for i, k in enumerate(keys):
            cx = W / 2 + (i % 3 - 1) * 74
            cy = 230 + (i // 3) * 66
            self.create_oval(cx - 27, cy - 27, cx + 27, cy + 27, fill="#262c40", outline="")
            self.create_text(cx, cy, text=k, fill="#ffffff", font=F(17))
        cy = 230 + 4 * 66 + 8
        self.create_oval(W / 2 - 31, cy - 31, W / 2 + 31, cy + 31, fill=T["green"], outline="", tags="call")
        icon(self, "phone", W / 2, cy, 24, "#ffffff", bg=T["green"])
        self.handlers = {"call": on_call}

    def running(self):
        self.frame()
        rrect(self, 40, 250, self.W - 40, 330, 16, fill="#f4f5f8", outline="")
        self.create_text(self.W / 2 + 14, 290, text="Running USSD code...", fill="#222", font=F(11))
        self._spin = 0

        def spin():
            if not alive(self) or not self.find_withtag("spin_on"):
                return
            self.delete("spin")
            self.create_arc(58, 278, 82, 302, start=self._spin, extent=110, style="arc", outline=T["orange"],
                            width=3, tags="spin")
            self._spin -= 16
            self.after(30, spin)
        self.create_line(0, 0, 0, 0, tags="spin_on")
        spin()

    def dialog(self, text, final, on_send, on_cancel):
        self.frame()
        W = self.W
        lines = text.split("\n")
        wrap = W - 100
        # estimate wrapped line count
        n = sum(max(1, math.ceil(measure(l, 11) / wrap)) for l in lines)
        box_h = 40 + n * 20 + (54 if not final else 0) + 46
        top = max(80, (self.H - box_h) / 2)
        y = top + 30
        rrect(self, 34, top + 18, W - 34, top + 18 + box_h, 18, fill="#000000", outline="")   # shadow
        rrect(self, 34, top + 12, W - 34, top + 12 + box_h, 18, fill="#f4f5f8", outline="")
        txt = self.create_text(52, y, text=text, anchor="nw", fill="#1d2230", font=F(11), width=wrap)
        bb = self.bbox(txt)
        y = bb[3] + 14
        if not final:
            rrect(self, 50, y, W - 50, y + 38, 8, fill="#e3e6ee", outline="")
            self.input.delete(0, "end")
            self.input_win = self.create_window(62, y + 19, window=self.input, anchor="w", width=W - 124)
            self.input.focus_set()
            y += 50
            self.create_text(W - 64, y + 12, text="SEND", fill=T["orange"], font=F(10, "bold"), anchor="e", tags="send")
            self.create_text(64, y + 12, text="CANCEL", fill="#6b7280", font=F(10, "bold"), anchor="w", tags="cancel")
            self.handlers = {"send": on_send, "cancel": on_cancel}
        else:
            self.create_text(W - 64, y + 12, text="OK", fill=T["orange"], font=F(10, "bold"), anchor="e", tags="cancel")
            self.handlers = {"cancel": on_cancel}
        self.input.bind("<Return>", lambda e: on_send() if not final else None)

    def sms(self, sender, text):
        self.frame()
        W = self.W
        rrect(self, self.sx0, 74, self.sx1, 120, 0, fill="#1b2134", outline="")
        self.create_oval(34, 82, 62, 110, fill=T["orange"], outline="")
        self.create_text(48, 96, text=sender[:1], fill="#fff", font=F(11, "bold"))
        self.create_text(72, 96, text=sender, anchor="w", fill="#fff", font=F(11, "bold"))
        t = self.create_text(44, 150, text=text, anchor="nw", fill="#1d2230", font=F(10), width=W - 110)
        bb = self.bbox(t)
        rrect(self, 32, 138, max(bb[2] + 14, 120), bb[3] + 12, 14, fill="#f4f5f8", outline="")
        self.tag_raise(t)
        self.create_text(36, bb[3] + 24, text="now · via Applink SMS", anchor="w", fill="#9aa3b8", font=F(8))

    def chat(self, messages, contact="Shohayok", typing=False):
        """SMS thread. messages = [(is_user, text), ...] oldest first."""
        self.frame()
        W = self.W
        rrect(self, self.sx0, 74, self.sx1, 120, 0, fill="#1b2134", outline="")
        self.create_oval(34, 82, 62, 110, fill=T["orange"], outline="")
        self.create_text(48, 96, text=contact[:1], fill="#fff", font=F(11, "bold"))
        self.create_text(72, 90, text=contact, anchor="w", fill="#fff", font=F(11, "bold"))
        self.create_text(72, 106, text="SMS · no internet needed", anchor="w", fill="#9aa3b8", font=F(8))
        rrect(self, 30, self.sy1 - 52, W - 30, self.sy1 - 16, 18, fill="#252b3d", outline="")
        self.create_text(48, self.sy1 - 34, text="Text message", anchor="w", fill="#7c869c", font=F(9))
        y = self.sy1 - 66
        if typing:
            rrect(self, 34, y - 34, 96, y, 14, fill="#f4f5f8", outline="")
            for i in range(3):
                self.create_oval(48 + i * 14, y - 21, 56 + i * 14, y - 13, fill="#9aa3b8", outline="")
            y -= 44
        for is_user, text in reversed(messages):
            t = self.create_text(0, 0, text=text, anchor="nw", font=F(9), width=178,
                                 fill="#ffffff" if is_user else "#1d2230")
            x1, y1, x2, y2 = self.bbox(t)
            w, h = x2 - x1, y2 - y1
            top = y - h - 18
            if top < 128:
                self.delete(t)
                break
            bx = W - 34 - w - 22 if is_user else 34
            self.coords(t, bx + 11, top + 9)
            b = rrect(self, bx, top, bx + w + 22, y, 14, fill=T["orange"] if is_user else "#f4f5f8", outline="")
            self.tag_lower(b, t)
            y = top - 10

    def _click(self, e):
        for tag, fn in list(self.handlers.items()):
            for item in self.find_withtag(tag):
                x1, y1, x2, y2 = self.bbox(item)
                if x1 - 12 <= e.x <= x2 + 12 and y1 - 12 <= e.y <= y2 + 12:
                    fn()
                    return


def table(parent, cols, widths, height=10):
    f = tk.Frame(parent, bg=parent.cget("bg"))
    t = ttk.Treeview(f, columns=cols, show="headings", height=height, style="M.Treeview")
    for c, w in zip(cols, widths):
        t.heading(c, text=c.upper(), anchor="w")
        t.column(c, width=w, anchor="w", stretch=True)
    sb = ttk.Scrollbar(f, orient="vertical", command=t.yview, style="M.Vertical.TScrollbar")
    t.configure(yscrollcommand=sb.set)
    t.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    t.tag_configure("odd", background=T["card2"])
    for name in ("green", "amber", "red", "blue", "purple", "orange", "muted"):
        t.tag_configure(name, foreground=T[name] if name != "muted" else T["muted"])
    return f, t
