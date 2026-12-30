import bisect
import codecs
import datetime
import hashlib
import math
import os
import struct
import tkinter as tk
from tkinter import filedialog, font as tkfont
import zlib
from .binary_core import get_binary_core
from .ui import ModernScrollbar, Splitter, create_flat_button

BINARY_EXTS = {
    ".bin", ".dat", ".exe", ".dll", ".sys", ".obj", ".o", ".lib", ".a", ".so", ".dylib",
    ".class", ".pyc", ".pyo", ".wasm", ".zip", ".7z", ".rar", ".gz", ".tar", ".bz2", ".xz",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff",
    ".pdf", ".docx", ".xlsx", ".pptx", ".mp3", ".wav", ".flac", ".ogg",
    ".mp4", ".mkv", ".avi", ".mov", ".ttf", ".otf", ".woff", ".woff2",
    ".db", ".sqlite", ".sqlite3", ".lnk", ".res", ".pdb",
}
BINARY_FILE_TYPES = [
    ("Binary Files", "*.bin;*.dat;*.exe;*.dll;*.sys;*.obj;*.lib;*.zip;*.7z;*.rar;*.png;*.jpg;*.jpeg;*.gif;*.ico;*.pdf"),
    ("All Files (*.*)", "*.*"),
]

def is_binary_file(path):
    try:
        return bool(get_binary_core().is_binary_file(path))
    except Exception:
        pass
    try:
        with open(path, "rb") as f:
            sample = f.read(8192)
    except OSError:
        return False
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    try:
        if os.path.splitext(path)[1].lower() in BINARY_EXTS:
            return True
    except Exception:
        pass
    if not sample:
        return False
    if b"\x00" in sample:
        return True
    controls = sum(1 for b in sample if b < 32 and b not in (9, 10, 12, 13))
    return (controls / len(sample)) > 0.10

BINARY_INSPECT_SPAN = 16
def detect_binary_format(data):
    return get_binary_core().detect_binary_format(data)
def binary_entropy(data):
    return get_binary_core().binary_entropy(data)
def format_byte_size(size):
    return get_binary_core().format_byte_size(size)
def _binary_sanitize_text(text, limit=32):
    out = []
    for ch in text:
        code = ord(ch)
        if ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif code < 32 or code == 127:
            out.append(f"\\x{code:02X}")
        elif code == 0xFEFF:
            out.append("\\uFEFF")
        elif 0xD800 <= code <= 0xDFFF:
            out.append("?")
        elif code < 127 or code >= 160:
            out.append(ch)
        else:
            out.append(f"\\x{code:02X}")
        if len(out) >= limit:
            out.append("…")
            break
    return "".join(out) if out else "(empty)"
def _binary_decode_ascii(data, limit=32):
    return get_binary_core().binary_decode_ascii(data, limit)
def _binary_decode_text(data, codec_name, align=1, limit=32):
    if not data:
        return "--"
    usable = data[:max(0, (len(data) // align) * align)]
    if not usable:
        return "--"
    try:
        decoder = codecs.getincrementaldecoder(codec_name)(errors="replace")
        text = decoder.decode(usable, final=False)
    except Exception:
        try:
            text = usable.decode(codec_name, errors="replace")
        except Exception:
            return "--"
    if not text:
        try:
            text = usable.decode(codec_name, errors="replace")
        except Exception:
            return "--"
        if not text:
            return "--"
    return _binary_sanitize_text(text, limit)
def _binary_fmt_float(value, digits=0):
    if value is None:
        return "--"
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if value == 0.0:
        return "0"
    text = repr(float(value))
    if text.endswith(".0"):
        text = text[:-2]
    return text
def _binary_float_bits(data, n, endian, kind):
    if len(data) < n:
        return "--"
    chunk = bytes(data[:n])
    fmt_prefix = "<" if endian == "little" else ">"
    try:
        if kind == "f16":
            value = struct.unpack(fmt_prefix + "e", chunk)[0]
            digits = 7
        elif kind == "bf16":
            raw = int.from_bytes(chunk, endian)
            value = struct.unpack("<f", struct.pack("<I", raw << 16))[0]
            digits = 9
        elif kind == "f32":
            value = struct.unpack(fmt_prefix + "f", chunk)[0]
            digits = 9
        else:
            value = struct.unpack(fmt_prefix + "d", chunk)[0]
            digits = 12
    except (struct.error, OverflowError, ValueError):
        return "--"
    return _binary_fmt_float(value, digits)
def _binary_int(data, n, endian, signed):
    if len(data) < n:
        return "--"
    return str(int.from_bytes(bytes(data[:n]), endian, signed=signed))
def _binary_decode_uleb128(data):
    if not data:
        return None, 0
    result = 0
    shift = 0
    for index, b in enumerate(data[:10]):
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, index + 1
        shift += 7
    return None, 0
def _binary_decode_sleb128(data):
    if not data:
        return None, 0
    result = 0
    shift = 0
    for index, b in enumerate(data[:10]):
        result |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            if b & 0x40:
                result |= -(1 << shift)
            return result, index + 1
    return None, 0
def _format_leb128(value, consumed):
    if value is None:
        return "--"
    suffix = "byte" if consumed == 1 else "bytes"
    return f"{value}  ({consumed} {suffix})"
def format_binary_guid(data):
    return get_binary_core().format_binary_guid(data)
def build_binary_inspector_sections(buf, offset=0, total_size=None, file_type=None,
                                    modified_text="", header_hex=""):
    buf = bytes(buf or b"")
    offset = max(0, int(offset))
    if total_size is None:
        total_size = offset + len(buf)
    total_size = max(0, int(total_size))
    rows = []
    def section(title):
        rows.append(("section", str(title), ""))
    def row(label, value):
        rows.append(("row", str(label), "--" if value is None or value == "" else str(value)))
    width = max(8, len(f"{max(0, total_size - 1):X}")) if total_size > 0 else 8
    section("Cursor")
    row("Offset", f"0x{offset:0{width}X}  ({offset:,})")
    if total_size <= 0:
        row("Position", "Empty file")
        row("Index", "0 / 0")
    elif offset >= total_size:
        row("Position", "End of file")
        row("Index", f"{total_size:,} / {total_size:,}")
    else:
        row("Position", f"Row {offset // 16 + 1}, Col {offset % 16 + 1}")
        row("Index", f"{offset + 1:,} / {total_size:,}")
    section("Value")
    b0 = buf[0] if buf else None
    row("Hex", f"0x{b0:02X}" if b0 is not None else "--")
    row("Binary", f"{b0:08b}" if b0 is not None else "--")
    row("Octal", format(b0, "o") if b0 is not None else "--")
    row("uint8", str(b0) if b0 is not None else "--")
    row("int8", str(b0 - 256 if b0 >= 128 else b0) if b0 is not None else "--")
    for bits, n in ((16, 2), (24, 3), (32, 4), (64, 8)):
        for signed, prefix in ((False, "uint"), (True, "int")):
            for endian, tag in (("little", "LE"), ("big", "BE")):
                row(f"{prefix}{bits} {tag}", _binary_int(buf, n, endian, signed))
    for label, decoder in (("ULEB128", _binary_decode_uleb128), ("SLEB128", _binary_decode_sleb128)):
        value, consumed = decoder(buf)
        row(label, _format_leb128(value, consumed))
    for kind, label in (("f16", "float16"), ("bf16", "bfloat16"), ("f32", "float32"), ("f64", "float64")):
        n = 2 if kind in ("f16", "bf16") else (4 if kind == "f32" else 8)
        for endian, tag in (("little", "LE"), ("big", "BE")):
            row(f"{label} {tag}", _binary_float_bits(buf, n, endian, kind))
    row("GUID", format_binary_guid(buf))
    section("Text")
    row("ASCII", _binary_decode_ascii(buf))
    row("UTF-8", _binary_decode_text(buf, "utf-8"))
    row("UTF-16 LE", _binary_decode_text(buf, "utf-16-le", align=2))
    row("UTF-16 BE", _binary_decode_text(buf, "utf-16-be", align=2))
    row("UTF-32 LE", _binary_decode_text(buf, "utf-32-le", align=4))
    row("UTF-32 BE", _binary_decode_text(buf, "utf-32-be", align=4))
    row("GB18030", _binary_decode_text(buf, "gb18030"))
    row("BIG5", _binary_decode_text(buf, "big5"))
    row("Shift-JIS", _binary_decode_text(buf, "shift_jis"))
    row("EUC-KR", _binary_decode_text(buf, "cp949"))
    row("Windows-1252", _binary_decode_text(buf, "windows-1252"))
    section("File")
    row("Type", file_type or ("Empty file" if total_size <= 0 else "Binary data"))
    row("Size", format_byte_size(total_size))
    row("Modified", modified_text or "--")
    row("Header", header_hex or "--")
    return rows
class BinaryEditorWindow(tk.Toplevel):
    BPR = 16
    def __init__(self, parent, path=None, dark=False, on_close=None, on_saved=None, api=None):
        super().__init__(parent)
        self.parent = parent
        self._api = api
        self.dark = bool(dark)
        self.on_close = on_close
        self.on_saved = on_saved
        self.path = None
        self.modified = False
        self.size = 0
        self.sel_offset = 0
        self.sel_nibble = 0
        self.active_col = "hex"
        self.top_row = 0
        self._visible_rows = 1
        self._flat_buttons = []
        self._closed_notified = False
        self.load_ok = True
        self._file_type = "Empty file"
        self._file_header_hex = "--"
        self._file_modified_text = "--"
        self._profile_dirty = True
        self._inspector_rows = []
        self._inspector_window = None
        self.find_mode = "hex"
        self.matches = []
        self.match_len = 0
        self.match_index = -1
        self._match_key = None
        self._font = tkfont.Font(family="Consolas", size=11)
        self._char_w = self._font.measure("0")
        self._line_h = self._font.metrics("linespace") + 6
        self._offset_chars = 8
        self._core = get_binary_core()
        self._handle = self._core.binary_create()
        if not self._handle:
            self.load_ok = False
            self.after_idle(self.destroy)
            return
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self.bind("<Control-s>", self._event_ctrl_s)
        self.bind("<Control-S>", self._event_ctrl_s)
        self.bind("<Control-z>", self._event_undo)
        self.bind("<Control-Z>", self._event_redo)
        self.bind("<Control-y>", self._event_redo)
        self.bind("<Control-Y>", self._event_redo)
        self.bind("<F3>", self._event_find_next)
        self.bind("<Shift-F3>", self._event_find_prev)
        self.bind("<MouseWheel>", self._on_window_mousewheel, add="+")
        self.update_idletasks()
        sw, sh = parent.winfo_screenwidth(), parent.winfo_screenheight()
        w = max(900, min(1160, sw - 80))
        h = max(460, min(680, sh - 120))
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        self.minsize(min(980, max(760, sw - 40)), min(480, max(360, sh - 80)))
        self._api.set_window_title_theme(self, self.dark)
        if path:
            if not self.load_path(path):
                self.load_ok = False
                self.after_idle(self.destroy)
        else:
            self._update_title()
            self._redraw()
            self._update_status()

    def _theme_colors(self):
        return self._api.get_theme_colors(self.dark)

    @property
    def data(self):
        if not getattr(self, "_handle", None):
            return bytearray()
        try:
            return bytearray(self._core.binary_get_data(self._handle))
        except Exception:
            return bytearray()

    def _make_button(self, parent, text, command):
        btn, apply_style = create_flat_button(
            parent, text, command, self._theme_colors
        )
        self._flat_buttons.append(apply_style)
        return btn

    def _build_ui(self):
        c = self._theme_colors()
        self.configure(bg=c["bg"])
        self.toolbar = tk.Frame(self, bg=c["bg"])
        self.toolbar.pack(fill="x", padx=8, pady=(8, 4))
        for label, cmd in (
            ("Open...", self.open_dialog),
            ("Save", self.save),
            ("Save As...", self.save_as),
            ("Undo", self.undo),
            ("Redo", self.redo),
            ("Insert Byte", self._insert_byte),
            ("Delete Byte", self._delete_byte),
            ("File Info...", self.show_file_info),
        ):
            btn = self._make_button(self.toolbar, label, cmd)
            btn.pack(side="left", padx=2)

        self.navbar = tk.Frame(self, bg=c["bg"])
        self.navbar.pack(fill="x", padx=8, pady=(0, 4))
        self.offset_label = tk.Label(
            self.navbar, text="Offset:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)
        )
        self.offset_label.pack(side="left", padx=(0, 4))
        self.offset_var = tk.StringVar(value="00000000")
        self.offset_entry = tk.Entry(
            self.navbar, textvariable=self.offset_var, width=12,
            bg=c["entry_bg"], fg=c["fg"], insertbackground=c["insert"],
            relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Consolas", 10),
        )
        self.offset_entry.pack(side="left", padx=2)
        self.offset_entry.bind("<Return>", self._event_goto_offset)
        self.go_btn = self._make_button(self.navbar, "Go", self._goto_offset_entry)
        self.go_btn.pack(side="left", padx=2)

        self.findbar = tk.Frame(self, bg=c["bg"])
        self.findbar.pack(fill="x", padx=8, pady=(0, 6))
        self.find_label = tk.Label(
            self.findbar, text="Find:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)
        )
        self.find_label.pack(side="left", padx=(0, 4))
        self.find_var = tk.StringVar(value="")
        self.find_entry = tk.Entry(
            self.findbar, textvariable=self.find_var, width=26,
            bg=c["entry_bg"], fg=c["fg"], insertbackground=c["insert"],
            relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Consolas", 10),
        )
        self.find_entry.pack(side="left", padx=2)
        self.find_entry.bind("<Return>", self._event_find_next)
        self.find_mode_btn = self._make_button(self.findbar, "Hex", self._toggle_find_mode)
        self.find_mode_btn.pack(side="left", padx=2)
        self.find_next_btn = self._make_button(self.findbar, "Find Next", self._find_next)
        self.find_next_btn.pack(side="left", padx=2)
        self.find_prev_btn = self._make_button(self.findbar, "Find Prev", self._find_prev)
        self.find_prev_btn.pack(side="left", padx=2)
        self.replace_label = tk.Label(
            self.findbar, text="Replace:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)
        )
        self.replace_label.pack(side="left", padx=(10, 4))
        self.replace_var = tk.StringVar(value="")
        self.replace_entry = tk.Entry(
            self.findbar, textvariable=self.replace_var, width=22,
            bg=c["entry_bg"], fg=c["fg"], insertbackground=c["insert"],
            relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Consolas", 10),
        )
        self.replace_entry.pack(side="left", padx=2)
        self.replace_entry.bind("<Return>", self._event_replace_all)
        self.replace_all_btn = self._make_button(self.findbar, "Replace All", self._replace_all)
        self.replace_all_btn.pack(side="left", padx=2)

        self.status_frame = tk.Frame(self, bg=c["status_bg"])
        self.status_frame.pack(fill="x", side="bottom")
        self.status_label = tk.Label(
            self.status_frame, text="", bg=c["status_bg"], fg=c["status_fg"],
            font=("Consolas", 9), anchor="w"
        )
        self.status_label.pack(side="left", padx=10, pady=4)
        self.match_label = tk.Label(
            self.status_frame, text="", bg=c["status_bg"], fg=c["status_fg"],
            font=("Consolas", 9), anchor="e"
        )
        self.match_label.pack(side="right", padx=10, pady=4)

        self.viewer = tk.Frame(self, bg=c["bg"])
        self.viewer.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.viewer.rowconfigure(0, weight=1)
        self.viewer.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            self.viewer, bg=c["bg"], highlightthickness=0, bd=0,
            takefocus=1, cursor="xterm"
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar = ModernScrollbar(self.viewer, orient=tk.VERTICAL, command=self._hex_yview)
        self.vbar.update_theme(c["bg"], c["border"], c["active_bg"])
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.canvas.bind("<Configure>", lambda e: self._redraw())
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Key>", self._on_key)
        self.vbar.bind("<MouseWheel>", self._on_mousewheel, add="+")
        self.viewer.bind("<Configure>", self._on_viewer_configure, add="+")
        self._build_inspector(c)

    def _build_inspector(self, c):
        self.inspector_width = 328
        self._inspector_drag = None
        self._inspector_drag_blanks = []
        self.inspector_splitter = Splitter(
            self.viewer, orient="v", dark=self.dark, bg=c["bg"], colors=c,
            on_drag_start=self._on_inspector_split_start,
            on_drag=self._on_inspector_split_drag,
            on_drag_end=self._on_inspector_split_end,
        )
        self.inspector_splitter.grid(row=0, column=2, sticky="ns")
        self.inspector_splitter.bind("<Double-Button-1>", self._reset_inspector_width)
        self.inspector_frame = tk.Frame(
            self.viewer, bg=c["entry_bg"], width=self.inspector_width,
            highlightthickness=1, highlightbackground=c["border"],
            highlightcolor=c["border"]
        )
        self.inspector_frame.grid(row=0, column=3, sticky="ns")
        self.inspector_frame.grid_propagate(False)
        self.inspector_frame.pack_propagate(False)
        self.inspector_header = tk.Frame(self.inspector_frame, bg=c["entry_bg"])
        self.inspector_header.pack(fill="x", padx=12, pady=(10, 4))
        self.inspector_title = tk.Label(
            self.inspector_header, text="Data Inspector", bg=c["entry_bg"],
            fg=c["fg"], font=("Segoe UI", 10, "bold"), anchor="w"
        )
        self.inspector_title.pack(side="left")
        body = tk.Frame(self.inspector_frame, bg=c["entry_bg"])
        self.inspector_body = body
        body.pack(fill="both", expand=True)
        self.inspector_canvas = tk.Canvas(
            body, bg=c["entry_bg"], highlightthickness=0, bd=0, takefocus=0
        )
        self.inspector_vbar = ModernScrollbar(
            body, orient=tk.VERTICAL, command=self.inspector_canvas.yview
        )
        self.inspector_vbar.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.inspector_vbar.pack(side="right", fill="y")
        self.inspector_canvas.pack(side="left", fill="both", expand=True)
        self.inspector_canvas.configure(yscrollcommand=self.inspector_vbar.set)
        self.inspector_inner = tk.Frame(self.inspector_canvas, bg=c["entry_bg"])
        self._inspector_window = self.inspector_canvas.create_window(
            (0, 0), window=self.inspector_inner, anchor="nw"
        )
        for widget in (
            self.inspector_frame, self.inspector_header, self.inspector_title,
            self.inspector_body, self.inspector_canvas, self.inspector_vbar,
            self.inspector_inner,
        ):
            self._bind_inspector_wheel(widget)
        self.inspector_canvas.bind("<Configure>", self._on_inspector_canvas_configure)
        self.inspector_inner.bind("<Configure>", self._on_inspector_inner_configure)
        self._inspector_rows = []
        sections = build_binary_inspector_sections(b"", 0, 0, "Empty file", "--", "--")
        row_index = 0
        for kind, label, value in sections:
            if kind == "section":
                lbl = tk.Label(
                    self.inspector_inner, text=label.upper(), bg=c["entry_bg"],
                    fg=c["line_num_fg"], font=("Segoe UI", 8, "bold"),
                    anchor="w", justify="left"
                )
                lbl.grid(row=row_index, column=0, columnspan=2, sticky="w",
                         padx=(12, 8), pady=(10 if row_index else 4, 2))
                self._bind_inspector_wheel(lbl)
                self._inspector_rows.append(("section", label, lbl, None))
            else:
                name_lbl = tk.Label(
                    self.inspector_inner, text=label, bg=c["entry_bg"],
                    fg=c["line_num_fg"], font=("Segoe UI", 9),
                    anchor="nw", justify="left"
                )
                val_lbl = tk.Label(
                    self.inspector_inner, text=value, bg=c["entry_bg"],
                    fg=c["fg"], font=("Consolas", 9),
                    anchor="nw", justify="left"
                )
                name_lbl.grid(row=row_index, column=0, sticky="nw", padx=(12, 8), pady=1)
                val_lbl.grid(row=row_index, column=1, sticky="nw", padx=(0, 10), pady=1)
                self._bind_inspector_wheel(name_lbl)
                self._bind_inspector_wheel(val_lbl)
                self._inspector_rows.append(("row", label, name_lbl, val_lbl))
            row_index += 1
        self.inspector_inner.columnconfigure(0, minsize=94)
        self.inspector_inner.columnconfigure(1, weight=1)

    def _bind_inspector_wheel(self, widget):
        try:
            widget.bind("<MouseWheel>", self._on_inspector_mousewheel, add="+")
        except tk.TclError:
            pass

    def _widget_path(self, widget):
        if widget is None:
            return ""
        try:
            return str(widget)
        except Exception:
            return ""

    def _widget_in_inspector(self, widget):
        frame = getattr(self, "inspector_frame", None)
        if frame is None or widget is None:
            return False
        path = self._widget_path(widget)
        frame_path = self._widget_path(frame)
        return bool(frame_path) and (path == frame_path or path.startswith(frame_path + "."))

    def _widget_in_hex_area(self, widget):
        if widget is None:
            return False
        path = self._widget_path(widget)
        canvas = getattr(self, "canvas", None)
        vbar = getattr(self, "vbar", None)
        return bool(path) and path in (self._widget_path(canvas), self._widget_path(vbar))

    def _pointer_over_inspector(self, event):
        if self._widget_in_inspector(getattr(event, "widget", None)):
            return True
        try:
            under = self.winfo_containing(
                getattr(event, "x_root", -1), getattr(event, "y_root", -1)
            )
        except Exception:
            under = None
        return self._widget_in_inspector(under)

    def _inspector_limits(self):
        try:
            viewer_w = int(self.viewer.winfo_width())
        except (tk.TclError, ValueError):
            viewer_w = 0
        min_w = 220
        max_w = 560 if viewer_w <= 1 else max(min_w, min(560, viewer_w - 360))
        return min_w, max_w

    def _set_inspector_width(self, width):
        if not getattr(self, "inspector_frame", None):
            return
        try:
            new_w = int(width)
        except (TypeError, ValueError):
            return
        min_w, max_w = self._inspector_limits()
        new_w = max(min_w, min(max_w, new_w))
        if new_w == getattr(self, "inspector_width", None):
            return
        self.inspector_width = new_w
        try:
            self.inspector_frame.configure(width=new_w)
            self.inspector_frame.update_idletasks()
        except tk.TclError:
            pass

    def _split_event_x(self, event):
        x = getattr(event, "x_root", None)
        if x is None:
            x = getattr(event, "x", 0)
        try:
            return int(x or 0)
        except (TypeError, ValueError):
            return 0

    def _clear_inspector_drag_blanks(self):
        for blank in getattr(self, "_inspector_drag_blanks", []):
            try:
                blank.destroy()
            except Exception:
                pass
        self._inspector_drag_blanks = []

    def _show_inspector_drag_blanks(self):
        self._clear_inspector_drag_blanks()
        c = self._theme_colors()
        targets = []
        if getattr(self, "canvas", None) is not None:
            targets.append((self.canvas, c["bg"]))
        if getattr(self, "vbar", None) is not None:
            targets.append((self.vbar, c["bg"]))
        if getattr(self, "inspector_frame", None) is not None:
            targets.append((self.inspector_frame, c["entry_bg"]))
        for parent, bg in targets:
            try:
                blank = tk.Frame(parent, bg=bg, bd=0, highlightthickness=0)
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._inspector_drag_blanks.append(blank)
            except tk.TclError:
                pass

    def _on_inspector_split_start(self, event):
        self._inspector_drag = (self._split_event_x(event), int(self.inspector_width))
        self._show_inspector_drag_blanks()

    def _on_inspector_split_drag(self, event):
        if self._inspector_drag is None:
            return
        start_x, start_width = self._inspector_drag
        delta = start_x - self._split_event_x(event)
        self._set_inspector_width(start_width + delta)

    def _on_inspector_split_end(self, event=None):
        self._clear_inspector_drag_blanks()
        self._inspector_drag = None
        try:
            self.update_idletasks()
            self._redraw()
            self._on_inspector_canvas_configure()
            self._on_inspector_inner_configure()
        except tk.TclError:
            pass

    def _reset_inspector_width(self, event=None):
        self._inspector_drag = None
        self._clear_inspector_drag_blanks()
        self._set_inspector_width(328)
        try:
            self.update_idletasks()
            self._redraw()
            self._on_inspector_canvas_configure()
            self._on_inspector_inner_configure()
        except tk.TclError:
            pass
        return "break"

    def _on_viewer_configure(self, event=None):
        if getattr(self, "inspector_frame", None):
            self._set_inspector_width(self.inspector_width)

    def _on_inspector_canvas_configure(self, event=None):
        if not getattr(self, "inspector_canvas", None):
            return
        width = max(120, event.width if event is not None else self.inspector_canvas.winfo_width())
        self.inspector_canvas.itemconfigure(self._inspector_window, width=width)
        wrap = max(80, width - 122)
        for kind, _label, _lbl, val_lbl in getattr(self, "_inspector_rows", []):
            if kind == "row" and val_lbl is not None:
                val_lbl.configure(wraplength=wrap)

    def _on_inspector_inner_configure(self, event=None):
        if not getattr(self, "inspector_canvas", None):
            return
        try:
            self.inspector_canvas.configure(scrollregion=self.inspector_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_inspector_mousewheel(self, event):
        if not getattr(self, "inspector_canvas", None):
            return "break"
        delta = getattr(event, "delta", 0)
        if not delta:
            return "break"
        try:
            steps = -3 if delta > 0 else 3
            self.inspector_canvas.yview_scroll(steps, "units")
        except tk.TclError:
            pass
        return "break"

    def _read_bytes(self, start, count):
        if not getattr(self, "_handle", None) or start < 0 or count <= 0:
            return b""
        out = bytearray()
        for index in range(int(count)):
            value = self._core.binary_get_byte(self._handle, int(start) + index)
            if value < 0:
                break
            out.append(value & 0xFF)
        return bytes(out)

    def _refresh_file_profile_light(self):
        size = self._size()
        header = self._read_bytes(0, 64)
        self._file_type = detect_binary_format(header) if size > 0 else "Empty file"
        self._file_header_hex = " ".join(f"{b:02X}" for b in header[:8]) if header else "--"
        self._file_modified_text = "--"
        if self.path and os.path.isfile(self.path):
            try:
                self._file_modified_text = datetime.fromtimestamp(
                    os.path.getmtime(self.path)
                ).strftime("%Y-%m-%d %H:%M:%S")
            except OSError:
                pass
        self._profile_dirty = False

    def _update_inspector(self):
        if not getattr(self, "inspector_canvas", None) or not getattr(self, "_inspector_rows", None):
            return
        try:
            st = self._sync_state()
            size = int(st["size"])
            off = int(st["offset"])
            buf = self._read_bytes(off, BINARY_INSPECT_SPAN) if off < size else b""
            sections = build_binary_inspector_sections(
                buf, off, size, self._file_type, self._file_modified_text,
                self._file_header_hex
            )
            for item, widget_row in zip(sections, self._inspector_rows):
                kind, label, value = item
                w_kind, w_label, _name_widget, val_widget = widget_row
                if kind != w_kind or label != w_label:
                    continue
                if kind == "row" and val_widget is not None:
                    if val_widget.cget("text") != value:
                        val_widget.configure(text=value)
        except (tk.TclError, KeyError, ValueError, TypeError):
            pass

    def _style_inspector(self, c):
        if not getattr(self, "inspector_frame", None):
            return
        try:
            self.inspector_frame.configure(
                bg=c["entry_bg"], highlightbackground=c["border"],
                highlightcolor=c["border"]
            )
            self.inspector_header.configure(bg=c["entry_bg"])
            self.inspector_title.configure(bg=c["entry_bg"], fg=c["fg"])
            for w in (self.inspector_body, self.inspector_canvas, self.inspector_inner):
                w.configure(bg=c["entry_bg"])
            for kind, _label, name_widget, val_widget in self._inspector_rows:
                if kind == "section":
                    name_widget.configure(bg=c["entry_bg"], fg=c["line_num_fg"])
                else:
                    name_widget.configure(bg=c["entry_bg"], fg=c["line_num_fg"])
                    val_widget.configure(bg=c["entry_bg"], fg=c["fg"])
            self.inspector_vbar.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        except tk.TclError:
            pass

    def apply_theme(self, dark):
        self.dark = bool(dark)
        c = self._theme_colors()
        self.configure(bg=c["bg"])
        for w in (self.toolbar, self.navbar, self.findbar, self.viewer):
            try:
                w.configure(bg=c["bg"])
            except tk.TclError:
                pass
        try:
            self.status_frame.configure(bg=c["status_bg"])
            self.status_label.configure(bg=c["status_bg"], fg=c["status_fg"])
            self.match_label.configure(bg=c["status_bg"], fg=c["status_fg"])
            for lbl in (self.offset_label, self.find_label, self.replace_label):
                lbl.configure(bg=c["bg"], fg=c["fg"])
            for ent in (self.offset_entry, self.find_entry, self.replace_entry):
                ent.configure(
                    bg=c["entry_bg"], fg=c["fg"], insertbackground=c["insert"],
                    highlightbackground=c["entry_border"], highlightcolor=c["active_bg"]
                )
            self.canvas.configure(bg=c["bg"])
            self.vbar.update_theme(c["bg"], c["border"], c["active_bg"])
            self.inspector_splitter.update_theme(self.dark, c["bg"], c)
            self._style_inspector(c)
            for style_fn in self._flat_buttons:
                try:
                    style_fn()
                except Exception:
                    pass
            self._api.set_window_title_theme(self, self.dark)
            self._redraw()
        except tk.TclError:
            pass

    def _sync_state(self):
        if not getattr(self, "_handle", None):
            st = {"size": 0, "offset": 0, "nibble": 0, "col": "hex",
                  "modified": False, "undo": 0, "redo": 0}
        else:
            st = self._core.binary_get_state(self._handle)
        self.size = int(st["size"])
        self.sel_offset = int(st["offset"])
        self.sel_nibble = int(st["nibble"])
        self.active_col = "ascii" if st.get("col") == "ascii" else "hex"
        self.modified = bool(st["modified"])
        return st

    def _update_title(self):
        name = os.path.basename(self.path) if self.path else "Untitled.bin"
        mark = " *" if self.modified else ""
        self.title(f"{name}{mark} - Binary Editor")

    def _offset_width(self, size=None):
        if size is None:
            size = self._sync_state()["size"]
        return max(8, len(f"{max(0, int(size)):X}"))

    def _update_status(self):
        if getattr(self, "_profile_dirty", False):
            try:
                self._refresh_file_profile_light()
            except Exception:
                self._profile_dirty = False
        st = self._sync_state()
        size = st["size"]
        off = st["offset"]
        byte_text = "--"
        if 0 <= off < size:
            b = self._core.binary_get_byte(self._handle, off)
            if b >= 0:
                byte_text = f"0x{b:02X}"
        width = self._offset_width(size)
        self.status_label.config(
            text=f"Offset: 0x{off:0{width}X}   Byte: {byte_text}   Size: {size} bytes"
        )
        self._update_inspector()

    def _total_rows(self, size=None):
        if size is None:
            size = self.size
        return max(1, (int(size) + self.BPR - 1) // self.BPR)

    def _update_scrollbar(self, total_rows=None, vis=None):
        total_rows = total_rows or self._total_rows()
        vis = vis or max(1, self._visible_rows)
        if total_rows <= vis:
            self.vbar.set(0.0, 1.0)
        else:
            first = self.top_row / total_rows
            last = min(1.0, (self.top_row + vis) / total_rows)
            self.vbar.set(first, last)

    def _redraw(self):
        try:
            if not self.winfo_exists() or not getattr(self, "_handle", None):
                return
            cw = self.canvas.winfo_width()
            ch = self.canvas.winfo_height()
            if cw <= 1 or ch <= 1:
                return
            c = self._theme_colors()
            f = self._font
            char_w = max(6, f.measure("0"))
            line_h = max(16, f.metrics("linespace") + 6)
            self._char_w = char_w
            self._line_h = line_h
            st = self._sync_state()
            size = st["size"]
            self._offset_chars = self._offset_width(size)
            total_rows = self._total_rows(size)
            pad_x = 12
            pad_y = 8
            vis = max(1, (ch - 2 * pad_y) // line_h)
            self._visible_rows = vis
            max_top = max(0, total_rows - vis)
            self.top_row = max(0, min(self.top_row, max_top))
            self.canvas.delete("all")
            off_x = pad_x
            hex_start = off_x + self._offset_chars * char_w + 2 * char_w
            hex_chars = self.BPR * 3
            ascii_start = hex_start + hex_chars * char_w + 2 * char_w
            rows = self._core.binary_render_rows(self._handle, self.top_row, vis, self.BPR)
            if not rows and size == 0 and self.top_row == 0:
                rows = [(0, "", "")]
            visible_matches = []
            if self.matches and self.match_len > 0 and size > 0:
                first_off = self.top_row * self.BPR
                last_off = min(size, (self.top_row + vis) * self.BPR)
                i0 = bisect.bisect_left(self.matches, first_off - self.match_len + 1)
                for idx in range(i0, len(self.matches)):
                    m = self.matches[idx]
                    if m >= last_off:
                        break
                    if m + self.match_len > first_off:
                        visible_matches.append((idx, m))
            for row_idx, row_info in enumerate(rows):
                base_off, hex_text, ascii_text = row_info
                y = pad_y + row_idx * line_h
                self.canvas.create_text(
                    off_x, y + line_h // 2, anchor="w",
                    text=f"{base_off:0{self._offset_chars}X}",
                    fill=c["line_num_fg"], font=f
                )
                for idx, m in visible_matches:
                    seg_s = max(m, base_off)
                    seg_e = min(m + self.match_len, base_off + self.BPR, size)
                    if seg_e <= seg_s:
                        continue
                    cur = (idx == self.match_index)
                    if self.dark:
                        bg = "#7a6520" if cur else "#4b4217"
                    else:
                        bg = "#ffd54f" if cur else "#fff2a8"
                    for off in range(seg_s, seg_e):
                        bi = off - base_off
                        if bi < 0 or bi >= self.BPR:
                            continue
                        bx = hex_start + bi * 3 * char_w + (char_w if bi >= 8 else 0)
                        self.canvas.create_rectangle(
                            bx - 1, y + 1, bx + 2 * char_w + 1, y + line_h,
                            fill=bg, outline=""
                        )
                        ax = ascii_start + bi * char_w
                        self.canvas.create_rectangle(
                            ax, y + 1, ax + char_w, y + line_h,
                            fill=bg, outline=""
                        )
                if self.sel_offset < size and base_off <= self.sel_offset < base_off + self.BPR:
                    bi = self.sel_offset - base_off
                    if self.active_col == "hex":
                        bx = hex_start + bi * 3 * char_w + (char_w if bi >= 8 else 0)
                        self.canvas.create_rectangle(
                            bx - 1, y + 1, bx + 2 * char_w + 1, y + line_h,
                            fill=c["select_bg"], outline=""
                        )
                    else:
                        ax = ascii_start + bi * char_w
                        self.canvas.create_rectangle(
                            ax, y + 1, ax + char_w, y + line_h,
                            fill=c["select_bg"], outline=""
                        )
                if hex_text:
                    self.canvas.create_text(
                        hex_start, y + line_h // 2, anchor="w",
                        text=hex_text, fill=c["fg"], font=f
                    )
                if ascii_text:
                    self.canvas.create_text(
                        ascii_start, y + line_h // 2, anchor="w",
                        text=ascii_text, fill=c["fg"], font=f
                    )
                if (self.sel_offset < size and base_off <= self.sel_offset < base_off + self.BPR
                        and self.active_col == "hex"):
                    bi = self.sel_offset - base_off
                    bx = hex_start + bi * 3 * char_w + (char_w if bi >= 8 else 0)
                    nx = bx + self.sel_nibble * char_w
                    self.canvas.create_line(
                        nx, y + line_h - 2, nx + char_w, y + line_h - 2,
                        fill=c["modified_bar"], width=2
                    )
            if self.sel_offset >= size:
                if size == 0 and self.top_row == 0:
                    self.canvas.create_line(
                        hex_start, pad_y + line_h - 2,
                        hex_start + char_w, pad_y + line_h - 2,
                        fill=c["modified_bar"], width=2
                    )
                elif size > 0:
                    last_row = (size - 1) // self.BPR
                    if self.top_row <= last_row < self.top_row + vis:
                        y = pad_y + (last_row - self.top_row) * line_h
                        idx = size % self.BPR
                        if idx == 0:
                            idx = self.BPR
                        if self.active_col == "hex":
                            bx = hex_start + idx * 3 * char_w + (char_w if idx >= 8 else 0)
                            self.canvas.create_line(
                                bx, y + line_h - 2, bx + char_w, y + line_h - 2,
                                fill=c["modified_bar"], width=2
                            )
                        else:
                            ax = ascii_start + idx * char_w
                            self.canvas.create_line(
                                ax, y + line_h - 2, ax + char_w, y + line_h - 2,
                                fill=c["modified_bar"], width=2
                            )
            self._update_scrollbar(total_rows, vis)
        except tk.TclError:
            pass

    def _hex_yview(self, *args):
        if not args:
            return
        total_rows = self._total_rows()
        vis = max(1, self._visible_rows)
        max_top = max(0, total_rows - vis)
        if args[0] == "moveto" and len(args) > 1:
            try:
                frac = float(args[1])
            except ValueError:
                return
            self.top_row = int(round(frac * total_rows))
        elif args[0] == "scroll" and len(args) > 2:
            try:
                amount = int(args[1])
            except ValueError:
                return
            step = max(1, vis - 1) if args[2] == "pages" else 3
            self.top_row += amount * step
        self.top_row = max(0, min(self.top_row, max_top))
        self._redraw()

    def _on_mousewheel(self, event):
        if self._pointer_over_inspector(event):
            return self._on_inspector_mousewheel(event)
        delta = getattr(event, "delta", 0)
        if not delta:
            return "break"
        direction = -1 if delta > 0 else 1
        self._hex_yview("scroll", direction, "units")
        return "break"

    def _on_window_mousewheel(self, event):
        if self._pointer_over_inspector(event):
            return self._on_inspector_mousewheel(event)
        widget = getattr(event, "widget", None)
        if self._widget_in_hex_area(widget):
            return self._on_mousewheel(event)
        try:
            under = self.winfo_containing(
                getattr(event, "x_root", -1), getattr(event, "y_root", -1)
            )
        except Exception:
            under = None
        if self._widget_in_hex_area(under):
            return self._on_mousewheel(event)
        return None

    def _ensure_visible(self, off):
        row = int(off) // self.BPR
        vis = max(1, self._visible_rows)
        max_top = max(0, self._total_rows() - vis)
        if row < self.top_row:
            self.top_row = row
        elif row >= self.top_row + vis:
            self.top_row = row - vis + 1
        self.top_row = max(0, min(self.top_row, max_top))

    def _set_cursor(self, off, nibble=0, col=None, ensure=True):
        if col is None:
            col_id = 1 if self.active_col == "ascii" else 0
        else:
            col_id = 1 if col == "ascii" else 0
        self._core.binary_set_cursor(self._handle, int(off), int(nibble), col_id)
        self._sync_state()
        if ensure:
            self._ensure_visible(self.sel_offset)
        self._redraw()
        self._update_status()

    def _move_cursor(self, delta):
        st = self._sync_state()
        self._set_cursor(st["offset"] + delta, 0, None)

    def _after_native_edit(self):
        self._clear_matches()
        self._profile_dirty = True
        self._sync_state()
        self._ensure_visible(self.sel_offset)
        self._redraw()
        self._update_title()
        self._update_status()

    def _on_canvas_click(self, event):
        self.canvas.focus_set()
        st = self._sync_state()
        size = st["size"]
        char_w = max(6, self._char_w)
        line_h = max(16, self._line_h)
        pad_x = 12
        pad_y = 8
        vis = max(1, self._visible_rows)
        rel_y = event.y - pad_y
        row_in_view = 0 if rel_y < 0 else int(rel_y // line_h)
        row_in_view = max(0, min(vis - 1, row_in_view))
        row = self.top_row + row_in_view
        total_rows = self._total_rows(size)
        row = max(0, min(total_rows - 1, row))
        off_chars = self._offset_width(size)
        hex_start = pad_x + off_chars * char_w + 2 * char_w
        hex_chars = self.BPR * 3
        ascii_start = hex_start + hex_chars * char_w + 2 * char_w
        if size == 0:
            self._core.binary_set_cursor(self._handle, 0, 0, 0)
            self._sync_state()
            self._redraw()
            self._update_status()
            return "break"
        if event.x >= ascii_start - char_w // 2:
            col = "ascii"
            bi = int((event.x - ascii_start) / char_w) if event.x >= ascii_start else 0
            bi = max(0, min(self.BPR - 1, bi))
            nibble = 0
        else:
            col = "hex"
            best_i = 0
            nibble = 0
            best_dist = 1e18
            for i in range(self.BPR):
                bx = hex_start + i * 3 * char_w + (char_w if i >= 8 else 0)
                if bx - char_w * 0.5 <= event.x <= bx + 2 * char_w + char_w * 0.5:
                    best_i = i
                    nibble = 0 if event.x < bx + char_w else 1
                    best_dist = 0
                    break
                center = bx + char_w
                d = abs(event.x - center)
                if d < best_dist:
                    best_dist = d
                    best_i = i
                    nibble = 0 if event.x < bx + char_w else 1
            bi = best_i
        off = row * self.BPR + bi
        if off >= size:
            off = size
        self._core.binary_set_cursor(self._handle, off, nibble, 1 if col == "ascii" else 0)
        self._sync_state()
        self._redraw()
        self._update_status()
        return "break"

    def _on_key(self, event):
        ks = event.keysym
        state = int(getattr(event, "state", 0) or 0)
        ctrl = bool(state & 0x4)
        st = self._sync_state()
        size = st["size"]
        off = st["offset"]
        if ks in ("Left", "Right", "Up", "Down", "Prior", "Next", "Home", "End"):
            if size == 0 and ks not in ("Home", "End"):
                return "break"
            if ks == "Left":
                self._move_cursor(-1)
            elif ks == "Right":
                self._move_cursor(1)
            elif ks == "Up":
                self._move_cursor(-self.BPR)
            elif ks == "Down":
                self._move_cursor(self.BPR)
            elif ks == "Prior":
                self._move_cursor(-self.BPR * max(1, self._visible_rows - 1))
            elif ks == "Next":
                self._move_cursor(self.BPR * max(1, self._visible_rows - 1))
            elif ks == "Home":
                self._set_cursor(0 if ctrl else (off // self.BPR) * self.BPR)
            elif ks == "End":
                if ctrl:
                    self._set_cursor(size)
                else:
                    row_end = (off // self.BPR) * self.BPR + self.BPR - 1
                    self._set_cursor(min(row_end, size))
            return "break"
        if ks == "BackSpace":
            if st["col"] == "hex" and st["nibble"] == 1:
                self._set_cursor(off, 0, "hex")
            else:
                self._move_cursor(-1)
            return "break"
        if ks == "Delete":
            self._delete_byte()
            return "break"
        if ks == "Insert":
            self._insert_byte()
            return "break"
        if ks == "Tab":
            new_col = "ascii" if st["col"] == "hex" else "hex"
            self._set_cursor(off, 0, new_col)
            return "break"
        if ctrl:
            key = str(ks).lower()
            if key == "z":
                if state & 0x1:
                    self.redo()
                else:
                    self.undo()
                return "break"
            if key == "y":
                self.redo()
                return "break"
            if key == "s":
                self._event_ctrl_s(event)
                return "break"
            return "break"
        ch = event.char
        if not ch:
            return "break"
        if st["col"] == "hex":
            low = ch.lower()
            if low in "0123456789abcdef":
                self._core.binary_input_hex(self._handle, int(low, 16))
                self._after_native_edit()
            elif ch == " ":
                self._move_cursor(1)
        elif 32 <= ord(ch) <= 126:
            self._core.binary_input_ascii(self._handle, ord(ch))
            self._after_native_edit()
        return "break"

    def _insert_byte(self):
        self._core.binary_insert_byte(self._handle)
        self._after_native_edit()

    def _delete_byte(self):
        self._core.binary_delete_byte(self._handle)
        self._after_native_edit()

    def undo(self):
        if self._core.binary_undo(self._handle):
            self._after_native_edit()

    def redo(self):
        if self._core.binary_redo(self._handle):
            self._after_native_edit()

    def _event_undo(self, event=None):
        self.undo()
        return "break"

    def _event_redo(self, event=None):
        self.redo()
        return "break"

    def _event_ctrl_s(self, event=None):
        state = int(getattr(event, "state", 0) or 0) if event is not None else 0
        if state & 0x1:
            self.save_as()
        else:
            self.save()
        return "break"

    def _event_goto_offset(self, event=None):
        self._goto_offset_entry()
        return "break"

    def _event_find_next(self, event=None):
        self._find_next()
        return "break"

    def _event_find_prev(self, event=None):
        self._find_prev()
        return "break"

    def _event_replace_all(self, event=None):
        self._replace_all()
        return "break"

    def _goto_offset_entry(self):
        text = self.offset_var.get().strip()
        if not text:
            return
        try:
            val = int(text, 16)
        except ValueError:
            self.offset_entry.selection_range(0, tk.END)
            self.offset_entry.focus_set()
            return
        size = self._size()
        val = max(0, min(val, size))
        self._set_cursor(val, 0)
        width = self._offset_width(size)
        self.offset_var.set(f"{val:0{width}X}")
        self.offset_entry.selection_range(0, tk.END)
        self.canvas.focus_set()

    def _size(self):
        return int(self._core.binary_size(self._handle))

    def _clear_matches(self):
        self.matches = []
        self.match_len = 0
        self.match_index = -1
        self._match_key = None
        try:
            self.match_label.configure(text="")
        except tk.TclError:
            pass

    def _toggle_find_mode(self):
        self.find_mode = "text" if self.find_mode == "hex" else "hex"
        try:
            self.find_mode_btn.configure(text="Hex" if self.find_mode == "hex" else "Text")
        except tk.TclError:
            pass
        self._clear_matches()
        self._redraw()
        self._update_status()
        try:
            self.find_entry.focus_set()
        except tk.TclError:
            pass

    def _find_next(self):
        self._run_find(backward=False)

    def _find_prev(self):
        self._run_find(backward=True)

    def _run_find(self, backward=False):
        query = self.find_var.get()
        mode = 0 if self.find_mode == "hex" else 1
        if not query:
            self._clear_matches()
            self._redraw()
            return
        key = (query, mode)
        if key != self._match_key:
            res = self._core.binary_find_all(self._handle, query, mode, False)
            if not res.get("ok"):
                self._clear_matches()
                self._api.show_message(
                    "Binary Editor",
                    "Invalid hex pattern." if mode == 0 else "Invalid pattern.",
                    parent=self, dark=self.dark
                )
                self.find_entry.focus_set()
                self.find_entry.selection_range(0, tk.END)
                return
            self.matches = [int(x) for x in res.get("matches", [])]
            self.match_len = int(res.get("length", 0))
            self._match_key = key
            self.match_index = -1
        if not self.matches:
            self.match_index = -1
            self.match_label.configure(text="No matches")
            self._redraw()
            return
        st = self._sync_state()
        off = st["offset"]
        if backward:
            idx = -1
            for i, m in enumerate(self.matches):
                if m < off:
                    idx = i
                else:
                    break
            if idx < 0:
                idx = len(self.matches) - 1
        else:
            idx = None
            if 0 <= self.match_index < len(self.matches) and self.matches[self.match_index] == off:
                idx = (self.match_index + 1) % len(self.matches)
            else:
                for i, m in enumerate(self.matches):
                    if m >= off:
                        idx = i
                        break
                if idx is None:
                    idx = 0
        self.match_index = idx
        target = self.matches[idx]
        self._core.binary_set_cursor(self._handle, target, 0, 0)
        self._sync_state()
        self._ensure_visible(target)
        self._redraw()
        self._update_status()
        self.match_label.configure(text=f"{idx + 1} / {len(self.matches)}")

    def _replace_all(self):
        query = self.find_var.get()
        if not query:
            return
        repl = self.replace_var.get()
        mode = 0 if self.find_mode == "hex" else 1
        ok, cnt = self._core.binary_replace_all(self._handle, query, repl, mode, False)
        if not ok:
            self._api.show_message(
                "Binary Editor",
                "Invalid hex pattern or replacement." if mode == 0 else "Invalid pattern or replacement.",
                parent=self, dark=self.dark
            )
            self.find_entry.focus_set()
            self.find_entry.selection_range(0, tk.END)
            return
        self._clear_matches()
        self._profile_dirty = True
        self._sync_state()
        if cnt > 0:
            self._ensure_visible(self.sel_offset)
        self._redraw()
        self._update_title()
        self._update_status()
        try:
            self.match_label.configure(text=f"Replaced {cnt}" if cnt > 0 else "No matches")
        except tk.TclError:
            pass

    def _collect_file_info(self):
        data = bytes(self.data)
        size = len(data)
        file_type = detect_binary_format(data[:64])
        entropy = binary_entropy(data)
        printable = sum(1 for b in data if 32 <= b < 127 or b in (9, 10, 13))
        printable_pct = (printable * 100.0 / size) if size else 0.0
        nulls = data.count(0)
        header = " ".join(f"{b:02X}" for b in data[:16]) if data else "--"
        crc = zlib.crc32(data) & 0xFFFFFFFF
        md5 = hashlib.md5(data).hexdigest()
        sha1 = hashlib.sha1(data).hexdigest()
        sha256 = hashlib.sha256(data).hexdigest()
        name = os.path.basename(self.path) if self.path else "Untitled.bin"
        path_text = self.path or "(not saved)"
        modified_text = "--"
        created_text = "--"
        if self.path and os.path.isfile(self.path):
            try:
                st = os.stat(self.path)
                modified_text = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                created_text = datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
            except OSError:
                pass
        return [
            ("File", name),
            ("Path", path_text),
            ("File type", file_type),
            ("Size", format_byte_size(size)),
            ("Modified", modified_text),
            ("Created", created_text),
            ("Entropy", f"{entropy:.4f} bits/byte (max 8.0)"),
            ("Printable", f"{printable_pct:.1f}%"),
            ("Null bytes", f"{nulls:,}"),
            ("Header", header),
            ("CRC32", f"{crc:08X}"),
            ("MD5", md5),
            ("SHA-1", sha1),
            ("SHA-256", sha256),
            ("Status", "Modified (unsaved)" if self.modified else ("Unsaved" if not self.path else "Saved")),
        ]

    def show_file_info(self):
        c = self._theme_colors()
        rows = self._collect_file_info()
        name = os.path.basename(self.path) if self.path else "Untitled.bin"
        dlg = tk.Toplevel(self)
        dlg.title(f"File Info - {name}")
        dlg.transient(self)
        dlg.configure(bg=c["bg"])
        dlg.resizable(True, True)
        dlg.minsize(540, 420)
        try:
            self._api.set_window_title_theme(dlg, self.dark)
        except Exception:
            pass
        w, h = 680, 580
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = self.winfo_rootx() + max(0, (self.winfo_width() - w) // 2)
        y = self.winfo_rooty() + max(0, (self.winfo_height() - h) // 2)
        x = max(0, min(x, sw - w - 20))
        y = max(0, min(y, sh - h - 60))
        dlg.geometry(f"{w}x{h}+{x}+{y}")
        header = tk.Label(
            dlg, text="File Information", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 11, "bold"), anchor="w"
        )
        header.pack(fill="x", padx=16, pady=(14, 6))
        text_wrap = tk.Frame(dlg, bg=c["border"], highlightthickness=0)
        text_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        txt = tk.Text(
            text_wrap, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
            relief="flat", bd=0, font=("Consolas", 10), wrap="word",
            padx=12, pady=10, highlightthickness=0, selectbackground=c["select_bg"],
            selectforeground=c["select_fg"]
        )
        txt.pack(fill="both", expand=True, padx=1, pady=1)
        lines = []
        for label, value in rows:
            if label in ("MD5", "SHA-1", "SHA-256"):
                lines.append(f"{label}:")
                lines.append(f"  {value}")
            else:
                lines.append(f"{label:<10} {value}")
        content = "\n".join(lines) + "\n"
        txt.insert("1.0", content)
        txt.configure(state="disabled")
        buttons = tk.Frame(dlg, bg=c["bg"])
        buttons.pack(fill="x", padx=16, pady=(0, 12))
        flat_buttons = []
        def make_btn(parent, text, command):
            btn, apply_style = create_flat_button(
                parent, text, command, self._theme_colors
            )
            flat_buttons.append(apply_style)
            return btn
        def copy_info():
            try:
                dlg.clipboard_clear()
                dlg.clipboard_append(content)
            except tk.TclError:
                pass
        copy_btn = make_btn(buttons, "Copy Info", copy_info)
        copy_btn.pack(side="left")
        close_btn = make_btn(buttons, "Close", dlg.destroy)
        close_btn.pack(side="right")
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        return dlg

    def load_path(self, path):
        if not self._core.binary_load(self._handle, path):
            self._api.show_message("Binary Editor", f"Open failed:\n{path}", parent=self, dark=self.dark)
            return False
        self.path = os.path.abspath(path)
        self.top_row = 0
        self._profile_dirty = True
        self._clear_matches()
        self._sync_state()
        width = self._offset_width(self.size)
        self.offset_var.set("0" * width)
        self._update_title()
        self._redraw()
        self._update_status()
        try:
            self.canvas.focus_set()
        except tk.TclError:
            pass
        return True

    def open_dialog(self):
        if not self.maybe_close():
            return
        path = filedialog.askopenfilename(
            parent=self, title="Open Binary File", filetypes=BINARY_FILE_TYPES
        )
        if path:
            self.load_path(path)

    def save(self):
        if not self.path:
            return self.save_as()
        return self._write_to(self.path)

    def _write_to(self, path):
        if not self._core.binary_save(self._handle, path):
            self._api.show_message("Binary Editor", f"Save failed:\n{path}", parent=self, dark=self.dark)
            return False
        self.path = os.path.abspath(path)
        self._profile_dirty = True
        self._sync_state()
        self._update_title()
        self._update_status()
        if self.on_saved:
            try:
                self.on_saved(self, self.path)
            except Exception:
                pass
        return True

    def save_as(self):
        initial = os.path.basename(self.path) if self.path else "Untitled.bin"
        ext = os.path.splitext(initial)[1] or ".bin"
        path = filedialog.asksaveasfilename(
            parent=self, title="Save Binary File", defaultextension=ext,
            initialfile=initial, filetypes=BINARY_FILE_TYPES
        )
        if not path:
            return False
        return self._write_to(path)

    def maybe_close(self):
        self._sync_state()
        if not self.modified:
            return True
        name = os.path.basename(self.path) if self.path else "Untitled.bin"
        result = self._api.show_message(
            "Binary Editor", f"Save changes to {name}?",
            buttons=("Yes", "No", "Cancel"), parent=self, dark=self.dark
        )
        if result == "Cancel" or result is None:
            return False
        if result == "Yes":
            return bool(self.save())
        return True

    def _on_window_close(self):
        if not self.maybe_close():
            return
        self.destroy()

    def _notify_closed(self):
        if self._closed_notified:
            return
        self._closed_notified = True
        if self.on_close:
            try:
                self.on_close(self)
            except Exception:
                pass

    def destroy(self):
        self._notify_closed()
        handle = getattr(self, "_handle", None)
        if handle:
            self._handle = None
            try:
                self._core.binary_destroy(handle)
            except Exception:
                pass
        try:
            super().destroy()
        except tk.TclError:
            pass
