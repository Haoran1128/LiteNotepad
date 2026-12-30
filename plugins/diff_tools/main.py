import tkinter as tk
from tkinter import filedialog, font as tkfont
from .diff_core import get_diff_core
from .ui import ModernScrollbar, Splitter, create_flat_button

_api = None
_dialogs = []


class FileDiffDialog(tk.Toplevel):
    def __init__(self, parent, api, dark=False):
        super().__init__(parent)
        self._api = api
        self.core = get_diff_core()
        self.title("File Compare (Diff)")
        self.geometry("1100x650")
        self.dark = dark
        c = self._api.get_theme_colors(dark)
        self.configure(bg=c["bg"])
        self.file1_lines = []
        self.file2_lines = []
        self.map_a = []
        self.map_b = []
        self._split_ratio = 0.5
        self._diff_blanks = []
        self._diff_drag_x = 0
        self._diff_drag_ratio = 0.5
        self._diff_drag_avail = 1
        self.bg_del = "#662222" if dark else "#ffdddd"
        self.bg_add = "#225522" if dark else "#ddffdd"
        self.diff_font = tkfont.Font(family="Consolas", size=10)

        top_frame = tk.Frame(self, bg=c["bg"])
        top_frame.pack(fill="x", padx=8, pady=6)
        def get_c(): return self._api.get_theme_colors(self.dark)
        btn_a, _ = create_flat_button(top_frame, "Open File A", self.load_file_a, get_c)
        btn_a.pack(side="left", padx=4)
        btn_b, _ = create_flat_button(top_frame, "Open File B", self.load_file_b, get_c)
        btn_b.pack(side="left", padx=4)
        btn_cmp, _ = create_flat_button(top_frame, "Compare", self.do_diff, get_c)
        btn_cmp.pack(side="left", padx=4)
        self.stats_var = tk.StringVar(value="")
        self.stats_label = tk.Label(top_frame, textvariable=self.stats_var, bg=c["bg"],
                                    fg=c["status_fg"], font=("Segoe UI", 9), anchor="e")
        self.stats_label.pack(side="right", padx=8)

        self.body = tk.Frame(self, bg=c["bg"])
        self.body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.pane_a = tk.Frame(self.body, bg=c["bg"])
        self.pane_b = tk.Frame(self.body, bg=c["bg"])
        self.splitter = Splitter(self.body, orient="v", dark=dark,
                                 on_drag_start=self._diff_drag_start,
                                 on_drag=self._diff_drag,
                                 on_drag_end=self._diff_drag_end, bg=c["bg"], colors=c)
        for pane in (self.pane_a, self.pane_b):
            pane.rowconfigure(0, weight=1)
            pane.columnconfigure(1, weight=1)

        self.ln_a = tk.Canvas(self.pane_a, width=48, highlightthickness=0, bd=0, bg=c["line_num_bg"])
        self.ln_a.grid(row=0, column=0, sticky="ns")
        self.txt_a = tk.Text(self.pane_a, wrap="none", font=self.diff_font, bg=c["bg"], fg=c["fg"],
                             insertbackground=c["insert"], selectbackground=c["select_bg"],
                             selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
                             padx=6, pady=4)
        self.txt_a.grid(row=0, column=1, sticky="nsew")

        def on_scroll_a(first, last):
            self.sb_a.set(first, last)
            self._draw_diff_gutter("a")
            if not getattr(self.sb_b, "is_dragging", False):
                self.txt_b.yview_moveto(first)
                self.sb_b.set(*self.txt_b.yview())
                self._draw_diff_gutter("b")

        self.sb_a = ModernScrollbar(self.pane_a, orient=tk.VERTICAL, command=self.txt_a.yview)
        self.sb_a.update_theme(c["bg"], c["border"], c["active_bg"])
        self.sb_a.grid(row=0, column=2, sticky="ns")
        self.txt_a.configure(yscrollcommand=on_scroll_a)
        self.txt_a.bind("<Configure>", lambda e: self.after_idle(lambda: self._draw_diff_gutter("a")))

        self.ln_b = tk.Canvas(self.pane_b, width=48, highlightthickness=0, bd=0, bg=c["line_num_bg"])
        self.ln_b.grid(row=0, column=0, sticky="ns")
        self.txt_b = tk.Text(self.pane_b, wrap="none", font=self.diff_font, bg=c["bg"], fg=c["fg"],
                             insertbackground=c["insert"], selectbackground=c["select_bg"],
                             selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
                             padx=6, pady=4)
        self.txt_b.grid(row=0, column=1, sticky="nsew")

        def on_scroll_b(first, last):
            self.sb_b.set(first, last)
            self._draw_diff_gutter("b")
            if not getattr(self.sb_a, "is_dragging", False):
                self.txt_a.yview_moveto(first)
                self.sb_a.set(*self.txt_a.yview())
                self._draw_diff_gutter("a")

        self.sb_b = ModernScrollbar(self.pane_b, orient=tk.VERTICAL, command=self.txt_b.yview)
        self.sb_b.update_theme(c["bg"], c["border"], c["active_bg"])
        self.sb_b.grid(row=0, column=2, sticky="ns")
        self.txt_b.configure(yscrollcommand=on_scroll_b)
        self.txt_b.bind("<Configure>", lambda e: self.after_idle(lambda: self._draw_diff_gutter("b")))

        self.txt_a.tag_configure("del_line", background=self.bg_del)
        self.txt_b.tag_configure("add_line", background=self.bg_add)

        self.body.bind("<Configure>", self._layout_panes)
        self.after(30, self._layout_panes)

        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x,0)}+{max(y,0)}")
        self._api.set_window_title_theme(self, dark)

    def _layout_panes(self, event=None):
        try:
            w = self.body.winfo_width()
            h = self.body.winfo_height()
        except tk.TclError:
            return
        if w <= 4 or h <= 4:
            return
        sw = Splitter.THICKNESS
        avail = max(0, w - sw)
        lw = int(avail * self._split_ratio)
        if avail > 240:
            lw = max(100, min(avail - 100, lw))
        else:
            lw = max(0, min(avail, lw))
        self.pane_a.place(x=0, y=0, width=lw, height=h)
        self.splitter.place(x=lw, y=0, width=sw, height=h)
        self.pane_b.place(x=lw + sw, y=0, width=max(0, avail - lw), height=h)

    def _diff_drag_start(self, event):
        self._diff_drag_x = event.x_root
        self._diff_drag_ratio = self._split_ratio
        try:
            self._diff_drag_avail = max(1, self.body.winfo_width() - Splitter.THICKNESS)
        except tk.TclError:
            self._diff_drag_avail = 1
        c = self._api.get_theme_colors(self.dark)
        self._diff_blanks = []
        for pane in (self.pane_a, self.pane_b):
            blank = tk.Frame(pane, bg=c["bg"])
            blank.place(x=0, y=0, relwidth=1, relheight=1)
            blank.lift()
            self._diff_blanks.append(blank)

    def _diff_drag(self, event):
        dx = event.x_root - self._diff_drag_x
        lw = self._diff_drag_ratio * self._diff_drag_avail + dx
        if self._diff_drag_avail > 240:
            lw = max(100, min(self._diff_drag_avail - 100, lw))
        else:
            lw = max(0, min(self._diff_drag_avail, lw))
        self._split_ratio = lw / self._diff_drag_avail if self._diff_drag_avail else 0.5
        self._layout_panes()

    def _diff_drag_end(self, event):
        for b in self._diff_blanks:
            try: b.destroy()
            except Exception: pass
        self._diff_blanks = []
        self._layout_panes()
        try:
            self.update_idletasks()
        except tk.TclError:
            pass
        self._draw_diff_gutter("a")
        self._draw_diff_gutter("b")

    def _update_gutter_widths(self):
        max_a = max([n for n in self.map_a if n], default=1)
        max_b = max([n for n in self.map_b if n], default=1)
        wa = max(48, self.diff_font.measure(str(max_a)) + 24)
        wb = max(48, self.diff_font.measure(str(max_b)) + 24)
        try:
            self.ln_a.configure(width=wa)
            self.ln_b.configure(width=wb)
        except tk.TclError:
            pass

    def _draw_diff_gutter(self, side):
        if side == "a":
            ln, txt, nums = self.ln_a, self.txt_a, self.map_a
        else:
            ln, txt, nums = self.ln_b, self.txt_b, self.map_b
        c = self._api.get_theme_colors(self.dark)
        try:
            ln.delete("all")
            top_line = int(txt.index("@0,0").split(".")[0])
            bot_line = int(txt.index(f"@0,{max(1, txt.winfo_height())}").split(".")[0]) + 1
            w = int(float(ln.cget("width")))
            ln_h = max(1, ln.winfo_height())
        except (tk.TclError, ValueError, IndexError):
            return
        for line in range(top_line, bot_line + 1):
            if line - 1 >= len(nums):
                break
            if line - 1 < 0:
                continue
            num = nums[line - 1]
            if num is None:
                continue
            try:
                dline = txt.dlineinfo(f"{line}.0")
            except tk.TclError:
                continue
            if dline is None:
                continue
            y, height = dline[1], dline[3]
            ln.create_text(w - 8, y + height // 2, anchor="e", text=str(num),
                           fill=c["line_num_fg"], font=self.diff_font)
        ln.create_line(w - 1, 0, w - 1, ln_h, fill=c["border"], width=1)

    def _read_file_lines(self, path):
        content = self._api.read_file_text(path)
        if content is None:
            raise OSError(f"Failed to read file: {path}")
        content = content.replace("\r\n", "\n").replace("\r", "\n")
        return content.splitlines()

    def load_file_a(self):
        path = filedialog.askopenfilename(parent=self, title="Select File A", filetypes=self._api.get_open_filetypes())
        if not path: return
        try:
            self.file1_lines = self._read_file_lines(path)
        except Exception as e:
            self._api.show_message("Error", str(e), parent=self, dark=self.dark)
            return
        self.txt_a.delete("1.0", tk.END)
        self.txt_a.insert("1.0", "\n".join(self.file1_lines))
        self.txt_a.yview_moveto(0.0)
        self.map_a = list(range(1, len(self.file1_lines) + 1))
        self.stats_var.set("")
        self._update_gutter_widths()
        self._draw_diff_gutter("a")

    def load_file_b(self):
        path = filedialog.askopenfilename(parent=self, title="Select File B", filetypes=self._api.get_open_filetypes())
        if not path: return
        try:
            self.file2_lines = self._read_file_lines(path)
        except Exception as e:
            self._api.show_message("Error", str(e), parent=self, dark=self.dark)
            return
        self.txt_b.delete("1.0", tk.END)
        self.txt_b.insert("1.0", "\n".join(self.file2_lines))
        self.txt_b.yview_moveto(0.0)
        self.map_b = list(range(1, len(self.file2_lines) + 1))
        self.stats_var.set("")
        self._update_gutter_widths()
        self._draw_diff_gutter("b")

    def _set_diff_stats(self, stats):
        if not isinstance(stats, dict):
            self.stats_var.set("")
            return
        added = int(stats.get("added", 0))
        deleted = int(stats.get("deleted", 0))
        modified = int(stats.get("modified", 0))
        hunks = int(stats.get("hunks", 0))
        lines_a = int(stats.get("lines_a", 0))
        lines_b = int(stats.get("lines_b", 0))
        similarity = float(stats.get("similarity", 100.0))
        if added == 0 and deleted == 0 and modified == 0:
            self.stats_var.set(
                f"Identical   Lines: {lines_a} -> {lines_b}   Similarity: {similarity:.1f}%"
            )
        else:
            self.stats_var.set(
                f"Added: {added}   Deleted: {deleted}   Modified: {modified}   "
                f"Changes: {hunks}   Lines: {lines_a} -> {lines_b}   Similarity: {similarity:.1f}%"
            )

    def _apply_diff_view(self, view):
        self.txt_a.delete("1.0", tk.END)
        self.txt_b.delete("1.0", tk.END)
        del_ranges = view.get("del_ranges") or []
        add_ranges = view.get("add_ranges") or []
        self.txt_a.insert("1.0", view.get("a_text", ""))
        self.txt_b.insert("1.0", view.get("b_text", ""))
        try:
            for s, e in del_ranges:
                self.txt_a.tag_add("del_line", f"{int(s)}.0", f"{int(e)}.0")
            for s, e in add_ranges:
                self.txt_b.tag_add("add_line", f"{int(s)}.0", f"{int(e)}.0")
        except tk.TclError:
            pass
        self.map_a = list(view.get("map_a") or [])
        self.map_b = list(view.get("map_b") or [])
        self._set_diff_stats(view.get("stats"))
        self.txt_a.yview_moveto(0.0)
        self.txt_b.yview_moveto(0.0)
        self._update_gutter_widths()
        self.after_idle(lambda: (self._draw_diff_gutter("a"), self._draw_diff_gutter("b")))

    def do_diff(self):
        self.txt_a.delete("1.0", tk.END)
        self.txt_b.delete("1.0", tk.END)
        text_a = "\n".join(self.file1_lines)
        text_b = "\n".join(self.file2_lines)
        view = None
        try:
            view = self.core.diff_view(text_a, text_b)
        except Exception:
            view = None
        if not isinstance(view, dict) or "a_text" not in view or "b_text" not in view or \
                "map_a" not in view or "map_b" not in view or "stats" not in view:
            self.stats_var.set("Comparison failed")
            self._api.show_message("Error", "Failed to compare files.", parent=self, dark=self.dark)
            return
        self._apply_diff_view(view)


def _drop_dialog(dialog):
    try:
        _dialogs.remove(dialog)
    except ValueError:
        pass


def _cleanup_dialogs():
    for d in list(_dialogs):
        try:
            if not d.winfo_exists():
                _dialogs.remove(d)
        except tk.TclError:
            _dialogs.remove(d)


def show_compare(event=None):
    _cleanup_dialogs()
    dlg = FileDiffDialog(_api.app.root, _api, dark=bool(_api.app.dark_on))
    _dialogs.append(dlg)

    def _destroyed(e, d=dlg):
        if e.widget is d:
            _drop_dialog(d)

    dlg.bind("<Destroy>", _destroyed, add="+")
    return "break"


def _on_close():
    for d in list(_dialogs):
        try:
            if d.winfo_exists():
                d.destroy()
        except tk.TclError:
            pass
    _dialogs.clear()
    return True


def activate(api):
    global _api
    _api = api
    get_diff_core()
    api.register_menu_item("diff_compare", "Compare Two Files...", show_compare, menu="Tools")
    api.register_close_handler(_on_close)


def deactivate(api):
    global _api
    _on_close()
    _api = None
