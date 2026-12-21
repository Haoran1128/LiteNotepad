import os
import sys
import subprocess
import re
import json
import webbrowser
import locale
import multiprocessing
import pickle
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
AUTOCOMPLETE_FONT_SIZE = 12
MIN_ZOOM_PERCENT = 10
MAX_ZOOM_PERCENT = 1000
MIN_FONT_SIZE = 1
MAX_FONT_SIZE = 1000
LARGE_FILE_THRESHOLD = 2 * 1024 * 1024
EXTERNAL_CHANGE_CHECK_MS = 1200
CPP_EXTS = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".hxx"}
LIGHT = {
    "bg":"#ffffff","fg":"#1f2328","insert":"#000000","select_bg":"#cce8ff","select_fg":"#000000","status_bg":"#f3f3f3","status_fg":"#333333","menu_bg":"#f5f5f5","menu_fg":"#111111","active_bg":"#e5f3ff","active_fg":"#000000","btn_bg":"#f0f0f0","btn_fg":"#000000","btn_active":"#e0e0e0","entry_bg":"#f7f7f7","entry_border":"#cccccc","border":"#e0e0e0","line_num_bg":"#f8f8f8","line_num_fg":"#999999","caret_line":"#ededed","modified_bar":"#4285d4","bracket_match_bg":"#b4d8ff","bookmark_bg":"#fff3c4","bookmark_bar":"#c98a00",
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
    "bg":"#1e1e1e","fg":"#d4d4d4","insert":"#ffffff","select_bg":"#264f78","select_fg":"#ffffff","status_bg":"#2d2d2d","status_fg":"#cccccc","menu_bg":"#2d2d2d","menu_fg":"#dddddd","active_bg":"#094771","active_fg":"#ffffff","btn_bg":"#333333","btn_fg":"#ffffff","btn_active":"#444444","entry_bg":"#252526","entry_border":"#3c3c3c","border":"#3c3c3c","line_num_bg":"#252526","line_num_fg":"#858585","caret_line":"#333333","modified_bar":"#5899e2","bracket_match_bg":"#3e5a78","bookmark_bg":"#3a3320","bookmark_bar":"#e0b341",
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
        if self.core:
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
def _refresh_hwnd_titlebar(hwnd):
    if sys.platform != "win32" or not hwnd:
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.SendMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]
        user32.SendMessageW.restype = wintypes.LPARAM
        user32.GetForegroundWindow.restype = wintypes.HWND
        h = wintypes.HWND(int(hwnd))
        try:
            active = int(user32.GetForegroundWindow() or 0) == int(hwnd)
        except Exception:
            active = True
        user32.SendMessageW(h, 0x0086, 0, 0)
        user32.SendMessageW(h, 0x0086, 1, 0)
        if not active:
            user32.SendMessageW(h, 0x0086, 0, 0)
    except Exception:
        pass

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
            _refresh_hwnd_titlebar(hwnd)
        except Exception:
            pass
    _apply()
    try:
        tk_win.bind("<Map>", lambda e: _apply(), add="+")
        tk_win.after(15, _apply)
        tk_win.after(60, _apply)
    except Exception:
        pass

def apply_hwnd_titlebar_theme(hwnd, is_dark: bool, cap_color=None, txt_color=None):
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        h = wintypes.HWND(int(hwnd))
        dark_val = wintypes.DWORD(1 if is_dark else 0)
        for attr in (20, 19):
            try:
                dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(attr),
                                             ctypes.byref(dark_val),
                                             ctypes.sizeof(dark_val))
            except Exception:
                pass
        cap = cap_color or ("#1e1e1e" if is_dark else "#ffffff")
        txt = txt_color or ("#d4d4d4" if is_dark else "#1f2328")
        try:
            build = sys.getwindowsversion().build
        except Exception:
            build = 0
        if build >= 22000:
            try:
                backdrop = wintypes.DWORD(1)
                dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(38),
                                             ctypes.byref(backdrop),
                                             ctypes.sizeof(backdrop))
            except Exception:
                pass
            cap_val = wintypes.DWORD(_hex_to_colorref(cap))
            txt_val = wintypes.DWORD(_hex_to_colorref(txt))
            for attr, val in ((35, cap_val), (36, txt_val)):
                try:
                    dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(attr),
                                                 ctypes.byref(val),
                                                 ctypes.sizeof(val))
                except Exception:
                    pass
        try:
            user32.SetWindowPos.argtypes = [
                wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_int, wintypes.UINT
            ]
            user32.SetWindowPos(h, wintypes.HWND(0), 0, 0, 0, 0,
                                0x0001 | 0x0002 | 0x0004 | 0x0020)
        except Exception:
            pass
        _refresh_hwnd_titlebar(hwnd)
        return True
    except Exception:
        return False

def _find_window_by_pid_title(pid, title):
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found = []
        EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
        ]
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        def _cb(hwnd, lparam):
            try:
                proc_id = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(proc_id))
                if proc_id.value != int(pid):
                    return True
                if not user32.IsWindowVisible(hwnd):
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if buf.value == title:
                    found.append(int(hwnd))
                    return False
            except Exception:
                pass
            return True
        cb_ref = EnumProc(_cb)
        user32.EnumWindows(cb_ref, 0)
        return found[0] if found else None
    except Exception:
        return None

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
def _np_lexer_state_key(st):
    try:
        n = int(st.raw_delim_len)
    except Exception:
        n = 0
    if n < 0:
        n = 0
    elif n > 16:
        n = 16
    try:
        delim = st.raw_delim[:n]
    except Exception:
        delim = b""
    return (
        int(st.in_block_comment), int(st.in_raw_string), delim,
        n, int(st.string_quote), int(st.in_multi_string),
        int(st.preproc_depth), int(st.preproc_disabled), int(st.sub_lang),
        int(st.at_line_start), int(st.fold_depth), int(st.lang_id)
    )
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
            "autocomplete_enabled": True,
            "gplusplus_path": "g++",
            "tab_width": 4,
            "word_highlight": True,
            "fold_enabled": True,
            "zoom_percent": 100,
            "output_height": 180,
            "sync_scroll": True,
            "function_panel_visible": True,
            "function_panel_width": 250,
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
    THICKNESS = 14
    def __init__(self, master, orient=tk.VERTICAL, command=None, **kwargs):
        self.command = command
        self.orient = orient
        self.bg_color = "#f0f0f0"
        self.thumb_color = "#cccccc"
        self.thumb_hover_color = "#999999"
        t = self.THICKNESS
        self.w = t if orient == tk.VERTICAL else kwargs.get('width', 100)
        self.h = kwargs.get('height', 100) if orient == tk.VERTICAL else t
        super().__init__(master, width=self.w,
                         height=self.h,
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
        w = max(300, self.winfo_reqwidth())
        h = max(1, self.winfo_reqheight())
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        try:
            self.deiconify()
            self.lift()
        except tk.TclError:
            pass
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
        w, h = 300, self.winfo_height()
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
    def __init__(self, parent, max_line, dark=False, bookmark_count=0, initial_focus="line"):
        super().__init__(parent)
        self.title("Go to Line")
        self.transient(parent)
        try:
            self.attributes("-topmost", parent.attributes("-topmost"))
        except tk.TclError:
            pass
        self.resizable(False, False)
        self.result = None
        self.result_kind = "line"
        self.dark = dark
        self.bookmark_count = int(bookmark_count or 0)
        self._last_field = "line"
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        lbl = tk.Label(self, text=f"Line number (1 - {max_line}):", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9))
        lbl.pack(padx=20, pady=(15, 5))
        self.entry = tk.Entry(self, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                              relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                              highlightcolor=c["active_bg"], font=("Segoe UI", 9))
        self.entry.pack(padx=20, pady=5, fill="x")
        self.entry.bind("<FocusIn>", lambda e: setattr(self, "_last_field", "line"))
        if self.bookmark_count > 0:
            bm_lbl = tk.Label(self, text=f"Bookmark highlight # (1 - {self.bookmark_count}):",
                              bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9))
            bm_lbl.pack(padx=20, pady=(8, 5))
            self.bookmark_entry = tk.Entry(self, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                           relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                                           highlightcolor=c["active_bg"], font=("Segoe UI", 9))
            self.bookmark_entry.pack(padx=20, pady=5, fill="x")
            self.bookmark_entry.bind("<FocusIn>", lambda e: setattr(self, "_last_field", "bookmark"))
        else:
            bm_lbl = tk.Label(self, text="Bookmark highlight #: no bookmarks",
                              bg=c["bg"], fg=c["line_num_fg"], font=("Segoe UI", 9))
            bm_lbl.pack(padx=20, pady=(8, 5))
            self.bookmark_entry = tk.Entry(self, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                           relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                                           highlightcolor=c["active_bg"], font=("Segoe UI", 9), state="disabled")
            self.bookmark_entry.pack(padx=20, pady=5, fill="x")
        if initial_focus == "bookmark" and self.bookmark_count > 0:
            self.bookmark_entry.focus_set()
            self._last_field = "bookmark"
        else:
            self.entry.focus_set()
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.pack(padx=20, pady=(10, 15), fill="x")
        def go():
            raw_line = self.entry.get().strip()
            raw_bm = self.bookmark_entry.get().strip() if self.bookmark_count > 0 else ""
            pick_bookmark = (self._last_field == "bookmark" and raw_bm) or (not raw_line and raw_bm)
            if pick_bookmark:
                try:
                    num = int(raw_bm)
                except ValueError:
                    num = None
                if num is None or not (1 <= num <= self.bookmark_count):
                    ModernMessageBox(self, "Error", "Invalid bookmark highlight number.", dark=self.dark)
                    return
                self.result = num - 1
                self.result_kind = "bookmark"
                self.destroy()
                return
            if not raw_line:
                ModernMessageBox(self, "Error", "Invalid line number.", dark=self.dark)
                return
            if not raw_line.isdigit() or not (1 <= int(raw_line) <= max_line):
                ModernMessageBox(self, "Error", "Invalid line number.", dark=self.dark)
                return
            self.result = int(raw_line)
            self.result_kind = "line"
            self.destroy()
        def get_c(): return DARK if self.dark else LIGHT
        btn_go, _ = create_flat_button(btn_frame, "Go", go, get_c)
        btn_go.pack(side="left", expand=True, fill="x", padx=(0, 5))
        btn_cancel, _ = create_flat_button(btn_frame, "Cancel", self.destroy, get_c)
        btn_cancel.pack(side="left", expand=True, fill="x", padx=(5, 0))
        self.bind("<Return>", lambda e: go())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = 320, self.winfo_height()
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
        self._poll_after = None
        self._search_gen = 0
        self._searching = False
        self._search_queue = queue.Queue()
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
        self._search_gen += 1
        self._searching = False
        for attr in ("_rebuild_after", "_poll_after"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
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
        tk.Label(self, text="Go to #:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).grid(
            row=2, column=0, sticky="e", padx=(pad_x, 6), pady=pad_y)
        self.goto_var = tk.StringVar()
        self.goto_entry = tk.Entry(self, textvariable=self.goto_var, width=32,
                                   bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                                   relief="flat", highlightthickness=1,
                                   highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                                   font=("Segoe UI", 9))
        self.goto_entry.grid(row=2, column=1, sticky="we", padx=(0, pad_x), pady=pad_y, ipady=3)
        self.goto_entry.bind("<Return>", self.goto_match)
        self.goto_entry.bind("<KP_Enter>", self.goto_match)
        chk_frame = tk.Frame(self, bg=c["bg"])
        chk_frame.grid(row=3, column=1, sticky="we", padx=(0, pad_x), pady=(pad_y, pad_y*2))
        self.chk_case = ModernCheckbox(chk_frame, "Match case", self.match_case, dark=self.dark)
        self.chk_case.pack(side="left", padx=(0, 15))
        self.chk_regex = ModernCheckbox(chk_frame, "Regex", self.use_regex, dark=self.dark)
        self.chk_regex.pack(side="left")
        self.match_count_lbl = tk.Label(chk_frame, text="", bg=c["bg"],
                                        fg=c["status_fg"], font=("Segoe UI", 9))
        self.match_count_lbl.pack(side="right", padx=(15, 0))
        btns = tk.Frame(self, bg=c["bg"])
        btns.grid(row=4, column=0, columnspan=2, sticky="ew", padx=(pad_x, pad_x), pady=(0, pad_y*2))
        
        def get_c():
            return self._get_cur_color()
            
        for idx, (label, cb) in enumerate([
            ("Find Previous", self.find_previous),
            ("Find Next", self.find_next),
            ("Go to #", self.goto_match),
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
        self._rebuild_after = self.after(120, self._on_debounced_rebuild)
    def _on_debounced_rebuild(self):
        self._rebuild_after = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self._start_async_rebuild()
    def _cancel_poll(self):
        aid = getattr(self, "_poll_after", None)
        if aid is not None:
            try:
                self.after_cancel(aid)
            except Exception:
                pass
            self._poll_after = None
    def _get_full_text(self):
        try:
            return self.text.get("1.0", "end-1c")
        except tk.TclError:
            return ""
    def _compute_ranges(self, full_text, needle, use_re, match_case):
        ranges = self._core.find_all(full_text, needle, bool(use_re), bool(match_case))
        if ranges is None:
            return []
        return [(int(s), int(e)) for s, e in ranges]
    def _apply_ranges(self, ranges):
        try:
            self.text.tag_remove("search_hit_under", "1.0", tk.END)
            self.text.tag_remove("search_hit_current", "1.0", tk.END)
        except tk.TclError:
            pass
        self._match_list = [(int(s), int(e)) for s, e in ranges]
        self._match_idx = -1
        if self._match_list:
            tag_limit = min(len(self._match_list), 5000)
            if self._match_list[-1][1] > 2000000:
                tag_limit = min(tag_limit, 2000)
            try:
                for s, e in self._match_list[:tag_limit]:
                    self.text.tag_add("search_hit_under", f"1.0+{s}c", f"1.0+{e}c")
            except tk.TclError:
                pass
        self._update_match_count()
    def _start_async_rebuild(self):
        self._cancel_poll()
        self._search_gen += 1
        gen = self._search_gen
        needle = self.find_var.get()
        try:
            self.text.tag_remove("search_hit_under", "1.0", tk.END)
            self.text.tag_remove("search_hit_current", "1.0", tk.END)
        except tk.TclError:
            pass
        self._match_list = []
        self._match_idx = -1
        self._searching = False
        if not needle.strip():
            self._update_match_count()
            return
        full_text = self._get_full_text()
        use_re = bool(self.use_regex.get())
        mc = bool(self.match_case.get())
        self._searching = True
        self._update_match_count()
        q = self._search_queue
        def worker():
            try:
                ranges = self._compute_ranges(full_text, needle, use_re, mc)
            except Exception:
                ranges = []
            q.put((gen, ranges))
        threading.Thread(target=worker, daemon=True).start()
        try:
            self._poll_after = self.after(25, self._poll_async_search)
        except tk.TclError:
            self._searching = False
    def _poll_async_search(self):
        self._poll_after = None
        got = None
        try:
            while True:
                item = self._search_queue.get_nowait()
                if item[0] == self._search_gen:
                    got = item
        except queue.Empty:
            pass
        except Exception:
            pass
        if got is not None:
            gen, ranges = got
            if gen == self._search_gen:
                self._searching = False
                self._apply_ranges(ranges)
            return
        try:
            exists = bool(self.winfo_exists())
        except tk.TclError:
            return
        if exists and self._searching:
            try:
                self._poll_after = self.after(25, self._poll_async_search)
            except tk.TclError:
                pass
    def _flush_rebuild(self):
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
            self._rebuild_after = None
        self._cancel_poll()
        self._search_gen += 1
        self._searching = False
        self._rebuild_match_list()
    def _rebuild_match_list(self):
        if self._rebuild_after is not None:
            try:
                self.after_cancel(self._rebuild_after)
            except Exception:
                pass
            self._rebuild_after = None
        self._cancel_poll()
        self._search_gen += 1
        self._searching = False
        needle = self.find_var.get()
        self._match_list = []
        self._match_idx = -1
        if not needle.strip():
            try:
                self.text.tag_remove("search_hit_under", "1.0", tk.END)
                self.text.tag_remove("search_hit_current", "1.0", tk.END)
            except tk.TclError:
                pass
            self._update_match_count()
            return
        full_text = self._get_full_text()
        ranges = self._compute_ranges(full_text, needle,
                                      bool(self.use_regex.get()), bool(self.match_case.get()))
        self._apply_ranges(ranges)
    def _update_match_count(self):
        if not hasattr(self, "match_count_lbl"):
            return
        try:
            if not self.find_var.get().strip():
                self.match_count_lbl.config(text="")
            elif getattr(self, "_searching", False):
                self.match_count_lbl.config(text="Searching...")
            elif self._match_list:
                total = len(self._match_list)
                if 0 <= self._match_idx < total:
                    self.match_count_lbl.config(text=f"{self._match_idx + 1} of {total} matches")
                else:
                    self.match_count_lbl.config(text=f"{total} matches")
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
        self._update_match_count()
    def find_next(self, event=None):
        if self._rebuild_after is not None or getattr(self, "_searching", False):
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
        if self._rebuild_after is not None or getattr(self, "_searching", False):
            self._flush_rebuild()
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx - 1) % len(self._match_list))
        return "break"
    def goto_match(self, event=None):
        if self._rebuild_after is not None or getattr(self, "_searching", False):
            self._flush_rebuild()
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        total = len(self._match_list)
        raw = self.goto_var.get().strip()
        if not raw:
            self.goto_entry.focus_set()
            return "break"
        try:
            if not raw.isdecimal():
                raise ValueError
            num = int(raw, 10)
            if not (1 <= num <= total):
                raise ValueError
        except ValueError:
            ModernMessageBox(
                self, "Go to Match",
                f"Enter a match number between 1 and {total}.",
                dark=self.dark)
            self.goto_entry.focus_set()
            self.goto_entry.select_range(0, tk.END)
            return "break"
        self._select_match(num - 1)
        self.goto_entry.select_range(0, tk.END)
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
    THICKNESS = 8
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
    def __init__(self, parent, core, dark=False):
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
        self.stats_var = tk.StringVar(value="Open two files and click Compare")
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

    def _read_file_lines(self, path):
        content, enc, disp, le = self.core.read_file(path)
        if content is None:
            raise OSError(f"Failed to read file: {path}")
        return content.splitlines()

    def load_file_a(self):
        path = filedialog.askopenfilename(title="Select File A", filetypes=FILE_TYPES)
        if not path: return
        try:
            self.file1_lines = self._read_file_lines(path)
        except Exception as e:
            ModernMessageBox(self, "Error", str(e), dark=self.dark)
            return
        self.txt_a.delete("1.0", tk.END)
        self.txt_a.insert("1.0", "\n".join(self.file1_lines))
        self.txt_a.yview_moveto(0.0)
        self.map_a = list(range(1, len(self.file1_lines) + 1))
        self.stats_var.set("Click Compare to update statistics")
        self._update_gutter_widths()
        self._draw_diff_gutter("a")

    def load_file_b(self):
        path = filedialog.askopenfilename(title="Select File B", filetypes=FILE_TYPES)
        if not path: return
        try:
            self.file2_lines = self._read_file_lines(path)
        except Exception as e:
            ModernMessageBox(self, "Error", str(e), dark=self.dark)
            return
        self.txt_b.delete("1.0", tk.END)
        self.txt_b.insert("1.0", "\n".join(self.file2_lines))
        self.txt_b.yview_moveto(0.0)
        self.map_b = list(range(1, len(self.file2_lines) + 1))
        self.stats_var.set("Click Compare to update statistics")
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
            ModernMessageBox(self, "Error", "Failed to compare files.", dark=self.dark)
            return
        self._apply_diff_view(view)


class Notepad:
    def __init__(self, root, restore_session=True):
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
        self.zoom_percent = max(MIN_ZOOM_PERCENT, min(MAX_ZOOM_PERCENT, self.zoom_percent))
        self.font_size = self._calc_font_size()
        self.fold_enabled = bool(self.cfg.get("fold_enabled", True))
        self._ac_popup = None
        self._ac_after_id = None
        self._output_blanks = []
        self.output_visible = False
        self._output_suspended = False
        self.line_ending = "LF"
        self.read_only_mode = False
        self._suppress_modified = False
        self.find_dialog = None
        self.active_menu = None
        self.current_menu_btn = None
        self._theme_check_id = None
        self._app_running = True
        self._file_sigs = {}
        self._file_watch_id = None
        self._file_check_busy = False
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
        self.autocomplete_enabled = bool(self.cfg.get("autocomplete_enabled", True))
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
        _init_c = DARK if self.dark_on else LIGHT
        self.sync_scroll_enabled = bool(self.cfg.get("sync_scroll", True))
        self._syncing_scroll = False
        self.function_panel_visible = bool(self.cfg.get("function_panel_visible", True))
        try:
            self._function_panel_width = max(160, min(520, int(self.cfg.get("function_panel_width", 250))))
        except (TypeError, ValueError):
            self._function_panel_width = 250
        self._fn_symbols = []
        self._fn_refresh_id = None
        self._fn_scanned_tab = None
        self._fn_drag_start_x = 0
        self._fn_drag_start_w = 250
        self._fn_drag_blanks = []
        self._function_panel_suspended = False
        self.workspace_frame = tk.Frame(self.root, bg=_init_c["bg"])
        self.workspace_frame.grid(row=1, column=0, sticky="nsew")
        self.workspace_frame.rowconfigure(0, weight=1)
        self.workspace_frame.columnconfigure(0, weight=1)
        self.workspace_frame.columnconfigure(1, weight=0)
        self.workspace_frame.columnconfigure(2, weight=0)
        self.editor_container = tk.Frame(self.workspace_frame, bg=_init_c["bg"])
        self.editor_container.grid(row=0, column=0, sticky="nsew")
        self.editor_container.rowconfigure(0, weight=1)
        self.editor_container.columnconfigure(0, weight=1)
        self.notebook = ttk.Notebook(self.editor_container)
        self.notebook.grid(row=0, column=0, columnspan=3, sticky="nsew")
        self._panes = [{"notebook": self.notebook, "tabs": self.tabs}]
        self._active_pane = self._panes[0]
        self._split_active = False
        self.editor_splitter = None
        self.right_notebook = None
        try:
            self._split_ratio = max(0.15, min(0.85, float(self.cfg.get("split_ratio", 0.5))))
        except (TypeError, ValueError):
            self._split_ratio = 0.5
        self._split_drag_blanks = []
        self._pending_dirty_line = None
        self._fold_mark_seq = 0
        self._build_menubar()
        self._build_output()
        self._build_status()
        self._build_function_panel()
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
        if restore_session:
            self._restore_session()
        else:
            self._on_tab_changed()
        self.root.after(50, self._sync_scrollbars)
        self._check_theme()
        self._schedule_external_change_check()
    def _set_read_only(self, readonly):
        if readonly and self.macro_recorder.recording:
            self.stop_macro_record()
        self.read_only_mode = bool(readonly)
        if readonly:
            try:
                for _t in self._all_tabs():
                    if _t.get("text") is not None:
                        self._mc_clear(_t.get("text"), refresh_status=False)
            except Exception:
                pass
        if getattr(self, "tabs", None):
            try:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    self.tabs[idx]["read_only"] = self.read_only_mode
            except Exception:
                pass
            fname = getattr(self, "filename", None)
            if fname:
                for t in self._all_tabs():
                    if t.get("filename") != fname:
                        continue
                    t["read_only"] = self.read_only_mode
                    wt = t.get("text")
                    if wt is None or wt is self.text:
                        continue
                    try:
                        if self.read_only_mode:
                            wt.configure(state="disabled", undo=False, cursor="arrow")
                            ln = t.get("line_numbers")
                            if ln is not None:
                                ln.grid_remove()
                        else:
                            wt.configure(state="normal", undo=True, cursor="xterm")
                            ln = t.get("line_numbers")
                            if ln is not None and self.show_linenumber:
                                ln.grid(row=0, column=0, sticky="ns")
                    except tk.TclError:
                        pass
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
        try:
            self._update_line_numbers()
        except Exception:
            pass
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
            "split_ratio": getattr(self, "_split_ratio", 0.5),
            "sync_scroll": getattr(self, "sync_scroll_enabled", True),
            "function_panel_visible": getattr(self, "function_panel_visible", True),
            "function_panel_width": getattr(self, "_function_panel_width", 250),
            "window_geometry": geo_val,
            "syntax_enabled": self.syntax_enabled,
            "max_highlight_size": self.max_highlight_size,
            "auto_indent": self.auto_indent,
            "auto_indent_off_by_user": self.auto_indent_off_by_user,
            "autocomplete_enabled": getattr(self, "autocomplete_enabled", True),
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
                if getattr(self, "text", None) is not None:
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
                if getattr(self, "text", None) is not None:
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
                if getattr(self, "text", None) is not None:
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
        for tab in self._all_tabs():
            ln = tab.get("line_numbers")
            if ln is None:
                continue
            if self.show_linenumber and not tab.get("read_only"):
                ln.grid(row=0, column=0, sticky="ns")
            else:
                ln.grid_remove()
        self._refresh_visible_gutters()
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
        self._refresh_visible_gutters()
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_whitespace(self):
        self.show_whitespace = not self.show_whitespace
        self._update_whitespace_tags(all_tabs=True)
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_word_highlight(self):
        self.word_highlight = not self.word_highlight
        self._update_word_highlight(all_tabs=True)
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
    def _apply_whitespace_to_tab(self, tab):
        txt = tab.get("text") if tab is not None else None
        if txt is None:
            return
        try:
            txt.tag_remove("ws_space", "1.0", tk.END)
            txt.tag_remove("ws_tab", "1.0", tk.END)
            txt.tag_remove("ws_newline", "1.0", tk.END)
        except tk.TclError:
            return
        if not self.show_whitespace or tab.get("read_only"):
            return
        try:
            content = txt.get("1.0", "end-1c")
        except tk.TclError:
            return
        if len(content) > 500000:
            return
        tag_by_kind = ("ws_space", "ws_tab", "ws_newline")
        for kind, s, e in self.core.scan_whitespace(content):
            try:
                txt.tag_add(tag_by_kind[kind], f"1.0+{s}c", f"1.0+{e}c")
            except tk.TclError:
                pass

    def _update_whitespace_tags(self, event=None, all_tabs=False):
        if all_tabs:
            targets = self._all_tabs()
        else:
            targets = [tab for tab in self._all_tabs() if tab.get("text") is self.text]
        for tab in targets:
            self._apply_whitespace_to_tab(tab)

    def _apply_caret_line_to_text(self, text):
        if text is None:
            return
        try:
            text.tag_remove("caretline", "1.0", tk.END)
        except tk.TclError:
            return
        if not self.highlight_caret_line:
            self._update_pad_cover(text)
            return
        c = DARK if self.dark_on else LIGHT
        try:
            text.tag_configure("caretline", background=c["caret_line"])
            line = int(text.index(tk.INSERT).split(".")[0])
            text.tag_add("caretline", f"{line}.0", f"{line + 1}.0")
        except tk.TclError:
            pass
        self._update_pad_cover(text)

    def _get_pad_cover(self, txt):
        cover = getattr(txt, "_pad_cover", None)
        if cover is not None:
            return cover
        try:
            c = DARK if self.dark_on else LIGHT
            parent = txt.master
            cover = tk.Frame(parent, bd=0, highlightthickness=0, bg=c["bg"])
            cover.bind("<MouseWheel>", lambda e, t=txt: self._pad_cover_wheel(e, t))
            cover.bind("<Button-4>", lambda e, t=txt: self._pad_cover_wheel_linux(e, t, -1))
            cover.bind("<Button-5>", lambda e, t=txt: self._pad_cover_wheel_linux(e, t, 1))
            cover.bind("<Control-MouseWheel>", self._on_wheel_zoom)
            cover.bind("<Button-3>", lambda e, t=txt, cv=cover: self._pad_cover_context(e, t, cv))
            cover.bind("<Button-1>", lambda e, t=txt, cv=cover: self._pad_cover_click(e, t, cv))
            txt._pad_cover = cover
            return cover
        except tk.TclError:
            return None

    def _pad_cover_wheel(self, event, txt):
        try:
            delta = int(getattr(event, "delta", 0) or 0)
            if delta:
                steps = -int(delta / 120) * 3
                if steps == 0:
                    steps = -3 if delta > 0 else 3
                txt.yview_scroll(steps, "units")
                if txt is getattr(self, "text", None):
                    self._update_status()
                    self._update_caret_line()
        except Exception:
            pass
        return "break"

    def _pad_cover_wheel_linux(self, event, txt, direction):
        try:
            txt.yview_scroll(-3 if direction < 0 else 3, "units")
            if txt is getattr(self, "text", None):
                self._update_status()
                self._update_caret_line()
        except Exception:
            pass
        return "break"

    def _pad_cover_click(self, event, txt, cover):
        try:
            txt.focus_set()
            top = int(getattr(cover, "_pad_top", 0))
            idx = txt.index(f"@{event.x},{top + event.y}")
            txt.mark_set(tk.INSERT, idx)
            txt.mark_gravity(tk.INSERT, "right")
            self._apply_caret_line_to_text(txt)
            if txt is getattr(self, "text", None):
                self._update_status()
        except tk.TclError:
            pass
        return "break"

    def _pad_cover_context(self, event, txt, cover):
        try:
            txt.focus_set()
            self._ensure_widget_pane_active(txt)
            fake = type("E", (), {"x_root": event.x_root, "y_root": event.y_root, "widget": txt})()
            return self._show_context_menu(fake)
        except Exception:
            return "break"

    def _update_pad_cover(self, text=None):
        if text is not None:
            targets = [text]
        else:
            targets = [tab.get("text") for tab in self._all_tabs() if tab.get("text") is not None]
        for txt in targets:
            cover = getattr(txt, "_pad_cover", None)
            show = False
            try:
                ranges = txt.tag_ranges("bottom_pad")
                spacing = float(txt.tag_cget("bottom_pad", "spacing3") or 0)
                if ranges and spacing > 0:
                    dline = txt.dlineinfo("end-1c")
                    if dline is not None:
                        lh = self._editor_line_height()
                        top = int(dline[1]) + lh
                        height = int(dline[3]) - lh
                        view_h = int(txt.winfo_height())
                        max_h = max(0, view_h - top)
                        if height > max_h:
                            height = max_h
                        if height > 0:
                            if cover is None:
                                cover = self._get_pad_cover(txt)
                            if cover is not None:
                                c = DARK if self.dark_on else LIGHT
                                cover.configure(bg=c["bg"])
                                cover._pad_top = top
                                parent = txt.master
                                tx = int(txt.winfo_x())
                                ty = int(txt.winfo_y())
                                tw = max(1, int(txt.winfo_width()))
                                cover.place(in_=parent, x=tx, y=ty + top,
                                            width=tw, height=int(height))
                                cover.lift()
                                show = True
            except (tk.TclError, ValueError):
                pass
            if not show and cover is not None:
                try:
                    cover.place_forget()
                except tk.TclError:
                    pass

    def _update_caret_line(self, event=None):
        tabs = self._all_tabs()
        handled = False
        widget = getattr(event, "widget", None) if event is not None else None
        if widget is not None:
            for tab in tabs:
                if tab.get("text") is widget:
                    self._apply_caret_line_to_text(widget)
                    handled = True
                    break
        if not handled:
            for tab in tabs:
                self._apply_caret_line_to_text(tab.get("text"))
        self._update_bracket_match(event)
        try:
            self._mc_update_overlays()
        except Exception:
            pass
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
        nb = getattr(event, "widget", None)
        if self._pane_for_notebook(nb) is None:
            return
        try:
            idx = nb.index(f"@{event.x},{event.y}")
            if idx >= 0:
                bbox = nb.bbox(idx)
                if bbox:
                    x, y, w, h = bbox
                    if event.x >= x + w - 20:
                        if nb.cget("cursor") != "hand2":
                            nb.configure(cursor="hand2")
                    else:
                        if nb.cget("cursor") != "":
                            nb.configure(cursor="")
            else:
                if nb.cget("cursor") != "":
                    nb.configure(cursor="")
        except Exception:
            pass

    def _on_tab_leave(self, event):
        nb = getattr(event, "widget", None)
        if self._pane_for_notebook(nb) is not None:
            try:
                nb.configure(cursor="")
            except tk.TclError:
                pass
    def _ensure_tab_plus_button(self, pane):
        nb = pane.get("notebook")
        if nb is None:
            return None
        btn = pane.get("plus_btn")
        if btn is not None:
            try:
                if btn.winfo_exists():
                    return btn
            except Exception:
                pass
        c = DARK if self.dark_on else LIGHT
        bg = c.get("notebook_bg", c["bg"])
        btn = tk.Canvas(nb, width=28, height=26, highlightthickness=0, bd=0,
                        bg=bg, cursor="hand2", takefocus=0)
        pane["plus_btn"] = btn
        btn.bind("<Button-1>", lambda e, p=pane: self._on_tab_plus_click(p))
        btn.bind("<Enter>", lambda e, p=pane: self._set_tab_plus_hover(p, True))
        btn.bind("<Leave>", lambda e, p=pane: self._set_tab_plus_hover(p, False))
        return btn
    def _draw_tab_plus_button(self, pane):
        btn = pane.get("plus_btn")
        if btn is None:
            return
        try:
            if not btn.winfo_exists():
                return
            c = DARK if self.dark_on else LIGHT
            bg = c.get("notebook_bg", c["bg"])
            fg = c.get("modified_bar", c.get("active_bg", c["fg"])) if pane.get("plus_hover") else c.get("notebook_tab_fg", c["fg"])
            w = int(btn.cget("width"))
            h = int(btn.cget("height"))
            btn.configure(bg=bg)
            btn.delete("all")
            cx = w // 2
            cy = h // 2
            arm = 5
            btn.create_line(cx - arm, cy, cx + arm + 1, cy, fill=fg, width=2)
            btn.create_line(cx, cy - arm, cx, cy + arm + 1, fill=fg, width=2)
        except Exception:
            pass
    def _set_tab_plus_hover(self, pane, hover):
        pane["plus_hover"] = bool(hover)
        self._draw_tab_plus_button(pane)
    def _on_tab_plus_click(self, pane):
        try:
            was_active = pane is getattr(self, "_active_pane", None)
            self._make_pane_active(pane)
            if not was_active and pane.get("tabs"):
                self._on_tab_changed()
            self.add_new_tab()
            pane["plus_hover"] = False
            self._update_tab_plus_button(pane)
        except Exception:
            pass
        return "break"
    def _update_tab_plus_button(self, pane):
        nb = pane.get("notebook")
        if nb is None:
            return
        try:
            if not nb.winfo_exists():
                return
        except Exception:
            return
        btn = self._ensure_tab_plus_button(pane)
        if btn is None:
            return
        try:
            if not nb.winfo_ismapped():
                btn.place_forget()
                if not pane.get("_plus_retry_job"):
                    def _retry_plus(p=pane):
                        p["_plus_retry_job"] = None
                        self._update_tab_plus_button(p)
                    try:
                        pane["_plus_retry_job"] = self.root.after(60, _retry_plus)
                    except Exception:
                        pass
                return
            n = int(nb.index("end"))
            btn_w = 28
            max_w = nb.winfo_width()
            if n <= 0:
                btn.configure(width=btn_w, height=26)
                self._draw_tab_plus_button(pane)
                btn.place(x=6, y=0, width=btn_w, height=26)
                btn.lift()
                return
            tab_h = 26
            for yy in range(0, 61):
                try:
                    nb.index("@4,%d" % yy)
                except Exception:
                    break
                tab_h = yy + 1
            probe_y = max(1, min(8, tab_h - 1))
            try:
                nb.index("@0,%d" % probe_y)
            except Exception:
                btn.place_forget()
                return
            if max_w <= 1:
                btn.place_forget()
                return
            right_x = max_w - 1
            at_right = False
            try:
                idx = int(nb.index("@%d,%d" % (right_x, probe_y)))
                if idx >= 0:
                    at_right = True
            except Exception:
                at_right = False
            if at_right:
                btn.place_forget()
                return
            lo = 0
            hi = right_x
            while hi - lo > 1:
                mid = (lo + hi) // 2
                try:
                    idx = int(nb.index("@%d,%d" % (mid, probe_y)))
                    if idx >= 0:
                        lo = mid
                    else:
                        hi = mid
                except Exception:
                    hi = mid
            x = hi + 4
            if x + btn_w > max_w - 2:
                btn.place_forget()
                return
            btn.configure(width=btn_w, height=tab_h)
            self._draw_tab_plus_button(pane)
            btn.place(x=x, y=0, width=btn_w, height=tab_h)
            btn.lift()
        except Exception:
            pass
    def _apply_word_highlight_to_text(self, text):
        if text is None:
            return
        try:
            text.tag_remove("word_highlight", "1.0", tk.END)
        except tk.TclError:
            return
        if not self.word_highlight:
            return
        try:
            sel = text.get("sel.first", "sel.last")
        except tk.TclError:
            return
        try:
            content = text.get("1.0", "end-1c")
        except tk.TclError:
            return
        ranges = self.core.word_highlight(content, sel, 200000, 64)
        for s, e in ranges:
            try:
                text.tag_add("word_highlight", f"1.0+{s}c", f"1.0+{e}c")
            except tk.TclError:
                pass

    def _update_word_highlight(self, event=None, all_tabs=False):
        if all_tabs:
            for tab in self._all_tabs():
                self._apply_word_highlight_to_text(tab.get("text"))
            return
        target = getattr(event, "widget", None) if event is not None else None
        if target is None or not any(tab.get("text") is target for tab in self._all_tabs()):
            target = self.text
        self._apply_word_highlight_to_text(target)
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
        if 0 <= idx_tab < len(self.tabs):
            self._apply_bookmark_tags(self.tabs[idx_tab])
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
        self._schedule_function_list_refresh()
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
    def _hit_test_tab(self, nb, x, y):
        if nb is None:
            return -1, None
        manual_idx = -1
        manual_box = None
        try:
            font = tkfont.Font(family="Segoe UI", size=9)
            n = int(nb.index("end"))
            cx = 0
            for i in range(n):
                t = nb.tab(i, "text") or ""
                w = max(24, font.measure(t) + 20)
                if cx <= x < cx + w:
                    manual_idx = i
                    manual_box = (cx, 0, w, 26)
                    break
                cx += w
        except Exception:
            pass
        bbox_idx = -1
        try:
            idx = int(nb.index(f"@{x},{y}"))
            if idx >= 0:
                bbox_idx = idx
                bbox = nb.bbox(idx)
                if bbox and len(bbox) == 4 and bbox[2] > 32:
                    return idx, bbox
        except Exception:
            pass
        if manual_box is not None and 0 <= y <= 48:
            return (manual_idx if manual_idx >= 0 else bbox_idx), manual_box
        if bbox_idx < 0 and manual_idx < 0:
            return -1, None
        return -1, None

    def _on_tab_click(self, event):
        nb = getattr(event, "widget", None)
        pane = self._pane_for_notebook(nb)
        if pane is None:
            return
        try:
            if nb.index(nb.select()) < 0:
                return
            idx, bbox = self._hit_test_tab(nb, event.x, event.y)
            if idx < 0:
                return
            if idx != nb.index(nb.select()):
                return

            font = tkfont.Font(family="Segoe UI", size=9)
            tab_x = 0
            for i in range(idx):
                ti = nb.tab(i, "text") or ""
                tab_x += max(24, font.measure(ti) + 20)

            cur_text = nb.tab(idx, "text") or ""
            tab_w = max(24, font.measure(cur_text) + 20)
            if bbox and len(bbox) == 4:
                bx, by, bw, bh = bbox
                if bw > 32 and abs(bw - tab_w) < max(tab_w, 64):
                    tab_x, tab_w = bx, bw
            if tab_w >= 32 and event.x >= tab_x + tab_w - 24:
                if pane is not self._active_pane:
                    self._make_pane_active(pane)
                    self._on_tab_changed()
                self.close_tab()
                return "break"
        except Exception:
            pass

    def _on_tab_double_click(self, event):
        nb = getattr(event, "widget", None)
        pane = self._pane_for_notebook(nb)
        if pane is None:
            return
        try:
            idx, bbox = self._hit_test_tab(nb, event.x, event.y)
            if idx < 0 or idx >= len(pane["tabs"]):
                return "break"
            if bbox and len(bbox) == 4:
                bx, by, bw, bh = bbox
                if bw > 32 and event.x >= bx + bw - 24:
                    return "break"
        except Exception:
            return
        self._make_pane_active(pane)
        try:
            nb.select(idx)
        except Exception:
            pass
        self._on_tab_changed()
        self._detach_tab_to_new_window(pane["tabs"][idx])
        return "break"

    def _update_tab_label(self, idx, pane=None):
        pane = pane or getattr(self, "_active_pane", None)
        if pane is None:
            return
        tabs = pane.get("tabs", [])
        nb = pane.get("notebook")
        if nb is None:
            return
        if 0 <= idx < len(tabs):
            tab = tabs[idx]
            name = os.path.basename(tab["filename"]) if tab["filename"] else "Untitled"
            mark = " *" if tab["modified"] else ""
            try:
                nb.tab(idx, text=f"{name}{mark}   ✕")
            except tk.TclError:
                pass
            btn = pane.get("plus_btn")
            if btn is not None:
                self.root.after_idle(lambda p=pane: self._update_tab_plus_button(p))
    def _get_context_menu_items(self):
        has_selection = bool(self.text.tag_ranges("sel"))
        if self.read_only_mode:
            return [
                ("Copy", "Ctrl+C", self._edit_cmd_copy, None, lambda: not has_selection),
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
            ("Copy", "Ctrl+C", self._edit_cmd_copy, None, lambda: not has_selection),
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
            ("Comment/Uncomment Block", "Ctrl+Shift+/", self.toggle_block_comment_lines, None, lambda: self.read_only_mode),
            None,
            ("Select All", "Ctrl+A", self.select_all),
            None,
            ("Add Cursor Above", "Ctrl+Alt+Up", self.add_cursor_above),
            ("Add Cursor Below", "Ctrl+Alt+Down", self.add_cursor_below),
            ("Add Next Occurrence", "Ctrl+D", self.add_next_occurrence),
            ("Clear Extra Cursors", "Esc", self.clear_extra_cursors, None, lambda: not self._mc_has_extras())
        ]
    def _show_context_menu(self, event):
        if event is not None and getattr(event, "widget", None) is not None:
            self._ensure_widget_pane_active(event.widget)
        if self.active_menu:
            self.active_menu.destroy()
            self.active_menu = None
            self.current_menu_btn = None
            self._highlight_btn(None)
        items = self._get_context_menu_items()
        self.active_menu = CustomMenu(self.root, items, dark=self.dark_on, x=event.x_root, y=event.y_root, owner=self)
        self.current_menu_btn = None
        return "break"
    def _language_capabilities(self):
        forced = getattr(self, "_forced_lexer_name", None) or ""
        try:
            return self.core.language_capabilities(getattr(self, "filename", "") or "", forced)
        except Exception:
            return {"highlight": False, "function_list": False, "autocomplete": False}
    def _get_menu_items(self, name):
        def has_sel():
            return bool(self.text.tag_ranges("sel"))
        def no_sel():
            return not bool(self.text.tag_ranges("sel"))
        if name == "File":
            return [
                ("New Tab", "Ctrl+N", self.new_file),
                ("New Window", "Ctrl+Shift+N", self.new_app_window),
                ("Open Tab in New Window", "", self.open_current_tab_in_new_window),
                ("Open...", "Ctrl+O", self.open_file),
                ("Open Recent...", "Ctrl+Shift+O", self.show_recent_files, None, lambda: not self._get_recent_files()),
                None,
                ("Save", "Ctrl+S", self.save_file, None, lambda: self.read_only_mode),
                ("Save All", "Ctrl+Alt+Shift+S", self.save_all),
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
                ("Copy", "Ctrl+C", self._edit_cmd_copy, None, no_sel),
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
                ("Add Cursor Above", "Ctrl+Alt+Up", self.add_cursor_above, None, lambda: self.read_only_mode),
                ("Add Cursor Below", "Ctrl+Alt+Down", self.add_cursor_below, None, lambda: self.read_only_mode),
                ("Add Next Occurrence", "Ctrl+D", self.add_next_occurrence, None, lambda: self.read_only_mode),
                ("Clear Extra Cursors", "Esc", self.clear_extra_cursors, None, lambda: not self._mc_has_extras()),
                None,
                ("Delete Line", "Ctrl+Shift+K", self.delete_current_line, None, lambda: self.read_only_mode),
                ("Copy Line", "Ctrl+Shift+C", self.copy_current_line),
                ("Duplicate Line", "Ctrl+Shift+D", self.duplicate_line, None, lambda: self.read_only_mode),
                ("Move Line Up", "Alt+Up", self.move_line_up, None, lambda: self.read_only_mode),
                ("Move Line Down", "Alt+Down", self.move_line_down, None, lambda: self.read_only_mode),
                ("Indent", "Tab", self.indent_lines, None, lambda: self.read_only_mode),
                ("Outdent", "Shift+Tab", self._remove_tab, None, lambda: self.read_only_mode),
                ("Comment/Uncomment Line", "Ctrl+/", self.toggle_comment_lines, None, lambda: self.read_only_mode or not detect_cpp(self.filename)),
                ("Comment/Uncomment Block", "Ctrl+Shift+/", self.toggle_block_comment_lines, None, lambda: self.read_only_mode),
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
                ("Import Theme...", "", self.import_theme_dialog),
                None,
                ("Compare Two Files...", "", self.show_file_compare),
                None,
                ("Set g++ executable path...", "", self.set_gpp_path),
                None,
                ("Compile Current File", "Ctrl+B", self.compile_cpp_file, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
                ("Run Compiled Program", "Ctrl+R", self.run_compiled_program, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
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
                ("Syntax Highlighting", "", self.toggle_syntax_highlight, lambda: self.syntax_enabled,
                 lambda: not self._language_capabilities().get("highlight", False)),
                ("Code Folding", "", self.toggle_folding, lambda: self.fold_enabled),
                ("Split Editor", "Ctrl+Alt+S", self.toggle_split_view, lambda: self._split_active),
                ("Synchronized Scrolling", "", self.toggle_sync_scroll, lambda: self.sync_scroll_enabled,
                 lambda: not self._split_active),
                ("Function List", "Ctrl+Shift+L", self.toggle_function_panel, lambda: self.function_panel_visible,
                 lambda: not self._language_capabilities().get("function_list", False)),
                ("Change Language...", "", self.change_language),
                ("Set Max Highlight Size...", "", self.set_max_highlight_size),
                ("Font...", "", self.choose_font),
                ("Auto Indent", "", self.toggle_auto_indent, lambda: self.auto_indent, lambda: self.read_only_mode or not detect_cpp(self.filename)),
                ("Autocomplete", "", self.toggle_autocomplete, lambda: self.autocomplete_enabled,
                 lambda: self.read_only_mode or not self._language_capabilities().get("autocomplete", False)),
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
                ("Zoom In  [{self.zoom_percent}%]", "Ctrl++", lambda: self.zoom(10)),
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
            self._highlight_code()
            self._update_status()
    def _all_tabs(self):
        panes = getattr(self, "_panes", None)
        if not panes:
            return list(getattr(self, "tabs", []))
        out = []
        for p in panes:
            out.extend(p.get("tabs", []))
        return out

    def _pane_visible_tabs(self):
        out = []
        panes = getattr(self, "_panes", None)
        if not panes:
            panes = [{"notebook": getattr(self, "notebook", None), "tabs": getattr(self, "tabs", [])}]
        for pane in panes:
            nb = pane.get("notebook")
            tabs = pane.get("tabs") or []
            if nb is None or not tabs:
                continue
            try:
                idx = nb.index(nb.select())
            except Exception:
                continue
            if 0 <= idx < len(tabs):
                out.append((pane, tabs[idx]))
        return out

    def _refresh_visible_gutters(self):
        for pane, tab in self._pane_visible_tabs():
            try:
                self._update_line_numbers(tab=tab, notebook=pane.get("notebook"), tabs=pane.get("tabs", []))
            except Exception:
                pass

    def _refresh_tab_scrollbars(self, tab):
        txt = tab.get("text") if tab is not None else None
        if txt is None:
            return
        try:
            vb = tab.get("vbar")
            hb = tab.get("hbar")
            y0, y1 = txt.yview()
            x0, x1 = txt.xview()
            if vb is not None:
                vb.set(y0, y1)
                if y0 <= 0.0 and y1 >= 1.0:
                    vb.grid_remove()
                else:
                    vb.grid()
            if hb is not None:
                hb.set(x0, x1)
                if self.wrap_on or (x0 <= 0.0 and x1 >= 1.0):
                    hb.grid_remove()
                else:
                    hb.grid()
        except tk.TclError:
            pass

    def _refresh_visible_scrollbars(self):
        for _pane, tab in self._pane_visible_tabs():
            self._refresh_tab_scrollbars(tab)

    def _run_in_tab_context(self, pane, tab, fn):
        attrs = (
            "_active_pane", "notebook", "tabs", "text", "line_numbers", "vbar", "hbar",
            "filename", "modified", "file_encoding", "file_encoding_display", "line_ending",
            "_current_language", "_forced_lexer_name", "_lexer_cache", "read_only_mode",
            "modified_lines", "_cached_total_chars",
        )
        saved = {}
        for a in attrs:
            if hasattr(self, a):
                saved[a] = getattr(self, a)
        try:
            self._active_pane = pane
            self.notebook = pane.get("notebook", self.notebook)
            self.tabs = pane.get("tabs", self.tabs)
            self.text = tab.get("text", self.text)
            self.line_numbers = tab.get("line_numbers")
            self.vbar = tab.get("vbar")
            self.hbar = tab.get("hbar")
            self.filename = tab.get("filename")
            self.modified = tab.get("modified", False)
            self.file_encoding = tab.get("encoding", "utf-8")
            self.file_encoding_display = tab.get("encoding_display", "UTF-8")
            self.line_ending = tab.get("line_ending", "LF")
            self._current_language = tab.get("current_language", "")
            self._forced_lexer_name = tab.get("forced_lexer_name")
            self._lexer_cache = tab.get("lexer_cache", {})
            self.read_only_mode = bool(tab.get("read_only", False))
            self.modified_lines = tab.get("modified_lines", set())
            self._cached_total_chars = tab.get("cached_total_chars", 0)
            fn()
        finally:
            for a, v in saved.items():
                setattr(self, a, v)

    def _highlight_all_visible_panes(self):
        orig_pane = getattr(self, "_active_pane", None)
        orig_tab = None
        try:
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                orig_tab = self.tabs[idx]
        except Exception:
            orig_tab = None
        for pane, tab in self._pane_visible_tabs():
            if pane is orig_pane and tab is orig_tab:
                try:
                    self._highlight_code()
                except Exception:
                    pass
            else:
                try:
                    self._run_in_tab_context(pane, tab, self._highlight_code)
                except Exception:
                    pass
        try:
            self._update_status()
        except Exception:
            pass
        self._refresh_visible_gutters()

    def _pane_for_notebook(self, nb):
        if nb is None:
            return None
        for p in getattr(self, "_panes", []):
            if p.get("notebook") is nb:
                return p
        return None

    def _pane_for_tab(self, tab):
        for p in getattr(self, "_panes", []):
            if tab in p.get("tabs", []):
                return p
        return None

    def _pane_for_widget(self, widget):
        if widget is None:
            return None
        for p in getattr(self, "_panes", []):
            for tab in p.get("tabs", []):
                if widget is tab.get("text") or widget is tab.get("line_numbers"):
                    return p
        return None

    def _make_pane_active(self, pane):
        if pane is None:
            return
        self._active_pane = pane
        self.notebook = pane["notebook"]
        self.tabs = pane["tabs"]

    def _ensure_widget_pane_active(self, widget):
        pane = self._pane_for_widget(widget)
        if pane is None:
            return
        tab = None
        for t in pane.get("tabs", []):
            if t.get("text") is widget or t.get("line_numbers") is widget:
                tab = t
                break
        if pane is self._active_pane:
            if tab is not None:
                try:
                    idx = pane["tabs"].index(tab)
                    nb = pane["notebook"]
                    if nb.index(nb.select()) != idx:
                        nb.select(tab["frame"])
                except Exception:
                    pass
            return
        self._make_pane_active(pane)
        if tab is not None:
            try:
                pane["notebook"].select(tab["frame"])
            except Exception:
                pass
        self._on_tab_changed()

    def _bind_notebook_events(self, nb):
        nb.bind("<<NotebookTabChanged>>", lambda e, n=nb: self._on_notebook_tab_changed_event(n))
        nb.bind("<Motion>", self._on_tab_motion)
        nb.bind("<Leave>", self._on_tab_leave)
        nb.bind("<Button-1>", self._on_tab_click)
        nb.bind("<Double-Button-1>", self._on_tab_double_click, add="+")
        pane = self._pane_for_notebook(nb)
        if pane is not None:
            self._ensure_tab_plus_button(pane)
            nb.bind("<Configure>", lambda e, p=pane: self._update_tab_plus_button(p), add="+")
            self.root.after(30, lambda p=pane: self._update_tab_plus_button(p))

    def _on_notebook_tab_changed_event(self, nb):
        pane = self._pane_for_notebook(nb)
        if pane is None:
            return
        if pane is not self._active_pane:
            self._make_pane_active(pane)
        self._on_tab_changed()

    def _capture_tab_payload(self, tab):
        if not isinstance(tab, dict):
            return None
        txt = tab.get("text")
        if txt is None:
            return None
        try:
            content = txt.get("1.0", "end-1c")
            cursor = txt.index(tk.INSERT)
            yv = txt.yview()
            scroll = float(yv[0]) if yv else 0.0
        except tk.TclError:
            return None
        return {
            "path": tab.get("filename"),
            "content": content,
            "cursor": cursor,
            "scroll": scroll,
            "modified": bool(tab.get("modified", False)),
            "forced_lexer": tab.get("forced_lexer_name"),
            "encoding": tab.get("encoding", "utf-8"),
            "encoding_display": tab.get("encoding_display", "UTF-8"),
            "line_ending": tab.get("line_ending", "LF"),
            "read_only": bool(tab.get("read_only", False)),
        }

    def _fill_tab_from_payload(self, tab, payload, select=True):
        txt = tab["text"]
        content = payload.get("content") or ""
        try:
            self._mc_clear(txt, refresh_status=False)
            txt.configure(undo=False)
            txt.delete("1.0", tk.END)
            if content:
                txt.insert("1.0", content)
        finally:
            try:
                txt.configure(undo=True)
                txt.edit_reset()
                txt.edit_modified(False)
            except tk.TclError:
                pass
        tab["filename"] = payload.get("path")
        if tab["filename"]:
            self._remember_current_file_signature(tab["filename"])
        tab["encoding"] = payload.get("encoding", "utf-8")
        tab["encoding_display"] = payload.get("encoding_display", "UTF-8")
        tab["line_ending"] = payload.get("line_ending", "LF")
        tab["forced_lexer_name"] = payload.get("forced_lexer")
        tab["read_only"] = bool(payload.get("read_only", False))
        tab["modified"] = bool(payload.get("modified", False))
        tab["cached_total_chars"] = len(content)
        tab["line_states"] = []
        tab["fold_starts"] = {}
        try:
            tab["folded_starts"].clear()
            tab["folded_marks"] = []
            txt.tag_remove("folded", "1.0", tk.END)
        except Exception:
            pass
        pane = self._pane_for_tab(tab)
        if pane is not None:
            try:
                idx = pane["tabs"].index(tab)
                self._update_tab_label(idx, pane)
            except Exception:
                pass
        if payload.get("path"):
            try:
                self._add_recent_file(payload["path"])
            except Exception:
                pass
        self._apply_whitespace_to_tab(tab)
        if select:
            try:
                self.notebook.select(tab["frame"])
            except tk.TclError:
                pass

    def _open_tab_from_payload(self, payload):
        if not isinstance(payload, dict):
            return None
        tab = None
        try:
            if len(self.tabs) == 1 and self.filename is None and not self.modified:
                cur = self.tabs[0]
                if cur["text"].get("1.0", "end-1c") == "":
                    tab = cur
        except Exception:
            tab = None
        if tab is None:
            tab = self.add_new_tab()
        self._fill_tab_from_payload(tab, payload)
        try:
            self.notebook.select(tab["frame"])
        except tk.TclError:
            pass
        self._on_tab_changed()
        self._apply_tab_restore_state(tab, cursor=payload.get("cursor"), scroll=payload.get("scroll"))
        self._highlight_code()
        return tab

    def open_current_tab_in_new_window(self, event=None):
        tab = None
        try:
            if self.tabs:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    tab = self.tabs[idx]
        except Exception:
            tab = None
        if tab is not None:
            self._detach_tab_to_new_window(tab)
        return "break"
    def _detach_tab_to_new_window(self, tab):
        payload = self._capture_tab_payload(tab)
        if payload is None:
            return
        if not self._spawn_new_window_with_tab(payload):
            ModernMessageBox(self.root, APP_NAME,
                             "Failed to open the tab in a new window.",
                             dark=self.dark_on)
            return
        pane = self._pane_for_tab(tab)
        if pane is None:
            return
        try:
            idx = pane["tabs"].index(tab)
        except ValueError:
            return
        self._make_pane_active(pane)
        is_right = len(self._panes) > 1 and pane is not self._panes[0]
        self._remove_tab_at(pane, idx, ensure_nonempty=not is_right)
        if len(self._panes) == 1 and self.tabs:
            try:
                sel = min(idx, len(self.tabs) - 1)
                self.notebook.select(sel)
            except Exception:
                pass
            self._on_tab_changed()

    def _spawn_new_window_with_tab(self, payload):
        master = getattr(self.root, "master", None)
        handler = getattr(master, "_new_editor_with_tab", None) if master is not None else None
        if not callable(handler):
            handler = getattr(self.root, "_new_editor_with_tab", None)
        if callable(handler):
            try:
                handler(payload)
                return True
            except Exception:
                pass
        try:
            win = tk.Toplevel(self.root)
            win.withdraw()
            app = Notepad(win, restore_session=False)
            spawned = getattr(self, "_spawned_windows", None)
            if spawned is None:
                spawned = []
                self._spawned_windows = spawned
            spawned.append(app)
            def on_close(w=win, a=app):
                a._app_running = False
                try:
                    a._cancel_pending_loads()
                except Exception:
                    pass
                for attr in ("_theme_check_id", "_recount_id", "_syntax_delay_id",
                             "_ws_rebuild_id", "_find_rebuild_id", "_file_watch_id"):
                    tid = getattr(a, attr, None)
                    if tid is not None:
                        try:
                            w.after_cancel(tid)
                        except Exception:
                            pass
                        setattr(a, attr, None)
                try:
                    a._clear_search_hit()
                except Exception:
                    pass
                try:
                    w.destroy()
                except Exception:
                    pass
                if a in spawned:
                    spawned.remove(a)
            win.protocol("WM_DELETE_WINDOW", on_close)
            win.deiconify()
            win.after(10, lambda p=payload: app._open_tab_from_payload(p))
            win.after(10, app.create_app_icon)
            win.after(10, lambda: set_win_title_theme(win, app.dark_on))
            return True
        except Exception:
            return False

    def _remove_tab_at(self, pane, idx, ensure_nonempty=True):
        tabs = pane.get("tabs", [])
        nb = pane.get("notebook")
        if nb is None or not (0 <= idx < len(tabs)):
            return
        tab = tabs.pop(idx)
        tid = tab.get("_chunk_after_id")
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
            tab["_chunk_after_id"] = None
        tab["_loading_async"] = False
        try:
            nb.forget(idx)
        except tk.TclError:
            pass
        try:
            frame = tab.get("frame")
            if frame is not None:
                frame.destroy()
        except Exception:
            pass
        if pane.get("plus_btn") is not None:
            self.root.after_idle(lambda p=pane: self._update_tab_plus_button(p))
        if not tabs:
            if len(self._panes) > 1 and pane is not self._panes[0]:
                self._collapse_split_view()
            elif ensure_nonempty:
                self._make_pane_active(pane)
                self.add_new_tab()
    def toggle_split_view(self, event=None):
        if self._split_active:
            return self._collapse_split_view(event)
        return self._split_editor(event)

    def _create_right_pane(self, add_blank=True, ratio=None):
        if self._split_active:
            return self._panes[-1]
        c = DARK if self.dark_on else LIGHT
        if ratio is None:
            ratio = getattr(self, "_split_ratio", 0.5)
        try:
            ratio = float(ratio)
        except (TypeError, ValueError):
            ratio = 0.5
        ratio = max(0.15, min(0.85, ratio))
        self._split_ratio = ratio
        right_nb = ttk.Notebook(self.editor_container)
        right_nb.grid(row=0, column=2, sticky="nsew")
        self.right_notebook = right_nb
        self.editor_splitter = Splitter(self.editor_container, orient="v", dark=self.dark_on,
                                        on_drag_start=self._on_split_drag_start,
                                        on_drag=self._on_split_drag,
                                        on_drag_end=self._on_split_drag_end, bg=c["bg"])
        self.editor_splitter.grid(row=0, column=1, sticky="ns")
        self.editor_splitter.bind("<Double-Button-1>", lambda e: self._reset_split_ratio())
        try:
            self.notebook.grid_configure(row=0, column=0, columnspan=1, sticky="nsew")
        except tk.TclError:
            pass
        w0 = max(1, int(round(ratio * 1000)))
        self.editor_container.columnconfigure(0, weight=w0, uniform="editorsplit")
        self.editor_container.columnconfigure(2, weight=max(1, 1000 - w0), uniform="editorsplit")
        right_tabs = []
        right_pane = {"notebook": right_nb, "tabs": right_tabs}
        self._panes.append(right_pane)
        self._split_active = True
        self._bind_notebook_events(right_nb)
        if add_blank:
            self._make_pane_active(right_pane)
            self.add_new_tab()
        return right_pane

    def _teardown_right_pane(self):
        if len(self._panes) < 2:
            return
        right_pane = self._panes[1]
        if getattr(self, "editor_splitter", None) is not None:
            try:
                self.editor_splitter.destroy()
            except Exception:
                pass
            self.editor_splitter = None
        try:
            right_pane["notebook"].destroy()
        except Exception:
            pass
        self.right_notebook = None
        self._panes = [self._panes[0]]
        self._split_active = False
        self._make_pane_active(self._panes[0])
        try:
            self.editor_container.columnconfigure(0, weight=1, uniform="")
            self.editor_container.columnconfigure(1, weight=0, uniform="")
            self.editor_container.columnconfigure(2, weight=0, uniform="")
            self.notebook.grid_configure(row=0, column=0, columnspan=3, sticky="nsew")
        except tk.TclError:
            pass

    def _split_editor(self, event=None):
        if self._split_active:
            return "break"
        src_tab = None
        try:
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                src_tab = self.tabs[idx]
        except Exception:
            src_tab = None
        payload = self._capture_tab_payload(src_tab) if src_tab is not None else None
        right_pane = self._create_right_pane(add_blank=False)
        self._make_pane_active(right_pane)
        if payload is not None:
            tab = self.add_new_tab()
            self._fill_tab_from_payload(tab, payload)
            try:
                self.notebook.select(tab["frame"])
            except tk.TclError:
                pass
            self._on_tab_changed()
            self._apply_tab_restore_state(tab, cursor=payload.get("cursor"), scroll=payload.get("scroll"))
            self._highlight_code()
        else:
            self.add_new_tab()
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"

    def _collapse_split_view(self, event=None):
        if not self._split_active or len(self._panes) < 2:
            return "break"
        left_pane = self._panes[0]
        right_pane = self._panes[1]
        right_tabs = list(right_pane.get("tabs", []))
        self._make_pane_active(left_pane)
        for rtab in right_tabs:
            payload = self._capture_tab_payload(rtab)
            if payload is not None:
                tab = self.add_new_tab()
                self._fill_tab_from_payload(tab, payload)
                try:
                    self.notebook.select(tab["frame"])
                except tk.TclError:
                    pass
                self._on_tab_changed()
                self._apply_tab_restore_state(tab, cursor=payload.get("cursor"), scroll=payload.get("scroll"))
        self._teardown_right_pane()
        if not self.tabs:
            self.add_new_tab()
        else:
            try:
                sel = len(self.tabs) - 1 if right_tabs else 0
                self.notebook.select(sel)
            except Exception:
                pass
            self._on_tab_changed()
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"

    def _reset_split_ratio(self, event=None):
        if not self._split_active:
            return "break"
        self._split_ratio = 0.5
        try:
            self.editor_container.columnconfigure(0, weight=500, uniform="editorsplit")
            self.editor_container.columnconfigure(2, weight=500, uniform="editorsplit")
            self.editor_container.update_idletasks()
            self._update_line_numbers()
        except tk.TclError:
            pass
        self._dump_and_save_cfg()
        return "break"

    def _on_split_drag_start(self, event):
        if not self._split_active or len(self._panes) < 2:
            return
        c = DARK if self.dark_on else LIGHT
        self._split_drag_blanks = []
        for pane in self._panes:
            nb = pane.get("notebook")
            if nb is None:
                continue
            try:
                blank = tk.Frame(nb, bg=c["bg"], bd=0, highlightthickness=0)
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._split_drag_blanks.append(blank)
            except tk.TclError:
                pass

    def _on_split_drag(self, event):
        if not self._split_active or len(self._panes) < 2:
            return
        try:
            x0 = self.editor_container.winfo_rootx()
            total_w = max(1, self.editor_container.winfo_width())
            pos = max(120, min(total_w - 120, event.x_root - x0))
            ratio = max(0.15, min(0.85, pos / float(total_w)))
            self._split_ratio = ratio
            w0 = max(1, int(round(ratio * 1000)))
            self.editor_container.columnconfigure(0, weight=w0, uniform="editorsplit")
            self.editor_container.columnconfigure(2, weight=max(1, 1000 - w0), uniform="editorsplit")
        except tk.TclError:
            pass

    def _on_split_drag_end(self, event):
        for b in getattr(self, "_split_drag_blanks", []):
            try:
                b.destroy()
            except Exception:
                pass
        self._split_drag_blanks = []
        try:
            self.editor_container.update_idletasks()
            if self.tabs:
                self._update_line_numbers()
                self._update_caret_line()
        except tk.TclError:
            pass
        self._dump_and_save_cfg()

    def _collect_session(self, active_index=None, active_pane=None):
        panes = getattr(self, "_panes", None)
        if not panes:
            panes = [{"notebook": getattr(self, "notebook", None),
                      "tabs": getattr(self, "tabs", [])}]
        if active_pane is None:
            try:
                active_pane = panes.index(self._active_pane)
            except Exception:
                active_pane = 0
        try:
            active_pane = max(0, min(len(panes) - 1, int(active_pane)))
        except (TypeError, ValueError):
            active_pane = 0
        try:
            if active_index is None:
                active_index = self.notebook.index(self.notebook.select())
        except tk.TclError:
            active_index = 0
        entries = []
        for pane_idx, pane in enumerate(panes):
            for tab in pane.get("tabs", []):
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
                    "pane": pane_idx,
                }
                if (not path) or modified:
                    if len(content) <= 1024 * 1024:
                        entry["content"] = content
                entries.append(entry)
        try:
            active_index = int(active_index)
        except (TypeError, ValueError):
            active_index = 0
        active_count = max(0, len(panes[active_pane].get("tabs", [])))
        if active_count > 0:
            active_index = max(0, min(active_index, active_count - 1))
        else:
            active_index = 0
        return {"active": active_index, "active_pane": active_pane,
                "split": len(panes) > 1, "tabs": entries}
    def _save_session(self, active_index=None, active_pane=None):
        try:
            self.cfg["session"] = self._collect_session(active_index, active_pane)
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
        if tab["filename"]:
            self._remember_current_file_signature(tab["filename"])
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
        split = False
        active_pane = 0
        restored_tabs = []
        if isinstance(sess, dict):
            entries = sess.get("tabs")
            active_idx = sess.get("active", 0)
            split = bool(sess.get("split", False))
            try:
                active_pane = int(sess.get("active_pane", 0))
            except (TypeError, ValueError):
                active_pane = 0
            if isinstance(entries, list):
                for entry in entries[:100]:
                    if not isinstance(entry, dict):
                        continue
                    try:
                        pane_idx = int(entry.get("pane", 0))
                    except (TypeError, ValueError):
                        pane_idx = 0
                    if pane_idx == 1 and split:
                        if not self._split_active:
                            self._create_right_pane(add_blank=False)
                        self._make_pane_active(self._panes[1])
                    else:
                        self._make_pane_active(self._panes[0])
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
        if self._split_active and len(self._panes) > 1 and not self._panes[1].get("tabs"):
            self._teardown_right_pane()
        if self._split_active and len(self._panes) > 1 and not self._panes[0].get("tabs"):
            self._make_pane_active(self._panes[0])
            self.add_new_tab()
        if restored > 0:
            try:
                if len(self._panes) > 1 and active_pane == 1 and self._panes[1].get("tabs"):
                    self._make_pane_active(self._panes[1])
                else:
                    self._make_pane_active(self._panes[0])
                ai = max(0, min(len(self.tabs) - 1, int(active_idx)))
                self.notebook.select(ai)
                self._on_tab_changed()
                active_tab = self.tabs[ai]
                self.root.after(40, lambda t=active_tab: self._apply_tab_restore_state(t))
            except Exception:
                pass
        elif not self.tabs:
            self._make_pane_active(self._panes[0])
            self.add_new_tab()
    def add_new_tab(self, filename=None):
        c = DARK if self.dark_on else LIGHT
        
        frame = tk.Frame(self.notebook, bg=c["bg"])
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        
        line_numbers = tk.Canvas(frame, width=40, highlightthickness=0, bd=0, bg=c["line_num_bg"])
        line_numbers.bind("<Button-1>", self._on_gutter_click)
        line_numbers.bind("<Button-3>", self._on_gutter_right_click)
        line_numbers.grid(row=0, column=0, sticky="ns")
        
        text = tk.Text(frame, undo=True, maxundo=-1, wrap="word" if self.wrap_on else "none", 
                       font=(self.font_family, self.font_size), padx=12, pady=8, insertwidth=2, 
                       relief="flat", borderwidth=0, highlightthickness=0,
                       bg=c["bg"], fg=c["fg"], insertbackground=c["insert"], 
                       selectbackground=c["select_bg"], selectforeground=c["select_fg"])
        text.grid(row=0, column=1, sticky="nsew")
        line_numbers.bind("<Button-1>", lambda e, t=text: self._ensure_widget_pane_active(t), add="+")
        
        vbar = ModernScrollbar(frame, orient=tk.VERTICAL, command=text.yview)
        vbar.grid(row=0, column=2, sticky="ns")
        hbar = ModernScrollbar(frame, orient=tk.HORIZONTAL, command=text.xview)
        hbar.grid(row=1, column=1, sticky="ew")
        def on_scroll_y(first, last):
            vbar.set(first, last)
            if getattr(self, "text", None) == text:
                self._update_line_numbers()
                self._update_caret_line()
            else:
                self._refresh_inactive_gutter(text)
            if getattr(text, "_mc_extra", None):
                self._mc_update_overlays(text)
            if float(first) <= 0.0 and float(last) >= 1.0:
                vbar.grid_remove()
            else:
                vbar.grid()
            self._sync_scroll_from_text(text, first, last, "y")

        def on_scroll_x(first, last):
            hbar.set(first, last)
            if getattr(text, "_mc_extra", None):
                self._mc_update_overlays(text)
            if self.wrap_on:
                hbar.grid_remove()
                return
            if float(first) <= 0.0 and float(last) >= 1.0:
                hbar.grid_remove()
            else:
                hbar.grid()
            self._sync_scroll_from_text(text, first, last, "x")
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
            "bookmarks": [],
        }
        self.tabs.append(tab_data)
        self._bind_text_events(text)
        
        if filename:
            self._do_open(filename, tab_data)
        else:
            self._on_tab_changed()
            
        self.apply_theme()
        pane_now = self._pane_for_notebook(self.notebook)
        if pane_now is not None:
            self.root.after_idle(lambda p=pane_now: self._update_tab_plus_button(p))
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
        self._apply_bookmark_tags(tab)
        self._update_caret_line()
        self._sync_scrollbars()
        self._highlight_code()
        self._apply_whitespace_to_tab(tab)
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.text = self.text
            self.find_dialog._rebuild_match_list()
        try:
            self._sync_other_pane_scroll(self._active_pane)
        except Exception:
            pass
        self._sync_language_dependent_panels()
    def close_tab(self, event=None):
        if self.macro_recorder.recording:
            self.stop_macro_record()
        if not self.tabs:
            return "break"
        idx = self.notebook.index(self.notebook.select())
        if idx < 0: return "break"
        self._on_tab_changed()
        if not self._confirm_discard():
            return "break"
        pane = self._active_pane
        is_right = len(self._panes) > 1 and pane is not self._panes[0]
        self._remove_tab_at(pane, idx, ensure_nonempty=not is_right)
        if len(self._panes) == 1 and self.tabs:
            try:
                sel = min(idx, len(self.tabs) - 1)
                self.notebook.select(sel)
            except Exception:
                pass
            self._on_tab_changed()
        return "break"
    def _bind_text_events(self, text):
        text.bind("<<Modified>>", self._on_text_modified)
        text.bind("<FocusIn>", lambda e, t=text: self._ensure_widget_pane_active(t), add="+")
        text.bind("<Button-1>", lambda e, t=text: self._ensure_widget_pane_active(t), add="+")
        text.bind("<KeyRelease>", self._update_status)
        text.bind("<ButtonRelease-1>", self._update_status)
        text.bind("<Configure>", self._on_text_configure)
        text.bind("<Control-MouseWheel>", self._on_wheel_zoom)
        text.bind("<Control-Button-4>", lambda e: self.zoom(10))
        text.bind("<Control-Button-5>", lambda e: self.zoom(-10))
        text.bind("<KeyRelease>", self._update_caret_line, add="+")
        text.bind("<ButtonRelease-1>", self._update_caret_line, add="+")
        text.bind("<Tab>", self._insert_tab)
        text.bind("<Shift-Tab>", self._remove_tab)
        text.bind("<Control-slash>", self.toggle_comment_lines)
        text.bind("<Control-Shift-slash>", self.toggle_block_comment_lines)
        text.bind("<Control-Shift-question>", self.toggle_block_comment_lines)
        text.bind("<Control-Shift-KP_Divide>", self.toggle_block_comment_lines)
        text.bind("<BackSpace>", self._auto_pair_backspace, add="+")
        text.bind("<Map>", lambda e: self._update_line_numbers())
        text.bind("<Return>", self._on_return_dispatch, add="+")
        text.bind("<Button-3>", self._show_context_menu)
        text.bind("<Control-Button-1>", self._mc_on_mouse_add, add="+")
        text.bind("<Alt-Button-1>", self._mc_on_mouse_add, add="+")
        text.bind("<Button-1>", self._mc_on_mouse_click, add="+")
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

        text.bind("<Key>", self._mc_on_key, add="+")
        text.bind("<Key>", self._auto_pair_char, add="+")
        text.bind("<Key>", self._on_fold_edit_key, add="+")
        text.bind("<BackSpace>", self._on_fold_edit_key, add="+")
        text.bind("<Delete>", self._on_fold_edit_key, add="+")
        text.bind("<Return>", self._on_fold_edit_key, add="+")
        text.bind("<KeyRelease>", self._ensure_cursor_visible_from_fold, add="+")
        text.bind("<ButtonRelease-1>", self._ensure_cursor_visible_from_fold, add="+")
        for seq, ev in (("<Control-v>", "<<Paste>>"), ("<Control-V>", "<<Paste>>"), ("<Control-x>", "<<Cut>>"), ("<Control-X>", "<<Cut>>"), ("<Control-c>", "<<Copy>>"), ("<Control-C>", "<<Copy>>"), ("<Control-z>", "<<Undo>>"), ("<Control-Z>", "<<Undo>>"), ("<Control-y>", "<<Redo>>"), ("<Control-Y>", "<<Redo>>")):
            text.bind(seq, self._guard_edit(ev))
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
        self.output_visible = False
        self._output_suspended = False
        try:
            self.output_frame.grid_remove()
            self.output_splitter.grid_remove()
        except tk.TclError:
            pass
    def _suspend_output_panel(self):
        if not getattr(self, "output_visible", False):
            return
        self._output_suspended = True
        try:
            self.output_frame.grid_remove()
            self.output_splitter.grid_remove()
        except tk.TclError:
            pass
    def _restore_output_panel(self):
        if not getattr(self, "output_visible", False):
            self._output_suspended = False
            return
        if not getattr(self, "_output_suspended", False):
            return
        self._output_suspended = False
        try:
            if not self.output_splitter.winfo_manager():
                self.output_splitter.grid()
            if not self.output_frame.winfo_manager():
                self.output_frame.grid()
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
        self._split_drag_blanks = []
        parents = [p["notebook"] for p in getattr(self, "_panes", []) if p.get("notebook") is not None]
        parents.append(self.output_frame)
        for parent in parents:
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
    def _build_function_panel(self):
        c = DARK if self.dark_on else LIGHT
        self.fn_splitter = Splitter(self.workspace_frame, orient="v", dark=self.dark_on,
                                    on_drag_start=self._on_fn_drag_start,
                                    on_drag=self._on_fn_drag,
                                    on_drag_end=self._on_fn_drag_end, bg=c["bg"])
        self.fn_splitter.bind("<Double-Button-1>", lambda e: self._reset_function_panel_width())
        self.fn_splitter.grid(row=0, column=1, sticky="ns")
        self.function_panel = tk.Frame(self.workspace_frame, bg=c["bg"], width=self._function_panel_width)
        self.function_panel.grid(row=0, column=2, sticky="nsew")
        self.function_panel.grid_propagate(False)
        self.function_panel.pack_propagate(False)
        self.fn_header = tk.Frame(self.function_panel, bg=c["bg"], height=30)
        self.fn_header.pack(fill="x", side="top")
        self.fn_header.pack_propagate(False)
        self.fn_title = tk.Label(self.fn_header, text="Function List", anchor="w",
                                 font=("Segoe UI", 9, "bold"), bg=c["bg"], fg=c["fg"])
        self.fn_title.pack(side="left", padx=(10, 4), pady=5)
        self.fn_close = tk.Label(self.fn_header, text="✕", font=("Segoe UI", 9), cursor="hand2",
                                 bg=c["bg"], fg=c["status_fg"])
        self.fn_close.pack(side="right", padx=(4, 8), pady=5)
        self.fn_close.bind("<Button-1>", lambda e: self.toggle_function_panel())
        self.fn_border = tk.Frame(self.function_panel, height=1, bg=c["border"])
        self.fn_border.pack(fill="x", side="top")
        self.fn_body = tk.Frame(self.function_panel, bg=c["bg"])
        self.fn_body.pack(fill="both", expand=True)
        self.fn_body.rowconfigure(0, weight=1)
        self.fn_body.columnconfigure(0, weight=1)
        self.fn_listbox = tk.Listbox(self.fn_body, activestyle="none", exportselection=False,
                                     relief="flat", bd=0, highlightthickness=0,
                                     font=("Segoe UI", 9), bg=c["bg"], fg=c["fg"],
                                     selectbackground=c["select_bg"], selectforeground=c["select_fg"])
        self.fn_listbox.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        self.fn_scroll = ModernScrollbar(self.fn_body, orient=tk.VERTICAL, command=self.fn_listbox.yview)
        self.fn_scroll.grid(row=0, column=1, sticky="ns", pady=4)
        self.fn_listbox.configure(yscrollcommand=self._on_fn_list_scroll)
        self.fn_listbox.bind("<ButtonRelease-1>", self._on_fn_click)
        self.fn_listbox.bind("<Return>", self._on_fn_activate)
        self.fn_listbox.bind("<MouseWheel>", self._on_fn_mousewheel)
        self.fn_listbox.bind("<Button-4>", lambda e: self._fn_scroll_units(-3))
        self.fn_listbox.bind("<Button-5>", lambda e: self._fn_scroll_units(3))
        self._apply_function_panel_theme(c)
        if self.function_panel_visible:
            self.fn_splitter.grid()
            self.function_panel.grid()
            self.function_panel.configure(width=self._function_panel_width)
        else:
            self.fn_splitter.grid_remove()
            self.function_panel.grid_remove()
    def _apply_function_panel_theme(self, c=None):
        if c is None:
            c = DARK if self.dark_on else LIGHT
        if getattr(self, "fn_splitter", None) is not None:
            try:
                self.fn_splitter.update_theme(self.dark_on, c["bg"])
            except tk.TclError:
                pass
        if getattr(self, "function_panel", None) is None:
            return
        try:
            for w in (self.function_panel, self.fn_header, self.fn_body):
                w.configure(bg=c["bg"])
            self.fn_title.configure(bg=c["bg"], fg=c["fg"])
            self.fn_border.configure(bg=c["border"])
            self.fn_close.configure(bg=c["bg"], fg=c["status_fg"])
            self.fn_listbox.configure(bg=c["bg"], fg=c["fg"],
                                      selectbackground=c["select_bg"], selectforeground=c["select_fg"])
            self.fn_scroll.update_theme(c["bg"], c["border"], c["active_bg"])
            if self.fn_listbox.size() == 1 and not self._fn_symbols:
                self.fn_listbox.itemconfigure(0, foreground=c["status_fg"])
        except tk.TclError:
            pass
    def _on_fn_list_scroll(self, first, last):
        try:
            self.fn_scroll.set(first, last)
            if float(first) <= 0.0 and float(last) >= 1.0:
                self.fn_scroll.grid_remove()
            else:
                self.fn_scroll.grid()
        except (tk.TclError, ValueError):
            pass
    def _update_fn_scrollbar(self):
        lb = getattr(self, "fn_listbox", None)
        if lb is None:
            return
        try:
            if not lb.winfo_exists():
                return
            self._on_fn_list_scroll(*lb.yview())
        except Exception:
            pass
    def _fn_scroll_units(self, steps):
        try:
            self.fn_listbox.yview_scroll(int(steps), "units")
        except tk.TclError:
            pass
        return "break"
    def _on_fn_mousewheel(self, event):
        d = int(getattr(event, "delta", 0) or 0)
        steps = -1 if d > 0 else 1
        if abs(d) >= 240:
            steps *= max(1, abs(d) // 120)
        self._fn_scroll_units(steps)
        return "break"
    def _schedule_function_list_refresh(self, delay=280):
        if not getattr(self, "function_panel_visible", False):
            return
        if getattr(self, "_function_panel_suspended", False):
            return
        if getattr(self, "fn_listbox", None) is None:
            return
        tid = getattr(self, "_fn_refresh_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
        try:
            self._fn_refresh_id = self.root.after(delay, self._refresh_function_list)
        except tk.TclError:
            self._fn_refresh_id = None
    def _show_function_panel_widgets(self):
        if getattr(self, "fn_splitter", None) is None or getattr(self, "function_panel", None) is None:
            return
        self._function_panel_suspended = False
        try:
            if not self.fn_splitter.winfo_manager():
                self.fn_splitter.grid()
            if not self.function_panel.winfo_manager():
                self.function_panel.grid()
            self.function_panel.configure(width=self._function_panel_width)
        except tk.TclError:
            pass
    def _suspend_function_panel(self):
        if getattr(self, "fn_splitter", None) is None or getattr(self, "function_panel", None) is None:
            return
        self._function_panel_suspended = True
        tid = getattr(self, "_fn_refresh_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
            self._fn_refresh_id = None
        try:
            self.fn_splitter.grid_remove()
            self.function_panel.grid_remove()
        except tk.TclError:
            pass
    def _compile_supported_current_file(self):
        fn = getattr(self, "filename", None)
        return bool(fn and detect_cpp(fn))
    def _sync_language_dependent_panels(self):
        caps = self._language_capabilities()
        if caps.get("function_list", False):
            if getattr(self, "function_panel_visible", False):
                self._show_function_panel_widgets()
                self._refresh_function_list()
            else:
                self._suspend_function_panel()
                self._function_panel_suspended = False
        else:
            self._suspend_function_panel()
        if self._compile_supported_current_file():
            self._restore_output_panel()
        else:
            self._suspend_output_panel()
    def _refresh_function_list(self, force=False):
        self._fn_refresh_id = None
        if not getattr(self, "function_panel_visible", False):
            return
        if getattr(self, "_function_panel_suspended", False):
            return
        if getattr(self, "fn_listbox", None) is None:
            return
        txt = getattr(self, "text", None)
        if txt is None:
            return
        try:
            content = txt.get("1.0", "end-1c")
        except tk.TclError:
            return
        tab = None
        try:
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                tab = self.tabs[idx]
        except Exception:
            tab = None
        same_tab = tab is not None and tab is getattr(self, "_fn_scanned_tab", None)
        try:
            prev_top = self.fn_listbox.yview()[0] if self.fn_listbox.size() else 0.0
        except Exception:
            prev_top = 0.0
        symbols = []
        empty_msg = "No functions or classes found"
        if len(content) > 8 * 1024 * 1024:
            empty_msg = "File too large for Function List"
        elif not self._language_capabilities().get("function_list", False):
            empty_msg = "Not supported for this language"
        else:
            try:
                symbols = self.core.scan_symbols(
                    content,
                    getattr(self, "filename", "") or "",
                    getattr(self, "_forced_lexer_name", None) or ""
                )
            except Exception:
                symbols = []
        self._fn_symbols = list(symbols)
        c = DARK if self.dark_on else LIGHT
        lb = self.fn_listbox
        try:
            lb.delete(0, tk.END)
            if not self._fn_symbols:
                lb.insert(tk.END, "  " + empty_msg)
                lb.itemconfigure(0, foreground=c["status_fg"])
                lb.selection_clear(0, tk.END)
            else:
                class_tags = {"class", "struct", "union", "enum", "interface", "trait", "record",
                              "object", "protocol", "extension", "actor", "impl", "module"}
                for sym in self._fn_symbols:
                    try:
                        depth = max(0, int(sym.get("depth", 0) or 0))
                    except (TypeError, ValueError):
                        depth = 0
                    kind = sym.get("kind", "function")
                    name = str(sym.get("name", ""))
                    detail = str(sym.get("detail", "") or "")
                    if kind == "class":
                        tag = detail if detail in class_tags else "class"
                        label = f"[{tag}] {name}"
                    else:
                        label = f"[func] {name}()"
                    lb.insert(tk.END, ("  " * depth) + label)
                target_top = prev_top if same_tab else 0.0
                lb.yview_moveto(max(0.0, min(1.0, target_top)))
        except tk.TclError:
            return
        self._fn_scanned_tab = tab
        try:
            self.root.after_idle(self._update_fn_scrollbar)
        except tk.TclError:
            pass
    def _on_fn_click(self, event):
        lb = self.fn_listbox
        if not self._fn_symbols:
            return "break"
        try:
            idx = int(lb.nearest(event.y))
        except Exception:
            return "break"
        if idx < 0 or idx >= len(self._fn_symbols):
            return "break"
        try:
            bbox = lb.bbox(idx)
        except Exception:
            bbox = None
        if bbox is not None and not (bbox[1] <= event.y <= bbox[1] + bbox[3]):
            return "break"
        try:
            lb.selection_clear(0, tk.END)
            lb.selection_set(idx)
            lb.activate(idx)
        except tk.TclError:
            pass
        self._fn_jump_to(idx)
        return "break"
    def _on_fn_activate(self, event=None):
        try:
            sel = self.fn_listbox.curselection()
        except tk.TclError:
            sel = ()
        if sel:
            self._fn_jump_to(int(sel[0]))
        return "break"
    def _fn_jump_to(self, idx):
        if not (0 <= idx < len(self._fn_symbols)):
            return
        sym = self._fn_symbols[idx]
        tab = None
        try:
            i = self.notebook.index(self.notebook.select())
            if 0 <= i < len(self.tabs):
                tab = self.tabs[i]
        except Exception:
            tab = None
        if tab is None:
            return
        txt = tab.get("text")
        if txt is None:
            return
        try:
            line = int(sym.get("line", 1))
        except (TypeError, ValueError):
            line = 1
        try:
            max_line = int(txt.index("end-1c").split(".")[0])
        except tk.TclError:
            return
        line = max(1, min(line, max_line))
        if self.fold_enabled:
            fold_starts = tab.get("fold_starts", {})
            expanded = False
            for sline in list(tab.get("folded_starts", set())):
                eline = fold_starts.get(sline)
                if eline is not None and sline < line <= eline:
                    self._expand_fold_at_line(tab, sline)
                    expanded = True
            if expanded:
                self._apply_fold_tags(tab)
        if self._mc_has_extras(txt):
            self._mc_clear(txt, refresh_status=False)
        try:
            txt.mark_set(tk.INSERT, f"{line}.0")
            txt.tag_remove("sel", "1.0", tk.END)
            self._scroll_text_to_line(txt, line, 2)
            txt.focus_set()
        except tk.TclError:
            return
        self._update_status()
        self._update_caret_line()
        self._update_line_numbers()
        self._sync_scrollbars()
    def _scroll_text_to_line(self, txt, line, context_lines=2):
        if txt is None:
            return
        try:
            txt.yview(f"{line}.0")
            if line > context_lines:
                txt.yview_scroll(-context_lines, "units")
        except tk.TclError:
            try:
                txt.see(f"{line}.0")
            except tk.TclError:
                pass
    def toggle_function_panel(self, event=None):
        if not self._language_capabilities().get("function_list", False):
            self._suspend_function_panel()
            return "break"
        visible = not getattr(self, "function_panel_visible", False)
        self.function_panel_visible = visible
        if visible:
            self._show_function_panel_widgets()
            self._refresh_function_list(force=True)
        else:
            self._suspend_function_panel()
            self._function_panel_suspended = False
        self.cfg["function_panel_visible"] = self.function_panel_visible
        self._dump_and_save_cfg()
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"
    def _on_fn_drag_start(self, event):
        self._fn_drag_start_x = event.x_root
        try:
            self._fn_drag_start_w = self.function_panel.winfo_width() or self._function_panel_width
        except tk.TclError:
            self._fn_drag_start_w = self._function_panel_width
        c = DARK if self.dark_on else LIGHT
        self._fn_drag_blanks = []
        parents = [p["notebook"] for p in getattr(self, "_panes", []) if p.get("notebook") is not None]
        if getattr(self, "function_panel", None) is not None:
            parents.append(self.function_panel)
        for parent in parents:
            try:
                blank = tk.Frame(parent, bg=c["bg"], bd=0, highlightthickness=0)
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._fn_drag_blanks.append(blank)
            except tk.TclError:
                pass
    def _on_fn_drag(self, event):
        dx = event.x_root - self._fn_drag_start_x
        new_w = self._fn_drag_start_w - dx
        try:
            ws_w = self.workspace_frame.winfo_width()
        except tk.TclError:
            ws_w = 920
        max_w = max(200, min(520, ws_w - 260))
        new_w = max(160, min(max_w, int(new_w)))
        if new_w != self._function_panel_width:
            self._function_panel_width = int(new_w)
            try:
                self.function_panel.configure(width=self._function_panel_width)
            except tk.TclError:
                pass
    def _on_fn_drag_end(self, event):
        for b in getattr(self, "_fn_drag_blanks", []):
            try:
                b.destroy()
            except Exception:
                pass
        self._fn_drag_blanks = []
        try:
            w = self.function_panel.winfo_width()
            if w > 1:
                self._function_panel_width = int(w)
        except tk.TclError:
            pass
        self.cfg["function_panel_width"] = self._function_panel_width
        self._dump_and_save_cfg()
        try:
            self.workspace_frame.update_idletasks()
            self._update_line_numbers()
        except tk.TclError:
            pass
        self._ac_close()
    def _reset_function_panel_width(self):
        self._function_panel_width = 250
        try:
            self.function_panel.configure(width=self._function_panel_width)
            self.workspace_frame.update_idletasks()
            self._update_line_numbers()
        except tk.TclError:
            pass
        self.cfg["function_panel_width"] = self._function_panel_width
        self._dump_and_save_cfg()
        return "break"
    def _show_output(self, msg):
        self.output_visible = True
        self._output_suspended = False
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
        if getattr(self, "editor_container", None) is not None:
            try:
                self.editor_container.configure(bg=c["bg"])
            except tk.TclError:
                pass
        if getattr(self, "editor_splitter", None) is not None:
            try:
                self.editor_splitter.update_theme(self.dark_on, c["bg"])
            except tk.TclError:
                pass
        if getattr(self, "workspace_frame", None) is not None:
            try:
                self.workspace_frame.configure(bg=c["bg"])
            except tk.TclError:
                pass
        self._apply_function_panel_theme(c)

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
        for pane in getattr(self, "_panes", []):
            if pane.get("plus_btn") is not None:
                self._update_tab_plus_button(pane)
        self.status_bar.configure(bg=c["status_bg"])
        self.status_left.configure(bg=c["status_bg"], fg=c["status_fg"])
        self.status_right.configure(bg=c["status_bg"], fg=c["status_fg"])
        for tab in self._all_tabs():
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
            cover = getattr(t, "_pad_cover", None)
            if cover is not None:
                try:
                    cover.configure(bg=c["bg"])
                except tk.TclError:
                    pass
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
            t.tag_configure("mc_sel", background=c["select_bg"], foreground=c["select_fg"])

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
            try: t.tag_raise("word_highlight")
            except tk.TclError: pass
            for tag_name in ("search_hit_under", "search_hit_current"):
                try: t.tag_raise(tag_name)
                except tk.TclError: pass
            try: t.tag_raise("bracket_match")
            except tk.TclError: pass
            try: t.tag_raise("sel")
            except tk.TclError: pass
            try: t.tag_raise("mc_sel")
            except tk.TclError: pass
            try: self._mc_update_overlays(t)
            except Exception: pass
            try:
                self._apply_bookmark_tags(tab)
            except Exception:
                pass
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
        if self._all_tabs():
            self._refresh_visible_gutters()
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
    def _mc_ensure(self, text=None):
        t = text or getattr(self, "text", None)
        if t is None:
            return None
        if not hasattr(t, "_mc_extra"):
            t._mc_extra = []
            t._mc_mark_seq = 0
        return t

    def _mc_has_extras(self, text=None):
        t = text or getattr(self, "text", None)
        return bool(getattr(t, "_mc_extra", None))

    def _mc_norm(self, t, a, b):
        try:
            if t.compare(a, ">", b):
                return b, a
        except tk.TclError:
            pass
        return a, b

    def _mc_parse_idx(self, idx):
        try:
            parts = str(idx).split(".")
            return int(parts[0]), int(parts[1])
        except Exception:
            return 1, 0

    def _mc_collect_cursors(self, t=None):
        t = self._mc_ensure(t)
        if t is None:
            return [(1, 0, 1, 0)]
        try:
            ins = t.index(tk.INSERT)
        except tk.TclError:
            return [(1, 0, 1, 0)]
        try:
            sel = t.tag_ranges("sel")
        except tk.TclError:
            sel = ()
        if sel:
            try:
                s = t.index(sel[0])
                e = t.index(sel[1])
                s, e = self._mc_norm(t, s, e)
            except tk.TclError:
                s = e = ins
            if s == e:
                anchor = active = ins
            elif ins == s:
                anchor, active = e, s
            elif ins == e:
                anchor, active = s, e
            else:
                anchor, active = s, ins
        else:
            anchor = active = ins
        al, ac = self._mc_parse_idx(anchor)
        bl, bc = self._mc_parse_idx(active)
        out = [(al, ac, bl, bc)]
        for c in list(getattr(t, "_mc_extra", []) or []):
            try:
                a = t.index(c["a"])
                b = t.index(c["b"])
            except tk.TclError:
                continue
            la, ca = self._mc_parse_idx(a)
            lb, cb = self._mc_parse_idx(b)
            out.append((la, ca, lb, cb))
        return out

    def _mc_all_cursors(self, t=None):
        t = self._mc_ensure(t)
        if t is None:
            return []
        lc = self._mc_collect_cursors(t)
        refs = [None] + list(getattr(t, "_mc_extra", []) or [])
        out = []
        for i, (al, ac, bl, bc) in enumerate(lc):
            a_idx = f"{al}.{ac}"
            b_idx = f"{bl}.{bc}"
            s, e = (a_idx, b_idx) if (al, ac) <= (bl, bc) else (b_idx, a_idx)
            out.append({
                "kind": "primary" if i == 0 else "extra",
                "ref": refs[i] if i < len(refs) else None,
                "s": s, "e": e, "insert": b_idx, "anchor": a_idx,
            })
        return out

    def _mc_remove_entry(self, t, entry):
        for key in ("a", "b"):
            m = entry.get(key)
            if m:
                try:
                    t.mark_unset(m)
                except tk.TclError:
                    pass
        frame = entry.get("frame")
        if frame is not None:
            try:
                frame.destroy()
            except tk.TclError:
                pass

    def _mc_clear(self, text=None, refresh_status=True):
        t = text or getattr(self, "text", None)
        if t is None:
            return
        for c in list(getattr(t, "_mc_extra", []) or []):
            self._mc_remove_entry(t, c)
        try:
            t._mc_extra = []
        except Exception:
            pass
        try:
            t.tag_remove("mc_sel", "1.0", tk.END)
        except tk.TclError:
            pass
        if refresh_status:
            try:
                if t is getattr(self, "text", None):
                    self._update_status()
            except Exception:
                pass

    def _mc_new_entry(self, t):
        seq = getattr(t, "_mc_mark_seq", 0)
        t._mc_mark_seq = seq + 1
        ma = f"_mc_{seq}_a"
        mb = f"_mc_{seq}_b"
        t.mark_set(ma, "1.0")
        t.mark_set(mb, "1.0")
        t.mark_gravity(ma, tk.RIGHT)
        t.mark_gravity(mb, tk.RIGHT)
        return {"a": ma, "b": mb, "frame": None}

    def _mc_sync_cursors(self, t, cursors):
        if not cursors:
            return
        al, ac, bl, bc = cursors[0]
        a_idx = f"{int(al)}.{int(ac)}"
        b_idx = f"{int(bl)}.{int(bc)}"
        try:
            t.tag_remove("sel", "1.0", tk.END)
            if a_idx != b_idx:
                sa, sb = self._mc_norm(t, a_idx, b_idx)
                if sa != sb:
                    t.tag_add("sel", sa, sb)
            t.mark_set(tk.INSERT, b_idx)
        except tk.TclError:
            pass
        entries = list(getattr(t, "_mc_extra", []) or [])
        need = len(cursors) - 1
        new_entries = []
        for i in range(need):
            data = cursors[i + 1]
            xa = f"{int(data[0])}.{int(data[1])}"
            xb = f"{int(data[2])}.{int(data[3])}"
            entry = None
            if i < len(entries):
                candidate = entries[i]
                try:
                    t.mark_set(candidate["a"], xa)
                    t.mark_set(candidate["b"], xb)
                    t.mark_gravity(candidate["a"], tk.RIGHT)
                    t.mark_gravity(candidate["b"], tk.RIGHT)
                    entry = candidate
                except tk.TclError:
                    self._mc_remove_entry(t, candidate)
            if entry is None:
                try:
                    entry = self._mc_new_entry(t)
                    t.mark_set(entry["a"], xa)
                    t.mark_set(entry["b"], xb)
                    t.mark_gravity(entry["a"], tk.RIGHT)
                    t.mark_gravity(entry["b"], tk.RIGHT)
                except tk.TclError:
                    continue
            new_entries.append(entry)
        for entry in entries[need:]:
            self._mc_remove_entry(t, entry)
        t._mc_extra = new_entries
        self._mc_update_overlays(t)

    def _mc_on_cursor_frame_click(self, event=None):
        if event is not None:
            w = getattr(event, "widget", None)
            if w is not None:
                try:
                    w.master.focus_set()
                except Exception:
                    pass
        return "break"

    def _mc_update_overlays(self, text=None):
        t = text or getattr(self, "text", None)
        if t is None:
            return
        extras = getattr(t, "_mc_extra", None)
        if not extras:
            try:
                t.tag_remove("mc_sel", "1.0", tk.END)
            except tk.TclError:
                pass
            return
        try:
            c = DARK if self.dark_on else LIGHT
            color = c.get("insert", c.get("fg", "#000000"))
            t.tag_configure("mc_sel", background=c["select_bg"], foreground=c["select_fg"])
            t.tag_remove("mc_sel", "1.0", tk.END)
        except tk.TclError:
            return
        for entry in list(extras):
            try:
                a = t.index(entry["a"])
                b = t.index(entry["b"])
            except tk.TclError:
                continue
            s, e = self._mc_norm(t, a, b)
            if s != e:
                try:
                    t.tag_add("mc_sel", s, e)
                except tk.TclError:
                    pass
            frame = entry.get("frame")
            if frame is None:
                try:
                    frame = tk.Frame(t, width=2, bd=0, highlightthickness=0, bg=color)
                    frame.bind("<Button-1>", self._mc_on_cursor_frame_click)
                    entry["frame"] = frame
                except tk.TclError:
                    continue
            try:
                frame.configure(bg=color, width=2, height=1)
            except tk.TclError:
                continue
            bbox = None
            try:
                bbox = t.bbox(b)
            except tk.TclError:
                bbox = None
            if bbox is None:
                try:
                    if t.compare(b, ">", "1.0"):
                        prev = t.index(f"{b}-1c")
                        pb = t.bbox(prev)
                        if pb is not None:
                            try:
                                f = tkfont.Font(font=t.cget("font"))
                                w = f.measure(t.get(prev, b))
                            except Exception:
                                w = pb[2]
                            bbox = (pb[0] + w, pb[1], 2, pb[3])
                except tk.TclError:
                    bbox = None
            if bbox is None:
                try:
                    frame.place_forget()
                except tk.TclError:
                    pass
                continue
            x, y, w, h = bbox
            try:
                frame.place(x=int(x), y=int(y), width=2,
                            height=max(1, int(h)), bordermode="ignore")
                frame.lift()
            except tk.TclError:
                pass
        try:
            t.tag_raise("mc_sel")
        except tk.TclError:
            pass

    def _mc_apply_ops(self, t, ops):
        if not ops or self.read_only_mode:
            return "break"
        prepared = []
        for op in ops:
            try:
                sl, sc = int(op["sl"]), int(op["sc"])
                el, ec = int(op["el"]), int(op["ec"])
                prepared.append((sl, sc, el, ec, f"{sl}.{sc}", f"{el}.{ec}", op))
            except Exception:
                continue
        if not prepared:
            return "break"
        prepared.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
        was_auto = self._mc_begin_ops(t)
        try:
            try:
                t.tag_remove("sel", "1.0", tk.END)
            except tk.TclError:
                pass
            try:
                t.tag_remove("mc_sel", "1.0", tk.END)
            except tk.TclError:
                pass
            for sl, sc, el, ec, s_idx, e_idx, op in prepared:
                try:
                    if t.compare(s_idx, "!=", e_idx):
                        t.delete(s_idx, e_idx)
                    txt = op.get("text", "")
                    if txt:
                        t.insert(s_idx, txt)
                except tk.TclError:
                    continue
        finally:
            self._mc_end_ops(t, was_auto)
        return "break"

    def _mc_begin_ops(self, t):
        was_auto = False
        try:
            was_auto = bool(t.cget("autoseparators"))
            if was_auto:
                t.configure(autoseparators=False)
        except tk.TclError:
            pass
        try:
            t.edit_separator()
        except tk.TclError:
            pass
        return was_auto

    def _mc_end_ops(self, t, was_auto):
        try:
            t.edit_separator()
        except tk.TclError:
            pass
        try:
            if was_auto:
                t.configure(autoseparators=True)
        except tk.TclError:
            pass

    def _mc_page_lines(self, t):
        try:
            f = tkfont.Font(font=t.cget("font"))
            lh = max(1, f.metrics("linespace"))
            return max(1, (t.winfo_height() - 8) // lh - 1)
        except Exception:
            return 20

    def _mc_run(self, cmd, arg="", flags=0, page_lines=None, see=False, clipboard=False):
        t = self._mc_ensure(self.text)
        if t is None:
            return {"ok": 0, "handled": 0}
        core = self.core
        try:
            text = t.get("1.0", "end-1c")
        except tk.TclError:
            return {"ok": 0, "handled": 0}
        cursors = self._mc_collect_cursors(t)
        auto_cpp = bool(getattr(self, "auto_indent", False) and
                        detect_cpp(getattr(self, "filename", "")))
        if page_lines is None:
            page_lines = self._mc_page_lines(t) if (cmd == "move" and arg in ("Prior", "Next")) else 20
        try:
            res = core.mc_exec(
                text, cursors, cmd, arg,
                indent_size=getattr(self, "indent_size", 4),
                auto_cpp=auto_cpp, page_lines=page_lines, flags=flags,
            )
        except Exception:
            res = {"ok": 0, "handled": 0}
        if not res or not res.get("ok"):
            return res or {"ok": 0, "handled": 0}
        if clipboard and res.get("has_clipboard"):
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(res.get("clipboard", ""))
            except tk.TclError:
                pass
        ops = res.get("ops") or []
        if ops and not self.read_only_mode:
            self._mc_apply_ops(t, ops)
        if res.get("handled"):
            fc = res.get("cursors") or []
            if fc:
                self._mc_sync_cursors(t, fc)
            if see:
                try:
                    if cmd == "add_next" and len(fc) > 1:
                        last = fc[-1]
                        target = f"{int(last[2])}.{int(last[3])}"
                    else:
                        target = t.index(tk.INSERT)
                    t.see(target)
                except tk.TclError:
                    pass
            try:
                self._update_status()
                self._update_caret_line()
                self._update_line_numbers()
            except Exception:
                pass
            try:
                self._macro_record_cursor_state()
            except Exception:
                pass
        return res

    def _mc_add_cursor_at(self, index, select_to=None, see=True):
        if self.read_only_mode:
            return False
        t = self._mc_ensure(self.text)
        if t is None:
            return False
        try:
            idx = t.index(index)
        except tk.TclError:
            return False
        line, col = self._mc_parse_idx(idx)
        before = len(self._mc_collect_cursors(t))
        res = self._mc_run("add_at", arg=f"{line},{col}", see=False)
        if not res or not res.get("ok"):
            return False
        fc = res.get("cursors") or []
        if len(fc) <= before:
            return False
        if see:
            try:
                if t.bbox(idx) is None:
                    t.see(idx)
            except tk.TclError:
                pass
        return True

    def _mc_on_mouse_add(self, event=None):
        if event is None:
            return "break"
        t = getattr(event, "widget", None) or self.text
        try:
            self._ensure_widget_pane_active(t)
        except Exception:
            pass
        t = self.text
        if self.read_only_mode:
            return "break"
        self._ac_close()
        try:
            idx = t.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return "break"
        self._mc_add_cursor_at(idx)
        try:
            t.focus_set()
        except tk.TclError:
            pass
        return "break"

    def _mc_on_mouse_click(self, event=None):
        t = getattr(event, "widget", None) if event is not None else None
        t = t or getattr(self, "text", None)
        if t is not None and self._mc_has_extras(t):
            self._mc_clear(t)
        return None

    def _mc_expand_folds_for_cursors(self):
        if not getattr(self, "fold_enabled", False):
            return
        try:
            idx, tab = self._active_tab_for_folds()
        except Exception:
            return
        if not tab or not tab.get("folded_starts"):
            return
        lines = set()
        t = self.text
        try:
            lines.add(self._mc_parse_idx(t.index(tk.INSERT))[0])
            sel = t.tag_ranges("sel")
            if sel:
                for sidx in (sel[0], sel[1]):
                    lines.add(self._mc_parse_idx(t.index(sidx))[0])
        except tk.TclError:
            pass
        for c in list(getattr(t, "_mc_extra", []) or []):
            for key in ("a", "b"):
                try:
                    lines.add(self._mc_parse_idx(t.index(c[key]))[0])
                except tk.TclError:
                    pass
        if not lines:
            return
        changed = False
        fold_starts = tab.get("fold_starts", {})
        for sline in list(tab.get("folded_starts", set())):
            eline = fold_starts.get(sline)
            if eline is None:
                continue
            for ln in lines:
                if sline <= ln <= eline:
                    self._expand_fold_at_line(tab, sline)
                    changed = True
                    break
        if changed:
            self._apply_fold_tags(tab)
            self._update_line_numbers()
            self._sync_scrollbars()

    def _mc_insert_char(self, ch):
        if self.read_only_mode or not ch:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        self._mc_expand_folds_for_cursors()
        self._mc_run("insert", arg=ch, see=True)
        return "break"

    def _mc_backspace(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        self._mc_expand_folds_for_cursors()
        self._mc_run("backspace", see=True)
        return "break"

    def _mc_delete(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        self._mc_expand_folds_for_cursors()
        self._mc_run("delete", see=True)
        return "break"

    def _mc_enter(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        self._mc_expand_folds_for_cursors()
        self._mc_run("enter", see=True)
        return "break"

    def _mc_tab(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        self._mc_expand_folds_for_cursors()
        self._mc_run("tab", see=True)
        return "break"

    def _mc_dedent(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._mc_expand_folds_for_cursors()
        self._mc_run("dedent", see=True)
        return "break"

    def _mc_paste(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._ac_close()
        try:
            data = self.root.clipboard_get()
        except Exception:
            return "break"
        if not data:
            return "break"
        data = data.replace("\r\n", "\n").replace("\r", "\n")
        self._mc_expand_folds_for_cursors()
        self._mc_run("paste", arg=data, see=True)
        return "break"

    def _mc_copy(self, event=None):
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._mc_run("copy", clipboard=True)
        return "break"

    def _mc_cut(self, event=None):
        if self.read_only_mode:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        self._mc_run("cut", clipboard=True, see=True)
        return "break"

    def _mc_move_all(self, event=None):
        if event is None:
            return "break"
        t = self.text
        if not self._mc_has_extras(t):
            return None
        ks = getattr(event, "keysym", "") or ""
        state = int(getattr(event, "state", 0) or 0)
        flags = 0
        if state & 0x0001:
            flags |= 1
        if state & 0x0004:
            flags |= 2
        page = self._mc_page_lines(t) if ks in ("Prior", "Next") else 20
        self._mc_run("move", arg=ks, flags=flags, page_lines=page, see=True)
        return "break"

    def _mc_on_key(self, event=None):
        if event is None:
            return None
        if self.read_only_mode:
            return None
        t = getattr(event, "widget", None)
        if t is not None and t is not self.text:
            return None
        if not self._mc_has_extras(self.text):
            return None
        ks = getattr(event, "keysym", "") or ""
        if ks in ("Shift_L", "Shift_R", "Control_L", "Control_R",
                  "Alt_L", "Alt_R", "Caps_Lock", "Num_Lock"):
            return None
        state = int(getattr(event, "state", 0) or 0)
        ctrl = bool(state & 0x0004)
        alt_mask = 0x20000 if sys.platform.startswith("win") else 0x0008
        alt = bool(state & alt_mask)
        if ks in ("Left", "Right", "Up", "Down", "Home", "End", "Prior", "Next"):
            if ctrl and alt:
                return "break"
            return self._mc_move_all(event)
        if ctrl or alt:
            return "break"
        ch = getattr(event, "char", "") or ""
        if ch and (ord(ch) >= 32 or ch == "\t") and ch not in ("\x7f",):
            return self._mc_insert_char(ch)
        if ks == "BackSpace":
            return self._mc_backspace(event)
        if ks == "Delete":
            return self._mc_delete(event)
        if ks in ("Return", "KP_Enter"):
            return self._mc_enter(event)
        if ks == "Tab":
            return self._mc_tab(event)
        if ks == "ISO_Left_Tab":
            return self._mc_dedent(event)
        if ks == "Escape":
            return self._mc_escape(event)
        return None

    def _mc_escape(self, event=None):
        if self._mc_has_extras(self.text):
            self._mc_clear(self.text)
            return "break"
        return None

    def add_cursor_above(self, event=None):
        if self.read_only_mode:
            return "break"
        self._ac_close()
        before = len(self._mc_collect_cursors(self.text))
        res = self._mc_run("add_above", see=False)
        if res and res.get("ok") and len(res.get("cursors") or []) > before:
            try:
                fc = res["cursors"]
                last = fc[-1]
                idx = f"{int(last[2])}.{int(last[3])}"
                if self.text.bbox(idx) is None:
                    self.text.see(idx)
            except Exception:
                pass
        return "break"

    def add_cursor_below(self, event=None):
        if self.read_only_mode:
            return "break"
        self._ac_close()
        before = len(self._mc_collect_cursors(self.text))
        res = self._mc_run("add_below", see=False)
        if res and res.get("ok") and len(res.get("cursors") or []) > before:
            try:
                fc = res["cursors"]
                last = fc[-1]
                idx = f"{int(last[2])}.{int(last[3])}"
                if self.text.bbox(idx) is None:
                    self.text.see(idx)
            except Exception:
                pass
        return "break"

    def add_next_occurrence(self, event=None):
        if self.read_only_mode:
            return "break"
        self._ac_close()
        before = len(self._mc_collect_cursors(self.text))
        res = self._mc_run("add_next", see=True)
        if res and res.get("ok") and res.get("handled"):
            if len(res.get("cursors") or []) > before:
                pass
            try:
                self._update_word_highlight()
            except Exception:
                pass
        return "break"

    def clear_extra_cursors(self, event=None):
        t = getattr(self, "text", None)
        if t is not None and self._mc_has_extras(t):
            self._mc_clear(t)
            return "break"
        return None

    def _expand_folds_for_edit(self):
        if not getattr(self, "fold_enabled", False):
            return
        if self.text.tag_ranges("sel"):
            self._reveal_folds_for_selection()
            try:
                s_line, e_line = self._get_selection_or_cursor_lines()
                self._expand_folds_for_lines(s_line, e_line, include_start=True)
            except Exception:
                pass
        else:
            try:
                cur_line = int(self.text.index(tk.INSERT).split(".")[0])
            except tk.TclError:
                cur_line = 1
            self._expand_folds_for_lines(cur_line, cur_line)
        self._mc_expand_folds_for_cursors()

    def _auto_pair_char(self, event):
        if self._mc_has_extras():
            return self._mc_insert_char(getattr(event, "char", ""))
        if self.read_only_mode: return "break"
        char = event.char
        if char not in PAIR_MAP: return
        self._expand_folds_for_edit()
        self._mc_run("insert", arg=char, see=True)
        return "break"
    def _auto_pair_backspace(self, event):
        if self._mc_has_extras():
            return self._mc_backspace(event)
        if self.read_only_mode: return "break"
        pos = self.text.index(tk.INSERT)
        left_pos = pos + "-1c"
        try:
            left_ch = self.text.get(left_pos, pos)
            right_ch = self.text.get(pos, pos + "+1c")
        except tk.TclError:
            return
        if PAIR_MAP.get(left_ch) == right_ch:
            self._expand_folds_for_edit()
            self._mc_run("backspace", see=True)
            return "break"
    def _insert_tab(self, event=None):
        if self._ac_accept_if_open():
            return "break"
        if self._mc_has_extras():
            return self._mc_tab(event)
        if self.read_only_mode: return "break"
        self._ac_close()
        self._expand_folds_for_edit()
        self._mc_run("tab", see=True)
        return "break"
    def _on_return_dispatch(self, event=None):
        if self._mc_has_extras():
            self._ac_close()
            return self._mc_enter(event)
        if self._ac_accept_if_open():
            return "break"
        return self.on_return_key(event)
    def _get_ac_popup(self):
        if self._ac_popup is not None:
            try:
                if self._ac_popup.winfo_exists():
                    return self._ac_popup
            except tk.TclError:
                pass
        self._ac_popup = AutocompletePopup(
            self.root, dark=self.dark_on, font_family=self.font_family,
            font_size=AUTOCOMPLETE_FONT_SIZE, on_pick=self._ac_accept_word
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
        if not getattr(self, "autocomplete_enabled", True):
            self._ac_close()
            return
        if self._mc_has_extras():
            self._ac_close()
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
        if not getattr(self, "autocomplete_enabled", True):
            self._ac_close()
            return
        if self._mc_has_extras():
            self._ac_close()
            return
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
            if isinstance(cnt, (tuple, list)):
                cursor_pos = int(cnt[0]) if cnt else 0
            elif cnt is None:
                cursor_pos = 0
            else:
                cursor_pos = int(cnt)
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
                or popup.font_size != AUTOCOMPLETE_FONT_SIZE):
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
        if self._mc_has_extras() and event is not None:
            return self._mc_move_all(event)
        return None
    def _on_ac_escape(self, event=None):
        popup = getattr(self, "_ac_popup", None)
        if popup is not None and popup.is_visible():
            self._ac_close()
            return "break"
        if self._mc_has_extras():
            self._mc_clear(self.text)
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
        self._expand_folds_for_edit()
        self._mc_run("indent", see=True)
        return "break"
    def _remove_tab(self, event=None):
        if self.read_only_mode: return "break"
        self._expand_folds_for_edit()
        self._mc_run("dedent", see=True)
        return "break"
    def _guard_edit(self, virtual_event):
        def handler(event=None):
            if virtual_event == "<<Copy>>":
                if self._mc_has_extras():
                    return self._mc_copy(event) or "break"
                self.text.event_generate("<<Copy>>")
                return "break"
            if self.read_only_mode: return "break"
            if self._mc_has_extras():
                if virtual_event == "<<Cut>>":
                    return self._mc_cut(event) or "break"
                if virtual_event == "<<Paste>>":
                    return self._mc_paste(event) or "break"
                if virtual_event in ("<<Undo>>", "<<Redo>>"):
                    self._mc_clear()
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
            "<Control-Alt-Shift-S>": self.save_all,
            "<Control-Alt-Shift-s>": self.save_all,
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
            "<F2>": lambda e=None: self._goto_relative_bookmark(1, e),
            "<Shift-F2>": lambda e=None: self._goto_relative_bookmark(-1, e),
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
            "<Control-Alt-s>": self.toggle_split_view,
            "<Control-Alt-S>": self.toggle_split_view,
            "<Control-Shift-L>": self.toggle_function_panel,
            "<Control-Shift-l>": self.toggle_function_panel,
            "<Control-Alt-Up>": self.add_cursor_above,
            "<Control-Alt-Down>": self.add_cursor_below,
            "<Control-d>": self.add_next_occurrence,
            "<Control-D>": self.add_next_occurrence,
        }
        for seq, handler in bindings.items():
            self.root.bind(seq, handler)
        self._shortcut_bindings = dict(bindings)
        self._disable_tk_emacs_bindings()
        self._bind_notebook_events(self.notebook)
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

    def _ensure_cursor_visible_after_fold(self, txt, sline, end_idx):
        if txt is None:
            return False
        hidden_start = f"{sline + 1}.0"
        try:
            cursor_hidden = (txt.compare(tk.INSERT, ">=", hidden_start) and
                             txt.compare(tk.INSERT, "<", end_idx))
        except tk.TclError:
            cursor_hidden = False
        sel_hidden = False
        try:
            sel = txt.tag_ranges("sel")
            if sel:
                ss = txt.index(sel[0])
                se = txt.index(sel[1])
                if txt.compare(ss, ">", se):
                    ss, se = se, ss
                sel_hidden = not (txt.compare(se, "<=", hidden_start) or
                                  txt.compare(ss, ">=", end_idx))
        except tk.TclError:
            sel_hidden = False
        extras_hidden = False
        for c in list(getattr(txt, "_mc_extra", []) or []):
            for key in ("a", "b"):
                m = c.get(key)
                if not m:
                    continue
                try:
                    idx = txt.index(m)
                    if txt.compare(idx, ">=", hidden_start) and txt.compare(idx, "<", end_idx):
                        extras_hidden = True
                        break
                except tk.TclError:
                    pass
            if extras_hidden:
                break
        if not cursor_hidden and not sel_hidden and not extras_hidden:
            return False
        if extras_hidden:
            try:
                self._mc_clear(txt, refresh_status=False)
            except Exception:
                pass
        target = f"{sline}.end"
        try:
            if sel_hidden:
                txt.tag_remove("sel", "1.0", tk.END)
            if cursor_hidden or sel_hidden:
                txt.mark_set(tk.INSERT, target)
                txt.mark_gravity(tk.INSERT, "right")
                txt.see(target)
        except tk.TclError:
            pass
        return True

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
            end_idx = f"{eline + 1}.0"
            try:
                txt.tag_add("folded", f"{sline+1}.0", end_idx)
                self._ensure_cursor_visible_after_fold(txt, sline, end_idx)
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
        if self._mc_has_extras():
            self._mc_clear()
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
        if self._mc_has_extras() and event is not None and getattr(event, "keysym", "") == "Delete":
            return self._mc_delete(event)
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
    def _update_line_numbers(self, event=None, tab=None, notebook=None, tabs=None):
        if tab is None:
            if event is not None and event.widget is not self.text:
                return
            txt = self.text
            ln = self.line_numbers
            nb = self.notebook
            pane_tabs = self.tabs
            read_only = self.read_only_mode
            modified_lines = self.modified_lines
        else:
            txt = tab.get("text")
            ln = tab.get("line_numbers")
            if txt is None or ln is None:
                return
            if event is not None and event.widget is not txt:
                return
            nb = notebook if notebook is not None else self.notebook
            pane_tabs = tabs if tabs is not None else self.tabs
            read_only = bool(tab.get("read_only", False))
            modified_lines = tab.get("modified_lines", set())
        self._update_bottom_padding(txt)
        self._update_pad_cover(txt)
        if not self.show_linenumber or read_only:
            ln.delete("all")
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

        top_idx = txt.index("@0,0")
        bot_idx = txt.index(f"@0,{txt.winfo_height()}")
        start_line = int(top_idx.split(".")[0])
        end_line = int(bot_idx.split(".")[0]) + 2
        total_lines = int(txt.index("end-1c").split(".")[0])
        if end_line > total_lines:
            end_line = total_lines

        font_obj = tkfont.Font(family=self.font_family, size=self.font_size)
        line_height = max(1, font_obj.metrics("linespace"))
        line_text_width = font_obj.measure(str(total_lines))
        req_width = max(44, fold_area + line_text_width + 12)
        if int(ln.cget("width")) != req_width:
            ln.configure(width=req_width)

        c = DARK if self.dark_on else LIGHT
        mark_x = 4
        if tab is None:
            try:
                idx = nb.index(nb.select())
            except Exception:
                idx = -1
            tab = pane_tabs[idx] if 0 <= idx < len(pane_tabs) else {}
        fold_starts = tab.get("fold_starts", {})
        folded_starts = tab.get("folded_starts", set())
        try:
            bookmark_lines = {line for line, _m in self._bookmark_entries(tab)} if tab else set()
        except Exception:
            bookmark_lines = set()
        bookmark_color = c.get("bookmark_bar", c["modified_bar"])

        ln.delete("all")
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

            dline = txt.dlineinfo(i)
            if dline is None:
                continue
            y = dline[1]
            height = line_height
            if self.fold_enabled and linenum in fold_starts:
                sym = "+" if linenum in folded_starts else "-"
                ln.create_text(
                    fold_area // 2, y + height // 2, anchor="center", text=sym,
                    fill=c["line_num_fg"],
                    font=(self.font_family, self.font_size, "bold")
                )
            line_number_x = req_width - 8
            is_bookmark = linenum in bookmark_lines
            if is_bookmark:
                ln.create_line(
                    1, y + 2, 1, y + height - 2,
                    fill=bookmark_color, width=3
                )
            ln.create_text(
                line_number_x, y + height // 2,
                anchor="e", text=str(linenum),
                fill=bookmark_color if is_bookmark else c["line_num_fg"],
                font=(self.font_family, self.font_size)
            )
            if self.show_modified_markers and linenum in modified_lines:
                ln.create_line(
                    mark_x, y, mark_x, y + height,
                    fill=c["modified_bar"], width=2
                )
        if self.fold_enabled:
            ln.create_line(
                fold_area - 1, 0, fold_area - 1, ln.winfo_height(),
                fill=c["border"], width=1
            )
        ln.create_line(
            req_width - 1, 0, req_width - 1, ln.winfo_height(),
            fill=c["border"], width=1
        )
    def _on_text_configure(self, event=None):
        txt = getattr(event, "widget", None) if event is not None else None
        if txt is not None:
            self._update_bottom_padding(txt)
        self._update_line_numbers(event)
        if txt is not None:
            self._update_pad_cover(txt)

    def _editor_line_height(self):
        key = (self.font_family, int(self.font_size))
        cache = getattr(self, "_line_height_cache", None)
        if cache is None:
            cache = {}
            self._line_height_cache = cache
        line_h = cache.get(key)
        if line_h is None:
            try:
                line_h = max(1, int(tkfont.Font(family=key[0], size=key[1]).metrics("linespace")))
            except Exception:
                line_h = 19
            cache[key] = line_h
        return line_h

    def _compute_bottom_pad(self, txt):
        try:
            view_h = int(txt.winfo_height())
        except Exception:
            return 0
        if view_h <= 1:
            return 0
        metric_key = (view_h, self.font_family, int(self.font_size))
        cached = getattr(txt, "_bottom_pad_metric", None)
        if cached is not None and cached[0] == metric_key:
            return cached[1]
        try:
            line_h = self._editor_line_height()
            pady = int(txt.cget("pady"))
            border = int(txt.cget("borderwidth")) + int(txt.cget("highlightthickness"))
        except Exception:
            return 0
        margin = pady + border
        effective_view = max(1, view_h - 2 * margin)
        desired = view_h / 2.0 - margin - line_h / 2.0
        mod = effective_view % line_h
        k = round((desired - mod) / line_h)
        extra = max(0, int(k * line_h + mod))
        try:
            txt._bottom_pad_metric = (metric_key, extra)
        except Exception:
            pass
        return extra

    def _update_bottom_padding(self, text=None):
        targets = []
        if text is not None:
            targets = [text]
        else:
            for tab in self._all_tabs():
                t = tab.get("text")
                if t is not None:
                    targets.append(t)
        for txt in targets:
            if getattr(txt, "_pad_updating", False):
                continue
            try:
                txt._pad_updating = True
                extra = self._compute_bottom_pad(txt)
                start_idx = txt.index("end-1c linestart")
                end_idx = txt.index("end")
                try:
                    cur_spacing = str(txt.tag_cget("bottom_pad", "spacing3"))
                except tk.TclError:
                    cur_spacing = ""
                ranges = [str(x) for x in txt.tag_ranges("bottom_pad")]
                if (extra <= 0 and not ranges):
                    continue
                if (extra > 0 and ranges == [start_idx, end_idx] and
                        cur_spacing in (str(extra), str(float(extra)))):
                    continue
                txt.tag_configure("bottom_pad", spacing3=extra)
                txt.tag_remove("bottom_pad", "1.0", tk.END)
                if extra > 0:
                    txt.tag_add("bottom_pad", start_idx, end_idx)
            except tk.TclError:
                pass
            finally:
                try:
                    txt._pad_updating = False
                except Exception:
                    pass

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
        txt = getattr(self, "text", None)
        if txt is None:
            return
        try:
            self._on_yscroll(*txt.yview())
            self._on_xscroll(*txt.xview())
        except tk.TclError:
            pass
    def _selected_tab_for_pane(self, pane):
        if pane is None:
            return None
        nb = pane.get("notebook")
        if nb is None:
            return None
        try:
            idx = nb.index(nb.select())
        except Exception:
            return None
        tabs = pane.get("tabs", [])
        if 0 <= idx < len(tabs):
            return tabs[idx]
        return None
    def _refresh_inactive_gutter(self, text):
        pane = self._pane_for_widget(text)
        if pane is None:
            return
        tab = None
        for t in pane.get("tabs", []):
            if t.get("text") is text:
                tab = t
                break
        if tab is None:
            return
        try:
            self._update_line_numbers(tab=tab, notebook=pane.get("notebook"), tabs=pane.get("tabs", []))
        except Exception:
            pass
    def _sync_scroll_from_text(self, source_text, first, last, axis="y"):
        if getattr(self, "_syncing_scroll", False):
            return
        if not getattr(self, "sync_scroll_enabled", True):
            return
        if not getattr(self, "_split_active", False):
            return
        panes = getattr(self, "_panes", [])
        if len(panes) < 2:
            return
        src_pane = self._pane_for_widget(source_text)
        if src_pane is None:
            return
        target_pane = None
        for p in panes:
            if p is not src_pane and p.get("notebook") is not None:
                target_pane = p
                break
        if target_pane is None:
            return
        target_tab = self._selected_tab_for_pane(target_pane)
        if target_tab is None:
            return
        target_text = target_tab.get("text")
        if target_text is None or target_text is source_text:
            return
        try:
            frac = max(0.0, min(1.0, float(first)))
        except (TypeError, ValueError):
            return
        self._syncing_scroll = True
        try:
            if axis == "y":
                try:
                    top_line = int(source_text.index("@0,0").split(".")[0])
                except (tk.TclError, ValueError):
                    top_line = 0
                if top_line <= 1:
                    target_text.yview_moveto(0.0)
                else:
                    try:
                        target_text.yview(f"{top_line}.0")
                    except tk.TclError:
                        target_text.yview_moveto(frac)
            elif not getattr(self, "wrap_on", False):
                target_text.xview_moveto(frac)
        except tk.TclError:
            pass
        finally:
            self._syncing_scroll = False
    def _sync_other_pane_scroll(self, source_pane=None):
        if getattr(self, "_syncing_scroll", False):
            return
        if not getattr(self, "sync_scroll_enabled", True):
            return
        if not getattr(self, "_split_active", False):
            return
        panes = getattr(self, "_panes", [])
        if len(panes) < 2:
            return
        if source_pane is None:
            source_pane = getattr(self, "_active_pane", None)
        src_tab = self._selected_tab_for_pane(source_pane)
        if src_tab is None:
            return
        target_pane = None
        for p in panes:
            if p is not source_pane and p.get("notebook") is not None:
                target_pane = p
                break
        if target_pane is None:
            return
        dst_tab = self._selected_tab_for_pane(target_pane)
        if dst_tab is None:
            return
        src_txt = src_tab.get("text")
        dst_txt = dst_tab.get("text")
        if src_txt is None or dst_txt is None or src_txt is dst_txt:
            return
        try:
            yv = src_txt.yview()
            xv = src_txt.xview()
            top_line = int(src_txt.index("@0,0").split(".")[0])
        except (tk.TclError, ValueError):
            return
        self._syncing_scroll = True
        try:
            if top_line <= 1:
                dst_txt.yview_moveto(float(yv[0]))
            else:
                try:
                    dst_txt.yview(f"{top_line}.0")
                except tk.TclError:
                    dst_txt.yview_moveto(float(yv[0]))
            if not getattr(self, "wrap_on", False):
                dst_txt.xview_moveto(float(xv[0]))
        except tk.TclError:
            pass
        finally:
            self._syncing_scroll = False
    def toggle_sync_scroll(self, event=None):
        self.sync_scroll_enabled = not getattr(self, "sync_scroll_enabled", True)
        self.cfg["sync_scroll"] = self.sync_scroll_enabled
        if self.sync_scroll_enabled:
            try:
                self._sync_other_pane_scroll(self._active_pane)
            except Exception:
                pass
        self._dump_and_save_cfg()
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"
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
            elif res is None:
                self._cached_total_chars = 0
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
        try:
            mc_extras = len(getattr(self.text, "_mc_extra", []) or [])
        except Exception:
            mc_extras = 0
        if mc_extras > 0:
            right_text += f"       Cursors: {mc_extras + 1}"
        self.status_right.config(text=right_text)
    def _confirm_discard(self):
        if not self.modified: return True
        name = os.path.basename(self.filename) if self.filename else "Untitled"
        dlg = ModernMessageBox(self.root, APP_NAME, f"Save changes to {name}?", buttons=("Yes", "No", "Cancel"), dark=self.dark_on)
        if dlg.result == "Cancel" or dlg.result is None: return False
        if dlg.result == "Yes": return self.save_file()
        return True
    @staticmethod
    def _file_key(path):
        try:
            return os.path.normcase(os.path.abspath(path))
        except Exception:
            return path
    @staticmethod
    def _file_signature(path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        try:
            mtime = st.st_mtime_ns
        except AttributeError:
            mtime = int(st.st_mtime * 1000000000)
        return (mtime, int(st.st_size), int(getattr(st, "st_ino", 0) or 0))
    def _remember_current_file_signature(self, path):
        if not path or not hasattr(self, "_file_sigs"):
            return
        try:
            self._file_sigs[self._file_key(path)] = self._file_signature(path)
        except Exception:
            pass
    def _schedule_external_change_check(self, delay=EXTERNAL_CHANGE_CHECK_MS):
        if not getattr(self, "_app_running", True):
            return
        old = getattr(self, "_file_watch_id", None)
        if old is not None:
            try:
                self.root.after_cancel(old)
            except Exception:
                pass
            self._file_watch_id = None
        try:
            if self.root.winfo_exists():
                self._file_watch_id = self.root.after(delay, self._check_external_changes)
        except tk.TclError:
            self._file_watch_id = None
    def _check_external_changes(self):
        if not getattr(self, "_app_running", True):
            return
        if getattr(self, "_file_check_busy", False):
            return
        tid = getattr(self, "_file_watch_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
            self._file_watch_id = None
        self._file_check_busy = True
        try:
            self._poll_external_changes()
        finally:
            self._file_check_busy = False
            self._schedule_external_change_check()
    def _poll_external_changes(self):
        try:
            if self.root.state() in ("iconic", "withdrawn") or not self.root.winfo_viewable():
                return
        except tk.TclError:
            return
        panes = getattr(self, "_panes", None) or []
        tabs_by_key = {}
        order = []
        for pane in panes:
            for tab in pane.get("tabs", []):
                path = tab.get("filename")
                if not path:
                    continue
                key = self._file_key(path)
                if key not in tabs_by_key:
                    tabs_by_key[key] = []
                    order.append(key)
                tabs_by_key[key].append(tab)
        if not order:
            return
        if not hasattr(self, "_file_sigs"):
            self._file_sigs = {}
        for key in order:
            tabs = tabs_by_key.get(key) or []
            if not tabs:
                continue
            if any(t.get("_loading_async") for t in tabs):
                continue
            path = tabs[0].get("filename")
            if not path:
                continue
            sig = self._file_signature(path)
            if sig is None:
                if key in self._file_sigs:
                    self._file_sigs[key] = None
                continue
            if key not in self._file_sigs:
                self._file_sigs[key] = sig
                continue
            if self._file_sigs[key] == sig:
                continue
            self._prompt_external_change(path, tabs, sig)
    def _prompt_external_change(self, path, tabs, sig):
        name = os.path.basename(path) or path
        modified = any(t.get("modified") for t in tabs)
        msg = f'"{name}" has been modified by another program.\n\nDo you want to reload it?'
        if modified:
            msg += "\n\nUnsaved changes in this file will be lost if you reload."
        try:
            dlg = ModernMessageBox(self.root, "File Changed", msg, buttons=("Yes", "No"), dark=self.dark_on)
            choice = getattr(dlg, "result", None)
        except Exception:
            choice = None
        if choice == "Yes":
            self._reload_tabs_from_disk(tabs)
        self._file_sigs[self._file_key(path)] = sig
    def _reload_tabs_from_disk(self, tabs):
        try:
            orig_pane = self._active_pane
            orig_idx = self.notebook.index(self.notebook.select())
        except Exception:
            orig_pane = None
            orig_idx = 0
        orig_tab = None
        try:
            if orig_pane is not None and 0 <= orig_idx < len(orig_pane.get("tabs", [])):
                orig_tab = orig_pane["tabs"][orig_idx]
        except Exception:
            orig_tab = None
        changed_active_pane = False
        for tab in list(tabs):
            path = tab.get("filename")
            if not path or not os.path.isfile(path):
                continue
            txt = tab.get("text")
            if txt is None:
                continue
            try:
                if not txt.winfo_exists():
                    continue
            except tk.TclError:
                continue
            try:
                cursor = txt.index(tk.INSERT)
                scroll = float(txt.yview()[0])
            except Exception:
                cursor = None
                scroll = 0.0
            pane = self._pane_for_tab(tab)
            selected_in_pane = False
            if pane is not None:
                try:
                    selected_in_pane = pane["notebook"].index(pane["notebook"].select()) == pane["tabs"].index(tab)
                except Exception:
                    selected_in_pane = False
            if selected_in_pane and pane is not None and pane is not self._active_pane:
                self._make_pane_active(pane)
                self._on_tab_changed()
                changed_active_pane = True
            try:
                txt.configure(state="normal")
            except tk.TclError:
                pass
            tab["_pending_session_restore"] = {"cursor": cursor, "scroll": scroll}
            ok = self._do_open(path, tab)
            if not ok:
                tab.pop("_pending_session_restore", None)
                try:
                    txt.configure(state="disabled" if tab.get("read_only") else "normal")
                except tk.TclError:
                    pass
                continue
            if not tab.get("_loading_async"):
                tab.pop("_pending_session_restore", None)
            try:
                tab["modified"] = False
                tab["modified_lines"].clear()
                txt.edit_modified(False)
                self._refresh_inactive_gutter(txt)
            except Exception:
                pass
        if changed_active_pane and orig_pane in self._panes:
            try:
                self._make_pane_active(orig_pane)
                if orig_tab is not None and orig_tab in orig_pane.get("tabs", []):
                    orig_pane["notebook"].select(orig_tab["frame"])
                elif 0 <= orig_idx < len(orig_pane.get("tabs", [])):
                    orig_pane["notebook"].select(orig_idx)
                self._on_tab_changed()
            except Exception:
                pass
    @staticmethod
    def _read_text(path, core):
        res = core.read_file(path)
        if not res or res[0] is None:
            raise OSError(f"Failed to read file with native core: {path}")
        return res
    def show_goto_line(self, event=None, focus_bookmark=False):
        if self._mc_has_extras():
            self._mc_clear()
        max_line = int(self.text.index("end-1c").split(".")[0])
        tab = None
        try:
            if self.tabs:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    tab = self.tabs[idx]
        except Exception:
            tab = None
        bookmark_count = len(self._bookmark_entries(tab)) if tab else 0
        dlg = GoToLineDialog(self.root, max_line, dark=self.dark_on,
                             bookmark_count=bookmark_count,
                             initial_focus="bookmark" if focus_bookmark else "line")
        if dlg.result is not None:
            if getattr(dlg, "result_kind", "line") == "bookmark":
                return self._goto_bookmark(dlg.result)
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
        if not hasattr(self, "_file_sigs"):
            self._file_sigs = {}
        try:
            self._file_sigs[self._file_key(path)] = self._file_signature(path)
        except Exception:
            pass
        content = content.replace("\r\n", "\n")
        self._mc_clear(tab_data["text"], refresh_status=False)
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
        for mark_name in list(tab_data.get("bookmarks", [])):
            try:
                tab_data["text"].mark_unset(mark_name)
            except tk.TclError:
                pass
        tab_data["bookmarks"] = []
        pane = self._pane_for_tab(tab_data) or getattr(self, "_active_pane", None)
        if pane is not None:
            try:
                idx = pane["tabs"].index(tab_data)
                self._update_tab_label(idx, pane)
            except Exception:
                pass
        def finish():
            tab_data["_loading_async"] = False
            tab_data["_chunk_after_id"] = None
            try:
                if not tab_data["text"].winfo_exists():
                    return
                tab_data["text"].configure(undo=True)
                tab_data["text"].edit_reset()
                tab_data["text"].edit_modified(False)
            except tk.TclError:
                return
            tab_data["modified"] = False
            found_pane = None
            found_idx = -1
            try:
                for pane in self._panes:
                    ptabs = pane.get("tabs", [])
                    if tab_data in ptabs:
                        found_pane = pane
                        found_idx = ptabs.index(tab_data)
                        break
            except Exception:
                return
            if found_pane is not None:
                try:
                    self._update_tab_label(found_idx, pane=found_pane)
                except Exception:
                    pass
                try:
                    nb = found_pane.get("notebook")
                    sel_idx = nb.index(nb.select()) if nb is not None else -1
                    if found_pane is self._active_pane and sel_idx == found_idx:
                        if self.notebook.index(self.notebook.select()) == found_idx:
                            self.modified = False
                            self._update_title()
                        self._on_tab_changed()
                except (tk.TclError, ValueError):
                    pass
                try:
                    self._add_recent_file(path)
                except Exception:
                    pass
            if tab_data.get("_pending_session_restore"):
                try:
                    self._apply_tab_restore_state(tab_data)
                except Exception:
                    pass
        if len(content) <= 512 * 1024:
            tab_data["_loading_async"] = False
            tab_data["text"].insert("1.0", content)
            finish()
        else:
            tab_data["_loading_async"] = True
            tab_data["_chunk_after_id"] = None
            pos = 0
            def stop_loading():
                tab_data["_loading_async"] = False
                tid = tab_data.get("_chunk_after_id")
                if tid is not None:
                    try: self.root.after_cancel(tid)
                    except Exception: pass
                tab_data["_chunk_after_id"] = None
            def insert_chunk():
                nonlocal pos
                if not self._app_running:
                    stop_loading()
                    return
                try:
                    if not self.root.winfo_exists():
                        stop_loading()
                        return
                    widget = tab_data.get("text")
                    if widget is None or not widget.winfo_exists():
                        stop_loading()
                        return
                except tk.TclError:
                    stop_loading()
                    return
                if pos >= len(content):
                    tab_data["_chunk_after_id"] = None
                    try:
                        finish()
                    except tk.TclError:
                        tab_data["_loading_async"] = False
                    return
                end = min(pos + 256 * 1024, len(content))
                try:
                    widget.insert(tk.END, content[pos:end])
                except tk.TclError:
                    stop_loading()
                    return
                pos = end
                try:
                    tab_data["_chunk_after_id"] = self.root.after(5, insert_chunk)
                except tk.TclError:
                    stop_loading()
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
        self._remember_current_file_signature(self.filename)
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
        self._sync_language_dependent_panels()
        return True
    def _save_tab_direct(self, tab):
        path = tab.get("filename")
        txt = tab.get("text")
        if not path or txt is None:
            return False
        try:
            content = txt.get("1.0", "end-1c").replace("\r\n", "\n")
            if tab.get("line_ending") == "CRLF":
                content = content.replace("\n", "\r\n")
            with open(path, "w", encoding=tab.get("encoding", "utf-8"), newline='') as f:
                f.write(content)
        except tk.TclError:
            return False
        except OSError as e:
            ModernMessageBox(self.root, "Error", f"Save failed:\n{e}", dark=self.dark_on)
            return False
        self._remember_current_file_signature(path)
        tab["modified"] = False
        try:
            tab["modified_lines"].clear()
            txt.edit_modified(False)
        except Exception:
            pass
        pane = self._pane_for_tab(tab)
        if pane is not None:
            try:
                idx = pane["tabs"].index(tab)
                self._update_tab_label(idx, pane)
            except Exception:
                pass
        active_tab = None
        try:
            active_tab = self.tabs[self.notebook.index(self.notebook.select())]
        except Exception:
            pass
        if tab is active_tab:
            self.modified = False
            self._update_title()
            try:
                self._update_line_numbers()
            except Exception:
                pass
            try:
                self._highlight_code()
            except Exception:
                pass
        else:
            try:
                self._refresh_inactive_gutter(txt)
            except Exception:
                pass
        return True
    def save_all(self, event=None):
        try:
            orig_pane = self._active_pane
            orig_idx = self.notebook.index(self.notebook.select())
        except Exception:
            orig_pane = None
            orig_idx = 0
        switched = False
        ok = True
        for pane in list(self._panes):
            for tab in list(pane.get("tabs", [])):
                if not tab.get("modified"):
                    continue
                if tab.get("read_only"):
                    continue
                if tab.get("filename"):
                    if not self._save_tab_direct(tab):
                        ok = False
                        break
                else:
                    self._make_pane_active(pane)
                    try:
                        pane["notebook"].select(tab["frame"])
                    except Exception:
                        ok = False
                        break
                    self._on_tab_changed()
                    switched = True
                    if not self.save_as():
                        ok = False
                        break
            if not ok:
                break
        if switched:
            try:
                if orig_pane is not None and orig_pane in self._panes:
                    self._make_pane_active(orig_pane)
                    if 0 <= orig_idx < len(orig_pane.get("tabs", [])):
                        orig_pane["notebook"].select(orig_idx)
                    self._on_tab_changed()
            except Exception:
                pass
        return ok
    def _cancel_pending_loads(self):
        for pane in getattr(self, "_panes", []):
            for tab in pane.get("tabs", []):
                tid = tab.get("_chunk_after_id")
                if tid is not None:
                    try:
                        self.root.after_cancel(tid)
                    except Exception:
                        pass
                    tab["_chunk_after_id"] = None
                tab["_loading_async"] = False

    def on_close(self, event=None):
        try:
            active_pane_idx = self._panes.index(self._active_pane)
        except Exception:
            active_pane_idx = 0
        try:
            orig_active = self.notebook.index(self.notebook.select())
        except tk.TclError:
            orig_active = 0
        for pane in list(self._panes):
            self._make_pane_active(pane)
            for i, tab in enumerate(list(pane.get("tabs", []))):
                try:
                    self.notebook.select(i)
                except tk.TclError:
                    continue
                self._on_tab_changed()
                if tab.get("modified"):
                    if not self._confirm_discard():
                        try:
                            self._make_pane_active(self._panes[active_pane_idx])
                            self.notebook.select(orig_active)
                            self._on_tab_changed()
                        except Exception:
                            pass
                        return
        try:
            self._make_pane_active(self._panes[active_pane_idx])
            self.notebook.select(orig_active)
            self._on_tab_changed()
        except Exception:
            pass
        self._app_running = False
        try:
            self._cancel_pending_loads()
        except Exception:
            pass
        self._clear_search_hit()
        for attr in ("_theme_check_id", "_recount_id", "_syntax_delay_id", "_ws_rebuild_id", "_find_rebuild_id", "_file_watch_id"):
            tid = getattr(self, attr, None)
            if tid is not None:
                try: self.root.after_cancel(tid)
                except Exception: pass
                setattr(self, attr, None)
        self._save_session(orig_active, active_pane_idx)
        self.root.destroy()
    def _edit_cmd_undo(self):
        self._prepare_edit_for_replace()
        self.text.event_generate("<<Undo>>")
    def _edit_cmd_redo(self):
        self._prepare_edit_for_replace()
        self.text.event_generate("<<Redo>>")
    def _edit_cmd_copy(self):
        if self._mc_has_extras():
            self._mc_copy()
            return
        self.text.event_generate("<<Copy>>")
    def _edit_cmd_cut(self):
        if self._mc_has_extras():
            self._mc_cut()
            return
        self._reveal_folds_for_selection()
        self.text.event_generate("<<Cut>>")
    def _edit_cmd_paste(self):
        if self._mc_has_extras():
            self._mc_paste()
            return
        try:
            cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        except tk.TclError:
            cur_line = 1
        self._expand_folds_for_lines(cur_line, cur_line)
        self._reveal_folds_for_selection()
        self.text.event_generate("<<Paste>>")
    def delete_selection(self, event=None):
        if self.read_only_mode: return "break"
        if self._mc_has_extras():
            return self._mc_delete(event)
        self._reveal_folds_for_selection()
        try: self.text.delete("sel.first", "sel.last")
        except tk.TclError: pass
        self._macro_record_cursor_state()
        return "break"
    def select_all(self, event=None):
        if self._mc_has_extras():
            self._mc_clear()
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set(tk.INSERT, "1.0")
        self.text.see(tk.INSERT)
        self._update_status()
        self._update_caret_line()
        self._macro_record_cursor_state()
        return "break"
    def insert_datetime(self, event=None):
        if self.read_only_mode: return "break"
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if self._mc_has_extras():
            self._mc_insert_char(stamp)
            return "break"
        self.text.insert(tk.INSERT, stamp)
        self.text.see(tk.INSERT)
        self._update_caret_line()
        self._macro_record_cursor_state()
        return "break"
    def toggle_comment_lines(self, event=None):
        if self.read_only_mode or not detect_cpp(self.filename): return "break"
        if self._mc_has_extras():
            self._mc_clear()
        self._reveal_folds_for_selection()
        start_line, end_line = self._get_selection_or_cursor_lines()
        self._expand_folds_for_lines(start_line, end_line, include_start=True)
        original_text = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.toggle_comment(original_text)
        self.text.delete(f"{start_line}.0", f"{end_line}.end")
        self.text.insert(f"{start_line}.0", new_text)
        self._highlight_code()
        self._update_line_numbers()
        self._update_caret_line()
        self._update_status()
        self._macro_record_cursor_state()
        return "break"
    def toggle_block_comment_lines(self, event=None):
        if self.read_only_mode:
            return "break"
        if self._mc_has_extras():
            self._mc_clear()
        self._reveal_folds_for_selection()
        had_sel = bool(self.text.tag_ranges("sel"))
        if had_sel:
            start = self.text.index("sel.first")
            end = self.text.index("sel.last")
        else:
            start_line, end_line = self._get_selection_or_cursor_lines()
            start, end = f"{start_line}.0", f"{end_line}.end"
        try:
            original_text = self.text.get(start, end)
        except tk.TclError:
            return "break"
        new_text = self.core.toggle_block_comment(original_text)
        try:
            self.text.delete(start, end)
            self.text.insert(start, new_text)
            if had_sel:
                new_end = self.text.index(f"{start} + {len(new_text)}c")
                self.text.tag_remove("sel", "1.0", tk.END)
                self.text.tag_add("sel", start, new_end)
            self.text.see(start)
        except tk.TclError:
            return "break"
        self._highlight_code()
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
        if self._mc_has_extras():
            self._mc_clear()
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
        if self._mc_has_extras():
            self._mc_clear()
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
        if self._mc_has_extras():
            self._mc_clear()
        if not path or not os.path.exists(path):
            ModernMessageBox(self.root, "Find in Files", f"File no longer exists:\n{path}", dark=self.dark_on)
            return
        target_norm = os.path.normcase(os.path.abspath(path))
        target_pane = None
        target_idx = -1
        for pane in getattr(self, "_panes", []):
            for i, tab in enumerate(pane.get("tabs", [])):
                fn = tab.get("filename")
                if fn and os.path.normcase(os.path.abspath(fn)) == target_norm:
                    target_pane = pane
                    target_idx = i
                    break
            if target_idx >= 0:
                break
        if target_idx >= 0:
            if target_pane is not None and target_pane is not self._active_pane:
                self._make_pane_active(target_pane)
            try:
                self.notebook.select(target_idx)
            except tk.TclError:
                pass
            self._on_tab_changed()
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
        content = self.text.get("1.0", "end-1c")
        if not content.strip(): return "break"
        try:
            html_body = self.core.markdown_to_html(content)
        except Exception as e:
            ModernMessageBox(self.root, "Preview Error", f"Render failed:\n{e}", dark=self.dark_on)
            return "break"
        if html_body is None:
            ModernMessageBox(self.root, "Preview Error", "Markdown rendering failed.", dark=self.dark_on)
            return "break"
        if self.dark_on:
            css = "body{background:#1e1e1e;color:#d4d4d4;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#fff;}pre{background:#2d2d2d;padding:12px;border-radius:6px;overflow:auto;}code{background:#2d2d2d;}table{border-collapse:collapse;}th,td{border:1px solid #444;padding:6px 10px;}a{color:#5899e2;}blockquote{border-left:4px solid #555;padding-left:12px;color:#aaa;}img{max-width:100%;}.task-list-item{list-style:none;}"
        else:
            css = "body{background:#fff;color:#222;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#000;}pre{background:#f3f3f3;padding:12px;border-radius:6px;overflow:auto;}code{background:#f3f3f3;}table{border-collapse:collapse;}th,td{border:1px solid #ccc;padding:6px 10px;}a{color:#0066cc;}blockquote{border-left:4px solid #ccc;padding-left:12px;color:#666;}img{max-width:100%;}.task-list-item{list-style:none;}"
        theme = DARK if self.dark_on else LIGHT
        sb_track = theme.get("bg") or ("#1e1e1e" if self.dark_on else "#ffffff")
        sb_thumb = theme.get("border") or ("#3c3c3c" if self.dark_on else "#e0e0e0")
        sb_hover = theme.get("active_bg") or ("#094771" if self.dark_on else "#e5f3ff")
        sb_css = (
            f"html{{background:{sb_track};}}"
            f"::-webkit-scrollbar{{width:14px;height:20px;background:{sb_track};}}"
            f"::-webkit-scrollbar-track{{background:{sb_track};}}"
            f"::-webkit-scrollbar-thumb{{background:{sb_thumb};border:3px solid {sb_track};border-radius:0;min-height:24px;min-width:24px;}}"
            f"::-webkit-scrollbar-thumb:hover,::-webkit-scrollbar-thumb:active{{background:{sb_hover};border:3px solid {sb_track};}}"
            f"::-webkit-scrollbar-corner{{background:{sb_track};}}"
            "::-webkit-scrollbar-button{display:none;width:0;height:0;}"
        )
        full_html = f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}{sb_css}</style></head><body>{html_body}</body></html>"
        title_bg = theme.get("titlebar_bg") or theme.get("bg") or ("#1e1e1e" if self.dark_on else "#ffffff")
        title_fg = theme.get("titlebar_fg") or theme.get("fg") or ("#d4d4d4" if self.dark_on else "#1f2328")
        payload = {
            "html": full_html,
            "dark": bool(self.dark_on),
            "title_bg": title_bg,
            "title_fg": title_fg,
            "page_bg": "#1e1e1e" if self.dark_on else "#ffffff",
        }
        pickled_data = pickle.dumps(payload)
        p = multiprocessing.Process(target=_md_preview_worker, args=(pickled_data,))
        p.daemon = True
        p.start()
        return "break"
    def toggle_wrap(self):
        self.wrap_on = not self.wrap_on
        for tab in self._all_tabs():
            t = tab.get("text")
            if t is not None:
                t.configure(wrap="word" if self.wrap_on else "none")
        self.root.after(10, self._refresh_after_wrap_toggle)
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def _refresh_after_wrap_toggle(self):
        if not self._app_running:
            return
        try:
            self._refresh_visible_gutters()
            self._refresh_visible_scrollbars()
            self._update_caret_line()
        except Exception:
            pass
    def _apply_font(self):
        base_font = (self.font_family, self.font_size)
        bold_font = (self.font_family, self.font_size, "bold")
        italic_font = (self.font_family, self.font_size, "italic")
        for tab in self._all_tabs():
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
        panes = getattr(self, "_panes", None)
        if panes:
            for pane in panes:
                nb = pane.get("notebook")
                ptabs = pane.get("tabs") or []
                if nb is None or not ptabs:
                    continue
                try:
                    sel = int(nb.index(nb.select()))
                except Exception:
                    sel = -1
                if not (0 <= sel < len(ptabs)):
                    continue
                cur_tab = ptabs[sel]
                try:
                    self._update_line_numbers(tab=cur_tab, notebook=nb, tabs=ptabs)
                except Exception:
                    pass
                try:
                    cur_txt = cur_tab.get("text")
                    if cur_txt is not None:
                        vb = cur_tab.get("vbar")
                        hb = cur_tab.get("hbar")
                        y0, y1 = cur_txt.yview()
                        x0, x1 = cur_txt.xview()
                        if vb is not None:
                            vb.set(y0, y1)
                            if y0 <= 0.0 and y1 >= 1.0:
                                vb.grid_remove()
                            else:
                                vb.grid()
                        if hb is not None:
                            hb.set(x0, x1)
                            if self.wrap_on or (x0 <= 0.0 and x1 >= 1.0):
                                hb.grid_remove()
                            else:
                                hb.grid()
                except Exception:
                    pass
        else:
            self._update_line_numbers()
        self._update_caret_line()
        self._update_status()
    def _apply_tab_width(self):
        try:
            font = tkfont.Font(family=self.font_family, size=self.font_size)
            space_w = font.measure(" ")
            tab_px = max(1, space_w * self.indent_size)
            for tab in self._all_tabs():
                txt = tab.get("text")
                if txt is not None:
                    txt.configure(tabs=(tab_px,))
        except tk.TclError:
            pass
    def _calc_font_size(self):
        try:
            zp = max(MIN_ZOOM_PERCENT, min(MAX_ZOOM_PERCENT, int(self.zoom_percent)))
        except (TypeError, ValueError, AttributeError):
            zp = 100
        try:
            base = int(self.base_font_size)
        except (TypeError, ValueError, AttributeError):
            base = DEFAULT_FONT_SIZE
        return max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, int(round(base * zp / 100.0))))
    def zoom(self, delta):
        new_pct = max(MIN_ZOOM_PERCENT, min(MAX_ZOOM_PERCENT, self.zoom_percent + int(delta)))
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

        scrollbar_thickness = ModernScrollbar.THICKNESS
        horizontal_scrollbar_height = scrollbar_thickness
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
    def _compute_highlight_folds(self, start_line, end_line, use_text, ranges_use,
                                 lang_name, old_folds, delta, old_k, total_lines,
                                 full, reached_end):
        return self.core.compute_folds(
            start_line, end_line, use_text, ranges_use, lang_name,
            old_folds, delta, old_k, total_lines, full, reached_end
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

        lang_name = self.core.get_language_name(self.filename or "", forced) or ""
        self._current_language = lang_name
        old_states = list(tab.get("line_states") or [])
        if full or not old_states:
            full = True
        else:
            if dirty_line is None:
                dirty_line = int(self.text.index(tk.INSERT).split(".")[0])
            dirty_line = max(1, min(int(dirty_line), total_lines))
            start_line = max(1, dirty_line - 1)
            if start_line - 1 > len(old_states):
                full = True

        if full:
            start_line = 1
            end_line = total_lines
            old_folds = {}
            delta = 0
            old_k = 0
            sub_text = content
            start_state = NpLexerState()
            start_state.at_line_start = 1
            ranges4, end_state, raw_states = self.core.syntax_highlight_partial(
                sub_text, start_state, self.filename or "", forced,
                max_lines=sub_text.count("\n") + 3
            )
            if len(raw_states) >= total_lines:
                final_line_states = list(raw_states[:total_lines])
            else:
                last_st = raw_states[-1] if raw_states else end_state
                final_line_states = list(raw_states) + [last_st] * (total_lines - len(raw_states))
            use_text = sub_text
            ranges_use = list(ranges4)
            self._clear_syntax_tags()
            final_folds, _unresolved = self._compute_highlight_folds(
                start_line, end_line, use_text, ranges_use, lang_name,
                {}, 0, 0, total_lines, True, True
            )
        else:
            old_total = len(old_states)
            delta = total_lines - old_total
            old_folds = tab.get("fold_starts", {}) or {}
            if start_line > 1:
                start_state = old_states[start_line - 2]
            else:
                start_state = NpLexerState()
                start_state.at_line_start = 1
            window = 16
            converged = False
            end_line = start_line
            ranges_use = []
            use_text = ""
            final_folds = {}
            raw_states = []
            end_state = start_state
            old_k = 0
            while True:
                E = min(total_lines, start_line + window - 1)
                end_idx = f"{E+1}.0" if E < total_lines else "end-1c"
                sub_text = self.text.get(f"{start_line}.0", end_idx)
                ranges4, end_state, raw_states = self.core.syntax_highlight_partial(
                    sub_text, start_state, self.filename or "", forced,
                    max_lines=sub_text.count("\n") + 3
                )
                win_lines = E - start_line + 1
                cand = None
                for li in range(win_lines):
                    new_line = start_line + li
                    if new_line < dirty_line:
                        continue
                    if li >= len(raw_states):
                        continue
                    old_line = new_line - delta
                    if old_line < 1 or old_line > old_total:
                        continue
                    if _np_lexer_state_key(raw_states[li]) == _np_lexer_state_key(old_states[old_line - 1]):
                        cand = new_line
                        break
                if cand is not None:
                    K = cand
                    if K < total_lines:
                        pos = -1
                        need_nl = K - start_line + 1
                        ok = True
                        for _ in range(need_nl):
                            pos = sub_text.find("\n", pos + 1)
                            if pos < 0:
                                ok = False
                                break
                        cut_chars = (pos + 1) if ok else len(sub_text)
                    else:
                        cut_chars = len(sub_text)
                    use_text = sub_text[:cut_chars]
                    ranges_use = []
                    for cs, ce, tid, fold in ranges4:
                        if cs >= cut_chars:
                            continue
                        ce2 = ce if ce <= cut_chars else cut_chars
                        if ce2 > cs:
                            ranges_use.append((cs, ce2, tid, fold))
                    old_k = K - delta
                    final_folds, unresolved = self._compute_highlight_folds(
                        start_line, K, use_text, ranges_use, lang_name,
                        old_folds, delta, old_k, total_lines, False, K >= total_lines
                    )
                    if not unresolved:
                        end_line = K
                        converged = True
                        break
                    if E < total_lines:
                        window = total_lines - start_line + 1
                        continue
                if E >= total_lines:
                    end_line = total_lines
                    use_text = sub_text
                    ranges_use = list(ranges4)
                    old_k = total_lines - delta
                    final_folds, _unresolved = self._compute_highlight_folds(
                        start_line, total_lines, use_text, ranges_use, lang_name,
                        old_folds, delta, old_k, total_lines, False, True
                    )
                    converged = False
                    break
                next_window = max(window + 1, window * 4)
                remain = total_lines - start_line + 1
                window = remain if next_window >= remain else next_window
            win_needed = end_line - start_line + 1
            if len(raw_states) >= win_needed:
                win_part = list(raw_states[:win_needed])
            else:
                last_st = raw_states[-1] if raw_states else end_state
                win_part = list(raw_states) + [last_st] * (win_needed - len(raw_states))
            prefix = old_states[:start_line - 1]
            if converged and end_line < total_lines and 0 <= old_k <= old_total:
                final_line_states = prefix + win_part + list(old_states[old_k:])
            else:
                final_line_states = prefix + win_part
            if len(final_line_states) < total_lines:
                last_st = final_line_states[-1] if final_line_states else end_state
                final_line_states.extend([last_st] * (total_lines - len(final_line_states)))
            elif len(final_line_states) > total_lines:
                final_line_states = final_line_states[:total_lines]
            clear_end = f"{end_line+1}.0" if end_line < total_lines else tk.END
            self._clear_syntax_tags_range(f"{start_line}.0", clear_end)

        by_tag = {}
        for cs, ce, tid, fold in ranges_use:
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

        tab["line_states"] = final_line_states
        tab["fold_starts"] = final_folds
        self._sync_folded_from_marks(tab)
        self._apply_fold_tags(tab)
        self._update_line_numbers()
        self._update_status()
    def _tab_for_widget(self, widget):
        if widget is None:
            return None
        for tab in self._all_tabs():
            if tab.get("text") is widget or tab.get("line_numbers") is widget:
                return tab
        return None
    def _bookmark_entries(self, tab):
        if not tab:
            return []
        txt = tab.get("text")
        if txt is None:
            return []
        marks = list(tab.get("bookmarks", []))
        try:
            existing = set(txt.mark_names())
        except tk.TclError:
            return []
        valid = []
        entries = []
        for mark_name in marks:
            if mark_name not in existing:
                continue
            valid.append(mark_name)
            try:
                line = int(txt.index(mark_name).split(".")[0])
            except (tk.TclError, ValueError):
                continue
            entries.append((line, mark_name))
        if len(valid) != len(marks):
            tab["bookmarks"] = valid
        entries.sort(key=lambda item: (item[0], item[1]))
        return entries
    def _apply_bookmark_tags(self, tab):
        if not tab:
            return
        txt = tab.get("text")
        if txt is None:
            return
        try:
            txt.tag_remove("bookmark_line", "1.0", tk.END)
        except tk.TclError:
            return
        entries = self._bookmark_entries(tab)
        if not entries:
            return
        c = DARK if self.dark_on else LIGHT
        try:
            txt.tag_configure("bookmark_line", background=c.get("bookmark_bg", "#fff3c4"))
            for line, _mark in entries:
                try:
                    txt.tag_add("bookmark_line", f"{line}.0", f"{line + 1}.0")
                except tk.TclError:
                    pass
            if "caretline" not in txt.tag_names():
                txt.tag_configure("caretline", background=c["caret_line"])
            try:
                txt.tag_raise("bookmark_line", "caretline")
            except tk.TclError:
                pass
        except tk.TclError:
            pass
    def _refresh_tab_gutter(self, tab):
        if not tab:
            return
        pane = self._pane_for_tab(tab)
        if pane is None:
            return
        try:
            self._update_line_numbers(tab=tab, notebook=pane.get("notebook"), tabs=pane.get("tabs", []))
        except Exception:
            pass
    def _toggle_bookmark_at_line(self, tab, line):
        if not tab or line < 1:
            return
        txt = tab.get("text")
        if txt is None:
            return
        marks = list(tab.get("bookmarks", []))
        try:
            existing = set(txt.mark_names())
        except tk.TclError:
            return
        on_line = []
        keep = []
        for mark_name in marks:
            if mark_name not in existing:
                continue
            try:
                mark_line = int(txt.index(mark_name).split(".")[0])
            except (tk.TclError, ValueError):
                continue
            if mark_line == line:
                on_line.append(mark_name)
            else:
                keep.append(mark_name)
        if on_line:
            for mark_name in on_line:
                try:
                    txt.mark_unset(mark_name)
                except tk.TclError:
                    pass
        else:
            self._bookmark_seq = getattr(self, "_bookmark_seq", 0) + 1
            mark_name = f"bookmark_mark_{self._bookmark_seq}"
            while mark_name in existing:
                self._bookmark_seq += 1
                mark_name = f"bookmark_mark_{self._bookmark_seq}"
            try:
                txt.mark_set(mark_name, f"{line}.0")
                txt.mark_gravity(mark_name, "left")
                keep.append(mark_name)
            except tk.TclError:
                pass
        tab["bookmarks"] = keep
        self._apply_bookmark_tags(tab)
        self._refresh_tab_gutter(tab)
    def _on_gutter_right_click(self, event):
        self._ensure_widget_pane_active(event.widget)
        tab = self._tab_for_widget(event.widget)
        if tab is None or tab.get("line_numbers") is not event.widget or tab.get("text") is None:
            return "break"
        txt = tab["text"]
        try:
            line = int(txt.index(f"@0,{event.y}").split(".")[0])
            max_line = int(txt.index("end-1c").split(".")[0])
        except tk.TclError:
            return "break"
        line = max(1, min(line, max_line))
        if line == max_line:
            try:
                dline = txt.dlineinfo("end-1c")
                if dline is not None and event.y >= int(dline[1]) + self._editor_line_height():
                    return "break"
            except tk.TclError:
                pass
        self._toggle_bookmark_at_line(tab, line)
        return "break"
    def _goto_bookmark(self, index, event=None):
        tab = None
        try:
            if self.tabs:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    tab = self.tabs[idx]
        except Exception:
            tab = None
        entries = self._bookmark_entries(tab)
        if not (0 <= index < len(entries)):
            return "break"
        line = entries[index][0]
        txt = tab.get("text")
        if txt is None:
            return "break"
        if self._mc_has_extras(txt):
            self._mc_clear(txt, refresh_status=False)
        if self.fold_enabled:
            fold_starts = tab.get("fold_starts", {})
            expanded = False
            for sline in list(tab.get("folded_starts", set())):
                eline = fold_starts.get(sline)
                if eline is not None and sline < line <= eline:
                    self._expand_fold_at_line(tab, sline)
                    expanded = True
            if expanded:
                self._apply_fold_tags(tab)
        try:
            txt.mark_set(tk.INSERT, f"{line}.0")
            txt.tag_remove("sel", "1.0", tk.END)
            self._scroll_text_to_line(txt, line, 2)
            txt.focus_set()
        except tk.TclError:
            return "break"
        self._update_status()
        self._update_caret_line()
        self._update_line_numbers()
        self._sync_scrollbars()
        return "break"
    def _goto_relative_bookmark(self, direction, event=None):
        tab = None
        try:
            if self.tabs:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    tab = self.tabs[idx]
        except Exception:
            tab = None
        entries = self._bookmark_entries(tab)
        if not entries:
            return "break"
        try:
            cur_line = int(self.text.index(tk.INSERT).split(".")[0])
        except tk.TclError:
            cur_line = 1
        if direction > 0:
            target = next((i for i, (ln, _m) in enumerate(entries) if ln > cur_line), 0)
        else:
            target = next((i for i in range(len(entries) - 1, -1, -1) if entries[i][0] < cur_line), len(entries) - 1)
        return self._goto_bookmark(target)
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
        moved_cursor = False

        if line in target_tab.get("folded_starts", set()):
            self._expand_fold_at_line(target_tab, line)
        else:
            self._expand_folds_in_range(target_tab, line + 1, end_line)
            txt = target_tab["text"]
            end_idx = f"{end_line + 1}.0"
            try:
                txt.tag_add("folded", f"{line+1}.0", end_idx)
                txt.tag_raise("folded")
                moved_cursor = self._ensure_cursor_visible_after_fold(txt, line, end_idx)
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
        if moved_cursor:
            self._update_status()
            self._update_caret_line()
        return "break"
    def toggle_syntax_highlight(self):
        self.syntax_enabled = not self.syntax_enabled
        self._highlight_all_visible_panes()
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def toggle_folding(self):
        self.fold_enabled = not self.fold_enabled
        if not self.fold_enabled:
            for tab in self._all_tabs():
                self._clear_all_folds(tab)
            self._refresh_visible_gutters()
            self._refresh_visible_scrollbars()
        else:
            self._highlight_all_visible_panes()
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
        self._sync_language_dependent_panels()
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
            self._highlight_all_visible_panes()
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
    def toggle_autocomplete(self):
        self.autocomplete_enabled = not getattr(self, "autocomplete_enabled", True)
        if not self.autocomplete_enabled:
            self._ac_close()
        self.cfg["autocomplete_enabled"] = self.autocomplete_enabled
        if self.active_menu: self.active_menu.refresh_states()
        self._dump_and_save_cfg()
    def on_return_key(self, event=None):
        if self._mc_has_extras():
            return self._mc_enter(event)
        if (not self.auto_indent or self.read_only_mode or
                not detect_cpp(self.filename)):
            return None
        self._expand_folds_for_edit()
        res = self._mc_run("enter", see=True)
        if res and res.get("ok") and res.get("handled"):
            return "break"
        return None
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
            c = DARK if self.dark_on else LIGHT
            forced = self._forced_lexer_name or ""
            if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
                forced = ""
            colors = []
            for tid in range(27):
                tag_name = TAG_BY_ID.get(tid)
                colors.append(c.get(tag_name) if tag_name else None)
            body = self.core.export_html_body(content, self.filename or "", forced, colors)
            if not body:
                raise RuntimeError("Native HTML export failed")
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
            new_line = self.core.remove_line_numbers(line_text)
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
        data = pickle.loads(pickled_html)
        if isinstance(data, dict):
            html = data.get("html", "")
            preview_dark = bool(data.get("dark", False))
            title_bg = data.get("title_bg") or ("#1e1e1e" if preview_dark else "#ffffff")
            title_fg = data.get("title_fg") or ("#d4d4d4" if preview_dark else "#1f2328")
            page_bg = data.get("page_bg") or ("#1e1e1e" if preview_dark else "#ffffff")
        else:
            html = data or ""
            preview_dark = False
            title_bg = "#ffffff"
            title_fg = "#1f2328"
            page_bg = "#ffffff"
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
        window = webview.create_window("Markdown Preview", html=html, width=900, height=650,
                                       resizable=True, background_color=page_bg)
        window.expose(open_external)
        window.expose(open_in_edge)

        def _preview_hwnd():
            hwnd = None
            try:
                native = getattr(window, "native", None)
                if native is not None:
                    handle = getattr(native, "Handle", None)
                    if handle is not None:
                        try:
                            hwnd = int(handle.ToInt64())
                        except Exception:
                            hwnd = int(handle)
            except Exception:
                hwnd = None
            if not hwnd:
                hwnd = _find_window_by_pid_title(os.getpid(), "Markdown Preview")
            return hwnd
        def _pre_show_titlebar():
            try:
                hwnd = _preview_hwnd()
                if hwnd:
                    apply_hwnd_titlebar_theme(hwnd, preview_dark, title_bg, title_fg)
            except Exception:
                pass
        try:
            window.events.before_show += _pre_show_titlebar
        except Exception:
            pass

        def _apply_preview_titlebar_theme():
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.windll.user32
                user32.IsWindowVisible.argtypes = [wintypes.HWND]
                def _is_visible(h):
                    try:
                        return bool(user32.IsWindowVisible(wintypes.HWND(int(h))))
                    except Exception:
                        return True
            except Exception:
                def _is_visible(h):
                    return True
            hwnd = None
            deadline = time.time() + 20.0
            while time.time() < deadline:
                cand = _preview_hwnd()
                if cand and _is_visible(cand):
                    hwnd = cand
                    apply_hwnd_titlebar_theme(hwnd, preview_dark, title_bg, title_fg)
                    break
                time.sleep(0.1)
            if hwnd:
                for delay in (0.2, 0.4, 0.8, 1.2):
                    time.sleep(delay)
                    cur = _preview_hwnd() or hwnd
                    apply_hwnd_titlebar_theme(cur, preview_dark, title_bg, title_fg)

        webview.start(_apply_preview_titlebar_theme)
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
        try:
            app._cancel_pending_loads()
        except Exception:
            pass
        for attr in ("_theme_check_id", "_recount_id", "_syntax_delay_id",
                     "_ws_rebuild_id", "_find_rebuild_id", "_file_watch_id"):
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
    def create(filename=None, restore_session=True, payload=None):
        win = tk.Toplevel(dummy_root)
        win.withdraw() 
        app = Notepad(win, restore_session=restore_session)
        window_list.append(app)
        win.protocol("WM_DELETE_WINDOW", lambda w=win,a=app: on_close_win(w,a))
        if payload is not None:
            win.after(10, lambda p=payload, a=app: a._open_tab_from_payload(p))
        elif filename and os.path.isfile(filename):
            win.after(10, lambda p=filename: _load_file_async(app, p))
        set_win_title_theme(win, app.dark_on)
        win.deiconify() 
        win.after(10, app.create_app_icon)
        win.after(10, lambda: set_win_title_theme(win, app.dark_on))
        return app
    def create_with_tab(payload):
        return create(None, restore_session=False, payload=payload)
    dummy_root._new_editor = create
    dummy_root._new_editor_with_tab = create_with_tab
    argfile = sys.argv[1] if len(sys.argv)>=2 else None
    create(argfile)
    dummy_root.mainloop()
if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
