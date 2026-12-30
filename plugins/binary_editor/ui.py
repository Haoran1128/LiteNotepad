import ctypes
import tkinter as tk

FALLBACK_LIGHT = {"bg": "#ffffff", "border": "#e0e0e0", "active_bg": "#e5f3ff"}
FALLBACK_DARK = {"bg": "#1e1e1e", "border": "#3c3c3c", "active_bg": "#094771"}


def get_dpi_scale(master):
    try:
        hwnd = master.winfo_id()
        dpi = ctypes.windll.user32.GetDpiForWindow(hwnd)
        return max(1.0, dpi / 96.0)
    except Exception:
        return 1.0


def create_flat_button(master, text, command, get_color, width=None):
    scale = get_dpi_scale(master.winfo_toplevel())
    pad_x = round(10 * scale)
    pad_y = round(3 * scale)
    btn = tk.Label(master, text=text, font=("Segoe UI", 9), cursor="hand2", padx=pad_x, pady=pad_y)
    def apply_style():
        c = get_color()
        btn.configure(bg=c["btn_bg"], fg=c["btn_fg"])
    def on_enter(e):
        c = get_color()
        btn.configure(bg=c["btn_active"])
    apply_style()
    if width:
        btn.configure(width=width)
    btn.bind("<Enter>", on_enter)
    btn.bind("<Leave>", lambda e: apply_style())
    btn.bind("<Button-1>", lambda e: command())
    return btn, apply_style


class ModernScrollbar(tk.Canvas):
    THICKNESS = 14
    def __init__(self, master, orient=tk.VERTICAL, command=None, **kwargs):
        self.command = command
        self.orient = orient
        self.bg_color = "#f0f0f0"
        self.thumb_color = "#cccccc"
        self.thumb_hover_color = "#999999"
        t = self.THICKNESS
        self.w = t if orient == tk.VERTICAL else kwargs.get("width", 100)
        self.h = kwargs.get("height", 100) if orient == tk.VERTICAL else t
        super().__init__(master, width=self.w, height=self.h,
                         highlightthickness=0, bd=0, bg=self.bg_color, cursor="arrow")
        self.first = 0.0
        self.last = 0.0
        self.thumb = None
        self.is_dragging = False
        self.drag_start_pos = 0
        self.drag_start_first = 0.0
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_click)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
    def set(self, first, last):
        self.first = float(first)
        self.last = float(last)
        self._draw()
    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1 or h <= 1:
            return
        self.create_rectangle(0, 0, w, h, fill=self.bg_color, outline="")
        if self.last - self.first >= 1.0:
            return
        if self.orient == tk.VERTICAL:
            y1 = self.first * h
            y2 = self.last * h
            min_size = 24
            if y2 - y1 < min_size:
                y2 = y1 + min_size
                if y2 > h:
                    y2 = h
                    y1 = h - min_size
            self.thumb = self.create_rectangle(3, y1, w - 3, y2, fill=self.thumb_color, outline="")
        else:
            x1 = self.first * w
            x2 = self.last * w
            min_size = 24
            if x2 - x1 < min_size:
                x2 = x1 + min_size
                if x2 > w:
                    x2 = w
                    x1 = w - min_size
            self.thumb = self.create_rectangle(x1, 3, x2, h - 3, fill=self.thumb_color, outline="")
    def _on_configure(self, event):
        self._draw()
    def _thumb_contains(self, event):
        if self.thumb is None:
            return False
        try:
            bbox = self.bbox(self.thumb)
        except tk.TclError:
            return False
        if not bbox:
            return False
        x = getattr(event, "x", None)
        y = getattr(event, "y", None)
        cx = (bbox[0] + bbox[2]) / 2.0 if x is None else float(x)
        cy = (bbox[1] + bbox[3]) / 2.0 if y is None else float(y)
        return bbox[0] - 2 <= cx <= bbox[2] + 2 and bbox[1] - 2 <= cy <= bbox[3] + 2
    def _on_click(self, event):
        if self.thumb is None:
            return
        if self._thumb_contains(event):
            self.is_dragging = True
            if self.orient == tk.VERTICAL:
                self.drag_start_pos = event.y
            else:
                self.drag_start_pos = event.x
            self.drag_start_first = self.first
        else:
            w = self.winfo_width()
            h = self.winfo_height()
            if self.orient == tk.VERTICAL:
                target = event.y / h
            else:
                target = event.x / w
            self._scroll_to(target - (self.last - self.first) / 2)
    def _on_drag(self, event):
        if not self.is_dragging or self.command is None:
            return
        if self.orient == tk.VERTICAL:
            delta = event.y - self.drag_start_pos
            frac = delta / self.winfo_height()
        else:
            delta = event.x - self.drag_start_pos
            frac = delta / self.winfo_width()
        self._scroll_to(self.drag_start_first + frac)
    def _on_release(self, event):
        self.is_dragging = False
        self._on_leave(event)
    def _on_enter(self, event):
        if self.thumb:
            self.itemconfig(self.thumb, fill=self.thumb_hover_color)
    def _on_leave(self, event):
        if self.thumb and not self.is_dragging:
            self.itemconfig(self.thumb, fill=self.thumb_color)
    def _scroll_to(self, target):
        target = max(0.0, min(1.0, target))
        if self.command:
            self.command("moveto", target)
    def update_theme(self, bg_color, thumb_color, hover_color):
        self.bg_color = bg_color
        self.thumb_color = thumb_color
        self.thumb_hover_color = hover_color
        self.configure(bg=self.bg_color)
        self._draw()


class Splitter(tk.Canvas):
    THICKNESS = 8
    def __init__(self, master, orient="h", dark=False, on_drag_start=None, on_drag=None,
                 on_drag_end=None, bg=None, colors=None):
        self.orient = orient
        self.dark = dark
        self.on_drag_start = on_drag_start
        self.on_drag = on_drag
        self.on_drag_end = on_drag_end
        self._dragging = False
        self._hover = False
        c = colors or (FALLBACK_DARK if dark else FALLBACK_LIGHT)
        self._bg = bg or c["bg"]
        self._line_color = c["border"]
        self._active_color = c["active_bg"]
        self._cur_color = self._line_color
        if orient == "h":
            super().__init__(master, height=self.THICKNESS, bg=self._bg, highlightthickness=0,
                             bd=0, cursor="sb_v_double_arrow")
        else:
            super().__init__(master, width=self.THICKNESS, bg=self._bg, highlightthickness=0,
                             bd=0, cursor="sb_h_double_arrow")
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)
    def _redraw(self):
        try:
            self.delete("all")
            w = self.winfo_width()
            h = self.winfo_height()
        except tk.TclError:
            return
        if w <= 1 or h <= 1:
            return
        if self.orient == "h":
            y = h // 2
            self.create_line(0, y, w, y, fill=self._cur_color, width=8)
        else:
            x = w // 2
            self.create_line(x, 0, x, h, fill=self._cur_color, width=8)
    def _set_color(self, color):
        if color != self._cur_color:
            self._cur_color = color
            self._redraw()
    def _on_enter(self, event):
        self._hover = True
        if not self._dragging:
            self._set_color(self._active_color)
    def _on_leave(self, event):
        self._hover = False
        if not self._dragging:
            self._set_color(self._line_color)
    def _on_press(self, event):
        self._dragging = True
        self._set_color(self._active_color)
        if self.on_drag_start:
            self.on_drag_start(event)
    def _on_motion(self, event):
        if self._dragging and self.on_drag:
            self.on_drag(event)
    def _on_release(self, event):
        was = self._dragging
        self._dragging = False
        self._set_color(self._active_color if self._hover else self._line_color)
        if was and self.on_drag_end:
            self.on_drag_end(event)
    def update_theme(self, dark, bg=None, colors=None):
        self.dark = dark
        c = colors or (FALLBACK_DARK if dark else FALLBACK_LIGHT)
        self._bg = bg or c["bg"]
        self._line_color = c["border"]
        self._active_color = c["active_bg"]
        self._cur_color = self._active_color if (self._hover or self._dragging) else self._line_color
        self.configure(bg=self._bg)
        self._redraw()