import os
import sys
import subprocess
import re
import json
import webbrowser
import locale
import multiprocessing
import pickle
import difflib
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter import font as tkfont
try:
    import winreg
except ImportError:
    winreg = None
HAS_PYGMENTS = None
PYG_MODULES = {}
PYG_TOKEN_MAP = {}
PYG_TAG_NAMES = [
    "lang_keyword", "lang_class", "lang_func", "lang_builtin",
    "lang_string", "lang_comment", "lang_number", "lang_op", "lang_punc"
]
def init_pygments():
    global HAS_PYGMENTS, PYG_MODULES, PYG_TOKEN_MAP
    if HAS_PYGMENTS is not None:
        return HAS_PYGMENTS
    try:
        import pygments
        from pygments import lex as pyg_lex
        from pygments.lexers import get_lexer_for_filename, get_lexer_by_name, TextLexer
        from pygments.token import Token, Name, Literal, Generic
        from pygments.formatters import HtmlFormatter
        from pygments.util import ClassNotFound
        from pygments import highlight as pyg_highlight
        
        PYG_MODULES.update({
            "lex": pyg_lex,
            "get_lexer_for_filename": get_lexer_for_filename,
            "get_lexer_by_name": get_lexer_by_name,
            "TextLexer": TextLexer,
            "HtmlFormatter": HtmlFormatter,
            "ClassNotFound": ClassNotFound,
            "highlight": pyg_highlight,
            "pygments": pygments,
        })
        PYG_TOKEN_MAP.clear()
        PYG_TOKEN_MAP.update({
            Token.Keyword:             "lang_keyword",
            Token.Name.Class:          "lang_class",
            Token.Name.Function:       "lang_func",
            Token.Name.Builtin:        "lang_builtin",
            Token.Name.Variable:       "lang_variable",
            Token.Name.Decorator:      "lang_decorator",
            Token.Name.Attribute:      "lang_attribute",
            Token.Literal.String:      "lang_string",
            Token.Literal.String.Escape: "lang_escape",
            Token.Literal.String.Regex:  "lang_regex",
            Token.Literal.Number:      "lang_number",
            Token.Comment:             "lang_comment",
            Token.Operator:            "lang_op",
            Token.Punctuation:         "lang_punc",
            Token.Name.Tag:            "lang_tag",
            Token.Name.Attribute:      "lang_attribute",
            Generic.Heading:           "lang_heading",
            Generic.Subheading:        "lang_heading",
            Generic.Strong:            "lang_bold",
            Generic.Emph:              "lang_italic",
            Generic.Link:              "lang_string",
            Generic.URL:               "lang_string",
        })
        
        HAS_PYGMENTS = True
    except ImportError:
        HAS_PYGMENTS = False
    return HAS_PYGMENTS
_mistune = None
HAS_MISTUNE = None

def get_mistune():
    global _mistune, HAS_MISTUNE
    if HAS_MISTUNE is None:
        try:
            import mistune
            _mistune = mistune
            HAS_MISTUNE = True
        except ImportError:
            HAS_MISTUNE = False
    return _mistune if HAS_MISTUNE else None
from notepad_core import get_core, TAG_BY_ID
APP_NAME = "Notepad"
FILE_TYPES = [
    ("All Supported Files", "*.txt;*.md;*.markdown;*.py;*.pyw;*.c;*.cpp;*.h;*.hpp;*.cc;*.cxx;*.hxx;*.java;*.js;*.ts;*.html;*.css;*.json;*.xml;*.yaml;*.yml;*.go;*.rs;*.sh;*.bat;*.ps1;*.sql;*.ini;*.log"),
    ("Text Files (*.txt;*.log)", "*.txt;*.log"),
    ("Markdown Files (*.md;*.markdown)", "*.md;*.markdown"),
    ("Python Files (*.py;*.pyw)", "*.py;*.pyw"),
    ("C/C++ Files (*.c;*.cpp;*.h;*.hpp;*.cc;*.cxx;*.hxx)", "*.c;*.cpp;*.h;*.hpp;*.cc;*.cxx;*.hxx"),
    ("Web Files (*.html;*.css;*.js;*.ts;*.jsx;*.tsx)", "*.html;*.css;*.js;*.ts;*.jsx;*.tsx"),
    ("Data/Config Files (*.json;*.xml;*.yaml;*.yml;*.ini;*.toml)", "*.json;*.xml;*.yaml;*.yml;*.ini;*.toml"),
    ("Scripts (*.sh;*.bat;*.ps1;*.vbs)", "*.sh;*.bat;*.ps1;*.vbs"),
    ("Other Languages (*.java;*.cs;*.go;*.rs;*.php;*.rb;*.swift;*.kt)", "*.java;*.cs;*.go;*.rs;*.php;*.rb;*.swift;*.kt"),
    ("All Files (*.*)", "*.*"),
]
DEFAULT_FONT_SIZE = 12
LARGE_FILE_THRESHOLD = 2 * 1024 * 1024
CPP_EXTS = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".hxx"}
LIGHT = {
    "bg":"#ffffff","fg":"#1f2328","insert":"#000000","select_bg":"#cce8ff","select_fg":"#000000","status_bg":"#f3f3f3","status_fg":"#333333","menu_bg":"#f5f5f5","menu_fg":"#111111","active_bg":"#e5f3ff","active_fg":"#000000","btn_bg":"#f0f0f0","btn_fg":"#000000","btn_active":"#e0e0e0","entry_bg":"#f7f7f7","entry_border":"#cccccc","border":"#e0e0e0","line_num_bg":"#f8f8f8","line_num_fg":"#999999","caret_line":"#e8f2fc","modified_bar":"#4285d4","search_hit_bg":"#fff280","search_hit_dark_bg":"#605000",
    "cpp_keyword":"#0000ff","cpp_type":"#2b91af","cpp_comment":"#008000","cpp_string":"#a31515","cpp_number":"#09885a","cpp_preproc":"#ff00ff","word_highlight_bg":"#e8e8e8",
    "lang_keyword":"#0000ff","lang_class":"#2b91af","lang_func":"#a71d5d",
    "lang_string":"#a31515","lang_comment":"#008000","lang_number":"#09885a",
    "lang_op":"#000000","lang_punc":"#000000","lang_builtin":"#0086b3",
    "lang_variable": "#001080",
    "lang_tag": "#800000",
    "lang_attribute": "#ff0000",
    "lang_regex": "#811f3f",
    "lang_escape": "#ee0000",
    "lang_decorator": "#808080",
    "lang_heading": "#0000ff",
    "lang_bold": "#2b91af",
    "lang_italic": "#795e26",
}
DARK = {
    "bg":"#1e1e1e","fg":"#d4d4d4","insert":"#ffffff","select_bg":"#264f78","select_fg":"#ffffff","status_bg":"#2d2d2d","status_fg":"#cccccc","menu_bg":"#2d2d2d","menu_fg":"#dddddd","active_bg":"#094771","active_fg":"#ffffff","btn_bg":"#333333","btn_fg":"#ffffff","btn_active":"#444444","entry_bg":"#252526","entry_border":"#3c3c3c","border":"#3c3c3c","line_num_bg":"#252526","line_num_fg":"#858585","caret_line":"#25374e","modified_bar":"#5899e2","search_hit_bg":"#fff280","search_hit_dark_bg":"#605000",
    "cpp_keyword":"#569cd6","cpp_type":"#4ec9b0","cpp_comment":"#6a9955","cpp_string":"#ce9178","cpp_number":"#b5cea8","cpp_preproc":"#c586c0","word_highlight_bg":"#3a3a3a",
    "lang_keyword":"#569cd6","lang_class":"#4ec9b0","lang_func":"#dcdcaa",
    "lang_string":"#ce9178","lang_comment":"#6a9955","lang_number":"#b5cea8",
    "lang_op":"#d4d4d4","lang_punc":"#d4d4d4","lang_builtin":"#4ec9b0",
    "lang_variable": "#9cdcfe",
    "lang_tag": "#569cd6",
    "lang_attribute": "#9cdcfe",
    "lang_regex": "#d16969",
    "lang_escape": "#d7ba7d",
    "lang_decorator": "#dcdcaa",
    "lang_heading": "#569cd6",
    "lang_bold": "#4ec9b0",
    "lang_italic": "#dcdcaa",
}
PYG_TOKEN_MAP = {}
PYG_TAG_NAMES = [
    "lang_keyword", "lang_class", "lang_func", "lang_builtin",
    "lang_string", "lang_comment", "lang_number", "lang_op", "lang_punc"
]
POPULAR_LEXERS = [
    "text", "cpp", "c", "python", "java", "javascript", "typescript",
    "go", "rust", "csharp", "php", "ruby", "kotlin", "swift",
    "html", "css", "scss", "json", "yaml", "xml", "toml",
    "markdown", "sql", "bash", "powershell", "batch", "ini",
    "docker", "make", "cmake", "diff", "lua", "perl", "r",
]
PAIR_MAP = {'(': ')', '[': ']', '{': '}', '"': '"', "'": "'"}
def set_win_title_theme(tk_win, is_dark: bool):
    if sys.platform != "win32":
        return
    try:
        if not tk_win.winfo_exists():
            return
    except Exception:
        return

    def _apply():
        if not tk_win.winfo_exists():
            return
        try:
            import ctypes
            from ctypes import wintypes

            dwmapi = ctypes.windll.dwmapi
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            user32.GetAncestor.restype = wintypes.HWND

            dwmapi.DwmSetWindowAttribute.argtypes = [
                wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
            ]
            dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long

            child_hwnd = tk_win.winfo_id()
            hwnd = user32.GetAncestor(child_hwnd, 2) or child_hwnd
            if not hwnd:
                return

            dark_val = wintypes.DWORD(1 if is_dark else 0)
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), wintypes.DWORD(20),
                ctypes.byref(dark_val), ctypes.sizeof(dark_val)
            )
            dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), wintypes.DWORD(19),
                ctypes.byref(dark_val), ctypes.sizeof(dark_val)
            )
            try:
                build = sys.getwindowsversion().build
            except Exception:
                build = 0
            if build >= 22000:
                cap_color = "#1e1e1e" if is_dark else "#ffffff"
                txt_color = "#d4d4d4" if is_dark else "#1f2328"
                cap_val = wintypes.DWORD(_hex_to_colorref(cap_color))
                txt_val = wintypes.DWORD(_hex_to_colorref(txt_color))
                dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), wintypes.DWORD(35),
                    ctypes.byref(cap_val), ctypes.sizeof(cap_val)
                )
                dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd), wintypes.DWORD(36),
                    ctypes.byref(txt_val), ctypes.sizeof(txt_val)
                )
        except Exception:
            pass

    _apply()
    try:
        tk_win.bind("<Map>", lambda e: _apply(), add="+")
        tk_win.after(15, _apply)
        tk_win.after(60, _apply)
    except Exception:
        pass
def detect_cpp(path):
    if not path:
        return False
    return os.path.splitext(path)[1].lower() in CPP_EXTS
def get_config_path():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    config_dir = os.path.join(appdata, "Notepad")
    try:
        os.makedirs(config_dir, exist_ok=True)
    except OSError:
        pass
    return os.path.join(config_dir, "notepad_config.json")
def _default_config():
    return {"dark_on": False, "auto_theme": True, "wrap_on": True, "topmost": False,
            "show_linenumber": True, "highlight_caret_line": False,
            "show_modified_markers": True, "font_family": "Consolas",
            "font_size": DEFAULT_FONT_SIZE, "window_geometry": "920x660",
            "show_whitespace": False,
            "cpp_syntax": False,
            "auto_indent": False,
            "cpp_syntax_off_by_user": False,
            "auto_indent_off_by_user": False,
            "gplusplus_path": "g++",
            "tab_width": 4,
            "word_highlight": True,
            "recent_files": []}
def load_config():
    default_cfg = _default_config()
    cfg_path = get_config_path()
    if os.path.exists(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            for k, v in default_cfg.items():
                if k not in user_cfg:
                    user_cfg[k] = v
            return user_cfg
        except Exception:
            return default_cfg
    old_path = os.path.join(os.environ.get("TEMP", os.environ.get("TMP", ".")), "notepad_config.json")
    if os.path.exists(old_path):
        try:
            with open(old_path, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            for k, v in default_cfg.items():
                if k not in user_cfg:
                    user_cfg[k] = v
            save_config(user_cfg)
            try:
                os.remove(old_path)
            except OSError:
                pass
            return user_cfg
        except Exception:
            pass
    return default_cfg
def save_config(cfg_data):
    cfg_path = get_config_path()
    try:
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
def get_system_dark_mode():
    if not winreg:
        return False
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return value == 0
    except Exception:
        return False
def get_dpi_scale(master):
    try:
        hwnd = master.winfo_id()
        from ctypes import windll
        dpi = windll.user32.GetDpiForWindow(hwnd)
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
    def __init__(self, master, orient=tk.VERTICAL, command=None, **kwargs):
        self.command = command
        self.orient = orient
        self.bg_color = "#f0f0f0"
        self.thumb_color = "#cccccc"
        self.thumb_hover_color = "#999999"
        self.w = 20 if orient == tk.VERTICAL else kwargs.get('width', 100)
        self.h = kwargs.get('height', 100) if orient == tk.VERTICAL else 12
        
        super().__init__(master, width=self.w if orient == tk.VERTICAL else kwargs.get('width', 100), 
                         height=kwargs.get('height', 100) if orient == tk.VERTICAL else 12,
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
            self.thumb = self.create_rectangle(3, y1, w-3, y2, fill=self.thumb_color, outline="")
        else:
            x1 = self.first * w
            x2 = self.last * w
            min_size = 24
            if x2 - x1 < min_size:
                x2 = x1 + min_size
                if x2 > w:
                    x2 = w
                    x1 = w - min_size
            self.thumb = self.create_rectangle(x1, 3, x2, h-3, fill=self.thumb_color, outline="")
            
    def _on_configure(self, event):
        self._draw()
        
    def _on_click(self, event):
        if self.thumb is None: return
        items = self.find_withtag("current")
        if self.thumb in items:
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
        if not self.is_dragging or self.command is None: return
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
def draw_modern_checkbox(canvas, checked, c, bg_color):
    canvas.configure(bg=bg_color)
    canvas.delete("all")
    scale = get_dpi_scale(canvas.winfo_toplevel())
    sz = round(14 * scale)
    inner_offset = round(3 * scale)
    if checked:
        canvas.create_rectangle(0, 0, sz, sz, fill=c["active_bg"], outline=c["active_bg"])
        canvas.create_rectangle(inner_offset, inner_offset, sz-inner_offset, sz-inner_offset, fill=c["fg"], outline=c["fg"])
    else:
        canvas.create_rectangle(0, 0, sz, sz, fill=bg_color, outline=c["border"], width=round(1*scale))
class ModernCheckbox(tk.Frame):
    def __init__(self, master, text, variable, dark=False):
        self.dark = dark
        c = DARK if dark else LIGHT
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
    def update_theme(self, dark):
        self.dark = dark
        c = DARK if dark else LIGHT
        self.c = c
        self.configure(bg=c["bg"])
        self.box.configure(bg=c["bg"])
        self.lbl.configure(bg=c["bg"], fg=c["fg"])
        self._draw()
    def _toggle(self, event=None):
        self.var.set(not self.var.get())
    def _draw(self, *args):
        draw_modern_checkbox(self.box, self.var.get(), self.c, self.c["bg"])
class ModernMessageBox(tk.Toplevel):
    def __init__(self, parent, title, message, buttons=("OK",), dark=False):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.dark = dark
        self.configure(bg=DARK["bg"] if dark else LIGHT["bg"])
        self._build_ui(message, buttons)
        self.update_idletasks()
        w, h = 300, self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
    def _get_cur_color(self):
        return DARK if self.dark else LIGHT
    def _build_ui(self, message, buttons):
        c = self._get_cur_color()
        lbl = tk.Label(self, text=message, bg=c["bg"], fg=c["fg"],
                       font=("Segoe UI", 10), wraplength=260, justify="center")
        lbl.pack(padx=20, pady=(20, 15), fill="x")
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(0, 15), padx=15, fill="x")
        def get_c():
            return self._get_cur_color()
        for text in buttons:
            def callback(t=text):
                self.result = t
                self.destroy()
            btn_widget, _ = create_flat_button(btns, text, callback, get_c)
            btn_widget.pack(side="left", fill="x", expand=True, padx=3)
class EncodingSelectDialog(tk.Toplevel):
    def __init__(self, parent, dark=False):
        super().__init__(parent)
        self.title("Select Encoding")
        self.transient(parent)
        self.resizable(False, False)
        self.dark = dark
        self.result = None
        self.choice_var = tk.StringVar(value="UTF-8")
        self.options = ["UTF-8", "System ANSI", "UTF-16"]
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        self._build_ui()
        self.update_idletasks()
        w, h = 400, self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
    def _get_cur_color(self):
        return DARK if self.dark else LIGHT
    def _build_ui(self):
        c = self._get_cur_color()
        self.option_widgets = []
        self.box_widgets = []
        self.lbl = tk.Label(self, text="Choose save encoding:", bg=c["bg"], fg=c["fg"],
                            font=("Segoe UI", 10))
        self.lbl.pack(padx=20, pady=(18, 12))
        radio_frame = tk.Frame(self, bg=c["bg"])
        radio_frame.pack(padx=24, fill="x")
        for opt in self.options:
            row = tk.Frame(radio_frame, bg=c["bg"], cursor="hand2")
            row.pack(anchor="w", pady=5)
            scale = get_dpi_scale(self.winfo_toplevel())
            box_sz = round(16 * scale)
            box = tk.Canvas(row, width=box_sz, height=box_sz, bg=c["bg"],
                            highlightthickness=0, cursor="hand2")
            box.pack(side="left")
            box.text = opt
            lbl = tk.Label(row, text=opt, bg=c["bg"], fg=c["fg"],
                           font=("Segoe UI", 9), cursor="hand2")
            lbl.pack(side="left", padx=(8, 0))
            self.option_widgets.extend([row, lbl])
            self.box_widgets.append(box)
            for w in (row, box, lbl):
                w.bind("<Button-1>", lambda e, v=opt: self._select(v))
        self._update_boxes()
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(18, 18), padx=18, fill="x")
        def get_c():
            return self._get_cur_color()
        def ok():
            self.result = self.choice_var.get()
            self.destroy()
        def cancel():
            self.result = None
            self.destroy()
        btn_ok, _ = create_flat_button(btns, "OK", ok, get_c)
        btn_ok.pack(side="left", fill="x", expand=True, padx=4)
        btn_cancel, _ = create_flat_button(btns, "Cancel", cancel, get_c)
        btn_cancel.pack(side="left", fill="x", expand=True, padx=4)
    def _select(self, value):
        self.choice_var.set(value)
        self._update_boxes()
    def _update_boxes(self):
        c = self._get_cur_color()
        for box in self.box_widgets:
            draw_modern_checkbox(box, self.choice_var.get() == box.text, c, c["bg"])
class GoToLineDialog(tk.Toplevel):
    def __init__(self, parent, max_line, dark=False):
        super().__init__(parent)
        self.title("Go to Line")
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.dark = dark
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        lbl = tk.Label(self, text=f"Line number (1 - {max_line}):", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9))
        lbl.pack(padx=20, pady=(15, 5))
        self.entry = tk.Entry(self, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                              relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                              highlightcolor=c["active_bg"], font=("Segoe UI", 9))
        self.entry.pack(padx=20, pady=5, fill="x")
        self.entry.focus_set()
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.pack(padx=20, pady=(10, 15), fill="x")
        def go():
            text = self.entry.get().strip()
            if not text.isdigit() or not (1 <= int(text) <= max_line):
                ModernMessageBox(self, "Error", "Invalid line number.", dark=self.dark)
                return
            self.result = int(text)
            self.destroy()
        def get_c(): return DARK if self.dark else LIGHT
        btn_go, _ = create_flat_button(btn_frame, "Go", go, get_c)
        btn_go.pack(side="left", expand=True, fill="x", padx=(0, 5))
        btn_cancel, _ = create_flat_button(btn_frame, "Cancel", self.destroy, get_c)
        btn_cancel.pack(side="left", expand=True, fill="x", padx=(5, 0))
        self.bind("<Return>", lambda e: go())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = 300, self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
class LanguageSelectDialog(tk.Toplevel):
    def __init__(self, parent, current_name="", dark=False):
        super().__init__(parent)
        self.title("Change Syntax Language")
        self.transient(parent)
        self.resizable(False, False)
        self.dark = dark
        self.result = None
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        tk.Label(self, text="Select syntax language:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=15, pady=(12, 6), anchor="w")
        list_frame = tk.Frame(self, bg=c["bg"])
        list_frame.pack(padx=15, pady=4, fill="both", expand=True)
        self.lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Segoe UI", 9), activestyle="none", height=15,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=self.lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.pack(side="right", fill="y")
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        self.items = ["Auto (by file extension)"] + POPULAR_LEXERS
        cur = current_name or ""
        if cur and cur not in self.items:
            self.items.append(cur)
        for item in self.items:
            self.lb.insert(tk.END, item)
        if not cur:
            self.lb.selection_set(0)
            self.lb.see(0)
        else:
            try:
                idx = self.items.index(cur)
                self.lb.selection_set(idx)
                self.lb.see(idx)
            except ValueError:
                self.lb.selection_set(0)
                
        self.lb.bind("<Double-Button-1>", lambda e: self._ok())
        self.lb.bind("<Return>", lambda e: self._ok())
        
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(12, 15), padx=15, fill="x")
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)
        
        def get_c():
            return DARK if self.dark else LIGHT
            
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(12, 15), padx=15, fill="x")
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)
        def get_c(): return DARK if self.dark else LIGHT
        btn_ok, _ = create_flat_button(btns, "OK", self._ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(btns, "Cancel", self._cancel, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        
        self.bind("<Escape>", lambda e: self._cancel())
        self.update_idletasks()
        w, h = 500, self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
        
    def _ok(self):
        sel = self.lb.curselection()
        if not sel:
            self.result = ""
        else:
            idx = sel[0]
            if idx == 0:
                self.result = ""
            else:
                self.result = self.items[idx]
        self.destroy()
        
    def _cancel(self):
        self.result = None
        self.destroy()
class RecentFilesDialog(tk.Toplevel):
    def __init__(self, parent, paths, dark=False, on_clear=None):
        super().__init__(parent)
        self.title("Recent Files")
        self.transient(parent)
        self.resizable(False, False)
        self.dark = dark
        self.result = None
        self.paths = list(paths)
        self.on_clear = on_clear
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        
        tk.Label(self, text="Double-click a file to open:",
                 bg=c["bg"], fg=c["fg"],
                 font=("Segoe UI", 9)).pack(padx=15, pady=(12, 6), anchor="w")
                 
        list_frame = tk.Frame(self, bg=c["bg"])
        list_frame.pack(padx=15, pady=4, fill="both", expand=True)
        
        self.lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Segoe UI", 9), activestyle="none", height=15,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=self.lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.pack(side="right", fill="y")
        
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        
        self._populate()
        self.lb.bind("<Double-Button-1>", lambda e: self._open_selected())
        self.lb.bind("<Return>", lambda e: self._open_selected())
        self.lb.bind("<Delete>", lambda e: self._remove_selected())
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(padx=15, pady=(8, 15), fill="x")
        for i in range(4):
            btns.grid_columnconfigure(i, weight=1)
        def get_c():
            return DARK if self.dark else LIGHT
        def clear_all():
            if self.on_clear:
                self.on_clear()
            self.paths = []
            self._populate()
        btn_open, _ = create_flat_button(btns, "Open", self._open_selected, get_c)
        btn_open.grid(row=0, column=0, sticky="ew", padx=3)
        btn_remove, _ = create_flat_button(btns, "Remove", self._remove_selected, get_c)
        btn_remove.grid(row=0, column=1, sticky="ew", padx=3)
        btn_clear, _ = create_flat_button(btns, "Clear All", clear_all, get_c)
        btn_clear.grid(row=0, column=2, sticky="ew", padx=3)
        btn_close, _ = create_flat_button(btns, "Close", self.destroy, get_c)
        btn_close.grid(row=0, column=3, sticky="ew", padx=3)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = 700, self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
        
    def _populate(self):
        self.lb.delete(0, tk.END)
        for p in self.paths:
            exists = os.path.exists(p)
            self.lb.insert(tk.END, p if exists else f"[missing]  {p}")
            if not exists:
                try:
                    self.lb.itemconfig(tk.END, foreground="#888888")
                except tk.TclError:
                    pass
                    
    def _open_selected(self):
        sel = self.lb.curselection()
        if not sel: return
        idx = sel[0]
        if idx >= len(self.paths): return
        path = self.paths[idx]
        if not os.path.exists(path):
            ModernMessageBox(self, "Recent Files", f"File no longer exists:\n{path}", dark=self.dark)
            return
        self.result = path
        self.destroy()
        
    def _remove_selected(self):
        sel = self.lb.curselection()
        if not sel: return
        idx = sel[0]
        if idx >= len(self.paths): return
        del self.paths[idx]
        self._populate()
class CustomMenu(tk.Toplevel):
    def __init__(self, master, items, dark=False, x=None, y=None, owner=None):
        super().__init__(master)
        self.overrideredirect(True)
        self.dark = dark
        self.owner = owner
        self.state_items = []
        self.disabled_widgets = set()
        c = DARK if dark else LIGHT
        self.configure(bg=c["border"])
        try:
            self.attributes("-topmost", master.attributes("-topmost"))
        except tk.TclError:
            pass
        self.container = tk.Frame(self, bg=c["menu_bg"])
        self.container.pack(fill="both", expand=True, padx=1, pady=1)
        self._after_id = None
        self.bind("<FocusOut>", self._on_focus_out)
        for item in items:
            if item is None:
                tk.Frame(self.container, bg=c["border"], height=1).pack(fill="x", padx=4, pady=3)
                continue
            disabled_getter = None
            is_state = False
            state_getter = None
            if len(item) == 5:
                label, accel, cmd, state_getter, disabled_getter = item
                is_state = (state_getter is not None)
            elif len(item) == 4:
                label, accel, cmd, state_getter = item
                is_state = True
                disabled_getter = None
            elif len(item) == 3:
                label, accel, cmd = item
                is_state = False
                state_getter = None
                disabled_getter = None
            else:
                continue
            row = tk.Frame(self.container, bg=c["menu_bg"], cursor="hand2")
            row.pack(fill="x")
            checked = False
            if is_state:
                checked = state_getter()
            box = None
            if is_state:
                scale = get_dpi_scale(self.winfo_toplevel())
                box_sz = round(14 * scale)
                box = tk.Canvas(row, width=box_sz, height=box_sz, bg=c["menu_bg"],
                                highlightthickness=0, cursor="hand2")
                box.pack(side="left", padx=(10, 0), pady=4)
                draw_modern_checkbox(box, checked, c, c["menu_bg"])
                lbl = tk.Label(row, text=label, bg=c["menu_bg"], fg=c["menu_fg"],
                               font=("Segoe UI", 9), anchor="w", padx=6, pady=4)
                lbl.pack(side="left")
                self.state_items.append((box, state_getter, disabled_getter))
            else:
                box = None
                lbl = tk.Label(row, text=label, bg=c["menu_bg"], fg=c["menu_fg"],
                               font=("Segoe UI", 9), anchor="w", padx=6, pady=4)
                lbl.pack(side="left", padx=(30, 0))
            acc = tk.Label(row, text=accel, bg=c["menu_bg"], fg=c["menu_fg"],
                           font=("Segoe UI", 8), anchor="e", padx=10, pady=4)
            acc.pack(side="right")
            is_disabled = False
            if disabled_getter is not None:
                is_disabled = bool(disabled_getter())
            if is_disabled:
                lbl.configure(fg="#888888")
                acc.configure(fg="#888888")
                row.configure(cursor="arrow")
                self.disabled_widgets.add(row)
            else:
                row.configure(cursor="hand2")
            def on_enter(e, r=row, l=lbl, a=acc, b=box, getter=state_getter, dis_get=disabled_getter):
                cc = DARK if self.dark else LIGHT
                dis = bool(dis_get()) if dis_get else False
                if dis:
                    return
                r.configure(bg=cc["active_bg"])
                l.configure(bg=cc["active_bg"], fg=cc["active_fg"])
                a.configure(bg=cc["active_bg"], fg=cc["active_fg"])
                if b and getter:
                    draw_modern_checkbox(b, getter(), cc, cc["active_bg"])
            def on_leave(e, r=row, l=lbl, a=acc, b=box, getter=state_getter, dis_get=disabled_getter):
                cc = DARK if self.dark else LIGHT
                dis = bool(dis_get()) if dis_get else False
                if dis:
                    return
                r.configure(bg=cc["menu_bg"])
                l.configure(bg=cc["menu_bg"], fg=cc["menu_fg"])
                a.configure(bg=cc["menu_bg"], fg=cc["menu_fg"])
                if b and getter:
                    draw_modern_checkbox(b, getter(), cc, cc["menu_bg"])
            def on_click(e, cb=cmd, dis_get=disabled_getter):
                dis = bool(dis_get()) if dis_get else False
                if dis:
                    return
                self.destroy()
                cb()
            widgets = [row, lbl, acc] + ([box] if box else [])
            for w in widgets:
                w.bind("<Enter>", on_enter)
                w.bind("<Leave>", on_leave)
                w.bind("<Button-1>", on_click)
        if x is not None and y is not None:
            self.geometry(f"+{x}+{y}")
    def refresh_states(self):
        if not self.winfo_exists():
            return
        cc = DARK if self.dark else LIGHT
        for box, getter, dis_getter in self.state_items:
            bg = box.cget("bg")
            draw_modern_checkbox(box, getter(), cc, bg)
    def destroy(self):
        if self.owner is not None and getattr(self.owner, "active_menu", None) is self:
            self.owner.active_menu = None
            self.owner.current_menu_btn = None
            try:
                self.owner._highlight_btn(None)
            except Exception:
                pass
        super().destroy()
    def _on_focus_out(self, event):
        if not self.winfo_exists():
            return
        try:
            mx, my = self.winfo_pointerxy()
            x1, y1 = self.winfo_rootx(), self.winfo_rooty()
            if x1 <= mx <= x1 + self.winfo_width() and y1 <= my <= y1 + self.winfo_height():
                return
        except tk.TclError:
            return
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(250, self._safe_close)
    def _safe_close(self):
        if not self.winfo_exists():
            return
        try:
            mx, my = self.winfo_pointerxy()
            x1, y1 = self.winfo_rootx(), self.winfo_rooty()
            if not (x1 <= mx <= x1 + self.winfo_width() and y1 <= my <= y1 + self.winfo_height()):
                self.destroy()
        except tk.TclError:
            try:
                self.destroy()
            except Exception:
                pass
class ModernFindDialog(tk.Toplevel):
    def __init__(self, master, text_widget, dark=False, clear_hit_callback=None):
        super().__init__(master)
        self.text = text_widget
        self.master_ref = master
        self.clear_hit_callback = clear_hit_callback
        self.title("Find & Replace")
        self.transient(master)
        self.resizable(False, False)
        self.dark = dark
        self._core = get_core()
        self.flat_buttons = []
        self._match_list = []
        self._match_idx = -1
        self.use_regex = tk.BooleanVar(value=False)
        self.match_case = tk.BooleanVar(value=False)
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        self._build_ui()
        try:
            sel = self.text.get("sel.first", "sel.last")
            if sel and "\n" not in sel:
                self.find_var.set(sel)
                self.find_entry.select_range(0, tk.END)
        except tk.TclError:
            pass
        self.find_entry.focus_set()
        self.bind("<Escape>", lambda e: self._on_close())
        self.bind("<Return>", lambda e: self.find_next())
        self.repl_entry.bind("<Return>", lambda e: self.replace())
        cb = lambda *a: self._rebuild_match_list()
        self.find_var.trace_add("write", cb)
        self.match_case.trace_add("write", cb)
        self.use_regex.trace_add("write", cb)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._rebuild_match_list()
        set_win_title_theme(self, self.dark)
    def _get_cur_color(self):
        return DARK if self.dark else LIGHT
    def update_theme(self, dark):
        self.dark = dark
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        def refresh(w):
            try:
                cls = w.winfo_class()
                if cls == "Frame":
                    w.configure(bg=c["bg"])
                    for child in w.winfo_children():
                        refresh(child)
                elif cls == "Label":
                    w.configure(bg=c["bg"], fg=c["fg"])
                elif cls == "Entry":
                    w.configure(bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                highlightbackground=c["entry_border"], highlightcolor=c["active_bg"])
                if hasattr(self, "chk_case"):
                    self.chk_case.update_theme(dark)
                if hasattr(self, "chk_regex"):
                    self.chk_regex.update_theme(dark)
            except tk.TclError:
                pass
        for child in self.winfo_children():
            refresh(child)
        for _, fn in self.flat_buttons:
            fn()
        set_win_title_theme(self, dark)
    def _on_close(self):
        if self.clear_hit_callback:
            self.clear_hit_callback()
        self.destroy()
    def _build_ui(self):
        c = self._get_cur_color()
        self.grid_columnconfigure(1, weight=1)
        pad_x, pad_y = 12, 6
        tk.Label(self, text="Find:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).grid(
            row=0, column=0, sticky="e", padx=(pad_x, 6), pady=(pad_y*2, pad_y))
        self.find_var = tk.StringVar()
        self.find_entry = tk.Entry(self, textvariable=self.find_var, width=32,
                                   bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                   relief="flat", highlightthickness=1,
                                   highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                                   font=("Segoe UI", 9))
        self.find_entry.grid(row=0, column=1, sticky="we", padx=(0, pad_x), pady=(pad_y*2, pad_y), ipady=3)
        tk.Label(self, text="Replace:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).grid(
            row=1, column=0, sticky="e", padx=(pad_x, 6), pady=pad_y)
        self.repl_var = tk.StringVar()
        self.repl_entry = tk.Entry(self, textvariable=self.repl_var, width=32,
                                   bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                   relief="flat", highlightthickness=1,
                                   highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                                   font=("Segoe UI", 9))
        self.repl_entry.grid(row=1, column=1, sticky="we", padx=(0, pad_x), pady=pad_y, ipady=3)
        chk_frame = tk.Frame(self, bg=c["bg"])
        chk_frame.grid(row=2, column=1, sticky="we", padx=(0, pad_x), pady=(pad_y, pad_y*2))
        self.chk_case = ModernCheckbox(chk_frame, "Match case", self.match_case, dark=self.dark)
        self.chk_case.pack(side="left", padx=(0, 15))
        self.chk_regex = ModernCheckbox(chk_frame, "Regex", self.use_regex, dark=self.dark)
        self.chk_regex.pack(side="left")
        self.match_count_lbl = tk.Label(chk_frame, text="", bg=c["bg"],
                                        fg=c["status_fg"], font=("Segoe UI", 9))
        self.match_count_lbl.pack(side="right", padx=(15, 0))
        btns = tk.Frame(self, bg=c["bg"])
        btns.grid(row=3, column=0, columnspan=2, sticky="ew", padx=(pad_x, pad_x), pady=(0, pad_y*2))
        
        def get_c():
            return self._get_cur_color()
            
        for idx, (label, cb) in enumerate([
            ("Find Previous", self.find_previous),
            ("Find Next", self.find_next),
            ("Replace", self.replace),
            ("Replace All", self.replace_all),
            ("Close", self._on_close),
        ]):
            btn, fn = create_flat_button(btns, label, cb, get_c)
            btn.pack(side="left", fill="x", expand=True, padx=3)
            self.flat_buttons.append((btn, fn))
        self.update_idletasks()
        w = 600
        h = self.winfo_height()
        x = self.master_ref.winfo_rootx() + self.master_ref.winfo_width() - w - 40
        y = self.master_ref.winfo_rooty() + 60

        if x < 0:
            x = self.master_ref.winfo_rootx() + (self.master_ref.winfo_width() - w) // 2
            
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
    def _compile(self, needle, use_re, match_case):
        flags = 0
        if not match_case:
            flags |= re.IGNORECASE
        return re.compile(needle if use_re else re.escape(needle), flags=flags)
    def _rebuild_match_list(self):
        needle = self.find_var.get()
        self.text.tag_remove("search_hit_under", "1.0", tk.END)
        self.text.tag_remove("search_hit_current", "1.0", tk.END)
        self._match_list.clear()
        self._match_idx = -1
        if not needle.strip():
            self._update_match_count()
            return
        full_text = self.text.get("1.0", "end-1c")
        if self._core is not None:
            try:
                ranges = self._core.find_all(full_text, needle,
                                             self.use_regex.get(), self.match_case.get())
                if ranges is not None:
                    for s, e in ranges:
                        self._match_list.append((f"1.0+{s}c", f"1.0+{e}c"))
                        self.text.tag_add("search_hit_under", f"1.0+{s}c", f"1.0+{e}c")
                    self._update_match_count()
                    return
            except Exception:
                pass
        try:
            pat = self._compile(needle, self.use_regex.get(), self.match_case.get())
            matches = list(pat.finditer(full_text))
        except re.error:
            self._update_match_count()
            return
        for m in matches:
            s = f"1.0+{m.start()}c"
            e = f"1.0+{m.end()}c"
            self._match_list.append((s, e))
            self.text.tag_add("search_hit_under", s, e)
        self._update_match_count()

    def _update_match_count(self):
        if not hasattr(self, "match_count_lbl"):
            return
        try:
            if not self.find_var.get().strip():
                self.match_count_lbl.config(text="")
            elif self._match_list:
                self.match_count_lbl.config(text=f"{len(self._match_list)} matches")
            else:
                self.match_count_lbl.config(text="Not found")
        except tk.TclError:
            pass
    def _try_compile_pattern(self):
        needle = self.find_var.get()
        try:
            return self._compile(needle, self.use_regex.get(), self.match_case.get())
        except re.error as e:
            ModernMessageBox(self, "Regex Error", f"Regular expression error:\n{e}", dark=self.dark)
            return None
    def _select_match(self, idx):
        pos, end_idx = self._match_list[idx]
        self._match_idx = idx
        self.text.tag_remove("search_hit_current", "1.0", tk.END)
        self.text.tag_add("search_hit_current", pos, end_idx)
        self.text.tag_remove("sel", "1.0", tk.END)
        self.text.tag_add("sel", pos, end_idx)
        self.text.mark_set(tk.INSERT, pos)
        self.text.see(pos)
    def find_next(self, event=None):
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx + 1) % len(self._match_list))
        return "break"
    def find_previous(self, event=None):
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx - 1) % len(self._match_list))
        return "break"
    def replace(self, event=None):
        if str(self.text.cget("state")) == "disabled":
            return "break"
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        needle = self.find_var.get()
        repl_raw = self.repl_var.get()
        if not needle or not self._match_list:
            return "break"
        if not self.text.tag_ranges("sel"):
            self.find_next()
            return "break"
        first = self.text.index("sel.first")
        last = self.text.index("sel.last")
        sel_txt = self.text.get(first, last)
        try:
            if self.use_regex.get():
                new_text = pat.sub(repl_raw, sel_txt, count=1)
            else:
                new_text = repl_raw
        except re.error as e:
            ModernMessageBox(self, "Replace Error", f"Replace error:\n{e}", dark=self.dark)
            return "break"
        self.text.delete(first, last)
        if new_text:
            self.text.insert(first, new_text)
        self._rebuild_match_list()
        self.find_next()
        return "break"
    def replace_all(self, event=None):
        if str(self.text.cget("state")) == "disabled":
            return "break"
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        needle = self.find_var.get()
        repl_raw = self.repl_var.get()
        if not needle:
            return "break"
        full_text = self.text.get("1.0", "end-1c")
        try:
            new_text, count = pat.subn(repl_raw, full_text)
        except re.error as e:
            ModernMessageBox(self, "Replace Error", f"Replace error:\n{e}", dark=self.dark)
            return "break"
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", new_text)
        self._rebuild_match_list()
        ModernMessageBox(self, "Replace", f"Replaced {count} occurrences.", dark=self.dark)
        return "break"
class FileDiffDialog(tk.Toplevel):
    def __init__(self, parent, core=None, dark=False):
        super().__init__(parent)
        self.core = core
        self.title("File Compare (Diff)")
        self.geometry("1100x650")
        self.dark = dark
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        self.file1_lines = []
        self.file2_lines = []
        self.bg_del = "#662222" if dark else "#ffdddd"
        self.bg_add = "#225522" if dark else "#ddffdd"
        
        top_frame = tk.Frame(self, bg=c["bg"])
        top_frame.pack(fill="x", padx=8, pady=6)
        
        def get_c(): return DARK if self.dark else LIGHT
        
        btn_a, _ = create_flat_button(top_frame, "Open File A", self.load_file_a, get_c)
        btn_a.pack(side="left", padx=4)
        btn_b, _ = create_flat_button(top_frame, "Open File B", self.load_file_b, get_c)
        btn_b.pack(side="left", padx=4)
        btn_cmp, _ = create_flat_button(top_frame, "Compare", self.do_diff, get_c)
        btn_cmp.pack(side="left", padx=4)
        
        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill="both", expand=True, padx=8, pady=8)
        frame_a = tk.Frame(paned, bg=c["bg"])
        self.txt_a = tk.Text(frame_a, wrap="none", font=("Consolas", 10), bg=c["bg"], fg=c["fg"], relief="flat", highlightthickness=0)
        
        def on_scroll_a(first, last):
            self.sb_a.set(first, last)
            if not getattr(self.sb_b, "is_dragging", False):
                self.txt_b.yview_moveto(first)
                self.sb_b.set(*self.txt_b.yview())
                
        self.sb_a = ModernScrollbar(frame_a, orient=tk.VERTICAL, command=self.txt_a.yview)
        self.sb_a.update_theme(c["bg"], c["border"], c["active_bg"])
        self.sb_a.pack(side="right", fill="y")
        self.txt_a.configure(yscrollcommand=on_scroll_a)
        self.txt_a.pack(fill="both", expand=True)
        paned.add(frame_a, weight=1)
        frame_b = tk.Frame(paned, bg=c["bg"])
        self.txt_b = tk.Text(frame_b, wrap="none", font=("Consolas", 10), bg=c["bg"], fg=c["fg"], relief="flat", highlightthickness=0)
        
        def on_scroll_b(first, last):
            self.sb_b.set(first, last)
            if not getattr(self.sb_a, "is_dragging", False):
                self.txt_a.yview_moveto(first)
                self.sb_a.set(*self.txt_a.yview())
                
        self.sb_b = ModernScrollbar(frame_b, orient=tk.VERTICAL, command=self.txt_b.yview)
        self.sb_b.update_theme(c["bg"], c["border"], c["active_bg"])
        self.sb_b.pack(side="right", fill="y")
        self.txt_b.configure(yscrollcommand=on_scroll_b)
        self.txt_b.pack(fill="both", expand=True)
        paned.add(frame_b, weight=1)
        
        self.txt_a.tag_configure("del_line", background=self.bg_del)
        self.txt_b.tag_configure("add_line", background=self.bg_add)
        
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        
    def load_file_a(self):
        path = filedialog.askopenfilename(title="Select File A", filetypes=FILE_TYPES)
        if not path: return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                self.file1_lines = f.read().splitlines()
        except Exception as e:
            ModernMessageBox(self, "Error", str(e), dark=self.dark)
            return
        self.txt_a.delete("1.0", tk.END)
        self.txt_a.insert(tk.END, "\n".join(self.file1_lines))
        
    def load_file_b(self):
        path = filedialog.askopenfilename(title="Select File B", filetypes=FILE_TYPES)
        if not path: return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                self.file2_lines = f.read().splitlines()
        except Exception as e:
            ModernMessageBox(self, "Error", str(e), dark=self.dark)
            return
        self.txt_b.delete("1.0", tk.END)
        self.txt_b.insert(tk.END, "\n".join(self.file2_lines))
        
    def do_diff(self):
        self.txt_a.delete("1.0", tk.END)
        self.txt_b.delete("1.0", tk.END)
        text_a = "\n".join(self.file1_lines)
        text_b = "\n".join(self.file2_lines)
        
        diff_str = None
        if self.core:
            try:
                diff_str = self.core.diff_text(text_a, text_b)
            except Exception:
                pass
                
        if diff_str is None:
            differ = difflib.Differ()
            diff_str = "\n".join(differ.compare(self.file1_lines, self.file2_lines))
        for line in diff_str.splitlines():
            prefix = line[:2]
            content = line[2:]
            if prefix == "- ":
                self.txt_a.insert(tk.END, content + "\n", "del_line")
                self.txt_b.insert(tk.END, "\n")
            elif prefix == "+ ":
                self.txt_a.insert(tk.END, "\n")
                self.txt_b.insert(tk.END, content + "\n", "add_line")
            elif prefix == "  ":
                self.txt_a.insert(tk.END, content + "\n")
                self.txt_b.insert(tk.END, content + "\n")
class Notepad:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.cfg = load_config()
        self.root.geometry(self.cfg["window_geometry"])
        self.root.columnconfigure(0, weight=1)
        self.root.minsize(420, 300)
        self.filename = None
        self.modified = False
        self.wrap_on = self.cfg["wrap_on"]
        self.dark_on = self.cfg["dark_on"]
        self.auto_theme = self.cfg["auto_theme"]
        self.topmost = self.cfg["topmost"]
        self.show_linenumber = self.cfg["show_linenumber"]
        self.highlight_caret_line = self.cfg["highlight_caret_line"]
        self.show_modified_markers = self.cfg["show_modified_markers"]
        self.show_whitespace = self.cfg.get("show_whitespace", False)
        self.auto_indent = self.cfg.get("auto_indent", False)
        self.modified_lines = set()
        self.font_family = self.cfg["font_family"]
        self.font_size = self.cfg["font_size"]
        self.line_ending = "LF"
        self.read_only_mode = False
        self._suppress_modified = False
        self.find_dialog = None
        self.active_menu = None
        self.current_menu_btn = None
        self._theme_check_id = None
        self._app_running = True
        self.file_encoding = "utf-8"
        self.file_encoding_display = "UTF-8"
        self.syntax_cpp = self.cfg.get("cpp_syntax", False)
        self.gplusplus_path = self.cfg.get("gplusplus_path", "g++")
        try:
            tw = int(self.cfg.get("tab_width", 4))
        except (TypeError, ValueError):
            tw = 4
        if not (1 <= tw <= 10):
            tw = 4
        self.indent_size = tw
        self.syntax_enabled = bool(self.cfg.get("syntax_enabled", True))
        self.max_highlight_size = int(self.cfg.get("max_highlight_size", 200 * 1024))
        self._current_language = ""
        self._lexer_cache = {}
        self._forced_lexer_name = None
        self.auto_indent_off_by_user = self.cfg.get("auto_indent_off_by_user", False)
        self._cached_total_chars = 0
        self.word_highlight = bool(self.cfg.get("word_highlight", True))
        self._recount_id = None
        self._syntax_delay_id = None
        self._core_warned = False
        self.core = get_core()
        self.tabs = []
        self.root.rowconfigure(1, weight=1)
        self.root.rowconfigure(2, weight=0)
        self.root.rowconfigure(3, weight=0)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        self._build_menubar()
        self._build_output()
        self._build_status()
        self.apply_theme()
        self._bind_events()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.add_new_tab()
        self.root.after(50, self._sync_scrollbars)
        self._check_theme()
        if self.core is None and not self._core_warned:
            self._core_warned = True
            self.root.after(500, self._warn_missing_core)
    def _set_read_only(self, readonly):
        self.read_only_mode = bool(readonly)
        if self.read_only_mode:
            self.text.tag_remove("ws_space", "1.0", tk.END)
            self.text.tag_remove("ws_tab", "1.0", tk.END)
            self.text.tag_remove("ws_newline", "1.0", tk.END)
            self.text.configure(state="disabled", undo=False, cursor="arrow")
            self.line_numbers.grid_remove()
        else:
            self.text.configure(state="normal", undo=True, cursor="xterm")
            if self.show_linenumber:
                self.line_numbers.grid(row=0, column=0, sticky="ns")
        self._update_title()
        self._update_status()
    def _clear_search_hit(self):
        self.text.tag_remove("search_hit_under", "1.0", tk.END)
        self.text.tag_remove("search_hit_current", "1.0", tk.END)
        self.text.tag_remove("word_highlight", "1.0", tk.END)
        self._update_caret_line()
    def _dump_and_save_cfg(self):
        try:
            win_state = self.root.state()
        except tk.TclError:
            win_state = "normal"
        if win_state in ("zoomed", "iconified"):
            geo_val = self.cfg.get("window_geometry", "920x660")
        else:
            geo_val = self.root.geometry()
        save_config({
            "dark_on": self.dark_on, "auto_theme": self.auto_theme, "wrap_on": self.wrap_on,
            "topmost": self.topmost, "show_linenumber": self.show_linenumber,
            "highlight_caret_line": self.highlight_caret_line,
            "show_modified_markers": self.show_modified_markers,
            "show_whitespace": self.show_whitespace,
            "font_family": self.font_family, "font_size": self.font_size,
            "window_geometry": geo_val,
            "syntax_enabled": self.syntax_enabled,
            "max_highlight_size": self.max_highlight_size,
            "auto_indent": self.auto_indent,
            "auto_indent_off_by_user": self.auto_indent_off_by_user,
            "gplusplus_path": self.gplusplus_path,
            "tab_width": self.indent_size,
            "word_highlight": self.word_highlight,
            "recent_files": self.cfg.get("recent_files", []),
        })
    def _warn_missing_core(self):
        ModernMessageBox(
            self.root,
            "Performance Warning",
            "C++ native core (notepad_core.dll) was not found.\n\n"
            "The editor has automatically fallen back to pure Python mode. "
            "Operations like line numbering, syntax highlighting, and file comparison "
            "may be slower when opening very large files.\n\n"
            "For the best performance, please ensure a C++ compiler (e.g., g++ or MSVC) "
            "is installed, then restart the application to compile the core automatically.",
            dark=self.dark_on
        )
    def _check_theme(self):
        if not self._app_running or not self.root.winfo_exists():
            return
        if self.auto_theme:
            dark = get_system_dark_mode()
            if dark != self.dark_on:
                self.dark_on = dark
                self.apply_theme()
                if self.find_dialog and self.find_dialog.winfo_exists():
                    self.find_dialog.update_theme(self.dark_on)
                self._update_caret_line()
                self._dump_and_save_cfg()
        if self._app_running and self.root.winfo_exists():
            self._theme_check_id = self.root.after(2000, self._check_theme)
    def toggle_theme(self):
        self.dark_on = not self.dark_on
        self.auto_theme = False
        self.apply_theme()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.update_theme(self.dark_on)
        self._update_caret_line()
        self._dump_and_save_cfg()
    def toggle_auto_theme(self):
        self.auto_theme = not self.auto_theme
        if self.auto_theme:
            dark = get_system_dark_mode()
            if dark != self.dark_on:
                self.dark_on = dark
                self.apply_theme()
                if self.find_dialog and self.find_dialog.winfo_exists():
                    self.find_dialog.update_theme(self.dark_on)
                self._update_caret_line()
        self._dump_and_save_cfg()
        if self.active_menu:
            self.active_menu.refresh_states()
    def toggle_topmost(self, event=None):
        self.topmost = not self.topmost
        try:
            self.root.attributes('-topmost', self.topmost)
        except tk.TclError:
            pass
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_linenumber(self):
        self.show_linenumber = not self.show_linenumber
        if self.show_linenumber and not self.read_only_mode:
            self.line_numbers.grid(row=0, column=0, sticky="ns")
        else:
            self.line_numbers.grid_remove()
        self._update_line_numbers()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_highlight_caret_line(self):
        self.highlight_caret_line = not self.highlight_caret_line
        self._update_caret_line()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_modified_markers(self):
        self.show_modified_markers = not self.show_modified_markers
        self._update_line_numbers()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_whitespace(self):
        self.show_whitespace = not self.show_whitespace
        self._update_whitespace_tags()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_word_highlight(self):
        self.word_highlight = not self.word_highlight
        if not self.word_highlight:
            self.text.tag_remove("word_highlight", "1.0", tk.END)
        else:
            self._update_word_highlight()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def _update_whitespace_tags(self):
        self.text.tag_remove("ws_space", "1.0", tk.END)
        self.text.tag_remove("ws_tab", "1.0", tk.END)
        self.text.tag_remove("ws_newline", "1.0", tk.END)
        if not self.show_whitespace or self.read_only_mode:
            return
        content = self.text.get("1.0", "end-1c")
        if len(content) > 500000:
            return
        for m in re.finditer(r' ', content):
            self.text.tag_add("ws_space", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(r'\t', content):
            self.text.tag_add("ws_tab", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(r'\n', content):
            self.text.tag_add("ws_newline", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
    def _update_caret_line(self, event=None):
        self.text.tag_remove("caretline", "1.0", tk.END)
        if not self.highlight_caret_line:
            return
        c = DARK if self.dark_on else LIGHT
        self.text.tag_configure("caretline", background=c["caret_line"])
        line = self.text.index(tk.INSERT).split(".")[0]
        self.text.tag_add("caretline", f"{line}.0", f"{line}.end")
    def _on_tab_motion(self, event):
        if event.widget != self.notebook:
            return
        try:
            idx = self.notebook.index(f"@{event.x},{event.y}")
            if idx >= 0:
                bbox = self.notebook.bbox(idx)
                if bbox:
                    x, y, w, h = bbox
                    if event.x >= x + w - 20:
                        if self.notebook.cget("cursor") != "hand2":
                            self.notebook.configure(cursor="hand2")
                    else:
                        if self.notebook.cget("cursor") != "":
                            self.notebook.configure(cursor="")
            else:
                if self.notebook.cget("cursor") != "":
                    self.notebook.configure(cursor="")
        except Exception:
            pass

    def _on_tab_leave(self, event):
        self.notebook.configure(cursor="")
    def _update_word_highlight(self, event=None):
        self.text.tag_remove("word_highlight", "1.0", tk.END)
        if not self.word_highlight:
            return
        try:
            sel = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            return
        if not sel or "\n" in sel or len(sel) > 64:
            return
        if not re.match(r'^\w+$', sel):
            return
        content = self.text.get("1.0", "end-1c")
        if len(content) > 200000:
            return
        if self.core:
            try:
                ranges = self.core.find_word(content, sel)
                for s, e in ranges:
                    self.text.tag_add("word_highlight", f"1.0+{s}c", f"1.0+{e}c")
                return
            except Exception:
                pass
        try:
            pat = re.compile(r'\b' + re.escape(sel) + r'\b')
        except re.error:
            return
        for m in pat.finditer(content):
            self.text.tag_add("word_highlight", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
    def _on_text_modified(self, event):
        if self._suppress_modified or self.read_only_mode:
            self.text.edit_modified(False)
            return "break"
        self.modified_lines.add(int(self.text.index(tk.INSERT).split(".")[0]))
        self.text.edit_modified(False)
        self.text.tag_remove("word_highlight", "1.0", tk.END)
        self._set_modified(True)
        self._update_line_numbers()
        self._schedule_recount()
        if self.show_whitespace:
            if getattr(self, "_ws_rebuild_id", None):
                try:
                    self.root.after_cancel(self._ws_rebuild_id)
                except Exception:
                    pass
            self._ws_rebuild_id = self.root.after(500, self._update_whitespace_tags)
        if self.find_dialog and self.find_dialog.winfo_exists():
            if getattr(self, "_find_rebuild_id", None):
                try:
                    self.root.after_cancel(self._find_rebuild_id)
                except Exception:
                    pass
            self._find_rebuild_id = self.root.after(300, self.find_dialog._rebuild_match_list)
    def _clear_modified_markers(self):
        self.modified_lines.clear()
        self._update_line_numbers()
    def _build_menubar(self):
        self.menubar = tk.Frame(self.root)
        self.menubar.grid(row=0, column=0, sticky="ew")
        self.menu_btns = {}
        for name in ("File", "Edit", "Format", "Tools", "View"):
            btn = tk.Label(self.menubar, text=name, font=("Segoe UI", 9), padx=10, pady=5, cursor="hand2")
            btn.pack(side="left")
            btn.bind("<Button-1>", lambda e, n=name: self._show_menu(n))
            btn.bind("<Enter>", lambda e, n=name: self._on_hover(n))
            self.menu_btns[name] = btn
        self.root.bind_all("<Button-1>", self._close_menus, add="+")
    def _on_hover(self, name):
        if self.active_menu and self.current_menu_btn != name:
            self._show_menu(name)
    def _close_menus(self, event=None):
        if event and self.active_menu:
            if str(event.widget).startswith(str(self.active_menu)):
                return
            if event.widget in self.menu_btns.values():
                return
        if self.active_menu:
            self.active_menu.destroy()
    def _highlight_btn(self, name):
        c = DARK if self.dark_on else LIGHT
        for n, btn in self.menu_btns.items():
            try:
                btn.configure(bg=c["active_bg"] if n == name else c["bg"], fg=c["active_fg"] if n == name else c["fg"])
            except tk.TclError:
                pass
    def _show_menu(self, name):
        if self.active_menu is not None and self.current_menu_btn == name:
            self.active_menu.destroy()
            return
        if self.active_menu:
            self.active_menu.destroy()
        items = self._get_menu_items(name)
        if not items:
            return
        self._highlight_btn(name)
        btn = self.menu_btns[name]
        x = btn.winfo_rootx()
        y = btn.winfo_rooty() + btn.winfo_height()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = min(x, max(0, sw - 1000))
        y = min(y, max(0, sh - 400))
        self.active_menu = CustomMenu(self.root, items, dark=self.dark_on, x=x, y=y, owner=self)
        self.current_menu_btn = name
    def _on_tab_click(self, event):
        if event.widget != self.notebook:
            return
        try:
            idx = self.notebook.index(f"@{event.x},{event.y}")
            if idx < 0:
                return
            if idx != self.notebook.index(self.notebook.select()):
                return
                
            bbox = self.notebook.bbox(idx)
            if bbox:
                x, y, w, h = bbox
                if event.x >= x + w - 22:
                    self.close_tab()
                    return "break"
        except Exception:
            pass
    def _update_tab_label(self, idx):
        if 0 <= idx < len(self.tabs):
            tab = self.tabs[idx]
            name = os.path.basename(tab["filename"]) if tab["filename"] else "Untitled"
            mark = " *" if tab["modified"] else ""
            self.notebook.tab(idx, text=f"{name}{mark}   ✕")
    def _get_context_menu_items(self):
        has_selection = bool(self.text.tag_ranges("sel"))
        if self.read_only_mode:
            return [
                ("Copy", "Ctrl+C", lambda: self.text.event_generate("<<Copy>>"), None, lambda: not has_selection),
                None,
                ("Select All", "Ctrl+A", self.select_all),
                ("Search in Bing", "Ctrl+Shift+B", self.search_in_bing),
                None,
                ("Export HTML...", "Ctrl+Shift+E", self.export_html),
            ]
        return [
            ("Undo", "Ctrl+Z", lambda: self.text.event_generate("<<Undo>>")),
            ("Redo", "Ctrl+Y", lambda: self.text.event_generate("<<Redo>>")),
            None,
            ("Cut", "Ctrl+X", lambda: self.text.event_generate("<<Cut>>"), None, lambda: not has_selection),
            ("Copy", "Ctrl+C", lambda: self.text.event_generate("<<Copy>>"), None, lambda: not has_selection),
            ("Paste", "Ctrl+V", lambda: self.text.event_generate("<<Paste>>")),
            ("Delete", "Del", self.delete_selection, None, lambda: not has_selection),
            None,
            ("Search in Bing", "Ctrl+Shift+B", self.search_in_bing),
            None,
            ("Add Line Numbers", "", self.add_line_numbers),
            ("Remove Line Numbers", "", self.remove_line_numbers),
            ("UPPERCASE", "", self.case_upper),
            ("lowercase", "", self.case_lower),
            ("Capitalize Lines", "", self.case_capitalize),
            ("Title Case", "", self.case_title),
            None,
            ("Delete Line", "Ctrl+Shift+K", self.delete_current_line),
            ("Copy Line", "Ctrl+Shift+C", self.copy_current_line),
            ("Duplicate Line", "Ctrl+Shift+D", self.duplicate_line),
            ("Move Line Up", "Alt+Up", self.move_line_up),
            ("Move Line Down", "Alt+Down", self.move_line_down),
            ("Indent", "Tab", self.indent_lines),
            ("Outdent", "Shift+Tab", self._remove_tab),
            ("Comment/Uncomment Line", "Ctrl+/", self.toggle_comment_lines, None, lambda: self.read_only_mode or not detect_cpp(self.filename)),
            None,
            ("Select All", "Ctrl+A", self.select_all)
        ]
    def _show_context_menu(self, event):
        if self.active_menu:
            self.active_menu.destroy()
            self.active_menu = None
            self.current_menu_btn = None
            self._highlight_btn(None)
        items = self._get_context_menu_items()
        self.active_menu = CustomMenu(self.root, items, dark=self.dark_on, x=event.x_root, y=event.y_root, owner=self)
        self.current_menu_btn = None
        return "break"
    def _get_menu_items(self, name):
        def has_sel():
            return bool(self.text.tag_ranges("sel"))
        def no_sel():
            return not bool(self.text.tag_ranges("sel"))
        if name == "File":
            return [
                ("New Tab", "Ctrl+N", self.new_file),
                ("New Window", "Ctrl+Shift+N", self.new_app_window),
                ("Open...", "Ctrl+O", self.open_file),
                ("Open Recent...", "Ctrl+Shift+O", self.show_recent_files, None, lambda: not self._get_recent_files()),
                None,
                ("Save", "Ctrl+S", self.save_file, None, lambda: self.read_only_mode),
                ("Save As...", "Ctrl+Shift+S", self.save_as),
                ("Export HTML...", "Ctrl+Shift+E", self.export_html),
                None,
                ("Close Tab", "Ctrl+W", self.close_tab),
                ("Unlock Edit", "", self.unlock_editing, None, lambda: not self.read_only_mode),
                None,
                ("Exit", "Ctrl+Q", self.on_close),
            ]
        elif name == "Edit":
            return [
                ("Undo", "Ctrl+Z", lambda: self.text.event_generate("<<Undo>>"), None, lambda: self.read_only_mode),
                ("Redo", "Ctrl+Y", lambda: self.text.event_generate("<<Redo>>"), None, lambda: self.read_only_mode),
                None,
                ("Cut", "Ctrl+X", lambda: self.text.event_generate("<<Cut>>"), None, lambda: self.read_only_mode or no_sel()),
                ("Copy", "Ctrl+C", lambda: self.text.event_generate("<<Copy>>"), None, no_sel),
                ("Paste", "Ctrl+V", lambda: self.text.event_generate("<<Paste>>"), None, lambda: self.read_only_mode),
                ("Delete", "Del", self.delete_selection, None, lambda: self.read_only_mode or no_sel()),
                None,
                ("Find...", "Ctrl+F", self.show_find),
                ("Replace...", "Ctrl+H", self.show_find),
                ("Go to Line...", "Ctrl+G", self.show_goto_line),
                ("Search in Bing", "Ctrl+Shift+B", self.search_in_bing),
                None,
                ("Select All", "Ctrl+A", self.select_all),
                None,
                ("Delete Line", "Ctrl+Shift+K", self.delete_current_line, None, lambda: self.read_only_mode),
                ("Copy Line", "Ctrl+Shift+C", self.copy_current_line),
                ("Duplicate Line", "Ctrl+Shift+D", self.duplicate_line, None, lambda: self.read_only_mode),
                ("Move Line Up", "Alt+Up", self.move_line_up, None, lambda: self.read_only_mode),
                ("Move Line Down", "Alt+Down", self.move_line_down, None, lambda: self.read_only_mode),
                ("Indent", "Tab", self.indent_lines, None, lambda: self.read_only_mode),
                ("Outdent", "Shift+Tab", self._remove_tab, None, lambda: self.read_only_mode),
                ("Comment/Uncomment Line", "Ctrl+/", self.toggle_comment_lines, None, lambda: self.read_only_mode or not detect_cpp(self.filename)),
                None,
                ("Insert Date/Time", "F5", self.insert_datetime, None, lambda: self.read_only_mode),
            ]
        elif name == "Format":
            return [
                ("Word Wrap", "", self.toggle_wrap, lambda: self.wrap_on),
                None,
                ("Convert to CRLF (Windows)", "", lambda: self.convert_line_ending("CRLF"), None, lambda: self.read_only_mode),
                ("Convert to LF (Unix)", "", lambda: self.convert_line_ending("LF"), None, lambda: self.read_only_mode),
                None,
                ("Tab Width...", "", self.set_tab_width),
                None,
                ("Add Line Numbers", "", self.add_line_numbers, None, lambda: self.read_only_mode),
                ("Remove Line Numbers", "", self.remove_line_numbers, None, lambda: self.read_only_mode),
                None,
                ("UPPERCASE", "", self.case_upper, None, lambda: self.read_only_mode),
                ("lowercase", "", self.case_lower, None, lambda: self.read_only_mode),
                ("Capitalize Lines", "", self.case_capitalize, None, lambda: self.read_only_mode),
                ("Title Case", "", self.case_title, None, lambda: self.read_only_mode),
                None,
                ("Sort Lines Ascending", "", lambda: self.sort_lines(True, False), None, lambda: self.read_only_mode),
                ("Sort Lines Descending", "", lambda: self.sort_lines(False, False), None, lambda: self.read_only_mode),
                ("Sort Lines Ascending (Ignore Case)", "", lambda: self.sort_lines(True, True), None, lambda: self.read_only_mode),
                ("Sort Lines Descending (Ignore Case)", "", lambda: self.sort_lines(False, True), None, lambda: self.read_only_mode),
                ("Remove Duplicate Lines", "", self.remove_duplicate_lines, None, lambda: self.read_only_mode),
            ]
        elif name == "Tools":
            return [
                ("Open Windows Run", "", self.open_windows_run),
                ("Open Command Prompt Here", "", self.open_cmd),
                None,
                ("Compare Two Files...", "", self.show_file_compare),
                None,
                ("Set g++ executable path...", "", self.set_gpp_path),
                None,
                ("Compile Current File", "Ctrl+B", self.compile_cpp_file, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
                ("Run Compiled Program", "Ctrl+R", self.run_compiled_program, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
            ]
        elif name == "View":
            return [
                ("Topmost", "Ctrl+T", self.toggle_topmost, lambda: self.topmost),
                None,
                ("Show Line Number", "", self.toggle_linenumber, lambda: self.show_linenumber, lambda: self.read_only_mode),
                ("Highlight Current Line", "", self.toggle_highlight_caret_line, lambda: self.highlight_caret_line, lambda: self.read_only_mode),
                ("Show Modified Markers", "", self.toggle_modified_markers, lambda: self.show_modified_markers, lambda: self.read_only_mode),
                ("Show Whitespace", "", self.toggle_whitespace, lambda: self.show_whitespace),
                ("Highlight Same Words", "", self.toggle_word_highlight, lambda: self.word_highlight),
                None,
                ("Syntax Highlighting", "", self.toggle_syntax_highlight, lambda: self.syntax_enabled),
                ("Change Language...", "", self.change_language),
                ("Set Max Highlight Size...", "", self.set_max_highlight_size),
                ("Auto Indent", "", self.toggle_auto_indent, lambda: self.auto_indent, lambda: self.read_only_mode or not detect_cpp(self.filename)),
                None,
                ("Dark Mode", "", self.toggle_theme, lambda: self.dark_on, lambda: self.auto_theme),
                ("Follow System Theme", "", self.toggle_auto_theme, lambda: self.auto_theme),
                None,
                ("Preview Markdown", "Ctrl+Shift+P", self.preview_markdown),
                None,
                ("Zoom In", "Ctrl++", lambda: self.zoom(2)),
                ("Zoom Out", "Ctrl+-", lambda: self.zoom(-2)),
                ("Reset Zoom", "Ctrl+0", self.reset_zoom),
            ]
        return []
    def set_gpp_path(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Set g++ executable path")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        
        tk.Label(dlg, text="Path to g++ :", bg=c["bg"], fg=c["fg"], font=("Segoe UI",9)).pack(padx=18, pady=(14,8))
        row_frame = tk.Frame(dlg, bg=c["bg"])
        row_frame.pack(padx=18, pady=4, fill="x")
        row_frame.columnconfigure(0, weight=1)
        entry = tk.Entry(row_frame, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"], relief="flat", highlightthickness=1, highlightbackground=c["entry_border"], font=("Segoe UI",9))
        entry.grid(row=0, column=0, sticky="ew")
        entry.insert(0, self.gplusplus_path)
        entry.focus_set()
        
        def browse():
            cur_val = entry.get().strip()
            init_dir = os.path.dirname(cur_val) if os.path.isfile(cur_val) else None
            sel = filedialog.askopenfilename(title="Select g++.exe", initialdir=init_dir, filetypes=[("Executable (*.exe)","*.exe"),("All files","*.*")])
            if sel:
                entry.delete(0, tk.END)
                entry.insert(0, os.path.normpath(sel))
                
        def get_c(): return DARK if self.dark_on else LIGHT
        btn_browse, _ = create_flat_button(row_frame, "Browse", browse, get_c)
        btn_browse.grid(row=0, column=1, padx=(8,0))
        
        def ok():
            val = entry.get().strip()
            if val:
                self.gplusplus_path = val
                self.cfg["gplusplus_path"] = self.gplusplus_path
                self._dump_and_save_cfg()
            dlg.destroy()
        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(14, 15), padx=18, fill="x")
        frm.grid_columnconfigure(0, weight=1)
        frm.grid_columnconfigure(1, weight=1)
        
        btn_ok, _ = create_flat_button(frm, "OK", ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", dlg.destroy, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        dlg.update_idletasks()
        w, h = 400, dlg.winfo_height()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        dlg.wait_window()
    def open_windows_run(self, event=None):
        try:
            import ctypes
            VK_LWIN = 0x5B
            VK_R = 0x52
            KEYEVENTF_KEYUP = 0x0002
            ctypes.windll.user32.keybd_event(VK_LWIN, 0, 0, 0)
            ctypes.windll.user32.keybd_event(VK_R, 0, 0, 0)
            ctypes.windll.user32.keybd_event(VK_R, 0, KEYEVENTF_KEYUP, 0)
            ctypes.windll.user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
        except Exception as e:
            ModernMessageBox(self.root, "Error", f"Failed to open Run dialog:\n{e}", dark=self.dark_on)
        return "break"
    def open_cmd(self, event=None):
        cwd = None
        if self.filename:
            d = os.path.dirname(self.filename)
            if d and os.path.isdir(d):
                cwd = d
        if not cwd:
            cwd = os.getcwd()
        try:
            subprocess.Popen(["cmd.exe"], cwd=cwd, creationflags=subprocess.CREATE_NEW_CONSOLE)
        except Exception as e:
            ModernMessageBox(self.root, "Error", f"Failed to open Command Prompt:\n{e}", dark=self.dark_on)
        return "break"
    def set_tab_width(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Tab Width")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        
        tk.Label(dlg, text="Tab width in spaces (1 - 10):", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=20, pady=(15, 5))
        var = tk.StringVar(value=str(self.indent_size))
        entry = tk.Entry(dlg, textvariable=var, width=10, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"], relief="flat", highlightthickness=1, highlightbackground=c["entry_border"], highlightcolor=c["active_bg"], font=("Segoe UI", 9))
        entry.pack(padx=20, pady=5)
        entry.select_range(0, tk.END)
        entry.focus_set()
        
        def get_c(): return DARK if self.dark_on else LIGHT
        
        def ok():
            raw = var.get().strip()
            try:
                w = int(raw)
                if not (1 <= w <= 10): raise ValueError
            except ValueError:
                ModernMessageBox(self.root, "Error", "Please enter a number between 1 and 10.", dark=self.dark_on)
                return
            self.indent_size = w
            self._apply_tab_width()
            self._dump_and_save_cfg()
            dlg.destroy()
        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(14, 15), padx=20, fill="x")
        frm.grid_columnconfigure(0, weight=1)
        frm.grid_columnconfigure(1, weight=1)
        
        btn_ok, _ = create_flat_button(frm, "OK", ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", dlg.destroy, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w, h = 400, dlg.winfo_height()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        dlg.wait_window()
    def compile_cpp_file(self, event=None):
        if not self.filename or not detect_cpp(self.filename):
            ModernMessageBox(self.root, "Warning", "Please save the file as C/C++ first.", dark=self.dark_on)
            return False
        if self.modified:
            if not self.save_file(): return False
        src = self.filename
        out_exe = os.path.splitext(src)[0] + (".exe" if sys.platform.startswith("win") else ".out")
        try:
            if sys.platform.startswith("win"):
                cmd = f'chcp 65001 >nul && "{self.gplusplus_path}" "{src}" -o "{out_exe}" -static -static-libgcc -static-libstdc++ -fdiagnostics-color=never'
                proc = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                args = [self.gplusplus_path, src, "-o", out_exe, "-static", "-static-libgcc", "-static-libstdc++"]
                proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout_bytes, stderr_bytes = proc.communicate()
            stdout = stdout_bytes.decode("utf-8", errors="replace")
            stderr = stderr_bytes.decode("utf-8", errors="replace")
            ret_code = proc.returncode
        except FileNotFoundError:
            self._show_output(f"Cannot find g++!\nPath: {self.gplusplus_path}")
            return False
        except Exception as e:
            self._show_output(f"Compile Failed:\n{str(e)}")
            return False
        full_output = (stdout + "\n" + stderr).strip()
        if ret_code == 0:
            self._show_output(f"Compiled OK!\nOutput file:\n{out_exe}\n\n{full_output}")
            return True
        else:
            self._show_output(f"g++ return code: {ret_code}\n\n{full_output}")
            return False
    def run_compiled_program(self, event=None):
        if not self.filename or not detect_cpp(self.filename): return
        src = self.filename
        out_exe = os.path.splitext(src)[0] + (".exe" if sys.platform.startswith("win") else ".out")
        if not os.path.exists(out_exe):
            if not self.compile_cpp_file(): return
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["cmd", "/k", out_exe], cwd=os.path.dirname(out_exe))
            else:
                subprocess.Popen(["x-terminal-emulator", "-e", out_exe], cwd=os.path.dirname(out_exe))
        except Exception as e:
            ModernMessageBox(self.root, "Run Error", f"Failed to run executable:\n{str(e)}", dark=self.dark_on)
    def unlock_editing(self):
        dlg = ModernMessageBox(self.root, APP_NAME, "File is large, enable editing may use lots of memory.\nContinue?", buttons=("Yes", "No"), dark=self.dark_on)
        if dlg.result == "Yes":
            self._set_read_only(False)
            self.text.edit_reset()
            self.text.edit_modified(False)
            self._set_modified(False)
            self._clear_modified_markers()
            self._update_whitespace_tags()
            self._update_status()
    def add_new_tab(self, filename=None):
        c = DARK if self.dark_on else LIGHT
        
        frame = tk.Frame(self.notebook, bg=c["bg"])
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        
        line_numbers = tk.Canvas(frame, width=40, highlightthickness=0, bd=0, bg=c["line_num_bg"])
        line_numbers.grid(row=0, column=0, sticky="ns")
        
        text = tk.Text(frame, undo=True, maxundo=-1, wrap="word" if self.wrap_on else "none", 
                       font=(self.font_family, self.font_size), padx=12, pady=8, insertwidth=2, 
                       relief="flat", borderwidth=0, highlightthickness=0,
                       bg=c["bg"], fg=c["fg"], insertbackground=c["insert"], 
                       selectbackground=c["select_bg"], selectforeground=c["select_fg"])
        text.grid(row=0, column=1, sticky="nsew")
        
        vbar = ModernScrollbar(frame, orient=tk.VERTICAL, command=text.yview)
        vbar.grid(row=0, column=2, sticky="ns")
        hbar = ModernScrollbar(frame, orient=tk.HORIZONTAL, command=text.xview)
        hbar.grid(row=1, column=1, sticky="ew")
        def on_scroll_y(first, last):
            vbar.set(first, last)
            if getattr(self, "text", None) == text:
                self._update_line_numbers()
                self._update_caret_line()
            if float(first) <= 0.0 and float(last) >= 1.0:
                vbar.grid_remove()
            else:
                vbar.grid()

        def on_scroll_x(first, last):
            hbar.set(first, last)
            if self.wrap_on:
                hbar.grid_remove()
                return
            if float(first) <= 0.0 and float(last) >= 1.0:
                hbar.grid_remove()
            else:
                hbar.grid()
        text.configure(yscrollcommand=on_scroll_y, xscrollcommand=on_scroll_x)
        self.notebook.add(frame, text="Untitled  ✕")
        self.notebook.select(frame)
        
        tab_data = {
            "frame": frame, "text": text, "line_numbers": line_numbers,
            "vbar": vbar, "hbar": hbar, "filename": None, "modified": False,
            "encoding": "utf-8", "encoding_display": "UTF-8", "line_ending": "LF",
            "current_language": "", "forced_lexer_name": None, "lexer_cache": {},
            "read_only": False, "modified_lines": set(), "cached_total_chars": 0
        }
        self.tabs.append(tab_data)
        self._bind_text_events(text)
        
        if filename:
            self._do_open(filename, tab_data)
        else:
            self._on_tab_changed()
            
        self.apply_theme()
        return tab_data
    def _on_tab_changed(self, event=None):
        if not hasattr(self, "tabs") or not self.tabs: return
        idx = self.notebook.index(self.notebook.select())
        if idx < 0 or idx >= len(self.tabs): return
        tab = self.tabs[idx]
        self.text = tab["text"]
        self.line_numbers = tab["line_numbers"]
        self.vbar = tab["vbar"]
        self.hbar = tab["hbar"]
        self.filename = tab["filename"]
        self.modified = tab["modified"]
        self.file_encoding = tab["encoding"]
        self.file_encoding_display = tab["encoding_display"]
        self.line_ending = tab["line_ending"]
        self._current_language = tab["current_language"]
        self._forced_lexer_name = tab["forced_lexer_name"]
        self._lexer_cache = tab["lexer_cache"]
        self.read_only_mode = tab["read_only"]
        self.modified_lines = tab["modified_lines"]
        self._cached_total_chars = tab["cached_total_chars"]
        if self.read_only_mode:
            self.text.configure(state="disabled", undo=False, cursor="arrow")
            self.line_numbers.grid_remove()
        else:
            self.text.configure(state="normal", undo=True, cursor="xterm")
            if self.show_linenumber:
                self.line_numbers.grid(row=0, column=0, sticky="ns")
        self._update_title()
        self._update_status()
        self._update_line_numbers()
        self._update_caret_line()
        self._sync_scrollbars()
        self._highlight_code()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.text = self.text
            self.find_dialog._rebuild_match_list()
    def close_tab(self, event=None):
        idx = self.notebook.index(self.notebook.select())
        if idx < 0: return "break"
        self._on_tab_changed()
        if not self._confirm_discard():
            return "break"
        self.tabs.pop(idx)
        self.notebook.forget(idx)
        if not self.tabs:
            self.add_new_tab()
        else:
            self._on_tab_changed()
        return "break"
    def _bind_text_events(self, text):
        text.bind("<<Modified>>", self._on_text_modified)
        text.bind("<KeyRelease>", self._update_status)
        text.bind("<ButtonRelease-1>", self._update_status)
        text.bind("<Configure>", self._update_line_numbers)
        text.bind("<Control-MouseWheel>", self._on_wheel_zoom)
        text.bind("<Control-Button-4>", lambda e: self.zoom(2))
        text.bind("<Control-Button-5>", lambda e: self.zoom(-2))
        text.bind("<KeyRelease>", self._update_caret_line, add="+")
        text.bind("<ButtonRelease-1>", self._update_caret_line, add="+")
        text.bind("<Key>", self._auto_pair_char)
        text.bind("<Tab>", self._insert_tab)
        text.bind("<Shift-Tab>", self._remove_tab)
        text.bind("<Control-slash>", self.toggle_comment_lines)
        text.bind("<BackSpace>", self._auto_pair_backspace, add="+")
        text.bind("<Map>", lambda e: self._update_line_numbers())
        text.bind("<<Modified>>", lambda e: self._trigger_syntax_highlight(), add="+")
        text.bind("<Return>", self.on_return_key, add="+")
        text.bind("<Button-3>", self._show_context_menu)
        text.bind("<ButtonRelease-1>", self._update_word_highlight, add="+")
        text.bind("<KeyRelease>", self._update_word_highlight, add="+")
        text.bind("<Control-Shift-K>", self.delete_current_line)
        text.bind("<Control-Shift-k>", self.delete_current_line)
        text.bind("<Control-Shift-C>", self.copy_current_line)
        text.bind("<Control-Shift-c>", self.copy_current_line)
        text.bind("<Control-Shift-D>", self.duplicate_line)
        text.bind("<Control-Shift-d>", self.duplicate_line)
        text.bind("<Alt-Up>", self.move_line_up)
        text.bind("<Alt-Down>", self.move_line_down)
        for seq, ev in (("<Control-v>", "<<Paste>>"), ("<Control-V>", "<<Paste>>"), ("<Control-x>", "<<Cut>>"), ("<Control-X>", "<<Cut>>"), ("<Control-z>", "<<Undo>>"), ("<Control-Z>", "<<Undo>>"), ("<Control-y>", "<<Redo>>"), ("<Control-Y>", "<<Redo>>")):
            text.bind(seq, self._guard_edit(ev))
    def _build_output(self):
        self.output_frame = tk.Frame(self.root, height=180)
        self.output_frame.grid(row=2, column=0, sticky="nsew")
        self.output_frame.grid_propagate(False)
        self.output_frame.grid_remove()
        
        self.output_header = tk.Frame(self.output_frame)
        self.output_header.pack(fill="x")
        self.output_title = tk.Label(self.output_header, text="Output", font=("Segoe UI", 9, "bold"), anchor="w")
        self.output_title.pack(side="left", padx=10, pady=4)
        self.output_close = tk.Label(self.output_header, text="✕", font=("Segoe UI", 10), cursor="hand2")
        self.output_close.pack(side="right", padx=10)
        self.output_close.bind("<Button-1>", lambda e: self.output_frame.grid_remove())
        
        self.output_text = tk.Text(self.output_frame, wrap="none", font=("Consolas", 9), relief="flat", borderwidth=0, highlightthickness=0, padx=10, pady=5)
        self.output_text.pack(fill="both", expand=True)
        self.output_text.configure(state="disabled")
    def _build_status(self):
        bar = tk.Frame(self.root, relief="flat", bd=0, height=22)
        bar.grid(row=3, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        self.status_bar = bar
        self.root.rowconfigure(3, minsize=24)
        
        self.status_left = tk.Label(bar, text="", anchor="w", padx=12, pady=3, relief="flat", bd=0, font=("Segoe UI", 9))
        self.status_left.grid(row=0, column=0, sticky="ew")
        self.status_right = tk.Label(bar, text="", anchor="e", padx=12, pady=3, relief="flat", bd=0, font=("Segoe UI", 9))
        self.status_right.grid(row=0, column=1, sticky="e")
    def _show_output(self, msg):
        c = DARK if self.dark_on else LIGHT
        self.output_frame.configure(bg=c["status_bg"])
        self.output_header.configure(bg=c["status_bg"])
        self.output_title.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.output_close.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.output_text.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"])
        
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert("1.0", msg)
        self.output_text.configure(state="disabled")
        
        self.output_frame.grid()
    def create_app_icon(self):
        try:
            icon = tk.PhotoImage(width=32, height=32)
            bg_color, paper_color, line_color = ("#4daafc", "#1e1e1e", "#4daafc") if self.dark_on else ("#0078d7", "#ffffff", "#0078d7")
            icon.put(bg_color, to=(2, 2, 30, 30))
            icon.put(paper_color, to=(6, 6, 26, 26))
            icon.put(line_color, to=(10, 10, 22, 12))
            icon.put(line_color, to=(10, 15, 22, 17))
            icon.put(line_color, to=(10, 20, 16, 22))
            self.root.iconphoto(True, icon)
            self.app_icon = icon
        except Exception:
            pass
    def apply_theme(self):
        c = DARK if self.dark_on else LIGHT
        self.root.configure(bg=c["bg"])
        self.menubar.configure(bg=c["bg"])
        
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TNotebook", background=c["bg"], borderwidth=0, highlightthickness=0)
        style.configure("TNotebook.Tab", 
            background=c["btn_bg"], foreground=c["fg"], padding=[10, 4], borderwidth=0,
            lightcolor=c["btn_bg"], bordercolor=c["btn_bg"], darkcolor=c["btn_bg"]
        )
        style.map("TNotebook.Tab", 
                  background=[("selected", c["bg"]), ("active", c["active_bg"])],
                  foreground=[("selected", c["active_fg"])],
                  lightcolor=[("selected", c["bg"]), ("active", c["active_bg"])],
                  bordercolor=[("selected", c["bg"]), ("active", c["active_bg"])],
                  darkcolor=[("selected", c["bg"]), ("active", c["active_bg"])])
        style.layout("TNotebook.Tab", [
            ("Notebook.tab", {
                "sticky": "nswe",
                "children": [
                    ("Notebook.padding", {
                        "side": "top",
                        "sticky": "nswe",
                        "children": [
                            ("Notebook.label", {"side": "top", "sticky": ""})
                        ]
                    })
                ]
            })
        ])

        self.status_bar.configure(bg=c["status_bg"])
        self.status_left.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.status_right.configure(bg=c["status_bg"], fg=c["status_fg"])
        for tab in self.tabs:
            tab["frame"].configure(bg=c["bg"])
            tab["line_numbers"].configure(bg=c["line_num_bg"])
            tab["vbar"].update_theme(c["bg"], c["border"], c["active_bg"])
            tab["hbar"].update_theme(c["bg"], c["border"], c["active_bg"])
            t = tab["text"]
            t.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"], selectbackground=c["select_bg"], selectforeground=c["select_fg"])
            t.tag_configure("caretline", background=c["caret_line"])
            t.tag_configure("search_hit_under", underline=True)
            t.tag_configure("search_hit_current", background=c["search_hit_dark_bg"] if self.dark_on else c["search_hit_bg"], underline=True)
            t.tag_configure("ws_space", background=c["active_bg"])
            t.tag_configure("ws_tab", background=c["select_bg"])
            t.tag_configure("ws_newline", background=c["status_bg"])
            t.tag_lower("caretline")
            t.tag_raise("search_hit_under")
            t.tag_raise("search_hit_current")
            t.tag_configure("cpp_keyword", foreground=c["cpp_keyword"])
            t.tag_configure("cpp_type", foreground=c["cpp_type"])
            t.tag_configure("cpp_number", foreground=c["cpp_number"])
            t.tag_configure("cpp_preproc", foreground=c["cpp_preproc"])
            t.tag_configure("cpp_comment", foreground=c["cpp_comment"])
            t.tag_configure("cpp_string", foreground=c["cpp_string"])
            t.tag_configure("word_highlight", background=c["word_highlight_bg"])
            t.tag_configure("lang_keyword", foreground=c["lang_keyword"])
            t.tag_configure("lang_class", foreground=c["lang_class"])
            t.tag_configure("lang_func", foreground=c["lang_func"])
            t.tag_configure("lang_builtin", foreground=c["lang_builtin"])
            t.tag_configure("lang_string", foreground=c["lang_string"])
            t.tag_configure("lang_comment", foreground=c["lang_comment"])
            t.tag_configure("lang_number", foreground=c["lang_number"])
            t.tag_configure("lang_op", foreground=c["lang_op"])
            t.tag_configure("lang_punc", foreground=c["lang_punc"])
            t.tag_configure("lang_variable", foreground=c["lang_variable"])
            t.tag_configure("lang_tag", foreground=c["lang_tag"])
            t.tag_configure("lang_attribute", foreground=c["lang_attribute"])
            t.tag_configure("lang_regex", foreground=c["lang_regex"])
            t.tag_configure("lang_escape", foreground=c["lang_escape"])
            t.tag_configure("lang_decorator", foreground=c["lang_decorator"])
            t.tag_configure("lang_heading", foreground=c["lang_heading"], font=(self.font_family, self.font_size, "bold"))
            t.tag_configure("lang_bold", foreground=c["lang_bold"], font=(self.font_family, self.font_size, "bold"))
            t.tag_configure("lang_italic", foreground=c["lang_italic"], font=(self.font_family, self.font_size, "italic"))
            t.tag_raise("lang_comment")
            t.tag_raise("lang_string")
            t.tag_lower("word_highlight")
            t.tag_raise("cpp_preproc")
            t.tag_raise("cpp_string")
            t.tag_raise("lang_keyword")
            t.tag_raise("lang_heading")
        for btn in self.menu_btns.values():
            btn.configure(bg=c["bg"], fg=c["fg"])
        if self.active_menu:
            self.active_menu.destroy()
        self.active_menu = None
        self.current_menu_btn = None
        if hasattr(self, "output_frame"):
            self.output_frame.configure(bg=c["status_bg"])
            self.output_header.configure(bg=c["status_bg"])
            self.output_title.configure(bg=c["status_bg"], fg=c["status_fg"])
            self.output_close.configure(bg=c["status_bg"], fg=c["status_fg"])
            self.output_text.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"])
        if self.tabs:
            self._update_line_numbers()
            self._apply_tab_width()
            self._highlight_code()
        self.create_app_icon()
        set_win_title_theme(self.root, self.dark_on)
        try:
            for w in self.root.winfo_children():
                if isinstance(w, tk.Toplevel):
                    try:
                        if w.overrideredirect():
                            continue
                    except Exception:
                        pass
                    set_win_title_theme(w, self.dark_on)
        except Exception:
            pass
    def _auto_pair_char(self, event):
        if self.read_only_mode: return "break"
        char = event.char
        if char not in PAIR_MAP: return
        close_char = PAIR_MAP[char]
        try:
            if self.text.tag_ranges("sel"):
                s = self.text.index("sel.first")
                e = self.text.index("sel.last")
                content = self.text.get(s, e)
                self.text.delete(s, e)
                self.text.insert(s, char + content + close_char)
                self.text.tag_add("sel", f"{s}+1c", f"{s}+{1+len(content)}c")
            else:
                idx = self.text.index(tk.INSERT)
                self.text.insert(idx, char)
                self.text.insert(idx + "+1c", close_char)
                self.text.mark_set(tk.INSERT, idx + "+1c")
            return "break"
        except tk.TclError:
            return
    def _auto_pair_backspace(self, event):
        if self.read_only_mode: return "break"
        pos = self.text.index(tk.INSERT)
        left_pos = pos + "-1c"
        try:
            left_ch = self.text.get(left_pos, pos)
            right_ch = self.text.get(pos, pos + "+1c")
        except tk.TclError:
            return
        if PAIR_MAP.get(left_ch) == right_ch:
            self.text.delete(left_pos, pos + "+1c")
            return "break"
    def _insert_tab(self, event=None):
        if self.read_only_mode: return "break"
        spaces = " " * self.indent_size
        if self.text.tag_ranges("sel"):
            start_line, end_line = self._get_selection_or_cursor_lines()
            for ln in range(start_line, end_line + 1):
                self.text.insert(f"{ln}.0", spaces)
        else:
            self.text.insert(tk.INSERT, spaces)
        return "break"
    def indent_lines(self, event=None):
        if self.read_only_mode: return "break"
        start_line, end_line = self._get_selection_or_cursor_lines()
        spaces = " " * self.indent_size
        for ln in range(start_line, end_line + 1):
            self.text.insert(f"{ln}.0", spaces)
        return "break"
    def _remove_tab(self, event=None):
        if self.read_only_mode: return "break"
        start_line, end_line = self._get_selection_or_cursor_lines()
        for ln in range(start_line, end_line + 1):
            self._dedent_line(ln)
        return "break"
    def _dedent_line(self, ln):
        line_text = self.text.get(f"{ln}.0", f"{ln}.end")
        if not line_text: return
        if line_text.startswith("\t"):
            self.text.delete(f"{ln}.0", f"{ln}.1")
            return
        count = 0
        for ch in line_text:
            if ch == " " and count < self.indent_size: count += 1
            else: break
        if count > 0:
            self.text.delete(f"{ln}.0", f"{ln}.{count}")
    def _guard_edit(self, virtual_event):
        def handler(event=None):
            if self.read_only_mode: return "break"
            self.text.event_generate(virtual_event)
            return "break"
        return handler
    def _bind_events(self):
        bindings = {
            "<Control-n>": self.new_file,
            "<Control-Shift-N>": self.new_app_window,
            "<Control-o>": self.open_file,
            "<Control-w>": self.close_tab,
            "<Control-s>": self.save_file,
            "<Control-Shift-S>": self.save_as,
            "<Control-q>": self.on_close,
            "<Control-f>": self.show_find,
            "<Control-h>": self.show_find,
            "<Control-g>": self.show_goto_line,
            "<Control-a>": self.select_all,
            "<Control-Shift-P>": self.preview_markdown,
            "<Control-Shift-p>": self.preview_markdown,
            "<Control-plus>": lambda e: self.zoom(2),
            "<Control-equal>": lambda e: self.zoom(2),
            "<Control-minus>": lambda e: self.zoom(-2),
            "<Control-0>": self.reset_zoom,
            "<F5>": self.insert_datetime,
            "<Control-t>": self.toggle_topmost,
            "<Control-b>": self.compile_cpp_file,
            "<Control-r>": self.run_compiled_program,
            "<Control-Shift-B>": self.search_in_bing,
            "<Control-Shift-b>": self.search_in_bing,
            "<Control-Shift-E>": self.export_html,
            "<Control-Shift-e>": self.export_html,
            "<Control-Shift-O>": self.show_recent_files,
            "<Control-Shift-o>": self.show_recent_files,
        }
        for seq, handler in bindings.items():
            self.root.bind(seq, handler)
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self.notebook.bind("<Motion>", self._on_tab_motion)
        self.notebook.bind("<Leave>", self._on_tab_leave)
        self.notebook.bind("<Button-1>", self._on_tab_click)

    def _update_line_numbers(self, event=None):
        if not self.show_linenumber or self.read_only_mode:
            self.line_numbers.delete("all")
            return
        top_idx = self.text.index("@0,0")
        bot_idx = self.text.index(f"@0,{self.text.winfo_height()}")
        start_line = int(top_idx.split(".")[0])
        end_line = int(bot_idx.split(".")[0]) + 2

        total_lines = int(self.text.index("end-1c").split(".")[0])
        if end_line > total_lines:
            end_line = total_lines
        font_obj = tkfont.Font(family=self.font_family, size=self.font_size)
        req_width = max(36, font_obj.measure(str(total_lines)) + 20)
        if int(self.line_numbers.cget("width")) != req_width:
            self.line_numbers.configure(width=req_width)

        c = DARK if self.dark_on else LIGHT
        mark_x = 5
        self.line_numbers.delete("all")

        for linenum in range(start_line, end_line + 1):
            i = f"{linenum}.0"
            dline = self.text.dlineinfo(i)
            if dline is None:
                continue
                
            y, height = dline[1], dline[3]
            self.line_numbers.create_text(
                req_width - 8, y + height // 2,
                anchor="e", text=str(linenum),
                fill=c["line_num_fg"], font=(self.font_family, self.font_size)
            )
            if self.show_modified_markers and linenum in self.modified_lines:
                self.line_numbers.create_line(
                    mark_x, y, mark_x, y + height, 
                    fill=c["modified_bar"], width=2
                )
        self.line_numbers.create_line(
            req_width - 1, 0, req_width - 1, self.line_numbers.winfo_height(), 
            fill=c["border"], width=1
        )
    def _on_yscroll(self, first, last):
        self.vbar.set(first, last)
        self._update_line_numbers()
        self._update_caret_line()
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.vbar.grid_remove()
        else:
            self.vbar.grid()
    def _on_xscroll(self, first, last):
        self.hbar.set(first, last)
        if self.wrap_on:
            self.hbar.grid_remove()
            return
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.hbar.grid_remove()
        else:
            self.hbar.grid()
    def _sync_scrollbars(self):
        self._on_yscroll(*self.text.yview())
        self._on_xscroll(*self.text.xview())
    def _set_modified(self, flag):
        self.modified = flag
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self.tabs[idx]["modified"] = flag
            self._update_tab_label(idx)
        self._update_title()
    def _update_title(self):
        name = os.path.basename(self.filename) if self.filename else "Untitled"
        mark = " *" if self.modified else ""
        ro_text = " [READ-ONLY]" if self.read_only_mode else ""
        self.root.title(f"{name}{mark}{ro_text} - {APP_NAME}")
    def _recount_total_chars(self):
        self._recount_id = None
        if not self._app_running or not self.root.winfo_exists(): return
        try:
            self._cached_total_chars = self.text.count("1.0", "end-1c", "chars")[0]
        except Exception:
            self._cached_total_chars = len(self.text.get("1.0", "end-1c"))
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self.tabs[idx]["cached_total_chars"] = self._cached_total_chars
        self._update_status()
    def _schedule_recount(self):
        if self._recount_id is None:
            self._recount_id = self.root.after_idle(self._recount_total_chars)
    def _update_status(self, event=None):
        line, col = self.text.index(tk.INSERT).split(".")
        total = self._cached_total_chars
        sel_len = 0
        sel_rng = self.text.tag_ranges("sel")
        if sel_rng: sel_len = len(self.text.get(sel_rng[0], sel_rng[1]))
        enc_display = self.file_encoding_display if self.filename is not None else "Not saved"
        ro_status = "[READ-ONLY LARGE FILE] " if self.read_only_mode else ""
        lang_display = self._current_language or ""
        self.status_left.config(text=f"{ro_status}Line {line}, Col {int(col)+1}     {self.line_ending}     {lang_display}")
        right_text = f"Total: {total} chars   Encoding: {enc_display}"
        if sel_len > 0: right_text += f"       Selected: {sel_len}"
        self.status_right.config(text=right_text)
    def _confirm_discard(self):
        if not self.modified: return True
        name = os.path.basename(self.filename) if self.filename else "Untitled"
        dlg = ModernMessageBox(self.root, APP_NAME, f"Save changes to {name}?", buttons=("Yes", "No", "Cancel"), dark=self.dark_on)
        if dlg.result == "Cancel" or dlg.result is None: return False
        if dlg.result == "Yes": return self.save_file()
        return True
    @staticmethod
    def _read_text(path, core):
        if core:
            res = core.read_file(path)
            if res[0] is not None: return res
        with open(path, "rb") as f: raw = f.read()
        line_ending = "CRLF" if b"\r\n" in raw else "LF"
        head = raw[:4]
        if head.startswith(b"\xff\xfe") or head.startswith(b"\xfe\xff"):
            enc_list = [("utf-16", "UTF-16")]
        elif head.startswith(b"\xef\xbb\xbf"):
            enc_list = [("utf-8-sig", "UTF-8")]
        else:
            sys_ansi = locale.getpreferredencoding(False)
            enc_list = [("utf-8", "UTF-8"), (sys_ansi, "System ANSI"), ("latin-1", "Latin-1")]
        for enc, disp in enc_list:
            try: return raw.decode(enc), enc, disp, line_ending
            except (UnicodeDecodeError, UnicodeError): continue
        raise OSError("Unknown encoding")
    def show_goto_line(self, event=None):
        max_line = int(self.text.index("end-1c").split(".")[0])
        dlg = GoToLineDialog(self.root, max_line, dark=self.dark_on)
        if dlg.result:
            self.text.mark_set(tk.INSERT, f"{dlg.result}.0")
            self.text.see(tk.INSERT)
            self._update_status()
            self._update_caret_line()
        return "break"
    def search_in_bing(self, event=None):
        sel = ""
        try: sel = self.text.get("sel.first", "sel.last").strip()
        except tk.TclError: pass
        if not sel:
            try:
                idx = self.text.index(tk.INSERT)
                sel = self.text.get(self.text.index(f"{idx} wordstart"), self.text.index(f"{idx} wordend")).strip()
            except tk.TclError: pass
        if not sel:
            ModernMessageBox(self.root, "Search in Bing", "No text selected and no word under cursor.", dark=self.dark_on)
            return "break"
        if "\n" in sel: sel = sel.split("\n", 1)[0].strip()
        import urllib.parse
        query = urllib.parse.quote(sel)
        url = f"https://www.bing.com/search?q={query}"
        try: webbrowser.open(url)
        except Exception as e: ModernMessageBox(self.root, "Search Error", f"Failed to open browser:\n{e}", dark=self.dark_on)
        return "break"
    def _get_recent_files(self):
        lst = self.cfg.get("recent_files", [])
        if not isinstance(lst, list): return []
        return [p for p in lst if isinstance(p, str)][:20]
    def _add_recent_file(self, path):
        if not path: return
        try: path = os.path.abspath(path)
        except Exception: return
        lst = self._get_recent_files()
        key = os.path.normcase(path)
        lst = [p for p in lst if os.path.normcase(p) != key]
        lst.insert(0, path)
        self.cfg["recent_files"] = lst[:20]
        self._dump_and_save_cfg()
    def _clear_recent_files(self):
        self.cfg["recent_files"] = []
        self._dump_and_save_cfg()
    def show_recent_files(self, event=None):
        recent = self._get_recent_files()
        if not recent:
            ModernMessageBox(self.root, "Recent Files", "No recent files yet.", dark=self.dark_on)
            return "break"
        dlg = RecentFilesDialog(self.root, recent, dark=self.dark_on, on_clear=self._clear_recent_files)
        if dlg.result: self._open_recent_path(dlg.result)
        return "break"
    def _do_open(self, path, tab_data):
        try:
            file_size = os.path.getsize(path)
        except Exception:
            file_size = 0
        try:
            content, enc, disp_name, line_ending = self._read_text(path, self.core)
        except OSError as e:
            ModernMessageBox(self.root, "Error", f"Open failed:\n{e}", dark=self.dark_on)
            return False
        content = content.replace("\r\n", "\n")
        tab_data["text"].configure(undo=False)
        tab_data["text"].delete("1.0", tk.END)
        tab_data["filename"] = path
        tab_data["encoding"] = enc
        tab_data["encoding_display"] = disp_name
        tab_data["line_ending"] = line_ending
        tab_data["read_only"] = file_size > LARGE_FILE_THRESHOLD
        tab_data["modified"] = False
        tab_data["cached_total_chars"] = len(content)
        tab_data["modified_lines"].clear()
        idx = self.tabs.index(tab_data)
        self._update_tab_label(idx)
        def finish():
            tab_data["text"].configure(undo=True)
            tab_data["text"].edit_reset()
            tab_data["text"].edit_modified(False)
            tab_data["modified"] = False
            idx = self.tabs.index(tab_data)
            self._update_tab_label(idx)
            if self.notebook.index(self.notebook.select()) == idx:
                self.modified = False
                self._update_title()
            if self.notebook.index(self.notebook.select()) == idx:
                self._on_tab_changed()
            self._add_recent_file(path)
        if len(content) <= 512 * 1024:
            tab_data["text"].insert("1.0", content)
            finish()
        else:
            pos = 0
            def insert_chunk():
                nonlocal pos
                if not self._app_running: return
                if pos >= len(content):
                    finish()
                    return
                end = min(pos + 256 * 1024, len(content))
                tab_data["text"].insert(tk.END, content[pos:end])
                pos = end
                self.root.after(5, insert_chunk)
            insert_chunk()
        return True
    def convert_line_ending(self, target):
        if self.line_ending == target: return
        if self.read_only_mode:
            ModernMessageBox(self.root, "Warning", "Cannot convert line endings in read-only mode.", dark=self.dark_on)
            return
        text = self.text.get("1.0", "end-1c").replace("\r\n", "\n")
        if target == "CRLF": text = text.replace("\n", "\r\n")
        self._suppress_modified = True
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", text)
        self._cached_total_chars = len(text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self.line_ending = target
        self._set_modified(True)
        self._update_status()
        if self.active_menu: self.active_menu.destroy()
    def new_file(self, event=None):
        self.add_new_tab()
        return "break"
    def open_file(self, event=None):
        path = filedialog.askopenfilename(title="Open File", filetypes=FILE_TYPES)
        if not path:
            return "break"
        self.add_new_tab(filename=path)
        return "break"

    def _open_recent_path(self, path):
        if not self._confirm_discard(): return
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.destroy()
            self.find_dialog = None
        self.add_new_tab(filename=path)
    def save_file(self, event=None, force=False):
        if self.read_only_mode and not force:
            ModernMessageBox(self.root, "Warning", "Read-only mode, please use Save As or unlock edit.", dark=self.dark_on)
            return False
        if not self.filename: return self.save_as()
        content = self.text.get("1.0", "end-1c").replace("\r\n", "\n")
        if self.line_ending == "CRLF": content = content.replace("\n", "\r\n")
        try:
            with open(self.filename, "w", encoding=self.file_encoding, newline='') as f:
                f.write(content)
        except OSError as e:
            ModernMessageBox(self.root, "Error", f"Save failed:\n{e}", dark=self.dark_on)
            return False
        self._set_modified(False)
        self._clear_modified_markers()
        return True
    def save_as(self, event=None):
        dlg_enc = EncodingSelectDialog(self.root, dark=self.dark_on)
        sel = dlg_enc.result
        if sel is None: return False
        sys_ansi = locale.getpreferredencoding(False)
        enc_map = {"UTF-8": ("utf-8", "UTF-8"), "System ANSI": (sys_ansi, "System ANSI"), "UTF-16": ("utf-16", "UTF-16")}
        target_enc, disp_name = enc_map[sel]
        self.file_encoding = target_enc
        self.file_encoding_display = disp_name
        initial = os.path.basename(self.filename) if self.filename else "Untitled.txt"
        cur_ext = os.path.splitext(self.filename)[1].lower() if self.filename else ""
        default_ext = cur_ext if cur_ext else ".txt"
        path = filedialog.asksaveasfilename(title="Save As", defaultextension=default_ext, filetypes=FILE_TYPES, initialfile=initial)
        if not path: return False
        old, old_enc = self.filename, self.file_encoding
        self.filename = path
        self.file_encoding = target_enc
        if not self.save_file(force=True):
            self.filename = old
            self.file_encoding = old_enc
            return False
        self._set_read_only(False)
        self._update_title()
        self._add_recent_file(self.filename)
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self.tabs[idx]["filename"] = self.filename
            self._update_tab_label(idx)
        return True
    def on_close(self, event=None):
        for i, tab in enumerate(self.tabs):
            self.notebook.select(i)
            self._on_tab_changed()
            if tab["modified"]:
                if not self._confirm_discard(): return
        self._app_running = False
        self._clear_search_hit()
        for attr in ("_theme_check_id", "_recount_id", "_syntax_delay_id", "_ws_rebuild_id", "_find_rebuild_id"):
            tid = getattr(self, attr, None)
            if tid is not None:
                try: self.root.after_cancel(tid)
                except Exception: pass
                setattr(self, attr, None)
        self._dump_and_save_cfg()
        self.root.destroy()
    def delete_selection(self, event=None):
        if self.read_only_mode: return "break"
        try: self.text.delete("sel.first", "sel.last")
        except tk.TclError: pass
        return "break"
    def select_all(self, event=None):
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set(tk.INSERT, "1.0")
        self.text.see(tk.INSERT)
        self._update_status()
        self._update_caret_line()
        return "break"
    def insert_datetime(self, event=None):
        if self.read_only_mode: return "break"
        self.text.insert(tk.INSERT, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.text.see(tk.INSERT)
        self._update_caret_line()
        return "break"
    def toggle_comment_lines(self, event=None):
        if self.read_only_mode or not detect_cpp(self.filename): return "break"
        start_line, end_line = self._get_selection_or_cursor_lines()
        original_text = self.text.get(f"{start_line}.0", f"{end_line}.end")
        if self.core:
            new_text = self.core.toggle_comment(original_text)
        else:
            lines = original_text.split("\n")
            non_empty = [l for l in lines if l.strip()]
            all_commented = bool(non_empty) and all(l.lstrip().startswith("//") for l in non_empty)
            new_lines = []
            for line_text in lines:
                if all_commented:
                    m = re.match(r'^([ \t]*)// ?', line_text)
                    new_lines.append(m.group(1) + line_text[m.end():] if m else line_text)
                else:
                    if not line_text.strip():
                        new_lines.append(line_text)
                        continue
                    m = re.match(r'^([ \t]*)', line_text)
                    new_lines.append(m.group(1) + "// " + line_text[len(m.group(1)):])
            new_text = "\n".join(new_lines)
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._update_caret_line()
        self._update_status()
        return "break"
    def _get_selection_or_cursor_lines(self):
        if self.text.tag_ranges("sel"):
            start = self.text.index("sel.first")
            end = self.text.index("sel.last")
            start_line = int(start.split(".")[0])
            end_line = int(end.split(".")[0])
            if start_line < end_line and end.endswith(".0"): end_line -= 1
            return start_line, end_line
        line = int(self.text.index(tk.INSERT).split(".")[0])
        return line, line
    def _get_selection_or_all_lines(self):
        if self.text.tag_ranges("sel"): return self._get_selection_or_cursor_lines()
        return 1, int(self.text.index("end-1c").split(".")[0])
    def sort_lines(self, ascending=True, ignore_case=False, event=None):
        if self.read_only_mode: return "break"
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line <= start_line: return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        if self.core:
            new_text = self.core.sort_lines(original, ascending, ignore_case)
        else:
            lines = original.split("\n")
            key = (lambda s: s.lower()) if ignore_case else None
            lines.sort(key=key, reverse=not ascending)
            new_text = "\n".join(lines)
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_line_numbers()
        self._update_status()
        self._trigger_syntax_highlight()
        return "break"
    def remove_duplicate_lines(self, event=None):
        if self.read_only_mode: return "break"
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line <= start_line: return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        if self.core:
            new_text = self.core.remove_duplicate_lines(original)
        else:
            seen, uniq = set(), []
            for l in original.split("\n"):
                if l not in seen: seen.add(l); uniq.append(l)
            new_text = "\n".join(uniq)
        if new_text == original: return "break"
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_line_numbers()
        self._update_status()
        self._trigger_syntax_highlight()
        return "break"
    def delete_current_line(self, event=None):
        if self.read_only_mode: return "break"
        line = int(self.text.index(tk.INSERT).split(".")[0])
        total = int(self.text.index("end-1c").split(".")[0])
        if total == 1: self.text.delete("1.0", "end-1c")
        elif line < total: self.text.delete(f"{line}.0", f"{line+1}.0")
        else: self.text.delete(f"{line-1}.end", f"{line}.end")
        self._update_status()
        return "break"
    def copy_current_line(self, event=None):
        line = int(self.text.index(tk.INSERT).split(".")[0])
        content = self.text.get(f"{line}.0", f"{line}.end") + "\n"
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        return "break"
    def move_line_up(self, event=None):
        if self.read_only_mode: return "break"
        line, col = map(int, self.text.index(tk.INSERT).split("."))
        if line <= 1: return "break"
        cur = self.text.get(f"{line}.0", f"{line}.end")
        prev = self.text.get(f"{line-1}.0", f"{line-1}.end")
        self.text.delete(f"{line-1}.0", f"{line}.end")
        self.text.insert(f"{line-1}.0", cur + "\n" + prev)
        self.text.mark_set(tk.INSERT, f"{line-1}.{col}")
        self.text.see(tk.INSERT)
        self._update_status()
        return "break"
    def move_line_down(self, event=None):
        if self.read_only_mode: return "break"
        line, col = map(int, self.text.index(tk.INSERT).split("."))
        total = int(self.text.index("end-1c").split(".")[0])
        if line >= total: return "break"
        cur = self.text.get(f"{line}.0", f"{line}.end")
        nxt = self.text.get(f"{line+1}.0", f"{line+1}.end")
        self.text.delete(f"{line}.0", f"{line+1}.end")
        self.text.insert(f"{line}.0", nxt + "\n" + cur)
        self.text.mark_set(tk.INSERT, f"{line+1}.{col}")
        self.text.see(tk.INSERT)
        self._update_status()
        return "break"
    def duplicate_line(self, event=None):
        if self.read_only_mode: return "break"
        line, col = map(int, self.text.index(tk.INSERT).split("."))
        content = self.text.get(f"{line}.0", f"{line}.end")
        self.text.insert(f"{line}.end", "\n" + content)
        self.text.mark_set(tk.INSERT, f"{line+1}.{col}")
        self.text.see(tk.INSERT)
        self._update_status()
        return "break"
    def show_find(self, event=None):
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.deiconify()
            self.find_dialog.lift()
            self.find_dialog.focus_force()
            self.find_dialog.find_entry.focus_set()
            self.find_dialog.text = self.text
            self.find_dialog._rebuild_match_list()
        else:
            self.find_dialog = ModernFindDialog(self.root, self.text, dark=self.dark_on, clear_hit_callback=self._clear_search_hit)
        return "break"
    def preview_markdown(self, event=None):
        mistune = get_mistune()
        if mistune is None:
            ModernMessageBox(self.root, "Preview Error", "mistune is not installed.\nRun: pip install mistune", dark=self.dark_on)
            return "break"
        content = self.text.get("1.0", "end-1c")
        if not content.strip(): return "break"
        try:
            md = mistune.create_markdown(plugins=['strikethrough', 'table', 'task_lists'], escape=False)
            html_body = md(content)
        except Exception as e:
            ModernMessageBox(self.root, "Preview Error", f"Render failed:\n{e}", dark=self.dark_on)
            return "break"
        if self.dark_on:
            css = "body{background:#1e1e1e;color:#d4d4d4;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#fff;}pre{background:#2d2d2d;padding:12px;border-radius:6px;overflow:auto;}code{background:#2d2d2d;}table{border-collapse:collapse;}th,td{border:1px solid #444;padding:6px 10px;}a{color:#5899e2;}blockquote{border-left:4px solid #555;padding-left:12px;color:#aaa;}"
        else:
            css = "body{background:#fff;color:#222;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#000;}pre{background:#f3f3f3;padding:12px;border-radius:6px;overflow:auto;}code{background:#f3f3f3;}table{border-collapse:collapse;}th,td{border:1px solid #ccc;padding:6px 10px;}a{color:#0066cc;}blockquote{border-left:4px solid #ccc;padding-left:12px;color:#666;}"
        full_html = f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{html_body}</body></html>"
        pickled_data = pickle.dumps(full_html)
        p = multiprocessing.Process(target=_md_preview_worker, args=(pickled_data,))
        p.daemon = True
        p.start()
        return "break"
    def toggle_wrap(self):
        self.wrap_on = not self.wrap_on
        self.text.configure(wrap="word" if self.wrap_on else "none")
        self.root.after(10, self._sync_scrollbars)
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def _apply_font(self):
        for tab in self.tabs: tab["text"].configure(font=(self.font_family, self.font_size))
        self._apply_tab_width()
        self._update_line_numbers()
        self._update_caret_line()
    def _apply_tab_width(self):
        try:
            font = tkfont.Font(family=self.font_family, size=self.font_size)
            space_w = font.measure(" ")
            tab_px = max(1, space_w * self.indent_size)
            for tab in self.tabs: tab["text"].configure(tabs=(tab_px,))
        except tk.TclError:
            pass
    def zoom(self, delta):
        new_size = max(6, min(72, self.font_size + delta))
        if new_size != self.font_size:
            self.font_size = new_size
            self._apply_font()
            self._dump_and_save_cfg()
        return "break"
    def reset_zoom(self, event=None):
        self.font_size = DEFAULT_FONT_SIZE
        self._apply_font()
        self._dump_and_save_cfg()
        return "break"
    def _on_wheel_zoom(self, event):
        self.zoom(2 if event.delta > 0 else -2)
        return "break"
    def _get_lexer_for_file(self, filename):
        if not init_pygments() or not filename: return None
        if self._forced_lexer_name:
            try: return PYG_MODULES["get_lexer_by_name"](self._forced_lexer_name, stripnl=False, ensurenl=False)
            except PYG_MODULES["ClassNotFound"]: pass
        key = os.path.basename(filename).lower()
        if key in self._lexer_cache: return self._lexer_cache[key]
        try: lexer = PYG_MODULES["get_lexer_for_filename"](key, stripnl=False, ensurenl=False)
        except PYG_MODULES["ClassNotFound"]: lexer = None
        except Exception: lexer = None
        self._lexer_cache[key] = lexer
        return lexer
    def _clear_syntax_tags(self):
        for t in ("cpp_keyword", "cpp_type", "cpp_comment", "cpp_string", "cpp_number", "cpp_preproc") + tuple(PYG_TAG_NAMES):
            self.text.tag_remove(t, "1.0", tk.END)
    def _highlight_code(self):
        self._clear_syntax_tags()
        self._current_language = ""
        if self.filename is None or self.read_only_mode:
            self._update_status()
            return
        content = self.text.get("1.0", "end-1c")
        if len(content) > self.max_highlight_size:
            self._current_language = "Highlight disabled (>%dKB)" % (self.max_highlight_size // 1024)
            self._update_status()
            return
        if detect_cpp(self.filename) and self.core:
            try:
                ranges = self.core.cpp_highlight(content)
                for s, e, tid in ranges: self.text.tag_add(TAG_BY_ID[tid], f"1.0+{s}c", f"1.0+{e}c")
                self._current_language = "C++"
                self._update_status()
                return
            except Exception: pass
        if not init_pygments() or not self.syntax_enabled: return
        lexer = self._get_lexer_for_file(self.filename)
        if lexer is None: return
        try: self._current_language = getattr(lexer, "name", "") or ""
        except Exception: self._current_language = ""
        pos = 0
        try:
            for token, value in PYG_MODULES["lex"](content, lexer):
                if not value: continue
                tag_name = None
                t = token
                while t:
                    if t in PYG_TOKEN_MAP:
                        tag_name = PYG_TOKEN_MAP[t]
                        break
                    t = t.parent
                if tag_name is not None: self.text.tag_add(tag_name, f"1.0+{pos}c", f"1.0+{pos + len(value)}c")
                pos += len(value)
        except Exception: pass
        self._update_status()
    def _trigger_syntax_highlight(self):
        if self._syntax_delay_id is not None: self.root.after_cancel(self._syntax_delay_id)
        self._syntax_delay_id = self.root.after(200, self._highlight_code)
    def toggle_syntax_highlight(self):
        self.syntax_enabled = not self.syntax_enabled
        self._highlight_code()
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def change_language(self, event=None):
        if not init_pygments():
            ModernMessageBox(self.root, "Change Language", "pygments is not installed.\nRun: pip install pygments", dark=self.dark_on)
            return "break"
        cur = self._forced_lexer_name or ""
        dlg = LanguageSelectDialog(self.root, current_name=cur, dark=self.dark_on)
        if dlg.result is None: return "break"
        self._forced_lexer_name = dlg.result or None
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs): self.tabs[idx]["forced_lexer_name"] = self._forced_lexer_name
        self._highlight_code()
        self._dump_and_save_cfg()
        return "break"
    def set_max_highlight_size(self, event=None):
        dlg = tk.Toplevel(self.root)
        dlg.title("Max Highlight Size")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        
        tk.Label(dlg, text="Max file size for syntax highlighting (KB):", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=20, pady=(15, 5))
        var = tk.StringVar(value=str(self.max_highlight_size // 1024))
        entry = tk.Entry(dlg, textvariable=var, width=10, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"], relief="flat", highlightthickness=1, highlightbackground=c["entry_border"], highlightcolor=c["active_bg"], font=("Segoe UI", 9))
        entry.pack(padx=20, pady=5)
        entry.select_range(0, tk.END)
        entry.focus_set()
        
        def get_c(): return DARK if self.dark_on else LIGHT
        
        def ok():
            try:
                n = int(var.get().strip())
                if n < 1: raise ValueError
            except ValueError:
                ModernMessageBox(dlg, "Error", "Please enter a positive integer.", dark=self.dark_on)
                return
            self.max_highlight_size = n * 1024
            self._dump_and_save_cfg()
            self._highlight_code()
            dlg.destroy()
        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(14, 15), padx=20, fill="x")
        frm.grid_columnconfigure(0, weight=1)
        frm.grid_columnconfigure(1, weight=1)
        
        btn_ok, _ = create_flat_button(frm, "OK", ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", dlg.destroy, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w, h = 400, dlg.winfo_height()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        dlg.wait_window()
        return "break"
    def toggle_auto_indent(self):
        self.auto_indent = not self.auto_indent
        self.auto_indent_off_by_user = not self.auto_indent
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def on_return_key(self, event=None):
        if (not self.auto_indent or self.read_only_mode or
                not detect_cpp(self.filename)):
            return None
        if not self.auto_indent or self.read_only_mode: return None
        if self.text.tag_ranges("sel"): self.text.delete("sel.first", "sel.last")
        line_idx = self.text.index(tk.INSERT).split(".")[0]
        line_text = self.text.get(f"{line_idx}.0", f"{line_idx}.end")
        indent_str = ""
        for ch in line_text:
            if ch in (" ", "\t"): indent_str += ch
            else: break
        stripped_line = line_text.strip()
        if stripped_line.startswith("}"):
            if len(indent_str) >= self.indent_size: indent_str = indent_str[:-self.indent_size]
        if line_text.rstrip().endswith("{"): indent_str += " " * self.indent_size
        self.text.insert(tk.INSERT, "\n" + indent_str)
        return "break"
    def new_app_window(self, event=None):
        if hasattr(self.root.master, "_new_editor"): self.root.master._new_editor()
    def export_html(self, event=None):
        if not init_pygments():
            ModernMessageBox(self.root, "Export HTML", "pygments is required.\nRun: pip install pygments", dark=self.dark_on)
            return "break"
        content = self.text.get("1.0", "end-1c")
        if not content.strip():
            ModernMessageBox(self.root, "Export HTML", "Nothing to export.", dark=self.dark_on)
            return "break"
        initial = (os.path.splitext(os.path.basename(self.filename))[0] + ".html" if self.filename else "Untitled.html")
        path = filedialog.asksaveasfilename(title="Export to HTML", defaultextension=".html", filetypes=[("HTML Files (*.html)", "*.html"), ("All Files (*.*)", "*.*")], initialfile=initial)
        if not path: return "break"
        try:
            if self._forced_lexer_name:
                try: lexer = PYG_MODULES["get_lexer_by_name"](self._forced_lexer_name, stripnl=False, ensurenl=False)
                except PYG_MODULES["ClassNotFound"]: lexer = self._get_lexer_for_file(self.filename) or PYG_MODULES["TextLexer"]()
            else: lexer = self._get_lexer_for_file(self.filename) or PYG_MODULES["TextLexer"]()
            style = "monokai" if self.dark_on else "default"
            formatter = PYG_MODULES["HtmlFormatter"](full=True, style=style, linenos=False, wrapcode=True, noclasses=False)
            html = PYG_MODULES["highlight"](content, lexer, formatter)
            html = html.replace("</head>", f"<style>body{{font-family:Consolas,'Courier New',monospace;font-size:{self.font_size}pt;}}</style></head>")
            with open(path, "w", encoding="utf-8") as f: f.write(html)
        except Exception as e:
            ModernMessageBox(self.root, "Export Failed", f"Failed to export:\n{e}", dark=self.dark_on)
            return "break"
        ModernMessageBox(self.root, "Export HTML", f"Exported to:\n{path}", dark=self.dark_on)
        return "break"
    def _strip_line_numbers(self, start_line, end_line):
        for ln in range(start_line, end_line + 1):
            try:
                line_text = self.text.get(f"{ln}.0", f"{ln}.end")
            except tk.TclError:
                continue
            m = re.match(r'^\d+\. ', line_text)
            if m:
                self.text.delete(f"{ln}.0", f"{ln}.{len(m.group(0))}")

    def add_line_numbers(self, event=None):
        if self.read_only_mode:
            return "break"
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line < start_line:
            return "break"
            
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        
        if self.core:
            new_text = self.core.add_line_numbers(original, 1)
        else:
            self._strip_line_numbers(start_line, end_line)
            lines = original.split("\n")
            new_text = "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))
            
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_status()
        return "break"

    def remove_line_numbers(self, event=None):
        if self.read_only_mode:
            return "break"
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line < start_line:
            return "break"
            
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        
        if self.core:
            new_text = self.core.remove_line_numbers(original)
        else:
            self._strip_line_numbers(start_line, end_line)
            new_text = original
            
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_status()
        return "break"
    def _transform_case(self, mode, event=None):
        if self.read_only_mode: return "break"
        has_sel = bool(self.text.tag_ranges("sel"))
        if has_sel:
            s = self.text.index("sel.first")
            e = self.text.index("sel.last")
            content = self.text.get(s, e)
        else:
            s, e = "1.0", "end-1c"
            content = self.text.get(s, e)
        if not content: return "break"
        
        if self.core:
            mode_int = 0 if mode == "upper" else 1 if mode == "lower" else 2 if mode == "capitalize" else 3
            new = self.core.convert_case(content, mode_int)
        else:
            if mode == "upper": new = content.upper()
            elif mode == "lower": new = content.lower()
            elif mode == "capitalize": new = re.sub(r'^(\s*)(\S)', lambda m: m.group(1) + m.group(2).upper(), content, flags=re.MULTILINE)
            elif mode == "title": new = re.sub(r'(^|\s)(\S)', lambda m: m.group(1) + m.group(2).upper(), content, flags=re.MULTILINE)
            else: return "break"

        if new == content: return "break"
        self._suppress_modified = True
        try:
            self.text.delete(s, e)
            self.text.insert(s, new)
        finally:
            self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        if has_sel:
            try: self.text.tag_add("sel", s, f"{s}+{len(new)}c")
            except tk.TclError: pass
        self._update_status()
        return "break"
    def case_upper(self, event=None): return self._transform_case("upper", event)
    def case_lower(self, event=None): return self._transform_case("lower", event)
    def case_capitalize(self, event=None): return self._transform_case("capitalize", event)
    def case_title(self, event=None): return self._transform_case("title", event)
    def show_file_compare(self, event=None):
        FileDiffDialog(self.root, core=self.core, dark=self.dark_on)
        return "break"
def _md_preview_worker(pickled_html):
    try:
        import webview
        html = pickle.loads(pickled_html)
        webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = False
        webview.settings['ALLOW_FILE_URLS'] = True
        def open_in_edge(url):
            if not url.startswith(("http://", "https://")):
                return
            try:
                subprocess.Popen(["msedge.exe", url])
            except Exception:
                import webbrowser
                webbrowser.open(url)
        inject_js = r"""
        <script>
        document.addEventListener('click', function(e){
            const a = e.target.closest('a');
            if(!a) return;
            const href = a.getAttribute('href');
            if(!href) return;
            if(href.startsWith('http://') || href.startsWith('https://')){
                e.preventDefault();
                pywebview.api.open_in_edge(href);
            }
        });
        </script>
        """
        html = html.replace("</body>", inject_js + "\n</body>")
        window = webview.create_window("Markdown Preview", html=html, width=900, height=650, resizable=True)
        window.expose(open_in_edge)
        webview.start()
    except Exception:
        pass
def _load_file_async(app, path):
    app.add_new_tab(filename=path)
def main():
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    import tkinter as tk
    dummy_root = tk.Tk()
    dummy_root.withdraw()
    window_list = []
    def on_close_win(win, app):
        if not app._confirm_discard():
            return
        app._app_running = False
        for attr in ("_theme_check_id", "_recount_id", "_syntax_delay_id",
                     "_ws_rebuild_id", "_find_rebuild_id"):
            tid = getattr(app, attr, None)
            if tid is not None:
                try:
                    app.root.after_cancel(tid)
                except Exception:
                    pass
                setattr(app, attr, None)
        app._clear_search_hit()
        app._dump_and_save_cfg()
        win.destroy()
        if app in window_list:
            window_list.remove(app)
        if len(window_list) == 0:
            dummy_root.quit()
    def create(filename=None):
        win = tk.Toplevel(dummy_root)
        win.withdraw() 
        app = Notepad(win)
        window_list.append(app)
        win.protocol("WM_DELETE_WINDOW", lambda w=win,a=app: on_close_win(w,a))
        if filename and os.path.isfile(filename):
            win.after(10, lambda p=filename: _load_file_async(app, p))
        win.deiconify() 
        win.after(10, app.create_app_icon)
        win.after(10, lambda: set_win_title_theme(win, app.dark_on))
        
        return app
    dummy_root._new_editor = create
    argfile = sys.argv[1] if len(sys.argv)>=2 else None
    create(argfile)
    dummy_root.mainloop()
if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()