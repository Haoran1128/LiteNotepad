import ctypes
import tkinter as tk

FALLBACK_LIGHT = {"bg": "#ffffff", "border": "#e0e0e0", "active_bg": "#e5f3ff"}
FALLBACK_DARK = {"bg": "#1e1e1e", "border": "#3c3c3c", "active_bg": "#094771"}
LIGHT = {
    "bg": "#ffffff", "fg": "#1f2328", "border": "#e0e0e0",
    "active_bg": "#e5f3ff", "active_fg": "#000000",
    "entry_bg": "#f7f7f7", "entry_border": "#cccccc",
    "btn_bg": "#f0f0f0", "btn_fg": "#000000", "btn_active": "#e0e0e0",
    "select_bg": "#cce8ff", "select_fg": "#000000",
    "status_fg": "#333333", "line_num_fg": "#999999",
    "sub": "#6e7781", "ok": "#1a7f37", "error": "#cf222e",
}
DARK = {
    "bg": "#1e1e1e", "fg": "#d4d4d4", "border": "#3c3c3c",
    "active_bg": "#094771", "active_fg": "#ffffff",
    "entry_bg": "#252526", "entry_border": "#3c3c3c",
    "btn_bg": "#333333", "btn_fg": "#ffffff", "btn_active": "#444444",
    "select_bg": "#264f78", "select_fg": "#ffffff",
    "status_fg": "#cccccc", "line_num_fg": "#858585",
    "sub": "#9da0a6", "ok": "#7ee787", "error": "#f47067",
}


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

def draw_modern_checkbox(canvas, checked, c, bg_color, size=None):
    canvas.configure(bg=bg_color)
    canvas.delete("all")
    scale = get_dpi_scale(canvas.winfo_toplevel())
    sz = round(14 * scale) if size is None else max(8, int(size))
    inner_offset = max(2, round(3 * scale))
    if checked:
        canvas.create_rectangle(0, 0, sz - 1, sz - 1,
                                fill=c["active_bg"], outline=c["active_bg"])
        canvas.create_rectangle(inner_offset, inner_offset,
                                sz - inner_offset - 1, sz - inner_offset - 1,
                                fill=c["fg"], outline=c["fg"])
    else:
        canvas.create_rectangle(1, 1, sz - 1, sz - 1, fill=bg_color,
                                outline=c["border"], width=max(1, round(1 * scale)))
class ModernCheckbox(tk.Frame):
    def __init__(self, master, text, variable, dark=False, command=None, get_color=None):
        self.dark = dark
        self.command = command
        self._get_color = get_color
        c = self._resolve_color()
        super().__init__(master, bg=c["bg"], cursor="hand2")
        self.var = variable
        self.c = c
        scale = get_dpi_scale(self.winfo_toplevel())
        box_sz = round(14 * scale)
        self.box = tk.Canvas(self, width=box_sz, height=box_sz, bg=c["bg"], highlightthickness=0, cursor="hand2")
        self.box.pack(side="left")
        self.lbl = tk.Label(self, text=text, bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9), cursor="hand2")
        self.lbl.pack(side="left", padx=(5, 0))
        for w in (self, self.box, self.lbl):
            w.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", self._draw)
        self._draw()
    def _resolve_color(self):
        if callable(self._get_color):
            try:
                return self._get_color()
            except Exception:
                pass
        return DARK if self.dark else LIGHT
    def update_theme(self, dark):
        self.dark = dark
        c = self._resolve_color()
        self.c = c
        self.configure(bg=c["bg"])
        self.box.configure(bg=c["bg"])
        self.lbl.configure(bg=c["bg"], fg=c["fg"])
        self._draw()
    def _toggle(self, event=None):
        self.var.set(not self.var.get())
        if callable(self.command):
            self.command()
    def _draw(self, *args):
        draw_modern_checkbox(self.box, self.var.get(), self.c, self.c["bg"])
class FlatDropdown(tk.Frame):
    def __init__(self, master, variable, values, command=None, get_color=None, width=8,
                 font=("Segoe UI", 9), max_visible=10):
        c = get_color() if callable(get_color) else DARK
        super().__init__(master, bg=c["entry_bg"], highlightthickness=1,
                         highlightbackground=c["entry_border"], bd=0, cursor="hand2")
        self.variable = variable
        self.values = tuple(values)
        self.command = command
        self._get_color = get_color if callable(get_color) else (lambda: c)
        self._font = font
        self.max_visible = max(1, int(max_visible or 10))
        self._popup = None
        self._click_binding = None
        self._prev_escape = None
        self._scale = get_dpi_scale(master.winfo_toplevel())
        self._label = tk.Label(self, textvariable=variable, bg=c["entry_bg"], fg=c["fg"],
                               font=font, anchor="w", width=width, padx=8, pady=3, cursor="hand2")
        self._label.pack(side="left", fill="y")
        self._arrow = tk.Canvas(self, width=round(22 * self._scale), height=1, bg=c["entry_bg"],
                                highlightthickness=0, bd=0, cursor="hand2")
        self._arrow.pack(side="right", fill="y")
        self._arrow.bind("<Configure>", self._draw_arrow)
        for widget in (self, self._label, self._arrow):
            widget.bind("<Button-1>", self._toggle_popup)
    def _draw_arrow(self, event=None):
        try:
            w = max(1, self._arrow.winfo_width())
            h = max(1, self._arrow.winfo_height())
            c = self._get_color()
            s = self._scale
            cx, cy = w / 2.0, h / 2.0
            self._arrow.delete("all")
            self._arrow.create_line(cx - 4 * s, cy - 2 * s, cx, cy + 2 * s, cx + 4 * s, cy - 2 * s,
                                    fill=c["fg"], width=max(1, round(1.4 * s)),
                                    capstyle="round", joinstyle="round")
        except tk.TclError:
            pass
    def _toggle_popup(self, event=None):
        if self._popup is not None:
            self._close_popup()
        else:
            self._open_popup()
        return "break"
    def _open_popup(self):
        self._close_popup()
        top = self.winfo_toplevel()
        c = self._get_color()
        popup = tk.Toplevel(top)
        popup.withdraw()
        popup.overrideredirect(True)
        try:
            popup.transient(top)
        except tk.TclError:
            pass
        popup.configure(bg=c["entry_border"])
        inner = tk.Frame(popup, bg=c["entry_bg"])
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        canvas = tk.Canvas(inner, bg=c["entry_bg"], highlightthickness=0, bd=0)
        rows = tk.Frame(canvas, bg=c["entry_bg"])
        win_id = canvas.create_window((0, 0), window=rows, anchor="nw")
        row_h = 1
        for value in self.values:
            row = tk.Label(rows, text=value, bg=c["entry_bg"], fg=c["fg"],
                           font=self._font, anchor="w", padx=8, pady=4, cursor="hand2")
            row.pack(fill="x")
            row.bind("<Enter>", lambda e, r=row, col=c: r.configure(bg=col["active_bg"], fg=col["active_fg"]))
            row.bind("<Leave>", lambda e, r=row, col=c: r.configure(bg=col["entry_bg"], fg=col["fg"]))
            row.bind("<Button-1>", lambda e, v=value: self._choose(v))
            row_h = max(row_h, row.winfo_reqheight())
        popup.update_idletasks()
        rows.update_idletasks()
        content_w = max(self.winfo_width(), rows.winfo_reqwidth(), 1)
        total_h = max(1, rows.winfo_reqheight())
        try:
            screen_w = popup.winfo_screenwidth()
            screen_h = popup.winfo_screenheight()
        except tk.TclError:
            screen_w = screen_h = 0
        max_h = row_h * self.max_visible
        if screen_h:
            max_h = min(max_h, max(row_h * 3, screen_h - 120))
        canvas.configure(yscrollincrement=row_h)
        scroll = None
        if total_h > max_h:
            scroll = ModernScrollbar(inner, orient=tk.VERTICAL, command=canvas.yview)
            scroll.configure(width=ModernScrollbar.THICKNESS)
            scroll.update_theme(c["entry_bg"], c["border"], c["active_bg"])
            scroll.pack(side="right", fill="y")
            canvas.configure(yscrollcommand=scroll.set, width=content_w, height=max_h)
        else:
            canvas.configure(width=content_w, height=total_h)
        canvas.pack(side="left", fill="both", expand=True)
        def _resize_rows(event=None):
            try:
                canvas.itemconfigure(win_id, width=max(1, canvas.winfo_width()))
                canvas.configure(scrollregion=canvas.bbox("all"))
            except tk.TclError:
                pass
        def _on_wheel(event, cv=canvas):
            delta = int(getattr(event, "delta", 0) or 0)
            if delta:
                steps = -1 if delta > 0 else 1
                if abs(delta) >= 120:
                    steps = int(-delta / 120)
                try:
                    cv.yview_scroll(steps, "units")
                except tk.TclError:
                    pass
            return "break"
        canvas.bind("<Configure>", _resize_rows)
        rows.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        for widget in (popup, inner, canvas, rows):
            widget.bind("<MouseWheel>", _on_wheel)
        for row in rows.winfo_children():
            row.bind("<MouseWheel>", _on_wheel)
        _resize_rows()
        popup.update_idletasks()
        w = max(self.winfo_width(), popup.winfo_reqwidth())
        h = popup.winfo_reqheight()
        _resize_rows()
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height()
        if screen_w:
            x = max(0, min(x, screen_w - w))
        if screen_h and y + h > screen_h:
            y = max(0, self.winfo_rooty() - h)
        popup.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        popup.deiconify()
        popup.lift()
        self._popup = popup
        self._click_binding = top.bind("<Button-1>", self._on_top_click, add="+")
        self._prev_escape = top.bind("<Escape>")
        try:
            if self._prev_escape:
                top.unbind("<Escape>")
            top.bind("<Escape>", self._on_escape)
        except tk.TclError:
            self._prev_escape = None
    def _on_escape(self, event=None):
        self._close_popup()
        return "break"
    def _choose(self, value):
        self._close_popup()
        self.variable.set(value)
        if callable(self.command):
            self.command(value)
        return "break"
    def _close_popup(self):
        popup = self._popup
        self._popup = None
        if popup is not None:
            try:
                popup.destroy()
            except tk.TclError:
                pass
        try:
            top = self.winfo_toplevel()
        except tk.TclError:
            top = None
        if top is not None:
            if self._click_binding is not None:
                try:
                    top.unbind("<Button-1>", self._click_binding)
                except tk.TclError:
                    pass
                self._click_binding = None
            if self._prev_escape is not None:
                prev = self._prev_escape
                self._prev_escape = None
                try:
                    top.unbind("<Escape>")
                    if prev:
                        top.bind("<Escape>", prev)
                except tk.TclError:
                    pass
    @staticmethod
    def _is_within(widget, ancestor):
        a = str(widget)
        b = str(ancestor)
        return a == b or a.startswith(b + ".")
    def _on_top_click(self, event):
        if self._popup is None:
            return
        w = event.widget
        if self._is_within(w, self) or self._is_within(w, self._popup):
            return
        self._close_popup()


def create_entry(master, textvariable=None, c=None, font=None, width=None, **kwargs):
    c = c or LIGHT
    opts = dict(
        bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
        disabledbackground=c["entry_bg"], disabledforeground=c.get("line_num_fg", c["fg"]),
        relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        highlightcolor=c["active_bg"], font=font or ("Segoe UI", 9),
    )
    if textvariable is not None:
        opts["textvariable"] = textvariable
    if width is not None:
        opts["width"] = width
    opts.update(kwargs)
    return tk.Entry(master, **opts)


def create_checkbox(master, text, variable, dark=False, command=None, get_color=None):
    return ModernCheckbox(master, text, variable, dark=dark, command=command,
                          get_color=get_color)


def create_dropdown(master, variable, values, get_color, command=None, width=12,
                    font=("Segoe UI", 9), max_visible=10):
    return FlatDropdown(master, variable, values, command=command, get_color=get_color,
                        width=width, font=font, max_visible=max_visible)


def _make_dialog_button_bar(dialog, buttons, pady=(0, 15), padx=15, grid_opts=None, style_list=None):
    c = dialog._get_cur_color()
    bar = tk.Frame(dialog, bg=c["bg"])
    if grid_opts is not None:
        bar.grid(**grid_opts)
    else:
        bar.pack(pady=pady, padx=padx, fill="x")
    for index in range(len(buttons)):
        bar.grid_columnconfigure(index, weight=1, uniform="dialog_btn")
    for index, (label, command) in enumerate(buttons):
        pair = create_flat_button(bar, label, command, dialog._get_cur_color)
        if style_list is not None:
            style_list.append(pair)
        pair[0].grid(row=0, column=index, sticky="ew", padx=3)
    return bar


class BaseDialog(tk.Toplevel):
    def __init__(self, parent, title, api, dark=None, modal=False, resizable=True,
                 grab=True, withdraw=True, transient=True):
        super().__init__(parent)
        self._parent = parent
        self._api = api
        self.result = None
        self.dark = bool(getattr(api.app, "dark_on", False)) if dark is None else bool(dark)
        self.c = api.get_theme_colors(self.dark)
        self._modal = bool(modal)
        self._grab = bool(grab)
        self.title(title)
        if transient:
            self.transient(parent)
        try:
            self.attributes("-topmost", parent.attributes("-topmost"))
        except tk.TclError:
            pass
        self.resizable(resizable, resizable)
        self.configure(bg=self.c["bg"])
        if withdraw:
            self.withdraw()
    def _get_cur_color(self):
        return self.c
    def _build_button_bar(self, buttons, pady=(0, 10), padx=12, grid_opts=None, style_list=None):
        return _make_dialog_button_bar(self, buttons, pady=pady, padx=padx,
                                       grid_opts=grid_opts, style_list=style_list)
    def _show(self, width=None, height=None, min_width=0, min_height=0,
              max_width=None, max_height=None, modal=None, grab=None,
              focus_widget=None, select_all=False, position=None):
        self.update_idletasks()
        scale = get_dpi_scale(self)
        if callable(width):
            w = width(self)
        elif width is None:
            w = self.winfo_reqwidth()
        else:
            w = round(width * scale)
        if callable(height):
            h = height(self)
        elif height is None or height == "req":
            h = self.winfo_reqheight()
        else:
            h = round(height * scale)
        if min_width:
            w = max(w, round(min_width * scale))
        if min_height:
            h = max(h, round(min_height * scale))
        if max_width:
            w = min(w, round(max_width * scale))
        if max_height:
            h = min(h, round(max_height * scale))
        try:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            w = min(w, max(320, sw - 80))
            h = min(h, max(240, sh - 100))
        except tk.TclError:
            pass
        if position is not None:
            x, y = position(self, w, h)
            x, y = max(0, int(x)), max(0, int(y))
            self.geometry(f"{w}x{h}+{x}+{y}")
        else:
            try:
                rx, ry = self._parent.winfo_rootx(), self._parent.winfo_rooty()
                rw, rh = self._parent.winfo_width(), self._parent.winfo_height()
            except tk.TclError:
                rx = ry = rw = rh = 0
            x = rx + (rw - w) // 2
            y = ry + (rh - h) // 2
            try:
                x = max(0, min(x, max(0, self.winfo_screenwidth() - w)))
                y = max(0, min(y, max(0, self.winfo_screenheight() - h - 48)))
            except tk.TclError:
                x, y = max(0, x), max(0, y)
            self.geometry(f"{w}x{h}+{x}+{y}")
        try:
            self._api.set_window_title_theme(self, self.dark)
        except Exception:
            try:
                set_win_title_theme(self, self.dark)
            except Exception:
                pass
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            pass
        use_modal = self._modal if modal is None else bool(modal)
        use_grab = self._grab if grab is None else bool(grab)
        if use_grab:
            try:
                self.grab_set()
            except tk.TclError:
                pass
        if focus_widget is not None:
            try:
                focus_widget.focus_set()
                if select_all:
                    focus_widget.select_range(0, tk.END)
            except tk.TclError:
                pass
        if use_modal:
            self.wait_window()
    def _center(self, width=None, height=None):
        self._show(width=width, height=height, modal=False, grab=self._grab)
    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass
