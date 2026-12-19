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
import threading
import queue
import time
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog
from tkinter import font as tkfont
try:
    import winreg
except ImportError:
    winreg = None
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
from notepad_core import get_core, TAG_BY_ID, NpLexerState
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
    ("Other Languages (*.java;*.cs;*.go;*.rs;*.php;*.rb;*.swift;*.kt;*.pl;*.pm)", "*.java;*.cs;*.go;*.rs;*.php;*.rb;*.swift;*.kt;*.pl;*.pm"),
    ("Hardware Files (*.v;*.sv;*.svh;*.vh;*.vhd;*.vhdl)", "*.v;*.sv;*.svh;*.vh;*.vhd;*.vhdl"),
    ("Terraform Files (*.tf;*.tfvars;*.hcl)", "*.tf;*.tfvars;*.hcl"),
    ("All Files (*.*)", "*.*"),
]
DEFAULT_FONT_SIZE = 12
LARGE_FILE_THRESHOLD = 2 * 1024 * 1024
CPP_EXTS = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".hxx"}
LIGHT = {
    "bg":"#ffffff","fg":"#1f2328","insert":"#000000","select_bg":"#cce8ff","select_fg":"#000000","status_bg":"#f3f3f3","status_fg":"#333333","menu_bg":"#f5f5f5","menu_fg":"#111111","active_bg":"#e5f3ff","active_fg":"#000000","btn_bg":"#f0f0f0","btn_fg":"#000000","btn_active":"#e0e0e0","entry_bg":"#f7f7f7","entry_border":"#cccccc","border":"#e0e0e0","line_num_bg":"#f8f8f8","line_num_fg":"#999999","caret_line":"#e8f2fc","modified_bar":"#4285d4","bracket_match_bg":"#b4d8ff",
    "search_hit_bg":"#fff280","search_hit_dark_bg":"#605000",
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
    "lang_section": "#800000",
    "lang_type": "#267f99",
    "cpp_disabled": "#888888",
    "notebook_bg": "#ffffff",
    "notebook_border": "#e0e0e0",
    "notebook_tab_bg": "#f0f0f0",
    "notebook_tab_fg": "#1f2328",
    "notebook_tab_selected_bg": "#ffffff",
    "notebook_tab_selected_fg": "#000000",
    "notebook_tab_active_bg": "#e5f3ff",
    "notebook_tab_active_fg": "#000000",
    "notebook_light": "#ffffff",
    "notebook_dark": "#ffffff",
    "notebook_trough": "#ffffff",
}
DARK = {
    "bg":"#1e1e1e","fg":"#d4d4d4","insert":"#ffffff","select_bg":"#264f78","select_fg":"#ffffff","status_bg":"#2d2d2d","status_fg":"#cccccc","menu_bg":"#2d2d2d","menu_fg":"#dddddd","active_bg":"#094771","active_fg":"#ffffff","btn_bg":"#333333","btn_fg":"#ffffff","btn_active":"#444444","entry_bg":"#252526","entry_border":"#3c3c3c","border":"#3c3c3c","line_num_bg":"#252526","line_num_fg":"#858585","caret_line":"#25374e","modified_bar":"#5899e2","bracket_match_bg":"#3e5a78",
    "search_hit_bg":"#fff280","search_hit_dark_bg":"#605000",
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
    "lang_section": "#c586c0",
    "lang_type": "#4ec9b0",
    "cpp_disabled": "#666666",
    "notebook_bg": "#1e1e1e",
    "notebook_border": "#3c3c3c",
    "notebook_tab_bg": "#333333",
    "notebook_tab_fg": "#d4d4d4",
    "notebook_tab_selected_bg": "#1e1e1e",
    "notebook_tab_selected_fg": "#ffffff",
    "notebook_tab_active_bg": "#094771",
    "notebook_tab_active_fg": "#ffffff",
    "notebook_light": "#1e1e1e",
    "notebook_dark": "#1e1e1e",
    "notebook_trough": "#1e1e1e",
}
PYG_TOKEN_MAP = {}
PYG_TAG_NAMES = [
    "lang_keyword", "lang_class", "lang_func", "lang_builtin",
    "lang_string", "lang_comment", "lang_number", "lang_op", "lang_punc"
]
POPULAR_LEXERS = [
    "text", "cpp", "c", "python", "java", "javascript", "typescript",
    "go", "rust", "csharp", "php", "ruby", "kotlin", "swift",
    "html", "xml", "css", "scss", "json", "yaml", "toml", "ini",
    "markdown", "sql", "bash", "powershell", "batch",
    "docker", "make", "cmake", "diff", "lua", "perl", "r",
    "verilog", "systemverilog", "vhdl", "terraform", "hcl",
]
PAIR_MAP = {'(': ')', '[': ']', '{': '}', '"': '"', "'": "'"}
MACRO_INSERT = "insert"
MACRO_DELETE = "delete"
MACRO_REPLACE = "replace"
MACRO_SET_CURSOR = "set_cursor"
MACRO_SELECT = "select"
class MacroRecorder:
    def __init__(self, editor=None):
        self.editor = editor
        self.core = editor.core if editor else None
        self._handle = None
        if self.core and hasattr(self.core, "macro_create"):
            self._handle = self.core.macro_create()
    @property
    def recording(self):
        if self._handle and self.core:
            return self.core.macro_is_recording(self._handle)
        return False
    def start(self):
        if self._handle and self.core:
            self.core.macro_start(self._handle)
    def stop(self):
        if self._handle and self.core:
            self.core.macro_stop(self._handle)
    def record(self, op):
        if not self._handle or not self.core or not self.recording:
            return
        self.core.macro_record_op(
            self._handle,
            op.get("type", ""),
            op.get("index", ""),
            op.get("start", ""),
            op.get("end", ""),
            op.get("text", "")
        )
    def has_ops(self):
        return bool(self._handle and self.core and self.core.macro_op_count(self._handle) > 0)
    def compress(self):
        if self._handle and self.core:
            self.core.macro_compress(self._handle)
    def save_to_file(self, path):
        if not self._handle or not self.core:
            raise RuntimeError("Macro engine unavailable")
        self.core.macro_stop(self._handle)
        js = self.core.macro_to_json(self._handle)
        with open(path, "w", encoding="utf-8") as f:
            f.write(js)
    def load_from_file(self, path):
        if not self._handle or not self.core:
            raise RuntimeError("Macro engine unavailable")
        with open(path, "r", encoding="utf-8") as f:
            js = f.read()
        self.core.macro_from_json(self._handle, js)
    def destroy(self):
        if self._handle and self.core:
            self.core.macro_destroy(self._handle)
            self._handle = None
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
                theme = DARK if is_dark else LIGHT
                cap_color = theme.get("titlebar_bg") or theme.get("bg") or ("#1e1e1e" if is_dark else "#ffffff")
                txt_color = theme.get("titlebar_fg") or theme.get("fg") or ("#d4d4d4" if is_dark else "#1f2328")
                cap_val = wintypes.DWORD(_hex_to_colorref(cap_color, tk_win))
                txt_val = wintypes.DWORD(_hex_to_colorref(txt_color, tk_win))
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
def _is_valid_color(val):
    if not isinstance(val, str):
        return False
    v = val.strip()
    if not v:
        return False
    if v.startswith("#"):
        h = v[1:]
        return len(h) in (3, 4, 6, 8) and all(c in "0123456789abcdefABCDEF" for c in h)
    return v.replace(" ", "").isalpha()
def _parse_theme_data(data, base_dir=""):
    base = str(data.get("base", data.get("mode", "both"))).lower()
    if base not in ("light", "dark", "both"):
        base = "both"
    if not isinstance(data, dict):
        raise ValueError("Theme file must contain a JSON object.")
    allowed_keys = set(LIGHT.keys()) | set(DARK.keys()) | {"titlebar_bg", "titlebar_fg"}
    theme = {
        "name": str(data.get("name", "Imported Theme")),
        "mode": base,
        "light": {},
        "dark": {},
        "icon": {"file": None, "default": {}, "light": {}, "dark": {}},
    }
    base = str(data.get("base", "both")).lower()
    colors = data.get("colors")
    colors_light = data.get("colors_light")
    colors_dark = data.get("colors_dark")
    def _clean_colors(src):
        out = {}
        if isinstance(src, dict):
            for k, v in src.items():
                if k in allowed_keys and _is_valid_color(v):
                    out[k] = v.strip()
        return out
    if isinstance(colors, dict):
        cc = _clean_colors(colors)
        if base == "light":
            theme["light"].update(cc)
        elif base == "dark":
            theme["dark"].update(cc)
        else:
            theme["light"].update(cc)
            theme["dark"].update(cc)
    if isinstance(colors_light, dict):
        theme["light"].update(_clean_colors(colors_light))
    if isinstance(colors_dark, dict):
        theme["dark"].update(_clean_colors(colors_dark))
    icon = data.get("icon")
    if isinstance(icon, str):
        icon = {"file": icon}
    if isinstance(icon, dict):
        f = icon.get("file")
        if isinstance(f, str) and f.strip():
            p = f.strip()
            if not os.path.isabs(p):
                p = os.path.normpath(os.path.join(base_dir, p))
            theme["icon"]["file"] = p
        for key in ("bg_color", "paper_color", "line_color"):
            if key in icon and _is_valid_color(icon[key]):
                theme["icon"]["default"][key] = icon[key].strip()
        for mode in ("light", "dark"):
            sub = icon.get(mode)
            if isinstance(sub, dict):
                for key in ("bg_color", "paper_color", "line_color"):
                    if key in sub and _is_valid_color(sub[key]):
                        theme["icon"][mode][key] = sub[key].strip()
    return theme
def _hex_to_colorref(hex_color: str, widget=None) -> int:
    if isinstance(hex_color, str) and hex_color.startswith("#"):
        h = hex_color.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) >= 6:
            r = int(h[0:2], 16)
            g = int(h[2:4], 16)
            b = int(h[4:6], 16)
            return r | (g << 8) | (b << 16)
    if widget is not None:
        try:
            r, g, b = widget.winfo_rgb(hex_color)
            return (r >> 8) | ((g >> 8) << 8) | ((b >> 8) << 16)
        except Exception:
            pass
    return 0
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
            "fold_enabled": True,
            "zoom_percent": 100,
            "output_height": 180,
            "custom_theme": None,
            "recent_files": [],
            "session": None}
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
    def __init__(self, master, text_widget, dark=False, clear_hit_callback=None, prepare_edit_callback=None):
        super().__init__(master)
        self.text = text_widget
        self.master_ref = master
        self.clear_hit_callback = clear_hit_callback
        self.prepare_edit_callback = prepare_edit_callback
        self.title("Find & Replace")
        self.transient(master)
        self.resizable(False, False)
        self.dark = dark
        self._core = get_core()
        self.flat_buttons = []
        self._match_list = []
        self._match_idx = -1
        self._rebuild_after = None
        self._pat_cache_key = None
        self._pat_cache = None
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
        cb = lambda *a: self._schedule_rebuild()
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
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
            self._rebuild_after = None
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
        key = (needle, bool(use_re), bool(match_case))
        if key == self._pat_cache_key and self._pat_cache is not None:
            return self._pat_cache
        flags = 0
        if not match_case:
            flags |= re.IGNORECASE
        pat = re.compile(needle if use_re else re.escape(needle), flags=flags)
        self._pat_cache_key = key
        self._pat_cache = pat
        return pat
    def _schedule_rebuild(self):
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
        self._rebuild_after = self.after(120, self._flush_rebuild)
    def _flush_rebuild(self):
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
            self._rebuild_after = None
        self._rebuild_match_list()
    def _rebuild_match_list(self):
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
            self._rebuild_after = None
        needle = self.find_var.get()
        try:
            self.text.tag_remove("search_hit_under", "1.0", tk.END)
            self.text.tag_remove("search_hit_current", "1.0", tk.END)
        except tk.TclError:
            pass
        self._match_list = []
        self._match_idx = -1
        if not needle.strip():
            self._update_match_count()
            return
        full_text = self.text.get("1.0", "end-1c")
        ranges = self._core.find_all(
            full_text, needle, self.use_regex.get(), self.match_case.get()
        )
        if ranges:
            self._match_list = [(s, e) for s, e in ranges]
            tag_limit = min(len(self._match_list), 5000)
            try:
                for s, e in self._match_list[:tag_limit]:
                    self.text.tag_add("search_hit_under", f"1.0+{s}c", f"1.0+{e}c")
            except tk.TclError:
                pass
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
        s, e = self._match_list[idx]
        pos, end_idx = f"1.0+{s}c", f"1.0+{e}c"
        self._match_idx = idx
        self.text.tag_remove("search_hit_current", "1.0", tk.END)
        self.text.tag_add("search_hit_current", pos, end_idx)
        self.text.tag_remove("sel", "1.0", tk.END)
        self.text.tag_add("sel", pos, end_idx)
        self.text.mark_set(tk.INSERT, pos)
        self.text.see(pos)
    def find_next(self, event=None):
        if self._rebuild_after is not None:
            self._flush_rebuild()
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx + 1) % len(self._match_list))
        return "break"
    def find_previous(self, event=None):
        if self._rebuild_after is not None:
            self._flush_rebuild()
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
        if self.use_regex.get():
            new_text, cnt = self._core.replace_all(
                sel_txt, needle, repl_raw, True, self.match_case.get()
            )
            if new_text is None:
                ModernMessageBox(self, "Replace Error", "Invalid regular expression.", dark=self.dark)
                return "break"
            if cnt == 0:
                new_text = sel_txt
        else:
            new_text = repl_raw
        if self.prepare_edit_callback:
            self.prepare_edit_callback()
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
        new_text, count = self._core.replace_all(
            full_text, needle, repl_raw, self.use_regex.get(), self.match_case.get()
        )
        if new_text is None:
            ModernMessageBox(self, "Replace Error", "Invalid regular expression.", dark=self.dark)
            return "break"
        if self.prepare_edit_callback:
            self.prepare_edit_callback()
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", new_text)
        self._rebuild_match_list()
        ModernMessageBox(self, "Replace", f"Replaced {count} occurrences.", dark=self.dark)
        return "break"
class FindInFilesDialog(tk.Toplevel):
    def __init__(self, master, dark=False, initial_folder="", on_open=None):
        super().__init__(master)
        self.master_ref = master
        self.dark = dark
        self.on_open = on_open
        self._core = get_core()
        self.flat_buttons = []
        self.results = []
        self._searching = False
        self._result_queue = queue.Queue()
        self.title("Find in Files")
        self.transient(master)
        self.configure(bg=(DARK if dark else LIGHT)["bg"])
        self.match_case = tk.BooleanVar(value=False)
        self.use_regex = tk.BooleanVar(value=False)
        self.recursive = tk.BooleanVar(value=True)
        self.folder_var = tk.StringVar(value=initial_folder or "")
        self.find_var = tk.StringVar()
        self.types_var = tk.StringVar(value="*.*")
        self._build_ui()
        self.find_entry.focus_set()
        self.bind("<Escape>", lambda e: self.destroy())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        set_win_title_theme(self, self.dark)
    def _get_cur_color(self):
        return DARK if self.dark else LIGHT
    def _build_ui(self):
        c = self._get_cur_color()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(4, weight=1)
        pad_x, pad_y = 12, 6
        def mk_label(text, row):
            tk.Label(self, text=text, bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).grid(
                row=row, column=0, sticky="e", padx=(pad_x, 6), pady=pad_y)
        def mk_entry(var, row, width=54):
            e = tk.Entry(self, textvariable=var, width=width,
                         bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                         relief="flat", highlightthickness=1,
                         highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                         font=("Segoe UI", 9))
            e.grid(row=row, column=1, sticky="we", padx=(0, pad_x), pady=pad_y, ipady=3)
            e.bind("<Return>", self._start_search)
            return e
        mk_label("Find:", 0)
        self.find_entry = mk_entry(self.find_var, 0)
        mk_label("Folder:", 1)
        folder_frame = tk.Frame(self, bg=c["bg"])
        folder_frame.grid(row=1, column=1, sticky="we", padx=(0, pad_x), pady=pad_y)
        folder_frame.grid_columnconfigure(0, weight=1)
        self.folder_entry = tk.Entry(folder_frame, textvariable=self.folder_var,
                                     bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                     relief="flat", highlightthickness=1,
                                     highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                                     font=("Segoe UI", 9))
        self.folder_entry.grid(row=0, column=0, sticky="we", ipady=3)
        btn_browse, fn_browse = create_flat_button(folder_frame, "Browse...", self._browse, self._get_cur_color)
        btn_browse.grid(row=0, column=1, padx=(6, 0))
        self.flat_buttons.append((btn_browse, fn_browse))
        mk_label("Files:", 2)
        self.types_entry = mk_entry(self.types_var, 2)
        chk_frame = tk.Frame(self, bg=c["bg"])
        chk_frame.grid(row=3, column=1, sticky="we", padx=(0, pad_x), pady=(pad_y, pad_y))
        self.chk_case = ModernCheckbox(chk_frame, "Match case", self.match_case, dark=self.dark)
        self.chk_case.pack(side="left", padx=(0, 15))
        self.chk_regex = ModernCheckbox(chk_frame, "Regex", self.use_regex, dark=self.dark)
        self.chk_regex.pack(side="left", padx=(0, 15))
        self.chk_rec = ModernCheckbox(chk_frame, "Include subfolders", self.recursive, dark=self.dark)
        self.chk_rec.pack(side="left")
        list_frame = tk.Frame(self, bg=c["bg"])
        list_frame.grid(row=4, column=0, columnspan=2, sticky="nsew", padx=pad_x, pady=pad_y)
        self.lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Consolas", 9), activestyle="none", height=16,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=self.lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.pack(side="right", fill="y")
        hsb = ModernScrollbar(list_frame, orient=tk.HORIZONTAL, command=self.lb.xview)
        hsb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        hsb.pack(side="bottom", fill="x")
        self.lb.configure(yscrollcommand=sb.set, xscrollcommand=hsb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        self.lb.bind("<Double-Button-1>", lambda e: self._open_selected())
        self.lb.bind("<Return>", lambda e: self._open_selected())
        btns = tk.Frame(self, bg=c["bg"])
        btns.grid(row=5, column=0, columnspan=2, sticky="ew", padx=pad_x, pady=(0, pad_y * 2))
        for i in range(3):
            btns.grid_columnconfigure(i, weight=1)
        self.btn_search, fn1 = create_flat_button(btns, "Find All", self._start_search, self._get_cur_color)
        self.btn_search.grid(row=0, column=0, sticky="ew", padx=3)
        self.flat_buttons.append((self.btn_search, fn1))
        btn_open, fn2 = create_flat_button(btns, "Open Result", self._open_selected, self._get_cur_color)
        btn_open.grid(row=0, column=1, sticky="ew", padx=3)
        self.flat_buttons.append((btn_open, fn2))
        btn_close, fn3 = create_flat_button(btns, "Close", self.destroy, self._get_cur_color)
        btn_close.grid(row=0, column=2, sticky="ew", padx=3)
        self.flat_buttons.append((btn_close, fn3))
        self.status_lbl = tk.Label(self, text="Enter a search term and choose a folder.", bg=c["bg"],
                                   fg=c["status_fg"], font=("Segoe UI", 9), anchor="w")
        self.status_lbl.grid(row=6, column=0, columnspan=2, sticky="we", padx=pad_x, pady=(0, pad_y * 2))
        self.update_idletasks()
        w = 820
        h = max(460, self.winfo_reqheight())
        x = self.master_ref.winfo_rootx() + (self.master_ref.winfo_width() - w) // 2
        y = self.master_ref.winfo_rooty() + (self.master_ref.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
    def _browse(self):
        cur = self.folder_var.get().strip()
        init = cur if cur and os.path.isdir(cur) else None
        try:
            folder = filedialog.askdirectory(parent=self, initialdir=init) if init else filedialog.askdirectory(parent=self)
        except Exception:
            folder = None
        if folder:
            self.folder_var.set(folder)
    def _start_search(self, event=None):
        if self._searching:
            return "break"
        needle = self.find_var.get()
        folder = self.folder_var.get().strip()
        if not needle:
            self.status_lbl.config(text="Please enter text to find.")
            return "break"
        if not folder or not os.path.isdir(folder):
            self.status_lbl.config(text="Please choose a valid folder.")
            return "break"
        self._searching = True
        try:
            self.btn_search.config(state="disabled")
        except Exception:
            pass
        self.status_lbl.config(text="Searching...")
        use_re = self.use_regex.get()
        mc = self.match_case.get()
        rec = self.recursive.get()
        exts = self.types_var.get()
        core = self._core
        try:
            while True:
                self._result_queue.get_nowait()
        except queue.Empty:
            pass
        t0 = time.perf_counter()
        q = self._result_queue
        def worker():
            try:
                res = core.find_in_files(folder, needle, use_re, mc, exts, rec, 20000)
            except Exception:
                res = None
            q.put((res, time.perf_counter() - t0))
        threading.Thread(target=worker, daemon=True).start()
        self.after(40, self._poll_search)
        return "break"
    def _poll_search(self):
        try:
            res, elapsed = self._result_queue.get_nowait()
            self._finish_search(res, elapsed)
            return
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self._searching:
            try:
                self.after(40, self._poll_search)
            except tk.TclError:
                pass
    def _finish_search(self, res, elapsed):
        self._searching = False
        try:
            self.btn_search.config(state="normal")
        except Exception:
            pass
        self.results = []
        self.lb.delete(0, tk.END)
        if res is None or res[0] is None:
            self.status_lbl.config(text="Search failed (invalid regex or unreadable folder).")
            return
        matches, scanned, matched, truncated = res
        self.results = matches
        root_folder = self.folder_var.get().strip()
        for m in matches:
            p = m.get("path", "")
            try:
                rel = os.path.relpath(p, root_folder)
            except Exception:
                rel = p
            line = m.get("line", 1)
            col = m.get("col", 1)
            text = (m.get("text", "") or "").strip()
            if len(text) > 160:
                text = text[:160] + "..."
            self.lb.insert(tk.END, f"{rel}:{line}:{col}   {text}")
        ms = int(elapsed * 1000)
        if not matches:
            self.status_lbl.config(text=f"No matches in {scanned} files ({ms} ms)")
        else:
            extra = " (limit reached)" if truncated else ""
            self.status_lbl.config(
                text=f"{len(matches)} matches in {matched} files ({scanned} scanned, {ms} ms){extra}"
            )
    def _open_selected(self):
        sel = self.lb.curselection()
        if not sel:
            return
        idx = sel[0]
        if idx >= len(self.results):
            return
        m = self.results[idx]
        if self.on_open:
            self.on_open(m.get("path", ""), m.get("line", 1), m.get("col", 1), m.get("len", 0))
class Splitter(tk.Canvas):
    """Thin draggable divider shared by the diff window and the compile panel.
    orient="h": horizontal bar between top/bottom panes (drag vertically).
    orient="v": vertical bar between left/right panes (drag horizontally)."""
    THICKNESS = 7
    def __init__(self, master, orient="h", dark=False, on_drag_start=None, on_drag=None, on_drag_end=None, bg=None):
        self.orient = orient
        self.dark = dark
        self.on_drag_start = on_drag_start
        self.on_drag = on_drag
        self.on_drag_end = on_drag_end
        self._dragging = False
        self._hover = False
        c = DARK if dark else LIGHT
        self._bg = bg or c["bg"]
        self._line_color = c["border"]
        self._active_color = c["active_bg"]
        self._cur_color = self._line_color
        if orient == "h":
            super().__init__(master, height=self.THICKNESS, bg=self._bg, highlightthickness=0, bd=0, cursor="sb_v_double_arrow")
        else:
            super().__init__(master, width=self.THICKNESS, bg=self._bg, highlightthickness=0, bd=0, cursor="sb_h_double_arrow")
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
            self.create_line(0, y, w, y, fill=self._cur_color, width=1)
        else:
            x = w // 2
            self.create_line(x, 0, x, h, fill=self._cur_color, width=1)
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
    def update_theme(self, dark, bg=None):
        self.dark = dark
        c = DARK if dark else LIGHT
        self._bg = bg or c["bg"]
        self._line_color = c["border"]
        self._active_color = c["active_bg"]
        self._cur_color = self._active_color if (self._hover or self._dragging) else self._line_color
        self.configure(bg=self._bg)
        self._redraw()


class AutocompletePopup(tk.Toplevel):
    MAX_VISIBLE = 12
    def __init__(self, master, dark=False, font_family="Consolas", font_size=12, on_pick=None):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.dark = dark
        self.font_family = font_family
        self.font_size = max(12, int(font_size))
        self.on_pick = on_pick
        self._items = []
        self._sel = 0
        self._visible = False
        c = DARK if dark else LIGHT
        self.configure(bg=c["border"])
        outer = tk.Frame(self, bg=c["border"])
        outer.pack(fill="both", expand=True)
        self.inner = tk.Frame(outer, bg=c["menu_bg"])
        self.inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.listbox = tk.Listbox(
            self.inner, bg=c["menu_bg"], fg=c["menu_fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=(self.font_family, self.font_size),
            activestyle="none", relief="flat", borderwidth=0, highlightthickness=0,
            width=44, height=10, exportselection=False, selectmode="browse",
        )
        self.listbox.pack(fill="both", expand=True, padx=2, pady=2)
        self.listbox.bind("<ButtonRelease-1>", self._on_click)
        self.listbox.bind("<MouseWheel>", self._on_wheel)
    def is_visible(self):
        try:
            return bool(self._visible) and bool(self.winfo_exists())
        except tk.TclError:
            return False
    def show_items(self, items, x, y):
        if not items:
            self.hide()
            return
        self._items = list(items)
        self._sel = 0
        self.listbox.delete(0, tk.END)
        for it in self._items:
            self.listbox.insert(tk.END, it)
        visible_rows = min(len(self._items), self.MAX_VISIBLE)
        self.listbox.configure(height=visible_rows)
        self._select(0)
        self.update_idletasks()
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()
        try:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
        except tk.TclError:
            sw, sh = 1920, 1080
        if x + w > sw - 8:
            x = max(0, sw - w - 8)
        if y + h > sh - 8:
            y = max(0, y - h - 28)
        self.geometry(f"+{int(x)}+{int(y)}")
        self.deiconify()
        self._visible = True
        try:
            self.lift()
        except tk.TclError:
            pass
    def _select(self, idx):
        if not self._items:
            return
        idx = max(0, min(len(self._items) - 1, idx))
        self._sel = idx
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self.listbox.activate(idx)
        self.listbox.see(idx)
    def move(self, delta):
        if self._items:
            self._select((self._sel + delta) % len(self._items))
    def current(self):
        if 0 <= self._sel < len(self._items):
            return self._items[self._sel]
        return None
    def hide(self):
        try:
            self.withdraw()
        except tk.TclError:
            pass
        self._visible = False
        self._items = []
        self._sel = 0
    def _on_click(self, event):
        idx = self.listbox.nearest(event.y)
        if 0 <= idx < len(self._items):
            self._sel = idx
            if self.on_pick:
                self.on_pick(self._items[idx])
    def _on_wheel(self, event):
        self.move(-1 if event.delta > 0 else 1)
        return "break"
    def update_theme(self, dark):
        self.dark = dark
        c = DARK if dark else LIGHT
        self.configure(bg=c["border"])
        self.inner.configure(bg=c["menu_bg"])
        self.listbox.configure(bg=c["menu_bg"], fg=c["menu_fg"],
                               selectbackground=c["active_bg"], selectforeground=c["active_fg"])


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
        def get_c(): return DARK if self.dark else LIGHT
        btn_a, _ = create_flat_button(top_frame, "Open File A", self.load_file_a, get_c)
        btn_a.pack(side="left", padx=4)
        btn_b, _ = create_flat_button(top_frame, "Open File B", self.load_file_b, get_c)
        btn_b.pack(side="left", padx=4)
        btn_cmp, _ = create_flat_button(top_frame, "Compare", self.do_diff, get_c)
        btn_cmp.pack(side="left", padx=4)

        self.body = tk.Frame(self, bg=c["bg"])
        self.body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.pane_a = tk.Frame(self.body, bg=c["bg"])
        self.pane_b = tk.Frame(self.body, bg=c["bg"])
        self.splitter = Splitter(self.body, orient="v", dark=dark,
                                 on_drag_start=self._diff_drag_start,
                                 on_drag=self._diff_drag,
                                 on_drag_end=self._diff_drag_end, bg=c["bg"])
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
        set_win_title_theme(self, dark)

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
        c = DARK if self.dark else LIGHT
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
        c = DARK if self.dark else LIGHT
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
        self.txt_a.yview_moveto(0.0)
        self.map_a = list(range(1, len(self.file1_lines) + 1))
        self._update_gutter_widths()
        self._draw_diff_gutter("a")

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
        self.txt_b.yview_moveto(0.0)
        self.map_b = list(range(1, len(self.file2_lines) + 1))
        self._update_gutter_widths()
        self._draw_diff_gutter("b")

    def do_diff(self):
        self.txt_a.delete("1.0", tk.END)
        self.txt_b.delete("1.0", tk.END)
        text_a = "\n".join(self.file1_lines)
        text_b = "\n".join(self.file2_lines)
        diff_str = self.core.diff_text(text_a, text_b)
        if diff_str is None:
            ModernMessageBox(self, "Error", "Failed to compare files (maybe too large).", dark=self.dark)
            return
        map_a = []
        map_b = []
        na = nb = 0
        for line in diff_str.splitlines():
            prefix = line[:2]
            content = line[2:]
            if prefix == "- ":
                na += 1
                map_a.append(na)
                map_b.append(None)
                self.txt_a.insert(tk.END, content + "\n", "del_line")
                self.txt_b.insert(tk.END, "\n")
            elif prefix == "+ ":
                nb += 1
                map_a.append(None)
                map_b.append(nb)
                self.txt_a.insert(tk.END, "\n")
                self.txt_b.insert(tk.END, content + "\n", "add_line")
            elif prefix == "  ":
                na += 1
                nb += 1
                map_a.append(na)
                map_b.append(nb)
                self.txt_a.insert(tk.END, content + "\n")
                self.txt_b.insert(tk.END, content + "\n")
        self.map_a = map_a
        self.map_b = map_b
        self.txt_a.yview_moveto(0.0)
        self.txt_b.yview_moveto(0.0)
        self._update_gutter_widths()
        self.after_idle(lambda: (self._draw_diff_gutter("a"), self._draw_diff_gutter("b")))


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
        try:
            self.base_font_size = int(self.cfg.get("font_size", DEFAULT_FONT_SIZE) or DEFAULT_FONT_SIZE)
        except (TypeError, ValueError):
            self.base_font_size = DEFAULT_FONT_SIZE
        self.base_font_size = max(6, min(72, self.base_font_size))
        try:
            self.zoom_percent = int(self.cfg.get("zoom_percent", 100))
        except (TypeError, ValueError):
            self.zoom_percent = 100
        self.zoom_percent = max(50, min(500, self.zoom_percent))
        self.font_size = self._calc_font_size()
        self.fold_enabled = bool(self.cfg.get("fold_enabled", True))
        self._ac_popup = None
        self._ac_after_id = None
        self._output_blanks = []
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
        self.core = get_core()
        self.macro_recorder = MacroRecorder(self)
        self._macro_snapshot = None
        self._macro_last_cursor = "1.0"
        self._macro_last_sel = None
        self._macro_applying = False
        self.tabs = []
        self.root.rowconfigure(1, weight=1)
        self.root.rowconfigure(2, weight=0)
        self.root.rowconfigure(3, weight=0)
        self.root.rowconfigure(4, weight=0)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        self._pending_dirty_line = None
        self._fold_mark_seq = 0
        self._build_menubar()
        self._build_output()
        self._build_status()
        self.icon_config = {
            "file": None,
            "light": {"bg_color": "#0078d7", "paper_color": "#ffffff", "line_color": "#0078d7"},
            "dark": {"bg_color": "#4daafc", "paper_color": "#1e1e1e", "line_color": "#4daafc"},
        }
        custom_theme = self.cfg.get("custom_theme")
        if isinstance(custom_theme, dict):
            self._merge_theme_data(custom_theme)
        self.apply_theme()
        self._bind_events()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._restore_session()
        self.root.after(50, self._sync_scrollbars)
        self._check_theme()
    def _set_read_only(self, readonly):
        if readonly and self.macro_recorder.recording:
            self.stop_macro_record()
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
            "font_family": self.font_family, "font_size": self.base_font_size,
            "zoom_percent": self.zoom_percent,
            "fold_enabled": self.fold_enabled,
            "output_height": getattr(self, "output_height", 180),
            "window_geometry": geo_val,
            "syntax_enabled": self.syntax_enabled,
            "max_highlight_size": self.max_highlight_size,
            "auto_indent": self.auto_indent,
            "auto_indent_off_by_user": self.auto_indent_off_by_user,
            "gplusplus_path": self.gplusplus_path,
            "tab_width": self.indent_size,
            "word_highlight": self.word_highlight,
            "custom_theme": self.cfg.get("custom_theme"),
            "recent_files": self.cfg.get("recent_files", []),
            "session": self.cfg.get("session"),
        })
    def _check_theme(self):
        if not self._app_running or not self.root.winfo_exists():
            return
        mode = self._theme_mode()
        if mode == "dark":
            if not self.dark_on or self.auto_theme:
                self.dark_on = True
                self.auto_theme = False
                self.apply_theme()
                if self.find_dialog and self.find_dialog.winfo_exists():
                    self.find_dialog.update_theme(self.dark_on)
                self._update_caret_line()
                self._dump_and_save_cfg()
            if self._app_running and self.root.winfo_exists():
                self._theme_check_id = self.root.after(2000, self._check_theme)
            return
        if mode == "light":
            if self.dark_on or self.auto_theme:
                self.dark_on = False
                self.auto_theme = False
                self.apply_theme()
                if self.find_dialog and self.find_dialog.winfo_exists():
                    self.find_dialog.update_theme(self.dark_on)
                self._update_caret_line()
                self._dump_and_save_cfg()
            if self._app_running and self.root.winfo_exists():
                self._theme_check_id = self.root.after(2000, self._check_theme)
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
        mode = self._theme_mode()
        if mode == "dark":
            if not self.dark_on:
                self.dark_on = True
                self.apply_theme()
            return
        if mode == "light":
            if self.dark_on:
                self.dark_on = False
                self.apply_theme()
            return
        self.dark_on = not self.dark_on
        self.auto_theme = False
        self.apply_theme()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.update_theme(self.dark_on)
        self._update_caret_line()
        self._dump_and_save_cfg()
    def toggle_auto_theme(self):
        if self._is_theme_single_mode():
            return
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
    def _theme_mode(self):
        ct = self.cfg.get("custom_theme")
        if not isinstance(ct, dict):
            return "both"
        mode = str(ct.get("mode", ct.get("base", ""))).lower()
        if mode in ("dark", "light", "both"):
            return mode
        has_light = bool(ct.get("light"))
        has_dark = bool(ct.get("dark"))
        if has_dark and not has_light:
            return "dark"
        if has_light and not has_dark:
            return "light"
        return "both"

    def _is_theme_dark_only(self):
        return self._theme_mode() == "dark"

    def _is_theme_light_only(self):
        return self._theme_mode() == "light"

    def _is_theme_single_mode(self):
        return self._theme_mode() in ("dark", "light")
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
    def _macro_cursor_and_sel(self):
        try:
            cur = self.text.index(tk.INSERT)
            if self.text.tag_ranges("sel"):
                s = self.text.index("sel.first")
                e = self.text.index("sel.last")
            else:
                s = e = None
            return cur, s, e
        except tk.TclError:
            return "1.0", None, None

    def _macro_record_cursor_state(self, event=None):
        if (not self.macro_recorder.recording or self._macro_applying or
                self.read_only_mode or getattr(self, "is_settings_tab", False)):
            return
        if event is not None and event.widget is not self.text:
            return
        cur, s, e = self._macro_cursor_and_sel()
        if s is not None and e is not None and s != e:
            if (s, e) != self._macro_last_sel:
                self.macro_recorder.record({
                    "type": MACRO_SELECT, "start": s, "end": e
                })
                self._macro_last_sel = (s, e)
                self._macro_last_cursor = cur
        else:
            if cur != self._macro_last_cursor:
                self.macro_recorder.record({
                    "type": MACRO_SET_CURSOR, "index": cur
                })
                self._macro_last_cursor = cur
                self._macro_last_sel = None

    def _macro_record_explicit(self, op):
        if not self.macro_recorder.recording or self._macro_applying:
            return
        self.macro_recorder.record(op)

    def _macro_refresh_snapshot(self):
        if self.macro_recorder.recording and not self._macro_applying:
            try:
                self._macro_snapshot = self.text.get("1.0", "end-1c")
                cur, s, e = self._macro_cursor_and_sel()
                self._macro_last_cursor = cur
                self._macro_last_sel = (s, e) if (s and e and s != e) else None
            except tk.TclError:
                pass

    def _macro_handle_text_diff(self):
        if (not self.macro_recorder.recording or self._macro_applying or
                self.read_only_mode or getattr(self, "is_settings_tab", False)):
            return
        if self._macro_snapshot is None:
            self._macro_snapshot = self.text.get("1.0", "end-1c")
            return
        try:
            new = self.text.get("1.0", "end-1c")
        except tk.TclError:
            return
        old = self._macro_snapshot
        if new == old:
            return
        n_old, n_new = len(old), len(new)
        p = 0
        limit = min(n_old, n_new)
        while p < limit and old[p] == new[p]:
            p += 1
        s = 0
        while (s < n_old - p and s < n_new - p and
               old[n_old - 1 - s] == new[n_new - 1 - s]):
            s += 1
        old_end = n_old - s
        new_end = n_new - s
        removed = old[p:old_end]
        added = new[p:new_end]
        if removed and added:
            op = {
                "type": MACRO_REPLACE,
                "start": f"1.0+{p}c",
                "end": f"1.0+{old_end}c",
                "text": added
            }
        elif added:
            op = {
                "type": MACRO_INSERT,
                "index": f"1.0+{p}c",
                "text": added
            }
        elif removed:
            op = {
                "type": MACRO_DELETE,
                "start": f"1.0+{p}c",
                "end": f"1.0+{old_end}c"
            }
        else:
            self._macro_snapshot = new
            return

        self.macro_recorder.record(op)
        self._macro_snapshot = new

    def start_macro_record(self, event=None):
        if self.read_only_mode:
            ModernMessageBox(self.root, "Macro", "Cannot record in read-only mode.",
                             dark=self.dark_on)
            return "break"
        if getattr(self, "is_settings_tab", False) or not getattr(self, "text", None):
            return "break"
        if self.macro_recorder.recording:
            return self.stop_macro_record(event)
        self.macro_recorder.start()
        try:
            self._macro_snapshot = self.text.get("1.0", "end-1c")
        except tk.TclError:
            self._macro_snapshot = ""
        cur, s, e = self._macro_cursor_and_sel()
        self._macro_last_cursor = cur
        self._macro_last_sel = (s, e) if (s and e and s != e) else None
        self._update_title()
        self._update_status()
        return "break"

    def stop_macro_record(self, event=None):
        if not self.macro_recorder.recording:
            return "break"
        self._macro_handle_text_diff()
        self._macro_record_cursor_state()
        self.macro_recorder.stop()
        self._macro_snapshot = None
        self._update_title()
        self._update_status()
        return "break"

    def toggle_macro_record(self, event=None):
        if self.macro_recorder.recording:
            return self.stop_macro_record(event)
        return self.start_macro_record(event)

    def _macro_apply_op(self, op):
        t = op.get("type")
        if t == MACRO_INSERT:
            idx = op["index"]
            txt = op.get("text", "")
            if not txt:
                return
            self.text.insert(idx, txt)
            self.text.mark_set(tk.INSERT, f"{idx}+{len(txt)}c")
            self.text.see(tk.INSERT)
        elif t == MACRO_DELETE:
            s, e = op["start"], op["end"]
            self.text.delete(s, e)
            self.text.mark_set(tk.INSERT, s)
            self.text.see(s)
        elif t == MACRO_REPLACE:
            s, e = op["start"], op["end"]
            txt = op.get("text", "")
            self.text.delete(s, e)
            if txt:
                self.text.insert(s, txt)
            self.text.mark_set(tk.INSERT, f"{s}+{len(txt)}c")
            self.text.see(tk.INSERT)
        elif t == MACRO_SET_CURSOR:
            idx = op["index"]
            self.text.mark_set(tk.INSERT, idx)
            self.text.see(idx)
        elif t == MACRO_SELECT:
            s, e = op["start"], op["end"]
            self.text.tag_remove("sel", "1.0", tk.END)
            self.text.tag_add("sel", s, e)
            self.text.mark_set(tk.INSERT, e)
            self.text.see(s)
        else:
            raise ValueError(f"Unknown macro op: {t}")

    def play_macro(self, event=None, count=1):
        if self.read_only_mode:
            ModernMessageBox(self.root, "Macro", "Cannot play macro in read-only mode.",
                             dark=self.dark_on)
            return "break"
        if getattr(self, "is_settings_tab", False) or not getattr(self, "text", None):
            return "break"
        if self.macro_recorder.recording:
            self.stop_macro_record()
        self.macro_recorder.compress()
        if not self.macro_recorder.has_ops():
            ModernMessageBox(self.root, "Macro", "No macro recorded or loaded.",
                             dark=self.dark_on)
            return "break"
        try:
            count = int(count)
        except Exception:
            count = 1
        if count < 1:
            return "break"

        content = self.text.get("1.0", "end-1c")
        result = self.core.macro_play(self.macro_recorder._handle, content, count)
        if result is None:
            return "break"
        new_text, cursor, sel_start, sel_end, has_sel = result

        self._macro_applying = True
        old_suppress = self._suppress_modified
        self._suppress_modified = True
        try:
            self.text.edit_separator()
            if new_text != content:
                self.text.delete("1.0", tk.END)
                self.text.insert("1.0", new_text)
            try:
                if has_sel:
                    self.text.tag_remove("sel", "1.0", tk.END)
                    self.text.tag_add("sel", f"1.0+{sel_start}c", f"1.0+{sel_end}c")
                self.text.mark_set(tk.INSERT, f"1.0+{cursor}c")
                self.text.see(tk.INSERT)
            except tk.TclError:
                pass
            self.text.edit_separator()
        finally:
            self._suppress_modified = old_suppress
            try:
                self.text.edit_modified(False)
            except tk.TclError:
                pass

        self._set_modified(True)
        self._update_line_numbers()
        self._schedule_recount()
        self._update_caret_line()
        self._highlight_code_incremental(full=True)
        self._update_status()
        self.root.after(20, lambda: setattr(self, "_macro_applying", False))
        return "break"
    def repeat_macro_dialog(self, event=None):
        if not self.macro_recorder.has_ops():
            ModernMessageBox(self.root, "Macro", "No macro recorded or loaded.",
                             dark=self.dark_on)
            return "break"
        dlg = tk.Toplevel(self.root)
        dlg.title("Repeat Macro")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        tk.Label(dlg, text="Repeat count (1 - 1000):",
                 bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=20, pady=(15, 5))
        var = tk.StringVar(value="2")
        entry = tk.Entry(dlg, textvariable=var, width=10, bg=c["entry_bg"],
                         fg=c["fg"], insertbackground=c["fg"], relief="flat",
                         highlightthickness=1, highlightbackground=c["entry_border"],
                         font=("Segoe UI", 9))
        entry.pack(padx=20, pady=5)
        entry.select_range(0, tk.END)
        entry.focus_set()

        def get_c():
            return DARK if self.dark_on else LIGHT

        def ok():
            try:
                n = int(var.get().strip())
                if not (1 <= n <= 1000):
                    raise ValueError
            except ValueError:
                ModernMessageBox(dlg, "Error", "Please enter a number between 1 and 1000.",
                                 dark=self.dark_on)
                return
            dlg.destroy()
            self.play_macro(count=n)

        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(14, 15), padx=20, fill="x")
        btn_ok, _ = create_flat_button(frm, "OK", ok, get_c)
        btn_ok.pack(side="left", fill="x", expand=True, padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", dlg.destroy, get_c)
        btn_cancel.pack(side="left", fill="x", expand=True, padx=4)
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w, h = 300, dlg.winfo_height()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        dlg.wait_window()
        return "break"

    def save_macro_dialog(self, event=None):
        if not self.macro_recorder.has_ops():
            ModernMessageBox(self.root, "Macro", "No macro recorded or loaded.",
                             dark=self.dark_on)
            return "break"
        path = filedialog.asksaveasfilename(
            title="Save Macro", defaultextension=".json",
            filetypes=[("Macro JSON (*.json)", "*.json"), ("All Files (*.*)", "*.*")])
        if not path:
            return "break"
        try:
            self.macro_recorder.save_to_file(path)
        except Exception as e:
            ModernMessageBox(self.root, "Save Macro Error",
                             f"Failed to save macro:\n{e}", dark=self.dark_on)
            return "break"
        return "break"

    def load_macro_dialog(self, event=None):
        path = filedialog.askopenfilename(
            title="Load Macro",
            filetypes=[("Macro JSON (*.json)", "*.json"), ("All Files (*.*)", "*.*")])
        if not path:
            return "break"
        try:
            if self.macro_recorder.recording:
                self.stop_macro_record()
            self.macro_recorder.load_from_file(path)
        except Exception as e:
            ModernMessageBox(self.root, "Load Macro Error",
                             f"Failed to load macro:\n{e}", dark=self.dark_on)
            return "break"
        self._update_status()
        return "break"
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
        if self.highlight_caret_line:
            c = DARK if self.dark_on else LIGHT
            self.text.tag_configure("caretline", background=c["caret_line"])
            line = self.text.index(tk.INSERT).split(".")[0]
            self.text.tag_add("caretline", f"{line}.0", f"{line}.end")
        self._update_bracket_match(event)
    def _update_bracket_match(self, event=None):
        t = getattr(self, "text", None)
        if t is None:
            return
        try:
            t.tag_remove("bracket_match", "1.0", tk.END)
        except tk.TclError:
            return
        if self.read_only_mode:
            return
        try:
            ins = t.index(tk.INSERT)
            ch_left = t.get(f"{ins} - 1c", ins) if t.compare(ins, ">", "1.0") else ""
            ch_right = t.get(ins, f"{ins} + 1c")
        except tk.TclError:
            return
        brackets = "()[]{}"
        if ch_right not in brackets and ch_left not in brackets:
            return
        try:
            content = t.get("1.0", "end-1c")
            if len(content) > 1024 * 1024:
                return
            cursor_pos = len(t.get("1.0", ins))
        except tk.TclError:
            return
        res = self.core.find_matching_bracket(content, cursor_pos)
        if not res:
            return
        s, e = res
        try:
            c = DARK if self.dark_on else LIGHT
            t.tag_configure("bracket_match", background=c.get("bracket_match_bg", "#b4d8ff"))
            t.tag_add("bracket_match", f"1.0+{s}c", f"1.0+{s+1}c")
            t.tag_add("bracket_match", f"1.0+{e}c", f"1.0+{e+1}c")
            t.tag_raise("bracket_match")
        except tk.TclError:
            return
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
        ranges = self.core.find_word(content, sel)
        for s, e in ranges:
            self.text.tag_add("word_highlight", f"1.0+{s}c", f"1.0+{e}c")
    def _on_text_modified(self, event):
        if getattr(self, "_macro_applying", False):
            try:
                self.text.edit_modified(False)
            except tk.TclError:
                pass
            return "break"
        if event is not None and event.widget is not self.text:
            try:
                event.widget.edit_modified(False)
            except tk.TclError:
                pass
            return "break"
        try:
            if event is not None and not event.widget.edit_modified():
                return "break"
        except (tk.TclError, AttributeError):
            pass
        if self._suppress_modified or self.read_only_mode:
            self.text.edit_modified(False)
            return "break"

        idx_tab = self.notebook.index(self.notebook.select()) if self.tabs else -1
        if 0 <= idx_tab < len(self.tabs):
            tab = self.tabs[idx_tab]
            try:
                cur_line = int(self.text.index(tk.INSERT).split(".")[0])
            except tk.TclError:
                cur_line = 1
            for sline in list(tab.get("folded_starts", set())):
                eline = tab.get("fold_starts", {}).get(sline)
                if eline is not None and sline < cur_line <= eline:
                    self._expand_fold_at_line(tab, sline)
                    self._apply_fold_tags(tab)
                    break

        if self.macro_recorder.recording:
            self._macro_handle_text_diff()
        cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        self.modified_lines.add(cur_line)
        self.text.edit_modified(False)
        self.text.tag_remove("word_highlight", "1.0", tk.END)
        self._set_modified(True)
        self._update_line_numbers()
        self._schedule_recount()
        self._trigger_syntax_highlight(dirty_line=cur_line)
        if self.show_whitespace:
            if getattr(self, "_ws_rebuild_id", None):
                try: self.root.after_cancel(self._ws_rebuild_id)
                except Exception: pass
            self._ws_rebuild_id = self.root.after(500, self._update_whitespace_tags)
        if self.find_dialog and self.find_dialog.winfo_exists():
            if getattr(self, "_find_rebuild_id", None):
                try: self.root.after_cancel(self._find_rebuild_id)
                except Exception: pass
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

            font = tkfont.Font(family="Segoe UI", size=9)
            tab_x = 0
            for i in range(idx):
                ti = self.notebook.tab(i, "text") or ""
                tab_x += max(24, font.measure(ti) + 20)

            cur_text = self.notebook.tab(idx, "text") or ""
            tab_w = max(24, font.measure(cur_text) + 20)
            bbox = self.notebook.bbox(idx)
            if bbox and len(bbox) == 4:
                bx, by, bw, bh = bbox
                if bw > 32 and abs(bw - tab_w) < max(tab_w, 64):
                    tab_x, tab_w = bx, bw
            if tab_w >= 32 and event.x >= tab_x + tab_w - 24:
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
            ("Undo", "Ctrl+Z", self._edit_cmd_undo),
            ("Redo", "Ctrl+Y", self._edit_cmd_redo),
            None,
            ("Cut", "Ctrl+X", self._edit_cmd_cut, None, lambda: not has_selection),
            ("Copy", "Ctrl+C", lambda: self.text.event_generate("<<Copy>>"), None, lambda: not has_selection),
            ("Paste", "Ctrl+V", self._edit_cmd_paste),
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
                ("Undo", "Ctrl+Z", self._edit_cmd_undo, None, lambda: self.read_only_mode),
                ("Redo", "Ctrl+Y", self._edit_cmd_redo, None, lambda: self.read_only_mode),
                None,
                ("Cut", "Ctrl+X", self._edit_cmd_cut, None, lambda: self.read_only_mode or no_sel()),
                ("Copy", "Ctrl+C", lambda: self.text.event_generate("<<Copy>>"), None, no_sel),
                ("Paste", "Ctrl+V", self._edit_cmd_paste, None, lambda: self.read_only_mode),
                ("Delete", "Del", self.delete_selection, None, lambda: self.read_only_mode or no_sel()),
                None,
                ("Find...", "Ctrl+F", self.show_find),
                ("Replace...", "Ctrl+H", self.show_find),
                ("Find in Files...", "Ctrl+Shift+F", self.show_find_in_files),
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
                None,
                ("Macro Recording", "Ctrl+Shift+R", self.toggle_macro_record,
                 lambda: self.macro_recorder.recording),
                ("Play Macro", "Ctrl+Shift+M", self.play_macro, None,
                 lambda: self.read_only_mode or not self.macro_recorder.has_ops()),
                ("Repeat Macro...", "", self.repeat_macro_dialog, None,
                 lambda: self.read_only_mode or not self.macro_recorder.has_ops()),
                ("Save Macro...", "", self.save_macro_dialog, None,
                 lambda: not self.macro_recorder.has_ops()),
                ("Load Macro...", "", self.load_macro_dialog),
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
                ("Import Theme...", "", self.import_theme_dialog),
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
                ("Code Folding", "", self.toggle_folding, lambda: self.fold_enabled),
                ("Change Language...", "", self.change_language),
                ("Set Max Highlight Size...", "", self.set_max_highlight_size),
                ("Font...", "", self.choose_font),
                ("Auto Indent", "", self.toggle_auto_indent, lambda: self.auto_indent, lambda: self.read_only_mode or not detect_cpp(self.filename)),
                None,
                ("Dark Mode", "", self.toggle_theme,
                 lambda: self.dark_on,
                 lambda: self.auto_theme or self._is_theme_single_mode()),
                ("Follow System Theme", "", self.toggle_auto_theme,
                 lambda: self.auto_theme,
                 lambda: self._is_theme_single_mode()),
                None,
                ("Preview Markdown", "Ctrl+Shift+P", self.preview_markdown),
                None,
                (f"Zoom In  [{self.zoom_percent}%]", "Ctrl++", lambda: self.zoom(10)),
                ("Zoom Out", "Ctrl+-", lambda: self.zoom(-10)),
                ("Reset Zoom (100%)", "Ctrl+0", self.reset_zoom),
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
    def _merge_theme_data(self, theme):
        if not isinstance(theme, dict):
            return
        lc = theme.get("light")
        dc = theme.get("dark")
        if isinstance(lc, dict) and lc:
            LIGHT.update({k: v for k, v in lc.items() if _is_valid_color(v)})
        if isinstance(dc, dict) and dc:
            DARK.update({k: v for k, v in dc.items() if _is_valid_color(v)})

        icon = theme.get("icon")
        if isinstance(icon, dict):
            if "file" in icon:
                f = icon.get("file")
                self.icon_config["file"] = f if (isinstance(f, str) and f) else None
            default_c = icon.get("default") or {}
            for mode_key in ("light", "dark"):
                sub = icon.get(mode_key) or {}
                for k in ("bg_color", "paper_color", "line_color"):
                    if k in sub and _is_valid_color(sub[k]):
                        self.icon_config[mode_key][k] = sub[k]
                    elif k in default_c and _is_valid_color(default_c[k]):
                        self.icon_config[mode_key][k] = default_c[k]
    def _apply_theme_data(self, theme, save=True):
        mode = str(theme.get("mode", theme.get("base", "both"))).lower()
        if mode == "dark":
            self.dark_on = True
            self.auto_theme = False
        elif mode == "light":
            self.dark_on = False
            self.auto_theme = False
        self._merge_theme_data(theme)
        if save:
            self.cfg["custom_theme"] = theme
            self._dump_and_save_cfg()
        self.apply_theme()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.update_theme(self.dark_on)
        self._update_caret_line()
        self._update_title()
    def import_theme_dialog(self, event=None):
        path = filedialog.askopenfilename(
            title="Import Theme",
            filetypes=[("Theme JSON (*.json)", "*.json"), ("All Files (*.*)", "*.*")]
        )
        if not path:
            return "break"
        self.import_theme_file(path)
        return "break"

    def import_theme_file(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            ModernMessageBox(self.root, "Theme Import Error",
                             f"Failed to read theme file:\n{e}", dark=self.dark_on)
            return False
        try:
            theme = _parse_theme_data(data, base_dir=os.path.dirname(os.path.abspath(path)))
        except Exception as e:
            ModernMessageBox(self.root, "Theme Import Error",
                             f"Invalid theme file:\n{e}", dark=self.dark_on)
            return False
        if not theme["light"] and not theme["dark"] and not theme["icon"]["file"] \
                and not theme["icon"]["default"] and not theme["icon"]["light"] and not theme["icon"]["dark"]:
            ModernMessageBox(self.root, "Theme Import Error",
                             "Theme file contains no valid color or icon settings.",
                             dark=self.dark_on)
            return False
        self._apply_theme_data(theme, save=True)
        ModernMessageBox(self.root, "Theme Imported",
                         f"Imported theme: {theme.get('name', 'Unnamed')}",
                         dark=self.dark_on)
        return True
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
    def _collect_session(self, active_index=None):
        entries = []
        try:
            if active_index is None:
                active_index = self.notebook.index(self.notebook.select())
        except tk.TclError:
            active_index = 0
        for tab in getattr(self, "tabs", []):
            txt = tab.get("text")
            if txt is None:
                continue
            try:
                if not txt.winfo_exists():
                    continue
                cursor = txt.index(tk.INSERT)
                yview = txt.yview()
                scroll = float(yview[0]) if yview else 0.0
                content = txt.get("1.0", "end-1c")
            except tk.TclError:
                continue
            path = tab.get("filename")
            modified = bool(tab.get("modified", False))
            entry = {
                "path": path,
                "cursor": cursor,
                "scroll": round(max(0.0, min(1.0, scroll)), 6),
                "modified": modified,
                "forced_lexer": tab.get("forced_lexer_name"),
                "encoding": tab.get("encoding", "utf-8"),
                "encoding_display": tab.get("encoding_display", "UTF-8"),
                "line_ending": tab.get("line_ending", "LF"),
            }
            if (not path) or modified:
                if len(content) <= 1024 * 1024:
                    entry["content"] = content
            entries.append(entry)
        try:
            active_index = int(active_index)
        except (TypeError, ValueError):
            active_index = 0
        return {"active": max(0, min(active_index, max(0, len(entries) - 1))), "tabs": entries}
    def _save_session(self, active_index=None):
        try:
            self.cfg["session"] = self._collect_session(active_index)
        except Exception:
            pass
        self._dump_and_save_cfg()
    def _apply_tab_restore_state(self, tab, cursor=None, scroll=None):
        state = tab.get("_pending_session_restore") or {}
        if cursor is None:
            cursor = state.get("cursor")
        if scroll is None:
            scroll = state.get("scroll")
        txt = tab.get("text")
        if txt is None:
            return
        try:
            if not txt.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            if cursor:
                total_lines = int(txt.index("end-1c").split(".")[0])
                line_s, _, col_s = str(cursor).partition(".")
                line = max(1, min(total_lines, int(line_s)))
                line_len = int(txt.index(f"{line}.end").split(".")[1])
                col = max(0, min(line_len, int(col_s or 0)))
                txt.mark_set(tk.INSERT, f"{line}.{col}")
                txt.tag_remove("sel", "1.0", tk.END)
        except (tk.TclError, ValueError):
            pass
        try:
            if scroll is not None:
                txt.yview_moveto(max(0.0, min(1.0, float(scroll))))
        except (tk.TclError, ValueError):
            pass
        try:
            if tab in self.tabs and self.notebook.index(self.notebook.select()) == self.tabs.index(tab):
                self._update_status()
                self._update_caret_line()
                self._update_line_numbers()
                self._sync_scrollbars()
        except tk.TclError:
            pass
    def _restore_tab_content(self, tab, entry):
        txt = tab["text"]
        content = entry.get("content") or ""
        try:
            txt.configure(undo=False)
            txt.delete("1.0", tk.END)
            txt.insert("1.0", content)
        finally:
            try:
                txt.configure(undo=True)
                txt.edit_reset()
                txt.edit_modified(False)
            except tk.TclError:
                pass
        tab["filename"] = entry.get("path")
        tab["encoding"] = entry.get("encoding", "utf-8")
        tab["encoding_display"] = entry.get("encoding_display", "UTF-8")
        tab["line_ending"] = entry.get("line_ending", "LF")
        tab["read_only"] = False
        tab["cached_total_chars"] = len(content)
        tab["modified"] = bool(entry.get("modified", False))
        tab["line_states"] = []
        tab["fold_starts"] = {}
        tab["folded_starts"].clear()
        idx = self.tabs.index(tab)
        self._update_tab_label(idx)
        try:
            if self.notebook.index(self.notebook.select()) == idx:
                self.filename = tab["filename"]
                self.modified = tab["modified"]
                self.file_encoding = tab["encoding"]
                self.file_encoding_display = tab["encoding_display"]
                self.line_ending = tab["line_ending"]
                self._update_title()
                self._update_status()
                self._highlight_code()
        except tk.TclError:
            pass
        return tab
    def _restore_session(self):
        sess = self.cfg.get("session")
        restored = 0
        active_idx = 0
        restored_tabs = []
        if isinstance(sess, dict):
            entries = sess.get("tabs")
            active_idx = sess.get("active", 0)
            if isinstance(entries, list):
                for entry in entries[:50]:
                    if not isinstance(entry, dict):
                        continue
                    path = entry.get("path")
                    content = entry.get("content")
                    cursor = entry.get("cursor")
                    scroll = entry.get("scroll", 0.0)
                    try:
                        if content is not None:
                            tab = self.add_new_tab()
                            self._restore_tab_content(tab, entry)
                        elif path and os.path.isfile(path):
                            tab = self.add_new_tab(filename=path)
                        else:
                            continue
                        forced = entry.get("forced_lexer")
                        if forced:
                            tab["forced_lexer_name"] = forced
                        tab["_pending_session_restore"] = {"cursor": cursor, "scroll": scroll}
                        if not tab.get("_loading_async"):
                            self._apply_tab_restore_state(tab)
                    except Exception:
                        continue
                    restored_tabs.append(tab)
                    restored += 1
        if restored > 0:
            try:
                ai = max(0, min(len(self.tabs) - 1, int(active_idx)))
                self.notebook.select(ai)
                self._on_tab_changed()
                active_tab = self.tabs[ai]
                self.root.after(40, lambda t=active_tab: self._apply_tab_restore_state(t))
            except Exception:
                pass
        else:
            self.add_new_tab()
    def add_new_tab(self, filename=None):
        c = DARK if self.dark_on else LIGHT
        
        frame = tk.Frame(self.notebook, bg=c["bg"])
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        
        line_numbers = tk.Canvas(frame, width=40, highlightthickness=0, bd=0, bg=c["line_num_bg"])
        line_numbers.bind("<Button-1>", self._on_gutter_click)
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
        text.tag_configure("folded", elide=True)
        self.notebook.add(frame, text="Untitled  ✕")
        self.notebook.select(frame)
        
        tab_data = {
            "frame": frame, "text": text, "line_numbers": line_numbers,
            "vbar": vbar, "hbar": hbar, "filename": None, "modified": False,
            "encoding": "utf-8", "encoding_display": "UTF-8", "line_ending": "LF",
            "current_language": "", "forced_lexer_name": None, "lexer_cache": {},
            "read_only": False, "modified_lines": set(), "cached_total_chars": 0,
            "line_states": [], "fold_starts": {}, "folded_starts": set(),
            "line_states": [], "fold_starts": {}, "folded_starts": set(),
            "folded_marks": [],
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
        if self.macro_recorder.recording:
            self.stop_macro_record()
        self._ac_close()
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
        if self.macro_recorder.recording:
            self.stop_macro_record()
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
        text.bind("<Control-Button-4>", lambda e: self.zoom(10))
        text.bind("<Control-Button-5>", lambda e: self.zoom(-10))
        text.bind("<KeyRelease>", self._update_caret_line, add="+")
        text.bind("<ButtonRelease-1>", self._update_caret_line, add="+")
        text.bind("<Tab>", self._insert_tab)
        text.bind("<Shift-Tab>", self._remove_tab)
        text.bind("<Control-slash>", self.toggle_comment_lines)
        text.bind("<BackSpace>", self._auto_pair_backspace, add="+")
        text.bind("<Map>", lambda e: self._update_line_numbers())
        text.bind("<Return>", self._on_return_dispatch, add="+")
        text.bind("<Button-3>", self._show_context_menu)
        text.bind("<ButtonRelease-1>", self._update_word_highlight, add="+")
        text.bind("<KeyRelease>", self._update_word_highlight, add="+")
        text.bind("<Down>", self._on_ac_nav, add="+")
        text.bind("<Up>", self._on_ac_nav, add="+")
        text.bind("<Escape>", self._on_ac_escape, add="+")
        text.bind("<KeyRelease>", self._on_ac_keyrelease, add="+")
        text.bind("<Button-1>", lambda e: self._ac_close(), add="+")
        text.bind("<MouseWheel>", lambda e: self._ac_close(), add="+")
        text.bind("<FocusOut>", self._on_text_focus_out, add="+")
        text.bind("<Control-Shift-K>", self.delete_current_line)
        text.bind("<Control-Shift-k>", self.delete_current_line)
        text.bind("<Control-Shift-C>", self.copy_current_line)
        text.bind("<Control-Shift-c>", self.copy_current_line)
        text.bind("<Control-Shift-D>", self.duplicate_line)
        text.bind("<Control-Shift-d>", self.duplicate_line)
        text.bind("<Alt-Up>", self.move_line_up)
        text.bind("<Alt-Down>", self.move_line_down)
        text.bind("<ButtonRelease-1>", self._macro_record_cursor_state, add="+")
        text.bind("<KeyRelease>", self._macro_record_cursor_state, add="+")

        text.bind("<Key>", self._auto_pair_char, add="+")
        text.bind("<Key>", self._on_fold_edit_key, add="+")
        text.bind("<BackSpace>", self._on_fold_edit_key, add="+")
        text.bind("<Delete>", self._on_fold_edit_key, add="+")
        text.bind("<Return>", self._on_fold_edit_key, add="+")
        text.bind("<KeyRelease>", self._ensure_cursor_visible_from_fold, add="+")
        text.bind("<ButtonRelease-1>", self._ensure_cursor_visible_from_fold, add="+")
        for seq, ev in (("<Control-v>", "<<Paste>>"), ("<Control-V>", "<<Paste>>"), ("<Control-x>", "<<Cut>>"), ("<Control-X>", "<<Cut>>"), ("<Control-z>", "<<Undo>>"), ("<Control-Z>", "<<Undo>>"), ("<Control-y>", "<<Redo>>"), ("<Control-Y>", "<<Redo>>")):
            text.bind(seq, self._guard_edit(ev))
        # Bind every application shortcut on the widget itself (widget bindtag runs before
        # the Text class bindings) and always return "break", so a Ctrl shortcut can never
        # fall through to Tk's built-in Text class handlers (which insert newlines/tabs,
        # delete characters or transpose text).
        for seq, handler in getattr(self, "_shortcut_bindings", {}).items():
            try:
                text.bind(seq, self._wrap_shortcut(handler))
            except tk.TclError:
                pass
    def _wrap_shortcut(self, handler):
        def _wrapped(event=None):
            try:
                handler(event)
            except Exception:
                pass
            return "break"
        return _wrapped
    def _disable_tk_emacs_bindings(self):
        # Tk ships Unix/Emacs key bindings on the Text/Entry/Spinbox classes that collide
        # with the editor's Windows-style Ctrl shortcuts:
        #   Ctrl+O -> insert newline        Ctrl+H -> delete previous character
        #   Ctrl+T -> transpose characters  Ctrl+K -> kill to end of line
        #   Ctrl+D -> delete forward char   Ctrl+I -> insert tab
        # Remove them for every widget class so shortcuts never modify the document.
        seqs = ("<Control-Key-o>", "<Control-Key-h>", "<Control-Key-t>",
                "<Control-Key-k>", "<Control-Key-d>", "<Control-Key-i>")
        for cls in ("Text", "Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox"):
            for seq in seqs:
                try:
                    self.root.bind_class(cls, seq, "")
                except tk.TclError:
                    pass
    def _build_output(self):
        c = DARK if self.dark_on else LIGHT
        try:
            self.output_height = max(70, int(self.cfg.get("output_height", 180)))
        except (TypeError, ValueError):
            self.output_height = 180
        self.output_splitter = Splitter(self.root, orient="h", dark=self.dark_on,
                                        on_drag_start=self._on_output_drag_start,
                                        on_drag=self._on_output_drag,
                                        on_drag_end=self._on_output_drag_end, bg=c["bg"])
        self.output_splitter.grid(row=2, column=0, sticky="ew")
        self.output_splitter.grid_remove()
        self.output_frame = tk.Frame(self.root, height=self.output_height)
        self.output_frame.grid(row=3, column=0, sticky="nsew")
        self.output_frame.grid_propagate(False)
        self.output_frame.pack_propagate(False)
        self.output_frame.grid_remove()
        
        self.output_header = tk.Frame(self.output_frame)
        self.output_header.pack(fill="x")
        self.output_title = tk.Label(self.output_header, text="Output", font=("Segoe UI", 9, "bold"), anchor="w")
        self.output_title.pack(side="left", padx=10, pady=4)
        self.output_close = tk.Label(self.output_header, text="✕", font=("Segoe UI", 10), cursor="hand2")
        self.output_close.pack(side="right", padx=10)
        self.output_close.bind("<Button-1>", lambda e: self._hide_output())
        
        self.output_text = tk.Text(self.output_frame, wrap="none", font=("Consolas", 9), relief="flat", borderwidth=0, highlightthickness=0, padx=10, pady=5)
        self.output_text.pack(fill="both", expand=True)
        self.output_text.configure(state="disabled")
    def _hide_output(self):
        try:
            self.output_frame.grid_remove()
            self.output_splitter.grid_remove()
        except tk.TclError:
            pass
    def _on_output_drag_start(self, event):
        c = DARK if self.dark_on else LIGHT
        self._output_drag_y = event.y_root
        self._output_drag_h = self.output_height
        try:
            root_h = self.root.winfo_height()
        except tk.TclError:
            root_h = 600
        self._output_drag_max = max(100, root_h - 200)
        self._output_blanks = []
        for parent in (self.notebook, self.output_frame):
            try:
                blank = tk.Frame(parent, bg=c["bg"])
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._output_blanks.append(blank)
            except tk.TclError:
                pass

    def _on_output_drag(self, event):
        dy = event.y_root - self._output_drag_y
        new_h = self._output_drag_h - dy
        new_h = max(70, min(self._output_drag_max, int(new_h)))
        if new_h != self.output_height:
            self.output_height = new_h
            try:
                self.output_frame.configure(height=new_h)
            except tk.TclError:
                pass

    def _on_output_drag_end(self, event):
        for b in self._output_blanks:
            try:
                b.destroy()
            except Exception:
                pass
        self._output_blanks = []
        try:
            self.output_frame.configure(height=self.output_height)
            self.root.update_idletasks()
        except tk.TclError:
            pass
        self.cfg["output_height"] = self.output_height
        self._dump_and_save_cfg()
        self._ac_close()
    def _build_status(self):
        bar = tk.Frame(self.root, relief="flat", bd=0, height=22)
        bar.grid(row=4, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        self.status_bar = bar
        self.root.rowconfigure(4, minsize=24)
        
        self.status_left = tk.Label(bar, text="", anchor="w", padx=12, pady=3, relief="flat", bd=0, font=("Segoe UI", 9))
        self.status_left.grid(row=0, column=0, sticky="ew")
        self.status_right = tk.Label(bar, text="", anchor="e", padx=12, pady=3, relief="flat", bd=0, font=("Segoe UI", 9))
        self.status_right.grid(row=0, column=1, sticky="e")
    def _show_output(self, msg):
        c = DARK if self.dark_on else LIGHT
        self.output_frame.configure(bg=c["status_bg"], height=self.output_height)
        self.output_header.configure(bg=c["status_bg"])
        self.output_title.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.output_close.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.output_text.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"])
        
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert("1.0", msg)
        self.output_text.configure(state="disabled")
        self.output_splitter.update_theme(self.dark_on, c["bg"])
        self.output_splitter.grid()
        self.output_frame.grid()
    def create_app_icon(self):
        try:
            file_path = self.icon_config.get("file")
            if file_path and os.path.exists(file_path):
                if file_path.lower().endswith(".ico"):
                    try:
                        self.root.iconbitmap(file_path)
                    except Exception:
                        pass
                else:
                    try:
                        icon = tk.PhotoImage(file=file_path)
                        self.root.iconphoto(True, icon)
                        self.app_icon = icon
                        return
                    except Exception:
                        pass
            mode_key = "dark" if self.dark_on else "light"
            cfg = self.icon_config.get(mode_key, {})
            bg_color = cfg.get("bg_color") or ("#4daafc" if self.dark_on else "#0078d7")
            paper_color = cfg.get("paper_color") or ("#1e1e1e" if self.dark_on else "#ffffff")
            line_color = cfg.get("line_color") or ("#4daafc" if self.dark_on else "#0078d7")
            icon = tk.PhotoImage(width=32, height=32)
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

        nb_bg = c.get("notebook_bg", c["bg"])
        nb_border = c.get("notebook_border", c["border"])
        nb_tab_bg = c.get("notebook_tab_bg", c["btn_bg"])
        nb_tab_fg = c.get("notebook_tab_fg", c["fg"])
        nb_sel_bg = c.get("notebook_tab_selected_bg", c["bg"])
        nb_sel_fg = c.get("notebook_tab_selected_fg", c["active_fg"])
        nb_act_bg = c.get("notebook_tab_active_bg", c["active_bg"])
        nb_act_fg = c.get("notebook_tab_active_fg", c["active_fg"])
        nb_light = c.get("notebook_light", nb_bg)
        nb_dark = c.get("notebook_dark", nb_bg)
        nb_trough = c.get("notebook_trough", nb_bg)

        style.configure("TNotebook",
            background=nb_bg,
            borderwidth=0,
            tabmargins=[0, 0, 0, 0],
            lightcolor=nb_light,
            darkcolor=nb_dark,
            bordercolor=nb_border,
            troughcolor=nb_trough,
        )
        style.configure("TNotebook.client",
            background=nb_bg,
            borderwidth=0,
            relief="flat",
            lightcolor=nb_light,
            darkcolor=nb_dark,
            bordercolor=nb_border,
        )
        style.configure("TNotebook.Tab",
            background=nb_tab_bg,
            foreground=nb_tab_fg,
            padding=[10, 4],
            borderwidth=0,
            lightcolor=nb_tab_bg,
            darkcolor=nb_tab_bg,
            bordercolor=nb_border,
        )
        style.map("TNotebook.Tab",
            background=[("selected", nb_sel_bg), ("active", nb_act_bg)],
            foreground=[("selected", nb_sel_fg), ("active", nb_act_fg)],
            lightcolor=[("selected", nb_sel_bg), ("active", nb_act_bg)],
            darkcolor=[("selected", nb_sel_bg), ("active", nb_act_bg)],
            bordercolor=[("selected", nb_border), ("active", nb_border)],
        )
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
            frame = tab.get("frame")
            if frame:
                frame.configure(bg=c["bg"])
            ln = tab.get("line_numbers")
            if ln:
                ln.configure(bg=c["line_num_bg"])
            vb = tab.get("vbar")
            if vb:
                vb.update_theme(c["bg"], c["border"], c["active_bg"])
            hb = tab.get("hbar")
            if hb:
                hb.update_theme(c["bg"], c["border"], c["active_bg"])
            t = tab.get("text")
            if t is None:
                continue
            t.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"],
                        selectbackground=c["select_bg"], selectforeground=c["select_fg"])
            t.tag_configure("caretline", background=c["caret_line"])
            t.tag_configure("search_hit_under", underline=True)
            t.tag_configure("search_hit_current",
                            background=c["search_hit_dark_bg"] if self.dark_on else c["search_hit_bg"],
                            underline=True)
            t.tag_configure("ws_space", background=c["active_bg"])
            t.tag_configure("ws_tab", background=c["select_bg"])
            t.tag_configure("ws_newline", background=c["status_bg"])
            t.tag_configure("word_highlight", background=c["word_highlight_bg"])
            t.tag_configure("folded", elide=True)
            t.tag_configure("bracket_match", background=c.get("bracket_match_bg", "#b4d8ff"))

            t.tag_configure("cpp_keyword", foreground=c["cpp_keyword"])
            t.tag_configure("cpp_type", foreground=c["cpp_type"])
            t.tag_configure("cpp_number", foreground=c["cpp_number"])
            t.tag_configure("cpp_preproc", foreground=c["cpp_preproc"])
            t.tag_configure("cpp_comment", foreground=c["cpp_comment"])
            t.tag_configure("cpp_string", foreground=c["cpp_string"])
            t.tag_configure("cpp_disabled", foreground=c["cpp_disabled"])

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
            t.tag_configure("lang_heading", foreground=c["lang_heading"],
                            font=(self.font_family, self.font_size, "bold"))
            t.tag_configure("lang_bold", foreground=c["lang_bold"],
                            font=(self.font_family, self.font_size, "bold"))
            t.tag_configure("lang_italic", foreground=c["lang_italic"],
                            font=(self.font_family, self.font_size, "italic"))
            t.tag_configure("lang_section", foreground=c["lang_section"],
                            font=(self.font_family, self.font_size, "bold"))
            t.tag_configure("lang_type", foreground=c["lang_type"])

            base_tags = [
                "cpp_keyword","cpp_type","cpp_number","cpp_preproc","cpp_comment","cpp_string","cpp_disabled",
                "lang_punc","lang_op","lang_variable","lang_number","lang_builtin",
                "lang_class","lang_func","lang_tag","lang_attribute","lang_decorator",
                "lang_keyword","lang_comment","lang_string",
                "lang_escape","lang_regex","lang_heading","lang_bold","lang_italic",
                "lang_section","lang_type",
            ]
            for tag_name in base_tags:
                try: t.tag_raise(tag_name)
                except tk.TclError: pass
            for tag_name in ("search_hit_under", "search_hit_current"):
                try: t.tag_raise(tag_name)
                except tk.TclError: pass
            try: t.tag_raise("bracket_match")
            except tk.TclError: pass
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
        if hasattr(self, "output_splitter") and self.output_splitter is not None:
            self.output_splitter.update_theme(self.dark_on, c["bg"])
        if self._ac_popup is not None:
            try:
                if self._ac_popup.winfo_exists():
                    self._ac_popup.update_theme(self.dark_on)
            except tk.TclError:
                pass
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
        if self.text.tag_ranges("sel"):
            self._reveal_folds_for_selection()
        else:
            try:
                cur_line = int(self.text.index(tk.INSERT).split(".")[0])
            except tk.TclError:
                return
            self._expand_folds_for_lines(cur_line, cur_line)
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
            self._macro_record_cursor_state()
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
        if self._ac_accept_if_open():
            return "break"
        if self.read_only_mode: return "break"
        spaces = " " * self.indent_size
        if self.text.tag_ranges("sel"):
            self._reveal_folds_for_selection()
            start_line, end_line = self._get_selection_or_cursor_lines()
            self._expand_folds_for_lines(start_line, end_line, include_start=True)
            for ln in range(start_line, end_line + 1):
                self.text.insert(f"{ln}.0", spaces)
        else:
            try:
                cur_line = int(self.text.index(tk.INSERT).split(".")[0])
            except tk.TclError:
                cur_line = 1
            self._expand_folds_for_lines(cur_line, cur_line)
            self.text.insert(tk.INSERT, spaces)
        self._macro_record_cursor_state()
        return "break"
    def _on_return_dispatch(self, event=None):
        if self._ac_accept_if_open():
            return "break"
        return self.on_return_key(event)
    # ------------------------------------------------------------------
    # Autocomplete (input suggestions) driven by the native C++ core
    # ------------------------------------------------------------------
    def _get_ac_popup(self):
        if self._ac_popup is not None:
            try:
                if self._ac_popup.winfo_exists():
                    return self._ac_popup
            except tk.TclError:
                pass
        self._ac_popup = AutocompletePopup(
            self.root, dark=self.dark_on, font_family=self.font_family,
            font_size=self.font_size, on_pick=self._ac_accept_word
        )
        return self._ac_popup
    def _ac_close(self):
        if getattr(self, "_ac_after_id", None) is not None:
            try:
                self.root.after_cancel(self._ac_after_id)
            except Exception:
                pass
            self._ac_after_id = None
        popup = getattr(self, "_ac_popup", None)
        if popup is not None:
            try:
                if popup.winfo_exists():
                    popup.hide()
            except tk.TclError:
                pass
    def _on_text_focus_out(self, event=None):
        # Delay the check so clicking an item inside the suggestion popup still works.
        try:
            self.root.after(80, self._ac_check_focus)
        except Exception:
            pass
    def _ac_check_focus(self):
        popup = getattr(self, "_ac_popup", None)
        if popup is None or not popup.is_visible():
            return
        try:
            fw = self.root.focus_get()
        except Exception:
            fw = None
        if fw is self.text:
            return
        try:
            if fw is popup or fw is popup.listbox:
                return
        except Exception:
            pass
        self._ac_close()
    def _schedule_autocomplete(self):
        if self._ac_after_id is not None:
            try:
                self.root.after_cancel(self._ac_after_id)
            except Exception:
                pass
        self._ac_after_id = self.root.after(20, self._update_autocomplete)
    def _on_ac_keyrelease(self, event=None):
        if event is not None and event.widget is not self.text:
            return
        ks = getattr(event, "keysym", "") if event is not None else ""
        if ks in ("Up", "Down", "Tab", "ISO_Left_Tab", "Shift_L", "Shift_R",
                  "Control_L", "Control_R", "Alt_L", "Alt_R", "Caps_Lock", "Escape"):
            return
        if self.read_only_mode:
            self._ac_close()
            return
        ch = getattr(event, "char", "") if event is not None else ""
        if ks == "BackSpace" or (len(ch) == 1 and (ch.isalnum() or ch == "_")):
            self._schedule_autocomplete()
        else:
            self._ac_close()
    def _update_autocomplete(self):
        self._ac_after_id = None
        if self.read_only_mode or not getattr(self, "text", None):
            self._ac_close()
            return
        try:
            ins = self.text.index(tk.INSERT)
            content = self.text.get("1.0", "end-1c")
            if len(content) > 1024 * 1024:
                self._ac_close()
                return
            cnt = self.text.count("1.0", ins, "chars")
            cursor_pos = int(cnt[0]) if isinstance(cnt, (tuple, list)) else int(cnt)
        except tk.TclError:
            self._ac_close()
            return
        p = cursor_pos
        while p > 0:
            ch = content[p - 1]
            if ch.isalnum() or ch == "_" or ord(ch) >= 128:
                p -= 1
            else:
                break
        prefix = content[p:cursor_pos]
        if not prefix or len(prefix) > 64:
            self._ac_close()
            return
        forced = self._forced_lexer_name or ""
        if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
            forced = ""
        try:
            items = self.core.autocomplete(content, self.filename or "", forced, cursor_pos, 80)
        except Exception:
            items = []
        if not items:
            self._ac_close()
            return
        popup = self._get_ac_popup()
        if (popup.dark != self.dark_on or popup.font_family != self.font_family
                or popup.font_size != max(12, int(self.font_size))):
            try:
                popup.destroy()
            except tk.TclError:
                pass
            self._ac_popup = None
            popup = self._get_ac_popup()
        bbox = self.text.bbox(tk.INSERT)
        if bbox is None:
            try:
                self.text.see(tk.INSERT)
                self.text.update_idletasks()
            except tk.TclError:
                pass
            bbox = self.text.bbox(tk.INSERT)
        if bbox is None:
            self._ac_close()
            return
        x = self.text.winfo_rootx() + bbox[0]
        y = self.text.winfo_rooty() + bbox[1] + bbox[3] + 2
        popup.show_items(items, x, y)
    def _on_ac_nav(self, event=None):
        popup = getattr(self, "_ac_popup", None)
        if popup is not None and popup.is_visible():
            popup.move(1 if getattr(event, "keysym", "") == "Down" else -1)
            return "break"
        return None
    def _on_ac_escape(self, event=None):
        popup = getattr(self, "_ac_popup", None)
        if popup is not None and popup.is_visible():
            self._ac_close()
            return "break"
        return None
    def _ac_accept_if_open(self):
        popup = getattr(self, "_ac_popup", None)
        if popup is None or not popup.is_visible():
            return False
        word = popup.current()
        self._ac_close()
        if not word:
            return False
        return self._ac_accept_word(word)
    def _ac_accept_word(self, word):
        if not word or self.read_only_mode:
            return False
        try:
            ins = self.text.index(tk.INSERT)
            before = self.text.get("1.0", ins)
            n = 0
            for ch in reversed(before):
                if ch.isalnum() or ch == "_" or ord(ch) >= 128:
                    n += 1
                else:
                    break
            if n > 0:
                self.text.delete(f"{ins} - {n}c", ins)
            cur = self.text.index(tk.INSERT)
            self.text.insert(cur, word)
            popup = getattr(self, "_ac_popup", None)
            if popup is not None and popup.is_visible():
                self._ac_close()
            self._macro_record_cursor_state()
            self._update_status()
            self._update_bracket_match()
            self.text.focus_set()
            return True
        except tk.TclError:
            return False
    def indent_lines(self, event=None):
        if self.read_only_mode: return "break"
        self._reveal_folds_for_selection()
        start_line, end_line = self._get_selection_or_cursor_lines()
        self._expand_folds_for_lines(start_line, end_line, include_start=True)
        spaces = " " * self.indent_size
        for ln in range(start_line, end_line + 1):
            self.text.insert(f"{ln}.0", spaces)
        self._macro_record_cursor_state()
        return "break"
    def _remove_tab(self, event=None):
        if self.read_only_mode: return "break"
        self._reveal_folds_for_selection()
        start_line, end_line = self._get_selection_or_cursor_lines()
        self._expand_folds_for_lines(start_line, end_line, include_start=True)
        for ln in range(start_line, end_line + 1):
            self._dedent_line(ln)
        self._macro_record_cursor_state()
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
            if virtual_event == "<<Cut>>":
                self._reveal_folds_for_selection()
            elif virtual_event == "<<Paste>>":
                try:
                    cur_line = int(self.text.index(tk.INSERT).split(".")[0])
                except tk.TclError:
                    cur_line = 1
                self._expand_folds_for_lines(cur_line, cur_line)
                self._reveal_folds_for_selection()
            elif virtual_event in ("<<Undo>>", "<<Redo>>"):
                self._prepare_edit_for_replace()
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
            "<Control-Shift-F>": self.show_find_in_files,
            "<Control-Shift-f>": self.show_find_in_files,
            "<Control-g>": self.show_goto_line,
            "<Control-a>": self.select_all,
            "<Control-Shift-P>": self.preview_markdown,
            "<Control-Shift-p>": self.preview_markdown,
            "<Control-plus>": lambda e: self.zoom(10),
            "<Control-equal>": lambda e: self.zoom(10),
            "<Control-minus>": lambda e: self.zoom(-10),
            "<Control-0>": self.reset_zoom,
            "<Control-KP_0>": self.reset_zoom,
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
            "<Control-Shift-R>": self.toggle_macro_record,
            "<Control-Shift-r>": self.toggle_macro_record,
            "<Control-Shift-M>": self.play_macro,
            "<Control-Shift-m>": self.play_macro,
        }
        for seq, handler in bindings.items():
            self.root.bind(seq, handler)
        self._shortcut_bindings = dict(bindings)
        self._disable_tk_emacs_bindings()
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self.notebook.bind("<Motion>", self._on_tab_motion)
        self.notebook.bind("<Leave>", self._on_tab_leave)
        self.notebook.bind("<Button-1>", self._on_tab_click)
    def _sync_folded_from_marks(self, tab):
        txt = tab.get("text")
        if txt is None:
            tab["folded_starts"] = set()
            tab["folded_marks"] = []
            return
        marks = tab.get("folded_marks", [])
        try:
            existing = set(txt.mark_names())
        except tk.TclError:
            existing = set()
        fold_starts = tab.get("fold_starts", {})
        valid_marks = []
        folded = set()
        for m in marks:
            if m not in existing:
                continue
            try:
                line = int(txt.index(m).split(".")[0])
            except tk.TclError:
                continue
            if line in fold_starts:
                folded.add(line)
                valid_marks.append(m)
            else:
                try:
                    txt.mark_unset(m)
                except tk.TclError:
                    pass
        tab["folded_marks"] = valid_marks
        tab["folded_starts"] = folded

    def _apply_fold_tags(self, tab):
        txt = tab.get("text")
        if txt is None:
            return
        try:
            txt.tag_remove("folded", "1.0", tk.END)
        except tk.TclError:
            return
        if not self.fold_enabled:
            return
        fold_starts = tab.get("fold_starts", {})
        folded_starts = tab.get("folded_starts", set())
        if not folded_starts:
            return
        try:
            total_lines = int(txt.index("end-1c").split(".")[0])
        except tk.TclError:
            total_lines = 1
        for sline in folded_starts:
            eline = fold_starts.get(sline)
            if eline is None or eline <= sline:
                continue
            if eline > total_lines:
                eline = total_lines
            end_idx = f"{eline+1}.0" if eline < total_lines else f"{eline}.end"
            try:
                txt.tag_add("folded", f"{sline+1}.0", end_idx)
            except tk.TclError:
                pass
        try:
            txt.tag_raise("folded")
        except tk.TclError:
            pass

    def _expand_fold_at_line(self, tab, sline):
        txt = tab.get("text")
        if txt is None:
            return
        fold_starts = tab.get("fold_starts", {})
        eline = fold_starts.get(sline)
        if eline is not None:
            try:
                txt.tag_remove("folded", f"{sline+1}.0", f"{eline+1}.0")
            except tk.TclError:
                pass
        new_marks = []
        for m in tab.get("folded_marks", []):
            try:
                mline = int(txt.index(m).split(".")[0])
            except tk.TclError:
                continue
            if mline == sline:
                try:
                    txt.mark_unset(m)
                except tk.TclError:
                    pass
            else:
                new_marks.append(m)
        tab["folded_marks"] = new_marks
        tab["folded_starts"].discard(sline)

    def _expand_folds_in_range(self, tab, start_line, end_line):
        fold_starts = tab.get("fold_starts", {})
        for sline in list(tab.get("folded_starts", set())):
            eline = fold_starts.get(sline)
            if eline is None:
                continue
            if not (end_line < sline or start_line > eline):
                self._expand_fold_at_line(tab, sline)

    def _clear_all_folds(self, tab):
        txt = tab.get("text")
        if txt is not None:
            for m in tab.get("folded_marks", []):
                try:
                    txt.mark_unset(m)
                except tk.TclError:
                    pass
            try:
                txt.tag_remove("folded", "1.0", tk.END)
            except tk.TclError:
                pass
        tab["folded_marks"] = []
        tab["folded_starts"] = set()
    def _active_tab_for_folds(self):
        if not self.fold_enabled or not self.tabs:
            return None, None
        try:
            idx = self.notebook.index(self.notebook.select())
        except tk.TclError:
            return None, None
        if not (0 <= idx < len(self.tabs)):
            return None, None
        return idx, self.tabs[idx]
    def _clear_all_folds_active_tab(self):
        idx, tab = self._active_tab_for_folds()
        if tab is None:
            return
        if not tab.get("folded_starts") and not tab.get("folded_marks"):
            return
        self._clear_all_folds(tab)
        self._apply_fold_tags(tab)
        self._update_line_numbers()
    def _prepare_edit_for_replace(self):
        # Whole-buffer/selection replacements bypass the edit guards, so drop every
        # fold first: stale folded marks would otherwise elide the wrong lines.
        if not self.fold_enabled or not self.tabs:
            return
        try:
            idx = self.notebook.index(self.notebook.select())
        except tk.TclError:
            return
        if not (0 <= idx < len(self.tabs)):
            return
        tab = self.tabs[idx]
        if not tab.get("folded_starts") and not tab.get("folded_marks"):
            return
        self._clear_all_folds(tab)
        self._apply_fold_tags(tab)
        self._update_line_numbers()
        self._sync_scrollbars()
    def _expand_folds_for_lines(self, start_line, end_line, include_start=False):
        idx, tab = self._active_tab_for_folds()
        if tab is None or not tab.get("folded_starts"):
            return
        fold_starts = tab.get("fold_starts", {})
        changed = False
        for sline in list(tab.get("folded_starts", set())):
            eline = fold_starts.get(sline)
            if eline is None:
                continue
            lo = sline if include_start else sline + 1
            if end_line < lo or start_line > eline:
                continue
            self._expand_fold_at_line(tab, sline)
            changed = True
        if changed:
            self._apply_fold_tags(tab)
            self._update_line_numbers()
            self._sync_scrollbars()
    def _reveal_folds_for_selection(self):
        if not self.fold_enabled or not self.tabs:
            return
        try:
            if not self.text.tag_ranges("sel"):
                return
            first = self.text.index("sel.first")
            last = self.text.index("sel.last")
        except tk.TclError:
            return
        try:
            s_line = int(first.split(".")[0])
            e_line = int(last.split(".")[0])
        except ValueError:
            return
        if last.endswith(".0") and e_line > s_line:
            e_line -= 1
        self._expand_folds_for_lines(s_line, e_line)
    def _on_fold_edit_key(self, event=None):
        if not self.fold_enabled or self.read_only_mode or not self.tabs:
            return None
        idx = self.notebook.index(self.notebook.select())
        if not (0 <= idx < len(self.tabs)):
            return None
        tab = self.tabs[idx]
        folded_starts = tab.get("folded_starts", set())
        if not folded_starts:
            return None
        self._reveal_folds_for_selection()
        try:
            pos = self.text.index(tk.INSERT)
            cur_line, cur_col = map(int, pos.split("."))
            line_end_col = int(self.text.index(f"{cur_line}.end").split(".")[1])
        except tk.TclError:
            return None
        fold_starts = tab.get("fold_starts", {})
        for sline in list(folded_starts):
            eline = fold_starts.get(sline)
            if eline is None:
                continue
            if sline < cur_line <= eline:
                self._expand_fold_at_line(tab, sline)
                self._apply_fold_tags(tab)
                self._update_line_numbers()
                return None
        key = event.keysym if event is not None else ""
        if key == "BackSpace":
            for sline in list(folded_starts):
                eline = fold_starts.get(sline)
                if eline is None:
                    continue
                if cur_line == eline + 1 and cur_col == 0:
                    self._expand_fold_at_line(tab, sline)
                    self._apply_fold_tags(tab)
                    self._update_line_numbers()
                    return None
        elif key == "Delete":
            for sline in list(folded_starts):
                eline = fold_starts.get(sline)
                if eline is None:
                    continue
                if cur_line == sline and cur_col == line_end_col:
                    self._expand_fold_at_line(tab, sline)
                    self._apply_fold_tags(tab)
                    self._update_line_numbers()
                    return None
        elif key == "Return":
            for sline in list(folded_starts):
                eline = fold_starts.get(sline)
                if eline is None:
                    continue
                if cur_line == sline:
                    self._expand_fold_at_line(tab, sline)
                    self._apply_fold_tags(tab)
                    self._update_line_numbers()
                    return None
        return None

    def _ensure_cursor_visible_from_fold(self, event=None):
        if not self.fold_enabled or self.read_only_mode or not self.tabs:
            return
        if event is not None and hasattr(event, "widget") and event.widget is not self.text:
            return
        idx = self.notebook.index(self.notebook.select())
        if not (0 <= idx < len(self.tabs)):
            return
        tab = self.tabs[idx]
        folded_starts = tab.get("folded_starts", set())
        if not folded_starts:
            return
        fold_starts = tab.get("fold_starts", {})
        try:
            cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        except tk.TclError:
            return
        for sline in list(folded_starts):
            eline = fold_starts.get(sline)
            if eline is not None and sline < cur_line <= eline:
                self._expand_fold_at_line(tab, sline)
                self._apply_fold_tags(tab)
                self._update_line_numbers()
                break
    def _update_line_numbers(self, event=None):
        if event is not None and event.widget is not self.text:
            return
        if not self.show_linenumber or self.read_only_mode:
            self.line_numbers.delete("all")
            return
        if self.fold_enabled:
            try:
                fold_font = tkfont.Font(family=self.font_family, size=self.font_size, weight="bold")
                fold_area = max(24, max(fold_font.measure("+"), fold_font.measure("-")) + 12)
            except tk.TclError:
                fold_area = 40
        else:
            fold_area = 0
        self._fold_area = fold_area

        top_idx = self.text.index("@0,0")
        bot_idx = self.text.index(f"@0,{self.text.winfo_height()}")
        start_line = int(top_idx.split(".")[0])
        end_line = int(bot_idx.split(".")[0]) + 2
        total_lines = int(self.text.index("end-1c").split(".")[0])
        if end_line > total_lines:
            end_line = total_lines

        font_obj = tkfont.Font(family=self.font_family, size=self.font_size)
        line_text_width = font_obj.measure(str(total_lines))
        req_width = max(44, fold_area + line_text_width + 12)
        if int(self.line_numbers.cget("width")) != req_width:
            self.line_numbers.configure(width=req_width)

        c = DARK if self.dark_on else LIGHT
        mark_x = 4
        idx = self.notebook.index(self.notebook.select()) if self.tabs else -1
        tab = self.tabs[idx] if 0 <= idx < len(self.tabs) else {}
        fold_starts = tab.get("fold_starts", {})
        folded_starts = tab.get("folded_starts", set())

        self.line_numbers.delete("all")
        for linenum in range(start_line, end_line + 1):
            i = f"{linenum}.0"
            skip_draw = False
            for fold_start in folded_starts:
                fold_end = fold_starts.get(fold_start)
                if fold_end is None:
                    continue
                if fold_start < linenum <= fold_end:
                    skip_draw = True
                    break
            if skip_draw:
                continue

            dline = self.text.dlineinfo(i)
            if dline is None:
                continue
            y, height = dline[1], dline[3]
            if self.fold_enabled and linenum in fold_starts:
                sym = "+" if linenum in folded_starts else "-"
                self.line_numbers.create_text(
                    fold_area // 2, y + height // 2, anchor="center", text=sym,
                    fill=c["line_num_fg"],
                    font=(self.font_family, self.font_size, "bold")
                )
            line_number_x = req_width - 8
            self.line_numbers.create_text(
                line_number_x, y + height // 2,
                anchor="e", text=str(linenum),
                fill=c["line_num_fg"], font=(self.font_family, self.font_size)
            )
            if self.show_modified_markers and linenum in self.modified_lines:
                self.line_numbers.create_line(
                    mark_x, y, mark_x, y + height,
                    fill=c["modified_bar"], width=2
                )
        if self.fold_enabled:
            self.line_numbers.create_line(
                fold_area - 1, 0, fold_area - 1, self.line_numbers.winfo_height(),
                fill=c["border"], width=1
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
            res = self.text.count("1.0", "end-1c", "chars")
            if isinstance(res, (tuple, list)):
                self._cached_total_chars = int(res[0]) if res else 0
            else:
                self._cached_total_chars = int(res)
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
        right_text = f"Total: {total} chars   Encoding: {enc_display}   Zoom: {self.zoom_percent}%"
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
        res = core.read_file(path)
        if not res or res[0] is None:
            raise OSError(f"Failed to read file with native core: {path}")
        return res
    def show_goto_line(self, event=None):
        max_line = int(self.text.index("end-1c").split(".")[0])
        dlg = GoToLineDialog(self.root, max_line, dark=self.dark_on)
        if dlg.result:
            self.text.mark_set(tk.INSERT, f"{dlg.result}.0")
            self.text.see(tk.INSERT)
            self._update_status()
            self._update_caret_line()
            self._macro_record_cursor_state()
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
        if self.macro_recorder.recording:
            self.stop_macro_record()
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
        tab_data["line_states"] = []
        tab_data["fold_starts"] = {}
        tab_data["folded_starts"].clear()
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
            tab_data["_loading_async"] = False
            if tab_data.get("_pending_session_restore"):
                self._apply_tab_restore_state(tab_data)
        if len(content) <= 512 * 1024:
            tab_data["_loading_async"] = False
            tab_data["text"].insert("1.0", content)
            finish()
        else:
            tab_data["_loading_async"] = True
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
        self._highlight_code()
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
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self.tabs[idx]["filename"] = self.filename
            self.tabs[idx]["line_states"] = []
            self.tabs[idx]["fold_starts"] = {}
            self.tabs[idx]["folded_starts"].clear()
        if not self.save_file(force=True):
            self.filename = old
            self.file_encoding = old_enc
            if 0 <= idx < len(self.tabs):
                self.tabs[idx]["filename"] = old
            return False
        self._set_read_only(False)
        self._update_title()
        self._add_recent_file(self.filename)
        if 0 <= idx < len(self.tabs):
            self._update_tab_label(idx)
        self._highlight_code()
        return True
    def on_close(self, event=None):
        try:
            orig_active = self.notebook.index(self.notebook.select())
        except tk.TclError:
            orig_active = 0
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
        self._save_session(orig_active)
        self.root.destroy()
    def _edit_cmd_undo(self):
        self._prepare_edit_for_replace()
        self.text.event_generate("<<Undo>>")
    def _edit_cmd_redo(self):
        self._prepare_edit_for_replace()
        self.text.event_generate("<<Redo>>")
    def _edit_cmd_cut(self):
        self._reveal_folds_for_selection()
        self.text.event_generate("<<Cut>>")
    def _edit_cmd_paste(self):
        try:
            cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        except tk.TclError:
            cur_line = 1
        self._expand_folds_for_lines(cur_line, cur_line)
        self._reveal_folds_for_selection()
        self.text.event_generate("<<Paste>>")
    def delete_selection(self, event=None):
        if self.read_only_mode: return "break"
        self._reveal_folds_for_selection()
        try: self.text.delete("sel.first", "sel.last")
        except tk.TclError: pass
        self._macro_record_cursor_state()
        return "break"
    def select_all(self, event=None):
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set(tk.INSERT, "1.0")
        self.text.see(tk.INSERT)
        self._update_status()
        self._update_caret_line()
        self._macro_record_cursor_state()
        return "break"
    def insert_datetime(self, event=None):
        if self.read_only_mode: return "break"
        self.text.insert(tk.INSERT, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self.text.see(tk.INSERT)
        self._update_caret_line()
        self._macro_record_cursor_state()
        return "break"
    def toggle_comment_lines(self, event=None):
        if self.read_only_mode or not detect_cpp(self.filename): return "break"
        self._reveal_folds_for_selection()
        start_line, end_line = self._get_selection_or_cursor_lines()
        self._expand_folds_for_lines(start_line, end_line, include_start=True)
        original_text = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.toggle_comment(original_text)
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._update_line_numbers()
        self._update_caret_line()
        self._update_status()
        self._macro_record_cursor_state()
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
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line <= start_line: return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.sort_lines(original, ascending, ignore_case)
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_line_numbers()
        self._update_status()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        return "break"
    def remove_duplicate_lines(self, event=None):
        if self.read_only_mode: return "break"
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line <= start_line: return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.remove_duplicate_lines(original)
        if new_text == original: return "break"
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._update_line_numbers()
        self._update_status()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        return "break"
    def _run_cpp_line_op(self, op):
        if self.read_only_mode:
            return "break"
        try:
            line, col = map(int, self.text.index(tk.INSERT).split("."))
        except tk.TclError:
            return "break"
        self._prepare_edit_for_replace()
        content = self.text.get("1.0", "end-1c")
        new_text, new_line = self.core.line_op(content, line, op)
        if new_text is None or new_text == content:
            return "break"
        self._suppress_modified = True
        try:
            self.text.delete("1.0", tk.END)
            self.text.insert("1.0", new_text)
        finally:
            self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        try:
            total = int(self.text.index("end-1c").split(".")[0])
            new_line = max(1, min(new_line, total))
            line_end = int(self.text.index(f"{new_line}.end").split(".")[1])
            target_col = min(col, line_end) if op != 3 else min(col, line_end)
            self.text.mark_set(tk.INSERT, f"{new_line}.{target_col}")
            self.text.see(tk.INSERT)
        except tk.TclError:
            pass
        self._update_line_numbers()
        self._update_status()
        self._update_caret_line()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        return "break"
    def delete_current_line(self, event=None):
        return self._run_cpp_line_op(3)
    def copy_current_line(self, event=None):
        line = int(self.text.index(tk.INSERT).split(".")[0])
        content = self.text.get(f"{line}.0", f"{line}.end") + "\n"
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        return "break"
    def move_line_up(self, event=None):
        return self._run_cpp_line_op(0)
    def move_line_down(self, event=None):
        return self._run_cpp_line_op(1)
    def duplicate_line(self, event=None):
        return self._run_cpp_line_op(2)
    def show_find(self, event=None):
        prepare = self._prepare_edit_for_replace
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.deiconify()
            self.find_dialog.lift()
            self.find_dialog.focus_force()
            self.find_dialog.find_entry.focus_set()
            self.find_dialog.text = self.text
            self.find_dialog.prepare_edit_callback = prepare
            self.find_dialog._rebuild_match_list()
        else:
            self.find_dialog = ModernFindDialog(self.root, self.text, dark=self.dark_on,
                                                clear_hit_callback=self._clear_search_hit,
                                                prepare_edit_callback=prepare)
        return "break"
    def show_find_in_files(self, event=None):
        folder = ""
        try:
            if self.filename and os.path.dirname(self.filename):
                folder = os.path.dirname(self.filename)
        except Exception:
            folder = ""
        if not folder or not os.path.isdir(folder):
            folder = os.path.expanduser("~")
            if not os.path.isdir(folder):
                folder = "C:\\"
        dlg = getattr(self, "find_in_files_dialog", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.deiconify()
                    dlg.lift()
                    dlg.focus_force()
                    dlg.folder_var.set(folder)
                    dlg.find_entry.focus_set()
                    return "break"
            except tk.TclError:
                pass
        self.find_in_files_dialog = FindInFilesDialog(
            self.root, dark=self.dark_on, initial_folder=folder,
            on_open=self._open_find_result
        )
        return "break"
    def _open_find_result(self, path, line, col, length=0):
        if not path or not os.path.exists(path):
            ModernMessageBox(self.root, "Find in Files", f"File no longer exists:\n{path}", dark=self.dark_on)
            return
        target_norm = os.path.normcase(os.path.abspath(path))
        target_idx = -1
        for i, tab in enumerate(self.tabs):
            fn = tab.get("filename")
            if fn and os.path.normcase(os.path.abspath(fn)) == target_norm:
                target_idx = i
                break
        if target_idx >= 0:
            try:
                self.notebook.select(target_idx)
            except tk.TclError:
                pass
        else:
            self.add_new_tab(filename=path)
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.text = self.text
        try:
            total = int(self.text.index("end-1c").split(".")[0])
        except tk.TclError:
            total = 1
        line = max(1, min(int(line), total))
        col = max(1, int(col))
        self._expand_folds_for_lines(line, line, include_start=True)
        try:
            line_end = int(self.text.index(f"{line}.end").split(".")[1])
        except tk.TclError:
            line_end = 0
        col0 = max(0, min(col - 1, line_end))
        start_idx = f"{line}.{col0}"
        self.text.tag_remove("sel", "1.0", tk.END)
        if length and length > 0:
            end_idx = self.text.index(f"{start_idx}+{int(length)}c")
            self.text.tag_add("sel", start_idx, end_idx)
            self.text.mark_set(tk.INSERT, start_idx)
            self.text.see(end_idx)
        else:
            self.text.mark_set(tk.INSERT, start_idx)
            self.text.see(start_idx)
        self.text.focus_set()
        self._update_line_numbers()
        self._update_status()
        self._update_caret_line()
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
        base_font = (self.font_family, self.font_size)
        bold_font = (self.font_family, self.font_size, "bold")
        italic_font = (self.font_family, self.font_size, "italic")
        for tab in self.tabs:
            t = tab.get("text")
            if t is None:
                continue
            try:
                t.configure(font=base_font)
                t.tag_configure("lang_heading", font=bold_font)
                t.tag_configure("lang_bold", font=bold_font)
                t.tag_configure("lang_italic", font=italic_font)
                t.tag_configure("lang_section", font=bold_font)
                t.tag_configure("lang_type", font=bold_font)
            except tk.TclError:
                pass
        self._apply_tab_width()
        self._update_line_numbers()
        self._update_caret_line()
        self._update_status()
    def _apply_tab_width(self):
        try:
            font = tkfont.Font(family=self.font_family, size=self.font_size)
            space_w = font.measure(" ")
            tab_px = max(1, space_w * self.indent_size)
            for tab in self.tabs: tab["text"].configure(tabs=(tab_px,))
        except tk.TclError:
            pass
    def _calc_font_size(self):
        try:
            zp = max(50, min(500, int(self.zoom_percent)))
        except (TypeError, ValueError, AttributeError):
            zp = 100
        try:
            base = int(self.base_font_size)
        except (TypeError, ValueError, AttributeError):
            base = DEFAULT_FONT_SIZE
        return max(6, min(72, int(round(base * zp / 100.0))))
    def zoom(self, delta):
        new_pct = max(50, min(500, self.zoom_percent + int(delta)))
        if new_pct != self.zoom_percent:
            self.zoom_percent = new_pct
            self.font_size = self._calc_font_size()
            self._apply_font()
            self._dump_and_save_cfg()
        return "break"
    def reset_zoom(self, event=None):
        self.zoom_percent = 100
        self.font_size = self._calc_font_size()
        self._apply_font()
        self._dump_and_save_cfg()
        return "break"
    def _on_wheel_zoom(self, event):
        self.zoom(10 if event.delta > 0 else -10)
        return "break"
    def choose_font(self, event=None):
        c = DARK if self.dark_on else LIGHT
        dlg = tk.Toplevel(self.root)
        dlg.title("Editor Font")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.configure(bg=c["bg"])

        tk.Label(dlg, text="Font family", bg=c["bg"], fg=c["fg"],
                  font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))
        tk.Label(dlg, text="Size", bg=c["bg"], fg=c["fg"],
                 font=("Segoe UI", 9)).grid(row=0, column=1, sticky="w", padx=(8, 16), pady=(14, 4))

        filter_var = tk.StringVar()
        filter_entry = tk.Entry(
            dlg, textvariable=filter_var, bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Segoe UI", 9)
        )
        filter_entry.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=2)

        size_var = tk.StringVar(value=str(self.base_font_size))
        size_entry = tk.Entry(
            dlg, textvariable=size_var, width=6,
            bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
            relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Segoe UI", 9)
        )
        size_entry.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=2)


        list_frame = tk.Frame(dlg, bg=c["entry_border"], bd=0)
        list_frame.grid(row=2, column=0, sticky="nsew", padx=(16, 8), pady=(6, 8))
        font_list = tk.Listbox(
            list_frame, exportselection=False, activestyle="none",
            bg=c["entry_bg"], fg=c["fg"], selectbackground=c["active_bg"],
            selectforeground=c["active_fg"], relief="flat", borderwidth=0,
            highlightthickness=0, font=("Segoe UI", 9), height=14
        )
        family_scrollbar = ModernScrollbar(
            list_frame, orient=tk.VERTICAL, command=font_list.yview
        )
        family_scrollbar.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        font_list.configure(yscrollcommand=family_scrollbar.set)
        font_list.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        family_scrollbar.pack(side="right", fill="y", padx=(0, 1), pady=1)

        ui_scale = get_dpi_scale(dlg)
        preview_width = round(280 * ui_scale)
        preview_height = round(330 * ui_scale)
        preview_frame = tk.Frame(
            dlg, bg=c["entry_border"], bd=0,
            width=preview_width, height=preview_height
        )
        preview_frame.grid(row=2, column=1, sticky="nsew", padx=(0, 16), pady=(6, 8))
        preview_frame.grid_propagate(False)
        preview_frame.pack_propagate(False)

        scrollbar_thickness = 20
        horizontal_scrollbar_height = 12
        preview_canvas = tk.Canvas(
            preview_frame, bg=c["entry_bg"], highlightthickness=0, borderwidth=0,
            width=preview_width - scrollbar_thickness - 2,
            height=preview_height - horizontal_scrollbar_height - 2
        )
        preview_y_scroll = ModernScrollbar(
            preview_frame, orient=tk.VERTICAL, command=preview_canvas.yview
        )
        preview_x_scroll = ModernScrollbar(
            preview_frame, orient=tk.HORIZONTAL, command=preview_canvas.xview
        )
        preview_y_scroll.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        preview_x_scroll.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        preview_canvas.configure(
            yscrollcommand=preview_y_scroll.set,
            xscrollcommand=preview_x_scroll.set
        )
        preview_canvas.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=(1, 0))
        preview_y_scroll.grid(row=0, column=1, sticky="ns", padx=(0, 1), pady=(1, 0))
        preview_x_scroll.grid(row=1, column=0, sticky="ew", padx=(1, 0), pady=(0, 1))
        preview_frame.grid_rowconfigure(0, weight=1)
        preview_frame.grid_columnconfigure(0, weight=1)

        preview_label = tk.Label(
            preview_canvas, text="AaBbCc\n0123456789\n() [] {}", justify="left",
            bg=c["entry_bg"], fg=c["fg"], padx=12, pady=12,
            font=(self.font_family, self.font_size)
        )
        preview_window = preview_canvas.create_window(
            (0, 0), window=preview_label, anchor="nw"
        )

        def sync_preview_scroll_region(_event=None):
            canvas_width = preview_canvas.winfo_width()
            required_width = preview_label.winfo_reqwidth()
            preview_canvas.itemconfigure(
                preview_window, width=max(required_width, canvas_width)
            )
            preview_canvas.configure(scrollregion=preview_canvas.bbox("all"))

        preview_label.bind("<Configure>", sync_preview_scroll_region)
        preview_canvas.bind("<Configure>", sync_preview_scroll_region)

        def preview_wheel(event):
            if event.state & 0x0001:
                preview_canvas.xview_scroll(int(-event.delta / 120), "units")
            else:
                preview_canvas.yview_scroll(int(-event.delta / 120), "units")

        preview_canvas.bind("<MouseWheel>", preview_wheel)
        preview_label.bind("<MouseWheel>", preview_wheel)

        dlg.grid_columnconfigure(0, weight=1)
        dlg.grid_columnconfigure(1, weight=1)
        dlg.grid_rowconfigure(2, weight=1)

        family_var = tk.StringVar(value=self.font_family)
        try:
            families = sorted(set(tkfont.families(self.root)))
        except tk.TclError:
            families = [self.font_family]
        if self.font_family not in families:
            families.insert(0, self.font_family)

        def refresh_families(*_args):
            keyword = filter_var.get().strip().lower()
            shown = [name for name in families if not keyword or keyword in name.lower()]
            font_list.delete(0, tk.END)
            for name in shown:
                font_list.insert(tk.END, name)
            selected = family_var.get()
            if selected in shown:
                index = shown.index(selected)
                font_list.selection_clear(0, tk.END)
                font_list.selection_set(index)
                font_list.activate(index)
                font_list.see(index)

        def update_preview(*_args):
            family = family_var.get() or self.font_family
            try:
                size = int(float(size_var.get()))
            except (TypeError, ValueError):
                size = self.base_font_size
            size = max(6, min(72, size))
            try:
                preview_label.configure(font=(family, size))
            except tk.TclError:
                pass

        def on_select(_event=None):
            selection = font_list.curselection()
            if selection:
                family_var.set(font_list.get(selection[0]))
                update_preview()

        font_list.bind("<<ListboxSelect>>", on_select)
        filter_var.trace_add("write", refresh_families)
        size_var.trace_add("write", update_preview)
        refresh_families()

        button_frame = tk.Frame(dlg, bg=c["bg"])
        button_frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 14))
        button_frame.grid_columnconfigure(0, weight=1)
        button_frame.grid_columnconfigure(1, weight=1)

        def apply_font():
            family = family_var.get().strip() or self.font_family
            try:
                size = int(float(size_var.get()))
            except (TypeError, ValueError):
                ModernMessageBox(dlg, "Invalid Size", "Please enter a font size between 6 and 72.", dark=self.dark_on)
                return
            size = max(6, min(72, size))
            self.font_family = family
            self.base_font_size = size
            self.zoom_percent = 100
            self.font_size = self._calc_font_size()
            self._apply_font()
            self._dump_and_save_cfg()
            if self.active_menu:
                self.active_menu.refresh_states()
            dlg.destroy()

        ok_button, _ = create_flat_button(button_frame, "OK", apply_font, lambda: c)
        cancel_button, _ = create_flat_button(button_frame, "Cancel", dlg.destroy, lambda: c)
        ok_button.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        cancel_button.grid(row=0, column=1, sticky="ew", padx=(5, 0))

        dlg.bind("<Return>", lambda _e: apply_font())
        dlg.bind("<Escape>", lambda _e: dlg.destroy())
        dlg.update_idletasks()
        width, height = round(560 * ui_scale), round(460 * ui_scale)
        dlg.minsize(width, height)
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dlg.geometry(f"{width}x{height}+{x}+{y}")
        set_win_title_theme(dlg, self.dark_on)
        filter_entry.focus_set()
        dlg.grab_set()
        dlg.wait_window()
        return "break"
    def _clear_syntax_tags_range(self, start_idx="1.0", end_idx=tk.END):
        if not getattr(self, "text", None):
            return
        for tag_name in set(TAG_BY_ID.values()):
            try:
                self.text.tag_remove(tag_name, start_idx, end_idx)
            except tk.TclError:
                pass

    def _clear_syntax_tags(self):
        self._clear_syntax_tags_range("1.0", tk.END)

    def _highlight_code(self):
        self._highlight_code_incremental(full=True)

    def _trigger_syntax_highlight(self, dirty_line=None):
        self._pending_dirty_line = dirty_line
        if self._syntax_delay_id is not None:
            try: self.root.after_cancel(self._syntax_delay_id)
            except Exception: pass
        self._syntax_delay_id = self.root.after(
            180,
            lambda: self._highlight_code_incremental(dirty_line=self._pending_dirty_line)
        )
    def _highlight_code_incremental(self, dirty_line=None, full=False):
        if self.read_only_mode or not getattr(self, "text", None):
            self._update_status()
            return
        if not self.syntax_enabled:
            self._clear_syntax_tags()
            self._current_language = ""
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                tab = self.tabs[idx]
                tab["line_states"] = []
                tab["fold_starts"] = {}
                tab["folded_starts"].clear()
                self._apply_fold_tags(tab)
            self._update_line_numbers()
            self._update_status()
            return
        idx = self.notebook.index(self.notebook.select())
        if not (0 <= idx < len(self.tabs)):
            return
        tab = self.tabs[idx]
        content = self.text.get("1.0", "end-1c")
        total_lines = int(self.text.index("end-1c").split(".")[0])

        if not content:
            self._clear_syntax_tags()
            tab["line_states"] = []
            tab["fold_starts"] = {}
            tab["folded_starts"].clear()
            self._current_language = ""
            self._update_status()
            self._update_line_numbers()
            return
        if len(content) > self.max_highlight_size:
            self._clear_syntax_tags()
            tab["line_states"] = []
            tab["fold_starts"] = {}
            self._current_language = "Highlight disabled (>%dKB)" % (self.max_highlight_size // 1024)
            self._update_status()
            return

        forced = self._forced_lexer_name or ""
        if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
            forced = ""

        states = tab.get("line_states") or []
        if full or not states:
            start_line = 1
            tab["line_states"] = []
            self._clear_syntax_tags()
        else:
            if dirty_line is None:
                dirty_line = int(self.text.index(tk.INSERT).split(".")[0])
            start_line = max(1, min(dirty_line, total_lines))
            if start_line > 1:
                start_line -= 1
            if start_line - 1 > len(states):
                start_line = 1
                self._clear_syntax_tags()

        if start_line > 1:
            start_state = states[start_line - 2]
        else:
            start_state = NpLexerState()
            start_state.at_line_start = 1

        sub_text = self.text.get(f"{start_line}.0", "end-1c")
        max_lines = sub_text.count("\n") + 3
        ranges4, end_state, new_states = self.core.syntax_highlight_partial(
            sub_text, start_state, self.filename or "", forced, max_lines=max_lines
        )
        for tag_name in set(TAG_BY_ID.values()):
            try:
                self.text.tag_remove(tag_name, f"{start_line}.0", tk.END)
            except tk.TclError:
                pass
        by_tag = {}
        for cs, ce, tid, fold in ranges4:
            tag_name = TAG_BY_ID.get(tid)
            if not tag_name:
                continue
            lst = by_tag.setdefault(tag_name, [])
            lst.append(f"{start_line}.0+{cs}c")
            lst.append(f"{start_line}.0+{ce}c")
        for tag_name, coords in by_tag.items():
            for k in range(0, len(coords), 1000):
                try:
                    self.text.tag_add(tag_name, *coords[k:k+1000])
                except tk.TclError:
                    pass
            try:
                self.text.tag_raise(tag_name)
            except tk.TclError:
                pass
        prefix = states[:start_line - 1]
        tab["line_states"] = prefix + new_states
        if len(tab["line_states"]) < total_lines:
            last_st = tab["line_states"][-1] if tab["line_states"] else end_state
            while len(tab["line_states"]) < total_lines:
                tab["line_states"].append(last_st)
        elif len(tab["line_states"]) > total_lines:
            tab["line_states"] = tab["line_states"][:total_lines]
        new_folds = {}
        fold_stack = []
        for cs, ce, tid, fold in sorted(ranges4, key=lambda x: x[0]):
            if fold == 0:
                continue
            line_no = start_line + sub_text.count("\n", 0, cs)
            if fold == 1:
                fold_stack.append(line_no)
            elif fold == -1:
                if fold_stack:
                    sline = fold_stack.pop()
                    if sline < line_no:
                        new_folds[sline] = line_no
            elif fold == 2:
                if fold_stack:
                    sline = fold_stack.pop()
                    if sline < line_no:
                        new_folds[sline] = line_no
                    fold_stack.append(line_no)

        lang_name = self.core.get_language_name(self.filename or "", forced) or ""
        self._current_language = lang_name

        if lang_name == "Python":
            indent_stack = []
            lines = sub_text.split("\n")
            for idx_line, line_text in enumerate(lines):
                stripped = line_text.lstrip(" \t")
                if not stripped:
                    continue
                indent = len(line_text) - len(stripped)
                cur_line = start_line + idx_line
                while indent_stack and indent <= indent_stack[-1][1]:
                    sline, _ = indent_stack.pop()
                    end_f = cur_line - 1
                    if sline < end_f:
                        new_folds[sline] = end_f
                code_part = stripped.split("#", 1)[0].rstrip()
                if code_part.endswith(":"):
                    indent_stack.append((cur_line, indent))

        if full:
            tab["fold_starts"] = new_folds
        else:
            for k in list(tab.get("fold_starts", {}).keys()):
                if k >= start_line:
                    del tab["fold_starts"][k]
            tab.setdefault("fold_starts", {}).update(new_folds)

        self._sync_folded_from_marks(tab)
        self._apply_fold_tags(tab)

        self._update_line_numbers()
        self._update_status()
    def _on_gutter_click(self, event):
        if self.read_only_mode or not self.tabs or not self.fold_enabled:
            return "break"
        target_tab = None
        for tdata in self.tabs:
            if tdata.get("line_numbers") is event.widget:
                target_tab = tdata
                break
        if target_tab is None or target_tab.get("text") is None:
            return "break"

        fold_area = getattr(self, "_fold_area", 40)
        if event.x > fold_area:
            return "break"

        try:
            line = int(target_tab["text"].index(f"@0,{event.y}").split(".")[0])
        except tk.TclError:
            return "break"
        fold_starts = target_tab.get("fold_starts", {})
        if line not in fold_starts:
            return "break"
        end_line = fold_starts[line]

        if line in target_tab.get("folded_starts", set()):
            self._expand_fold_at_line(target_tab, line)
        else:
            self._expand_folds_in_range(target_tab, line + 1, end_line)
            txt = target_tab["text"]
            try:
                total_lines = int(txt.index("end-1c").split(".")[0])
            except tk.TclError:
                total_lines = end_line
            end_idx = f"{end_line+1}.0" if end_line < total_lines else f"{end_line}.end"
            try:
                txt.tag_add("folded", f"{line+1}.0", end_idx)
                txt.tag_raise("folded")
            except tk.TclError:
                pass
            self._fold_mark_seq += 1
            mark_name = f"folded_mark_{self._fold_mark_seq}"
            try:
                txt.mark_set(mark_name, f"{line}.0")
                txt.mark_gravity(mark_name, "left")
                target_tab.setdefault("folded_marks", []).append(mark_name)
                target_tab.setdefault("folded_starts", set()).add(line)
            except tk.TclError:
                pass
        self._update_line_numbers()
        self._sync_scrollbars()
        return "break"
    def toggle_syntax_highlight(self):
        self.syntax_enabled = not self.syntax_enabled
        self._highlight_code()
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_folding(self):
        self.fold_enabled = not self.fold_enabled
        if not self.fold_enabled:
            for tab in self.tabs:
                self._clear_all_folds(tab)
            self._update_line_numbers()
            self._sync_scrollbars()
        else:
            self._highlight_code()
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def change_language(self, event=None):
        cur = self._forced_lexer_name or ""
        dlg = LanguageSelectDialog(self.root, current_name=cur, dark=self.dark_on)
        if dlg.result is None:
            return "break"
        self._forced_lexer_name = dlg.result or None
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self.tabs[idx]["forced_lexer_name"] = self._forced_lexer_name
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
        if self.text.tag_ranges("sel"):
            self._reveal_folds_for_selection()
            self.text.delete("sel.first", "sel.last")
        try:
            cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        except tk.TclError:
            return None
        self._expand_folds_for_lines(cur_line, cur_line, include_start=True)
        line_idx = self.text.index(tk.INSERT).split(".")[0]
        line_text = self.text.get(f"{line_idx}.0", f"{line_idx}.end")
        indent_str = ""
        if self.core is not None:
            indent_str = self.core.get_indent(line_text, self.indent_size)
        else:
            for ch in line_text:
                if ch in (" ", "\t"): indent_str += ch
                else: break
            stripped_line = line_text.strip()
            if stripped_line.startswith("}"):
                if len(indent_str) >= self.indent_size: indent_str = indent_str[:-self.indent_size]
            if line_text.rstrip().endswith("{"): indent_str += " " * self.indent_size
        self.text.insert(tk.INSERT, "\n" + indent_str)
        self._macro_record_cursor_state()
        return "break"
    def new_app_window(self, event=None):
        if hasattr(self.root.master, "_new_editor"): self.root.master._new_editor()
    def export_html(self, event=None):
        content = self.text.get("1.0", "end-1c")
        if not content.strip():
            ModernMessageBox(self.root, "Export HTML", "Nothing to export.", dark=self.dark_on)
            return "break"

        initial = (os.path.splitext(os.path.basename(self.filename))[0] + ".html"
                   if self.filename else "Untitled.html")
        path = filedialog.asksaveasfilename(
            title="Export to HTML", defaultextension=".html",
            filetypes=[("HTML Files (*.html)", "*.html"), ("All Files (*.*)", "*.*")],
            initialfile=initial
        )
        if not path:
            return "break"
        try:
            import html as _html
            c = DARK if self.dark_on else LIGHT
            forced = self._forced_lexer_name or ""
            if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
                forced = ""
            colors = []
            for tid in range(27):
                tag_name = TAG_BY_ID.get(tid)
                colors.append(c.get(tag_name) if tag_name else None)
            body = ""
            if self.core and hasattr(self.core, "export_html_body"):
                body = self.core.export_html_body(content, self.filename or "", forced, colors)
            if not body:
                body = _html.escape(content)
            full_html = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                f"<style>body{{background:{c['bg']};color:{c['fg']};"
                f"font-family:Consolas,monospace;font-size:{self.font_size}pt;"
                "padding:16px;white-space:pre-wrap;}}</style>"
                f"</head><body>{body}</body></html>"
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(full_html)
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
            new_line = self.core.remove_line_numbers(line_text) if self.core is not None else line_text
            if new_line != line_text:
                self.text.delete(f"{ln}.0", f"{ln}.end")
                if new_line:
                    self.text.insert(f"{ln}.0", new_line)
    def add_line_numbers(self, event=None):
        if self.read_only_mode:
            return "break"
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line < start_line:
            return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.add_line_numbers(original, 1)
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_status()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._update_line_numbers()
        return "break"
    def remove_line_numbers(self, event=None):
        if self.read_only_mode:
            return "break"
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line < start_line:
            return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.remove_line_numbers(original)
        self._suppress_modified = True
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._update_status()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        return "break"
    def _transform_case(self, mode, event=None):
        if self.read_only_mode: return "break"
        self._prepare_edit_for_replace()
        has_sel = bool(self.text.tag_ranges("sel"))
        if has_sel:
            s = self.text.index("sel.first")
            e = self.text.index("sel.last")
            content = self.text.get(s, e)
        else:
            s, e = "1.0", "end-1c"
            content = self.text.get(s, e)
        if not content: return "break"
        mode_int = 0 if mode == "upper" else 1 if mode == "lower" else 2 if mode == "capitalize" else 3
        new = self.core.convert_case(content, mode_int)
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
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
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
        # Let pywebview send any new-window link straight to the system browser,
        # and additionally intercept every anchor click / window.open in JS.
        try:
            webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
        except Exception:
            pass
        try:
            webview.settings['ALLOW_FILE_URLS'] = True
        except Exception:
            pass
        def open_external(url):
            if not url:
                return
            url = str(url).strip()
            if not url:
                return
            low = url.lower()
            if low.startswith("//"):
                url = "https:" + url
            elif not (low.startswith("http://") or low.startswith("https://") or low.startswith("mailto:")):
                # Ignore in-page anchors and other non-web targets
                return
            if sys.platform.startswith("win"):
                try:
                    os.startfile(url)
                    return
                except Exception:
                    pass
            try:
                subprocess.Popen(["msedge.exe", url])
                return
            except Exception:
                pass
            try:
                import webbrowser
                webbrowser.open(url)
            except Exception:
                pass
        def open_in_edge(url):
            open_external(url)
        inject_js = r"""
        <script>
        (function(){
            function ext(href){
                if(!href) return;
                href = String(href).trim();
                if(!href) return;
                var low = href.toLowerCase();
                if(low.charAt(0) === '#' || low.indexOf('javascript:') === 0) return;
                if(low.indexOf('//') === 0) href = 'https:' + href;
                low = href.toLowerCase();
                if(low.indexOf('http://') !== 0 && low.indexOf('https://') !== 0 && low.indexOf('mailto:') !== 0) return;
                try { pywebview.api.open_external(href); } catch(e) {}
            }
            document.addEventListener('click', function(e){
                var t = e.target;
                var a = t && t.closest ? t.closest('a') : null;
                if(!a) return;
                var href = a.getAttribute('href') || a.href || '';
                if(!href) return;
                e.preventDefault();
                e.stopPropagation();
                ext(href);
            }, true);
            document.addEventListener('auxclick', function(e){
                var t = e.target;
                var a = t && t.closest ? t.closest('a') : null;
                if(!a) return;
                var href = a.getAttribute('href') || a.href || '';
                if(!href) return;
                e.preventDefault();
                e.stopPropagation();
                ext(href);
            }, true);
            window.open = function(u){ ext(u); return null; };
        })();
        </script>
        """
        if "</body>" in html:
            html = html.replace("</body>", inject_js + "\n</body>")
        else:
            html = html + inject_js
        window = webview.create_window("Markdown Preview", html=html, width=900, height=650, resizable=True)
        window.expose(open_external)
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
    try:
        get_core()
    except Exception as e:
        root = tk.Tk()
        root.withdraw()
        from tkinter import messagebox
        messagebox.showerror("Notepad - Native Core Error", str(e))
        sys.exit(1)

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
        app._save_session()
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
