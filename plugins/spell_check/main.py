import os
import re
import sys
import tkinter as tk

_HERE = os.path.dirname(os.path.abspath(__file__))
_VENDOR_ZIP = os.path.join(_HERE, "vendor", "vendor.zip")
_vendor_added = False


def _ensure_vendor_gzip():
    global _vendor_added
    if os.path.isfile(_VENDOR_ZIP) and _VENDOR_ZIP not in sys.path:
        sys.path.insert(0, _VENDOR_ZIP)
        _vendor_added = True
    import gzip
    return gzip


def _dictionary_cache_path():
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or _HERE
    return os.path.join(base, "Notepad", "cache", "spell_words_en_v1.txt")

SPELL_TAG = "spell_error"
POLL_MS = 450
MAX_AUTO_CHARS = 200000
MAX_MANUAL_CHARS = 1000000
WORD_RE = re.compile(
    r"(?<![A-Za-z0-9_])[A-Za-z]+(?:['\u2019][A-Za-z]+)?(?![A-Za-z0-9_])"
)
SKIP_RE = re.compile(
    r"(?:https?://|www\.)\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"
)
EXTRA_WORDS = frozenset("""
api apis app argc argv async autocomplete autosave base64 bool builtin byte bytes
cfg cli clr config configs constexpr cpp crlf css ctypes cwd dll dlls dropdown dst
enum env exe filesystem formatter frontend gcc gdi github gitignore gzip hpp html
http https ide init int ipc json keybinding litenotepad linux lzma markdown menu
metadata mingw msbuild msvc multi namespace notepad nullptr overlay param params
parser plugin plugins py pyinstaller pywebview readme regex repo resize resizable
runtime scrollbar sdk search sfx src stderr stdin stdout string struct submenu
syntax tab tabs timestamp tk tkinter toml tooltip ui unicode unix utf uuid ux webview
win win32 windows winforms workspace www xml yaml zip
""".split())


class SpellCheckPlugin:
    def __init__(self, api):
        self._api = api
        self._words = None
        self._active = True
        self._live = bool(api.get_setting("live", True))
        self._dark = self._detect_dark(api.get_theme_colors())
        self._seen = []
        self._last_widget = None
        self._last_content = None
        self._poll_id = None
        self._poll_holder = None

    def _detect_dark(self, colors):
        try:
            bg = str(colors.get("bg", "")).strip().lstrip("#")
            if len(bg) == 6:
                r = int(bg[0:2], 16)
                g = int(bg[2:4], 16)
                b = int(bg[4:6], 16)
                return (299 * r + 587 * g + 114 * b) < 128000
        except Exception:
            pass
        return False

    def _load_dictionary(self):
        if self._words is not None:
            return
        cache_path = _dictionary_cache_path()
        words = None
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cached = set(f.read().splitlines())
            if cached:
                words = cached
        except Exception:
            words = None
        if words is None:
            gzip = _ensure_vendor_gzip()
            path = os.path.join(_HERE, "words_en.fr.gz")
            with gzip.open(path, "rb") as f:
                raw = f.read()
            word_list = []
            prev = b""
            pos = 0
            nraw = len(raw)
            while pos < nraw:
                plen = raw[pos]
                pos += 1
                end = raw.find(b"\n", pos)
                if end < 0:
                    end = nraw
                word = prev[:plen] + raw[pos:end]
                word_list.append(word.decode("utf-8"))
                prev = word
                pos = end + 1
            words = set(word_list)
            tmp_path = f"{cache_path}.{os.getpid()}.tmp"
            try:
                os.makedirs(os.path.dirname(cache_path), exist_ok=True)
                with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
                    f.write("\n".join(word_list))
                os.replace(tmp_path, cache_path)
            except Exception:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
        self._words = words
        self._words.update(EXTRA_WORDS)

    def _tag_color(self):
        return "#ff6b6b" if self._dark else "#d93025"

    def _configure_tag(self, widget):
        widget.tag_configure(
            SPELL_TAG,
            underline=True,
            underlinefg=self._tag_color(),
        )
        widget.tag_raise(SPELL_TAG)

    def _remember(self, widget):
        if widget not in self._seen:
            self._seen.append(widget)

    def _find_misspelled(self, content):
        masked = SKIP_RE.sub(lambda m: " " * len(m.group(0)), content)
        words = self._words
        extra = EXTRA_WORDS
        ranges = []
        for match in WORD_RE.finditer(masked):
            raw = match.group(0)
            if len(raw) <= 1:
                continue
            if "'" not in raw and any(ch.isupper() for ch in raw[1:]):
                continue
            if raw.isupper() and len(raw) <= 5:
                continue
            low = raw.lower().replace("\u2019", "'")
            if low in words or low in extra:
                continue
            if low.endswith("'s") and (low[:-2] in words or low[:-2] in extra):
                continue
            if low.endswith("'") and low[:-1] in words:
                continue
            ranges.append((match.start(), match.end()))
        return ranges

    def _check_widget(self, widget, force=False, content=None):
        try:
            if content is None:
                content = widget.get("1.0", "end-1c")
        except tk.TclError:
            return 0
        limit = MAX_MANUAL_CHARS if force else MAX_AUTO_CHARS
        try:
            widget.tag_remove(SPELL_TAG, "1.0", "end")
        except tk.TclError:
            return 0
        if len(content) > limit:
            return 0
        try:
            self._load_dictionary()
        except Exception:
            return 0
        self._remember(widget)
        try:
            self._configure_tag(widget)
            ranges = self._find_misspelled(content)
            for start, end in ranges:
                widget.tag_add(SPELL_TAG, f"1.0+{start}c", f"1.0+{end}c")
            self._configure_tag(widget)
            return len(ranges)
        except tk.TclError:
            return 0

    def _clear_widget(self, widget):
        try:
            if widget.winfo_exists():
                widget.tag_remove(SPELL_TAG, "1.0", "end")
        except tk.TclError:
            pass

    def _clear_all(self):
        for widget in list(self._seen):
            self._clear_widget(widget)

    def _schedule_poll(self):
        if not self._active or not self._live or self._poll_id is not None:
            return
        holder = None
        try:
            holder = self._api.current_text_widget()
        except Exception:
            pass
        if holder is None:
            holder = getattr(getattr(self._api, "app", None), "root", None)
        if holder is None:
            return
        try:
            self._poll_holder = holder
            self._poll_id = holder.after(POLL_MS, self._poll)
        except Exception:
            self._poll_id = None
            self._poll_holder = None

    def _cancel_poll(self):
        if self._poll_id is None:
            return
        try:
            self._poll_holder.after_cancel(self._poll_id)
        except Exception:
            pass
        self._poll_id = None
        self._poll_holder = None

    def _poll(self):
        self._poll_id = None
        self._poll_holder = None
        if not self._active or not self._live:
            return
        widget = None
        try:
            widget = self._api.current_text_widget()
        except Exception:
            pass
        if widget is not None:
            try:
                counts = widget.count("1.0", "end", "chars")
                count = counts[0] if isinstance(counts, (tuple, list)) else counts
                if int(count or 0) > MAX_AUTO_CHARS:
                    widget.tag_remove(SPELL_TAG, "1.0", "end")
                    self._last_widget = widget
                    self._last_content = None
                else:
                    content = widget.get("1.0", "end-1c")
                    if widget is not self._last_widget or content != self._last_content:
                        self._check_widget(widget, force=False, content=content)
                        self._last_widget = widget
                        self._last_content = content
            except tk.TclError:
                pass
        self._schedule_poll()

    def check_now(self):
        try:
            widget = self._api.current_text_widget()
        except Exception:
            widget = None
        if widget is None:
            return
        try:
            content = widget.get("1.0", "end-1c")
        except tk.TclError:
            return
        self._check_widget(widget, force=True, content=content)
        self._last_widget = widget
        self._last_content = content

    def toggle_live(self):
        self._live = not self._live
        self._api.set_setting("live", self._live)
        if self._live:
            self._last_widget = None
            self._last_content = None
            self._schedule_poll()
        else:
            self._cancel_poll()
            self._clear_all()
            self._last_widget = None
            self._last_content = None

    def on_theme(self, dark):
        self._dark = bool(dark)
        for widget in list(self._seen):
            try:
                if widget.winfo_exists():
                    self._configure_tag(widget)
            except tk.TclError:
                pass

    def deactivate(self):
        self._active = False
        self._cancel_poll()
        for widget in list(self._seen):
            try:
                if widget.winfo_exists():
                    widget.tag_delete(SPELL_TAG)
            except tk.TclError:
                pass
        self._seen.clear()
        self._last_widget = None
        self._last_content = None


_plugin = None


def activate(api):
    global _plugin
    _plugin = SpellCheckPlugin(api)
    api.register_command(
        "check_spelling",
        "Check Spelling",
        _plugin.check_now,
        shortcut="F7",
        menu="Plugins",
    )
    api.register_command(
        "toggle_live_spell_check",
        "Live Spell Check",
        _plugin.toggle_live,
        menu="Plugins",
        checked=lambda: bool(_plugin is not None and _plugin._live),
    )
    api.register_theme_listener(_plugin.on_theme)
    if _plugin._live:
        _plugin._schedule_poll()


def deactivate(api):
    global _plugin, _vendor_added
    if _plugin is not None:
        _plugin.deactivate()
        _plugin = None
    if _vendor_added and _VENDOR_ZIP in sys.path:
        sys.path.remove(_VENDOR_ZIP)
    _vendor_added = False
