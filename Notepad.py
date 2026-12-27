import os
import sys
import subprocess
import re
import json
import importlib.util
import traceback
import webbrowser
import locale
import multiprocessing
import pickle
import threading
import queue
import time
import bisect
import struct
import codecs
import shlex
import hashlib
import zlib
import math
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

PLUGIN_API_VERSION = 1
PLUGIN_MENU_NAMES = ("File", "Edit", "Format", "Tools", "View", "Plugins")


def _normalize_plugin_menus(menu):
    raw = list(menu) if isinstance(menu, (list, tuple, set)) else [menu]
    menus = []
    for entry in raw:
        text = str(entry or "").strip()
        matched = None
        for name in PLUGIN_MENU_NAMES:
            if text.casefold() == name.casefold():
                matched = name
                break
        if matched is None:
            matched = "Plugins"
        if matched not in menus:
            menus.append(matched)
    return menus or ["Plugins"]

_MODIFIER_KEYS = {
    "ctrl": "Control", "control": "Control",
    "shift": "Shift", "alt": "Alt", "win": "Super", "cmd": "Command",
}
_KEY_ALIASES = {
    "+": "plus", "plus": "plus", "=": "equal", "-": "minus", "minus": "minus",
    "space": "space", "spacebar": "space",
    "enter": "Return", "return": "Return",
    "esc": "Escape", "escape": "Escape",
    "del": "Delete", "delete": "Delete",
    "ins": "Insert", "insert": "Insert",
    "tab": "Tab", "backspace": "BackSpace",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
    "home": "Home", "end": "End",
    "pageup": "Prior", "pgup": "Prior", "pagedown": "Next", "pgdn": "Next",
}


def _plugin_dirs():
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return [
        os.path.join(base, "plugins"),
        os.path.join(appdata, "Notepad", "plugins"),
    ]


class PluginError(Exception):
    pass


def _read_manifest(folder):
    path = os.path.join(folder, "plugin.json")
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise PluginError("plugin.json must be a JSON object")
    pid = str(data.get("id", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", pid):
        raise PluginError("invalid or missing plugin id")
    entry = str(data.get("entry", "main.py")).strip()
    if not entry:
        raise PluginError("missing entry")
    try:
        version = int(data.get("api_version", 1))
    except (TypeError, ValueError):
        raise PluginError("invalid api_version")
    if version > PLUGIN_API_VERSION:
        raise PluginError(
            "requires plugin API v%d (host supports v%d)" % (version, PLUGIN_API_VERSION)
        )
    data["id"] = pid
    data["name"] = str(data.get("name") or pid).strip()
    data["entry"] = entry
    data["api_version"] = version
    data["folder"] = folder
    return data


def _shortcut_sequences(shortcut):
    raw = str(shortcut or "").strip()
    if not raw:
        return []
    if raw.endswith("++"):
        raw_parts = raw[:-2].split("+") + ["plus"]
    else:
        raw_parts = raw.split("+")
    mods = []
    key = None
    shift = False
    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        low = part.lower()
        if low in _MODIFIER_KEYS and key is None:
            if low == "shift":
                shift = True
            mod = _MODIFIER_KEYS[low]
            if mod not in mods:
                mods.append(mod)
            continue
        key = part
    if key is None:
        return []
    low_key = key.lower()
    if len(key) == 1 and key.isalpha():
        key = key.upper() if shift else key.lower()
    elif low_key in _KEY_ALIASES:
        key = _KEY_ALIASES[low_key]
    elif re.fullmatch(r"f\d{1,2}", low_key):
        key = low_key.upper()
    if not key:
        return []
    seq = "<" + "-".join(mods + [key]) + ">"
    seqs = [seq]
    if len(key) == 1 and key.isalpha() and not shift:
        seqs.append("<" + "-".join(mods + [key.upper()]) + ">")
    return seqs


def _shortcut_seq(shortcut):
    seqs = _shortcut_sequences(shortcut)
    if not seqs:
        return None
    return seqs[-1]


def _enabled_ok(fn):
    try:
        return bool(fn())
    except Exception:
        return False


def _module_name(pid):
    return "litenotepad_plugin_" + re.sub(r"[^A-Za-z0-9_]", "_", pid)


class PluginAPI:

    def __init__(self, manager, plugin_id):
        self._manager = manager
        self.app = manager.app
        self.plugin_id = plugin_id

    def current_tab(self):
        try:
            return self.app._current_tab_data()
        except Exception:
            return None

    def current_file(self):
        tab = self.current_tab()
        return tab.get("filename") if tab else None

    def _text_widget(self):
        tab = self.current_tab()
        return tab.get("text") if tab else None

    def get_text(self):
        w = self._text_widget()
        if w is None:
            return ""
        return w.get("1.0", "end-1c")

    def set_text(self, content):
        w = self._text_widget()
        if w is None:
            return False
        w.edit_separator()
        w.delete("1.0", "end")
        w.insert("1.0", str(content))
        w.edit_separator()
        return True

    def insert_text(self, content):
        w = self._text_widget()
        if w is None:
            return False
        w.insert("insert", str(content))
        return True

    def replace_selection(self, content):
        w = self._text_widget()
        if w is None:
            return False
        text = str(content)
        try:
            start = w.index("sel.first")
            w.delete("sel.first", "sel.last")
        except Exception:
            try:
                start = w.index("insert")
            except Exception:
                return False
        w.insert(start, text)
        try:
            w.mark_set("insert", f"{start}+{len(text)}c")
        except Exception:
            pass
        return True

    def get_selection(self):
        w = self._text_widget()
        if w is None:
            return ""
        try:
            return w.get("sel.first", "sel.last")
        except Exception:
            return ""

    def register_command(self, command_id, title, callback, shortcut=None,
                         menu="Plugins", enabled=None):
        return self._manager.register_command(
            self.plugin_id, command_id, title, callback,
            shortcut=shortcut, menu=menu, enabled=enabled,
        )

    def register_menu_item(self, command_id, title, callback, shortcut=None,
                           menu="Plugins", enabled=None):
        return self.register_command(
            command_id, title, callback,
            shortcut=shortcut, menu=menu, enabled=enabled,
        )

    def show_info(self, title, text):
        ModernMessageBox(
            self.app.root, str(title), str(text), buttons=("OK",),
            dark=bool(getattr(self.app, "dark_on", False)),
        )

    def show_error(self, title, text):
        ModernMessageBox(
            self.app.root, str(title), str(text), buttons=("OK",),
            dark=bool(getattr(self.app, "dark_on", False)),
        )

    def ask_string(self, title, prompt, initial=""):
        dlg = ModernInputDialog(
            self.app.root, str(title), str(prompt), initial=str(initial),
            dark=bool(getattr(self.app, "dark_on", False)),
        )
        return dlg.result

    def write_output(self, text):
        try:
            self.app._show_output_text(str(text))
        except Exception:
            print(text)

    def get_setting(self, key, default=None):
        return self._manager.settings_for(self.plugin_id).get(key, default)

    def set_setting(self, key, value):
        self._manager.settings_for(self.plugin_id)[key] = value
        self._manager.save_state()

    def register_external_tool(self, name, command, cwd="", save_before_run=True,
                               parse_diagnostics=True):
        return self._manager.register_external_tool(
            self.plugin_id, name, command, cwd=cwd,
            save_before_run=save_before_run,
            parse_diagnostics=parse_diagnostics,
        )


class PluginManager:
    def __init__(self, app, plugin_dirs=None):
        self.app = app
        if plugin_dirs is None:
            plugin_dirs = _plugin_dirs()
        elif isinstance(plugin_dirs, (str, os.PathLike)):
            plugin_dirs = [plugin_dirs]
        self.plugin_dirs = list(plugin_dirs)
        self.plugins = {}
        self.available = {}
        self.commands = {}
        self.errors = []
        self._failures = {}
        self._manager_dialog = None
        self._shortcut_map = {}
        self._bound_seqs = set()
        self._plugin_tools = {}
        self._plugin_order = {}
        self._command_pos = {}
        self._enabled_error_keys = {}
        raw = app.cfg.get("plugins", {})
        if not isinstance(raw, dict):
            raw = {}
            try:
                app.cfg["plugins"] = raw
            except Exception:
                pass
        self._state = raw

    def _plugin_state(self, pid):
        st = self._state.get(pid)
        if not isinstance(st, dict):
            st = {}
        st.setdefault("enabled", True)
        if not isinstance(st.get("settings"), dict):
            st["settings"] = {}
        self._state[pid] = st
        return st

    def settings_for(self, pid):
        return self._plugin_state(pid)["settings"]

    def save_state(self):
        self.app.cfg["plugins"] = self._state
        try:
            self.app._dump_and_save_cfg()
        except Exception:
            pass

    def _log_error(self, where, exc=None):
        if exc is not None:
            detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        else:
            detail = traceback.format_exc()
        message = ("[%s] %s" % (where, detail)).rstrip()
        self.errors.append(message)
        try:
            appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
            logdir = os.path.join(appdata, "Notepad")
            os.makedirs(logdir, exist_ok=True)
            with open(os.path.join(logdir, "plugin_errors.log"), "a", encoding="utf-8") as f:
                f.write(message + "\n")
        except Exception:
            pass

    def load_all(self):
        self.available.clear()
        self._failures.clear()
        for base in self.plugin_dirs:
            if not os.path.isdir(base):
                continue
            try:
                names = sorted(os.listdir(base))
            except OSError:
                continue
            for name in names:
                folder = os.path.join(base, name)
                if not os.path.isdir(folder):
                    continue
                try:
                    manifest = _read_manifest(folder)
                except Exception as exc:
                    self._log_error("manifest: " + name, exc)
                    continue
                if manifest is None:
                    continue
                pid = manifest["id"]
                if pid in self.available:
                    continue
                self.available[pid] = manifest
                if pid not in self._plugin_order:
                    self._plugin_order[pid] = len(self._plugin_order)
                if pid in self.plugins:
                    continue
                if not self._plugin_state(pid).get("enabled", True):
                    continue
                self._load_one(manifest)

    def _load_one(self, manifest):
        pid = manifest["id"]
        folder = manifest["folder"]
        entry = os.path.join(folder, manifest["entry"])
        self._failures.pop(pid, None)
        if not os.path.isfile(entry):
            message = "entry not found: " + manifest["entry"]
            self._failures[pid] = message
            self._log_error("load " + pid, PluginError(message))
            return False
        modname = _module_name(pid)
        api = PluginAPI(self, pid)
        rec = {"manifest": manifest, "module": None, "api": api,
               "folder": folder, "error": None}
        self.plugins[pid] = rec
        try:
            spec = importlib.util.spec_from_file_location(
                modname, entry, submodule_search_locations=[folder]
            )
            if spec is None or spec.loader is None:
                raise PluginError("cannot load " + entry)
            module = importlib.util.module_from_spec(spec)
            sys.modules[modname] = module
            spec.loader.exec_module(module)
            rec["module"] = module
            activate = getattr(module, "activate", None)
            if not callable(activate):
                raise PluginError("missing activate(api)")
            activate(api)
            self._failures.pop(pid, None)
            return True
        except Exception as exc:
            rec["error"] = str(exc)
            self._failures[pid] = str(exc)
            self._log_error("activate " + pid, exc)
            self._unregister_owner(pid)
            mod = rec.get("module")
            deact = getattr(mod, "deactivate", None) if mod else None
            if callable(deact):
                try:
                    deact(api)
                except Exception:
                    pass
            self._drop_plugin_modules(pid)
            return False

    def _unload_one(self, pid):
        rec = self.plugins.pop(pid, None)
        if rec is not None:
            mod = rec.get("module")
            deact = getattr(mod, "deactivate", None) if mod else None
            if callable(deact):
                try:
                    deact(rec["api"])
                except Exception as exc:
                    self._log_error("deactivate " + pid, exc)
        self._unregister_owner(pid)
        self._drop_plugin_modules(pid)
        self._failures.pop(pid, None)

    def is_plugin_enabled(self, pid):
        return bool(self._plugin_state(pid).get("enabled", True))

    def plugin_info(self, pid):
        manifest = self.available.get(pid)
        if manifest is None:
            return None
        rec = self.plugins.get(pid)
        error = rec.get("error") if rec is not None else None
        if error is None:
            error = self._failures.get(pid)
        loaded = pid in self.plugins and rec is not None and rec.get("error") is None
        return {
            "id": pid,
            "name": manifest.get("name") or pid,
            "version": manifest.get("version", ""),
            "description": manifest.get("description", ""),
            "folder": manifest.get("folder", ""),
            "enabled": self.is_plugin_enabled(pid),
            "loaded": loaded,
            "error": error,
        }

    def plugin_entries(self):
        entries = []
        for pid in self.available:
            info = self.plugin_info(pid)
            if info is not None:
                entries.append(info)
        entries.sort(key=lambda item: (str(item["name"]).lower(), item["id"]))
        return entries

    def set_plugin_enabled(self, pid, enabled, persist=True):
        manifest = self.available.get(pid)
        if manifest is None:
            return False
        want = bool(enabled)
        state = self._plugin_state(pid)
        state["enabled"] = want
        if persist:
            self.save_state()
        if want:
            if pid not in self.plugins:
                self._load_one(manifest)
        elif pid in self.plugins:
            self._unload_one(pid)
        else:
            self._unregister_owner(pid)
            self._drop_plugin_modules(pid)
            self._failures.pop(pid, None)
        return True

    def toggle_plugin(self, pid):
        if pid not in self.available:
            return None
        new_value = not self.is_plugin_enabled(pid)
        self.set_plugin_enabled(pid, new_value)
        return new_value

    def show_plugin_manager(self):
        dlg = self._manager_dialog
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.lift()
                    dlg.focus_force()
                    return
            except Exception:
                pass
        self._manager_dialog = _PluginManagerDialog(self)

    def _unregister_owner(self, owner):
        for cid in [c for c, r in self.commands.items() if r["owner"] == owner]:
            rec = self.commands.pop(cid)
            self._enabled_error_keys.pop(cid, None)
            seqs = rec.get("seqs") or ([rec.get("seq")] if rec.get("seq") else [])
            for seq in seqs:
                if self._shortcut_map.get(seq) == cid:
                    self._shortcut_map.pop(seq, None)
        self.remove_external_tools(owner)

    def _drop_plugin_modules(self, pid):
        modname = _module_name(pid)
        prefix = modname + "."
        for key in [k for k in sys.modules if k == modname or k.startswith(prefix)]:
            sys.modules.pop(key, None)

    def reload_all(self):
        for pid, rec in list(self.plugins.items()):
            mod = rec.get("module")
            deact = getattr(mod, "deactivate", None) if mod else None
            if callable(deact):
                try:
                    deact(rec["api"])
                except Exception as exc:
                    self._log_error("deactivate " + pid, exc)
            self._unregister_owner(pid)
            self._drop_plugin_modules(pid)
        self.plugins.clear()
        self._command_pos.clear()
        self._plugin_order.clear()
        self._enabled_error_keys.clear()
        self.load_all()

    def shutdown(self):
        dlg = self._manager_dialog
        if dlg is not None:
            try:
                dlg.close()
            except Exception:
                pass
            self._manager_dialog = None
        for pid, rec in list(self.plugins.items()):
            mod = rec.get("module")
            deact = getattr(mod, "deactivate", None) if mod else None
            if callable(deact):
                try:
                    deact(rec["api"])
                except Exception:
                    pass
            self._unregister_owner(pid)
        self.plugins.clear()

    def open_plugins_folder(self):
        if not self.plugin_dirs:
            self._log_error("open plugins folder", PluginError("no plugin directories configured"))
            return
        target = self.plugin_dirs[0]
        try:
            os.makedirs(target, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(target)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", target])
        except Exception as exc:
            self._log_error("open plugins folder", exc)

    def register_command(self, owner, command_id, title, callback, shortcut=None,
                         menu="Plugins", enabled=None):
        cid = str(command_id or "").strip()
        if not cid:
            raise PluginError("empty command id")
        if "." not in cid:
            cid = owner + "." + cid
        if cid in self.commands:
            raise PluginError("duplicate command: " + cid)
        if not callable(callback):
            raise PluginError("callback must be callable")
        seqs = _shortcut_sequences(shortcut)
        menus = _normalize_plugin_menus(menu)
        rec = {
            "id": cid,
            "owner": owner,
            "title": str(title),
            "callback": callback,
            "shortcut": str(shortcut or ""),
            "seq": seqs[-1] if seqs else None,
            "seqs": seqs,
            "menu": menus[0],
            "menus": menus,
            "enabled": enabled if callable(enabled) else None,
        }
        self.commands[cid] = rec
        self._enabled_error_keys.pop(cid, None)
        if owner not in self._plugin_order:
            self._plugin_order[owner] = len(self._plugin_order)
        pos = self._command_pos.setdefault(owner, {})
        if cid not in pos:
            pos[cid] = len(pos)
        for seq in seqs:
            self._shortcut_map[seq] = cid
            if seq not in self._bound_seqs:
                self._bound_seqs.add(seq)
                try:
                    self.app.root.bind(
                        seq, lambda e, s=seq: self._on_shortcut(s), add="+"
                    )
                except Exception:
                    self._bound_seqs.discard(seq)
                    raise
                self._bind_seq_on_editors(seq)
        return cid

    def _editor_text_widgets(self):
        try:
            tabs = self.app._all_tabs()
        except Exception:
            tabs = []
        out = []
        for tab in tabs:
            try:
                widget = tab.get("text")
            except Exception:
                widget = None
            if widget is not None:
                out.append(widget)
        return out

    def _bind_seq_to_widget(self, seq, widget):
        try:
            widget.bind(seq, lambda e, s=seq: self._on_shortcut(s), add="+")
        except Exception:
            pass

    def _bind_seq_on_editors(self, seq):
        for widget in self._editor_text_widgets():
            self._bind_seq_to_widget(seq, widget)

    def bind_shortcuts_to_widget(self, widget):
        if widget is None:
            return
        for seq in list(self._bound_seqs):
            self._bind_seq_to_widget(seq, widget)

    def _on_shortcut(self, seq):
        cid = self._shortcut_map.get(seq)
        if cid in self.commands:
            self.invoke(cid)
            return "break"
        return None

    def _check_enabled(self, cid, fn):
        try:
            return bool(fn())
        except Exception as exc:
            key = (type(exc).__name__, str(exc))
            if self._enabled_error_keys.get(cid) != key:
                self._enabled_error_keys[cid] = key
                self._log_error("enabled " + str(cid), exc)
            return False

    def invoke(self, cid):
        rec = self.commands.get(cid)
        if not rec:
            return
        if rec["enabled"] is not None:
            if not self._check_enabled(cid, rec["enabled"]):
                return
        try:
            rec["callback"]()
        except Exception as exc:
            self._log_error("command " + cid, exc)
            try:
                ModernMessageBox(
                    self.app.root, "Plugin Error", "%s\n\n%s" % (cid, exc),
                    buttons=("OK",), dark=bool(getattr(self.app, "dark_on", False)),
                )
            except Exception:
                pass

    def menu_items_for(self, menu_name):
        wanted = str(menu_name or "").strip().casefold()
        ordered = sorted(
            self.commands.items(),
            key=lambda item: (
                self._plugin_order.get(item[1].get("owner"), 10 ** 9),
                self._command_pos.get(item[1].get("owner"), {}).get(item[0], 10 ** 9),
                item[0],
            ),
        )
        items = []
        for cid, rec in ordered:
            menus = rec.get("menus") or [rec.get("menu", "Plugins")]
            if wanted not in [str(name).casefold() for name in menus]:
                continue
            accel = rec["shortcut"]
            if rec["enabled"] is not None:
                en = rec["enabled"]
                items.append((
                    rec["title"], accel,
                    lambda c=cid: self.invoke(c),
                    None,
                    lambda f=en, c=cid: not self._check_enabled(c, f),
                ))
            else:
                items.append((
                    rec["title"], accel,
                    lambda c=cid: self.invoke(c),
                ))
        if wanted == "plugins":
            if items:
                items.append(None)
            items.append(("Manage Plugins...", "", self.show_plugin_manager))
            items.append(("Reload Plugins", "", self.reload_all))
            items.append(("Open Plugins Folder", "", self.open_plugins_folder))
        return items

    def register_external_tool(self, owner, name, command, cwd="", save_before_run=True,
                               parse_diagnostics=True):
        tools = getattr(self.app, "external_tools", None)
        if not isinstance(tools, list):
            return False
        self.remove_external_tools(owner)
        tool = {
            "name": str(name),
            "command": str(command),
            "cwd": str(cwd or ""),
            "save_before_run": bool(save_before_run),
            "parse_diagnostics": bool(parse_diagnostics),
        }
        tools.append(tool)
        self._plugin_tools.setdefault(owner, []).append(tool)
        return True

    def remove_external_tools(self, owner):
        owned = self._plugin_tools.pop(owner, None)
        if not owned:
            return
        tools = getattr(self.app, "external_tools", None)
        if not isinstance(tools, list):
            return
        drop_ids = {id(t) for t in owned}
        tools[:] = [t for t in tools if id(t) not in drop_ids]

    def owned_external_tools(self):
        result = []
        for items in self._plugin_tools.values():
            result.extend(items)
        return result


_UI_LIGHT = {
    "bg": "#ffffff", "fg": "#1f2328", "sub": "#6e7781", "border": "#e0e0e0",
    "check_bg": "#ffffff", "accent": "#0969da", "accent_fg": "#ffffff",
    "btn_bg": "#f0f0f0", "btn_fg": "#1f2328", "btn_active": "#e0e0e0",
    "ok": "#1a7f37", "error": "#cf222e",
}
_UI_DARK = {
    "bg": "#1e1e1e", "fg": "#d4d4d4", "sub": "#9da0a6", "border": "#3c3c3c",
    "check_bg": "#1e1e1e", "accent": "#094771", "accent_fg": "#ffffff",
    "btn_bg": "#333333", "btn_fg": "#ffffff", "btn_active": "#444444",
    "ok": "#7ee787", "error": "#f47067",
}


class _PluginManagerDialog(tk.Toplevel):
    def __init__(self, manager):
        super().__init__(manager.app.root)
        self.manager = manager
        self.dark = bool(getattr(manager.app, "dark_on", False))
        self.c = _UI_DARK if self.dark else _UI_LIGHT
        self.vars = {}
        self.status_labels = {}
        self.check_boxes = {}
        self.row_frames = {}
        try:
            scale = float(manager.app.root.winfo_fpixels("1i")) / 96.0
        except Exception:
            scale = 1.0
        self._scale = max(1.0, min(3.0, scale))
        self._box_size = max(14, round(14 * self._scale))
        self._canvas = None
        self._list_inner = None
        self._list_window = None
        self._scrollbar = None
        self._wrap_width = 671
        self.title("Manage Plugins")
        self.transient(manager.app.root)
        self.resizable(False, False)
        self.configure(bg=self.c["bg"])
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self._build()
        self.update_idletasks()
        width = max(820, min(1040, self.winfo_reqwidth() + 60))
        height = self.winfo_reqheight()
        root = manager.app.root
        x = root.winfo_rootx() + (root.winfo_width() - width) // 2
        y = root.winfo_rooty() + (root.winfo_height() - height) // 2
        self.geometry("%dx%d+%d+%d" % (width, height, max(x, 0), max(y, 0)))
        self._apply_title_theme()
        try:
            self.deiconify()
            self.lift()
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_set()

    def _apply_title_theme(self):
        for modname in ("Notepad", "__main__"):
            mod = sys.modules.get(modname)
            fn = getattr(mod, "set_win_title_theme", None)
            if callable(fn):
                try:
                    fn(self, self.dark)
                    return
                except Exception:
                    pass

    def _draw_check(self, canvas, checked):
        draw_modern_checkbox(canvas, checked, DARK if self.dark else LIGHT,
                             self.c["bg"], self._box_size)

    def _accent_color(self):
        return "#4daafc" if self.dark else "#0078d7"

    def _sync_scrollregion(self, event=None):
        canvas = self._canvas
        if canvas is None:
            return
        try:
            bbox = canvas.bbox("all")
            if bbox:
                canvas.configure(scrollregion=bbox)
        except Exception:
            pass

    def _sync_list_height(self):
        canvas = self._canvas
        inner = self._list_inner
        if canvas is None or inner is None:
            return
        try:
            self.update_idletasks()
            content_h = max(1, inner.winfo_reqheight())
            scale = self._scale
            min_h = round(96 * scale)
            max_h = round(460 * scale)
            try:
                screen_h = self.winfo_screenheight()
                max_h = min(max_h, max(min_h, screen_h - round(220 * scale)))
            except Exception:
                pass
            height = max(min_h, min(content_h, max_h))
            canvas.configure(height=height)
            self.update_idletasks()
            self._sync_scrollregion()
            canvas.yview_moveto(0)
        except Exception:
            pass

    def _bind_wheel_tree(self, widget):
        try:
            widget.bind("<MouseWheel>", self._on_mousewheel, add="+")
            widget.bind("<Button-4>", self._on_mousewheel, add="+")
            widget.bind("<Button-5>", self._on_mousewheel, add="+")
        except Exception:
            pass
        try:
            children = widget.winfo_children()
        except Exception:
            children = []
        for child in children:
            self._bind_wheel_tree(child)

    def _on_mousewheel(self, event):
        canvas = self._canvas
        if canvas is None:
            return "break"
        try:
            delta = int(getattr(event, "delta", 0) or 0)
            if delta:
                steps = -1 if delta > 0 else 1
                if abs(delta) >= 120:
                    steps = int(round(-delta / 120.0))
            else:
                try:
                    num = int(getattr(event, "num", 0) or 0)
                except Exception:
                    num = 0
                if num == 4:
                    steps = -1
                elif num == 5:
                    steps = 1
                else:
                    return "break"
            if steps:
                first, last = canvas.yview()
                if last - first < 0.999:
                    canvas.yview_scroll(steps, "units")
        except Exception:
            pass
        return "break"

    def _build(self):
        c = self.c
        outer = tk.Frame(self, bg=c["border"])
        outer.pack(fill="both", expand=True, padx=18, pady=(14, 10))
        body = tk.Frame(outer, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=1, pady=1)
        canvas = tk.Canvas(
            body, bg=c["bg"], highlightthickness=0, bd=0, width=720, height=120,
        )
        scroll = ModernScrollbar(body, orient=tk.VERTICAL, command=canvas.yview)
        scroll.configure(width=ModernScrollbar.THICKNESS)
        accent = self._accent_color()
        try:
            scroll.update_theme(c["bg"], c["border"], accent)
        except Exception:
            try:
                scroll.bg_color = c["bg"]
                scroll.thumb_color = c["border"]
                scroll.thumb_hover_color = accent
                scroll.configure(bg=c["bg"])
                scroll._draw()
            except Exception:
                pass
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=scroll.set, yscrollincrement=24)
        self._canvas = canvas
        self._scrollbar = scroll
        inner = tk.Frame(canvas, bg=c["bg"])
        self._list_inner = inner
        self._list_window = canvas.create_window((0, 0), window=inner, anchor="nw", width=720)
        inner.bind("<Configure>", self._sync_scrollregion)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(self._list_window, width=e.width))
        self._wrap_width = max(240, 720 - 28 - self._box_size - 7)
        entries = self.manager.plugin_entries()
        if not entries:
            tk.Label(
                inner, text="No plugins found.", bg=c["bg"], fg=c["sub"],
                font=("Segoe UI", 9),
            ).pack(padx=14, pady=14, anchor="w")
        for idx, info in enumerate(entries):
            if idx:
                tk.Frame(inner, bg=c["border"], height=1).pack(fill="x", padx=12)
            self._add_row(inner, info)
        footer = tk.Frame(self, bg=c["bg"])
        footer.pack(fill="x", padx=18, pady=(0, 14))
        footer.grid_columnconfigure(0, weight=1, uniform="footer_btn")
        footer.grid_columnconfigure(1, weight=1, uniform="footer_btn")
        def get_c():
            return self.c
        open_btn, _ = create_flat_button(
            footer, "Open Plugins Folder", self.manager.open_plugins_folder, get_c
        )
        open_btn.grid(row=0, column=0, sticky="ew", padx=3)
        close_btn, _ = create_flat_button(footer, "Close", self.close, get_c)
        close_btn.grid(row=0, column=1, sticky="ew", padx=3)
        self.update_idletasks()
        self._sync_scrollregion()
        self._sync_list_height()
        self._bind_wheel_tree(self)

    def _add_row(self, parent, info):
        c = self.c
        pid = info["id"]
        row = tk.Frame(parent, bg=c["bg"])
        row.pack(fill="x")
        inner = tk.Frame(row, bg=c["bg"])
        inner.pack(fill="x", padx=14, pady=8)
        top = tk.Frame(inner, bg=c["bg"])
        top.pack(fill="x")
        var = tk.BooleanVar(self, value=bool(info["enabled"]))
        box = tk.Canvas(top, width=self._box_size, height=self._box_size,
                        bg=c["bg"], highlightthickness=0, cursor="hand2")
        box.pack(side="left")
        self._draw_check(box, bool(info["enabled"]))
        name_lbl = tk.Label(
            top, text=info["name"], bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"), cursor="hand2", anchor="w",
        )
        name_lbl.pack(side="left", padx=(7, 0))
        status_lbl = tk.Label(
            top, text="", bg=c["bg"], fg=c["sub"],
            font=("Segoe UI", 8, "bold"), anchor="e",
        )
        status_lbl.pack(side="right")
        self.vars[pid] = var
        self.status_labels[pid] = status_lbl
        self.check_boxes[pid] = box
        self.row_frames[pid] = inner
        self._refresh_status(pid)
        clickable = [box, name_lbl, status_lbl, inner, top]
        description = str(info.get("description") or "").strip()
        if description:
            desc_lbl = tk.Label(
                inner, text=description, bg=c["bg"], fg=c["sub"],
                font=("Segoe UI", 8), anchor="w", justify="left", wraplength=self._wrap_width,
            )
            desc_lbl.pack(fill="x", padx=(self._box_size + 7, 0), pady=(2, 0))
            clickable.append(desc_lbl)

        def toggle(event=None, p=pid):
            self.vars[p].set(not self.vars[p].get())
            return "break"

        for widget in clickable:
            widget.bind("<Button-1>", toggle)

        def on_var(*_args, p=pid):
            want = bool(self.vars[p].get())
            self.manager.set_plugin_enabled(p, want)
            self._draw_check(self.check_boxes[p], want)
            self._refresh_status(p)

        var.trace_add("write", on_var)

    def _refresh_status(self, pid):
        label = self.status_labels.get(pid)
        if label is None:
            return
        info = self.manager.plugin_info(pid)
        if info is None:
            label.configure(text="Missing", fg=self.c["error"])
        elif not info["enabled"]:
            label.configure(text="Disabled", fg=self.c["sub"])
        elif info["loaded"]:
            label.configure(text="Enabled", fg=self.c["ok"])
        else:
            label.configure(text="Error", fg=self.c["error"])

    def close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def destroy(self):
        if getattr(self.manager, "_manager_dialog", None) is self:
            self.manager._manager_dialog = None
        try:
            super().destroy()
        except tk.TclError:
            pass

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
        core = get_core()
        return bool(core.is_binary_file(path))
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
DEFAULT_FONT_SIZE = 12
AUTOCOMPLETE_FONT_SIZE = 12
MIN_ZOOM_PERCENT = 10
MAX_ZOOM_PERCENT = 1000
MIN_FONT_SIZE = 1
MAX_FONT_SIZE = 1000
LARGE_FILE_THRESHOLD = 2 * 1024 * 1024
STAGED_HIGHLIGHT_THRESHOLD = 128 * 1024
EXTERNAL_CHANGE_CHECK_MS = 1200
CPP_EXTS = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".hxx"}
COMPILER_DIAG_RE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*"
    r"(?P<level>fatal error|error|warning|note):\s*(?P<msg>.*)$"
)
COMPILER_CONTEXT_FILE_RE = re.compile(r"^(?P<file>.+?):\s*(?P<msg>(?:In .+|At .+))\s*$")
COMPILER_CONTEXT_LINE_RE = re.compile(
    r"^\s*(?P<msg>(?:In file included from .+|from .+|In function .+|In member function .+"
    r"|In instantiation of .+|At global scope:|At top level:))\s*$"
)
COMPILER_SNIPPET_RE = re.compile(r"^\s*\d*\s*\|")
TOOL_PLACEHOLDER_RE = re.compile(
    r"\{(file|file_dir|dir|file_name|name|file_stem|stem|file_ext|workspace|line|col)\}",
    re.IGNORECASE,
)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
DEFAULT_COMPILE_ARGS = "-std=c++17 -O2 -Wall"
DEFAULT_RUN_TIMEOUT = 5.0
TOOL_PLACEHOLDER_HINT = (
    "Placeholders: {file}  {file_dir}  {dir}  {file_name}  {name}  {file_stem}  {stem}  {file_ext}  {workspace}  {line}  {col}\n"
    "Examples: clang++ \"{file}\" -o \"{file_stem}.exe\" -fdiagnostics-color=never    build.bat \"{file}\"\n"
    "Working directory blank = current file folder"
)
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
_BASE_LIGHT = dict(LIGHT)
_BASE_DARK = dict(DARK)
_DEFAULT_ICON_CONFIG = {
    "file": None,
    "light": {"bg_color": "#0078d7", "paper_color": "#ffffff", "line_color": "#0078d7"},
    "dark": {"bg_color": "#4daafc", "paper_color": "#1e1e1e", "line_color": "#4daafc"},
}
def _reset_base_theme_colors():
    LIGHT.clear()
    LIGHT.update(_BASE_LIGHT)
    DARK.clear()
    DARK.update(_BASE_DARK)
def _new_icon_config():
    return {
        "file": _DEFAULT_ICON_CONFIG["file"],
        "light": dict(_DEFAULT_ICON_CONFIG["light"]),
        "dark": dict(_DEFAULT_ICON_CONFIG["dark"]),
    }
def _normalize_forced_lexer(forced):
    forced = forced or ""
    if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
        return ""
    return forced
POPULAR_LEXERS = [
    "text", "cpp", "c", "python", "java", "javascript", "typescript",
    "go", "rust", "csharp", "php", "ruby", "kotlin", "swift",
    "html", "xml", "css", "scss", "json", "yaml", "toml", "ini",
    "markdown", "sql", "bash", "powershell", "batch",
    "docker", "make", "cmake", "diff", "lua", "perl", "r",
    "verilog", "systemverilog", "vhdl", "terraform", "hcl",
]
UDL_RESERVED_NAMES = set(POPULAR_LEXERS) | {
    "auto", "auto (by file extension)", "text_only", "text only",
    "c++", "java/c#/kotlin/scala/groovy", "javascript/typescript", "html/xml",
    "batch/powershell", "ini/config", "verilog/systemverilog",
    "terraform/hcl", "dockerfile", "makefile",
}
def _udl_as_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off", ""):
            return False
    return default
def _udl_tokens(value, split_commas=False):
    if isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, (list, tuple)):
        raw_items = [item for item in value if isinstance(item, str)]
    else:
        raw_items = []
    out = []
    for item in raw_items:
        if split_commas:
            parts = re.split(r"[,\s]+", item)
        else:
            parts = item.split()
        for part in parts:
            part = part.strip()
            if part:
                out.append(part)
    return out
def _udl_dedupe(items):
    out = []
    seen = set()
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out
def normalize_udl_definition(raw):
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name", "") or "").strip()
    if not name:
        return None
    if name.lower() in UDL_RESERVED_NAMES:
        return None
    exts_raw = raw.get("extensions", raw.get("ext", []))
    exts = []
    for token in _udl_tokens(exts_raw, split_commas=True):
        e = token.strip().lower()
        if e.startswith("*."):
            e = e[2:]
        elif e.startswith("."):
            e = e[1:]
        if e and e not in ("*", "."):
            exts.append(e)
    exts = _udl_dedupe(exts)
    lc_raw = raw.get("line_comments", raw.get("line_comment", []))
    line_comments = _udl_dedupe(_udl_tokens(lc_raw, split_commas=False))
    bstart = str(raw.get("block_comment_start", "") or "").strip()
    bend = str(raw.get("block_comment_end", "") or "").strip()
    if not bstart or not bend:
        bstart = ""
        bend = ""
    sd_raw = raw.get("string_delimiters", raw.get("string_delimiter", []))
    delimiters = _udl_dedupe(_udl_tokens(sd_raw, split_commas=False))
    esc = raw.get("escape_char", "\\")
    esc = "" if esc is None else str(esc).strip()
    if esc.lower() in ("", "none", "off"):
        esc = ""
    if len(esc) > 4:
        esc = esc[:4]
    def _words(key):
        words = _udl_tokens(raw.get(key, []), split_commas=True)
        return _udl_dedupe(words)
    return {
        "name": name,
        "extensions": exts,
        "case_sensitive": _udl_as_bool(raw.get("case_sensitive", False)),
        "keywords": _words("keywords"),
        "types": _words("types"),
        "builtins": _words("builtins"),
        "line_comments": line_comments,
        "block_comment_start": bstart,
        "block_comment_end": bend,
        "string_delimiters": delimiters,
        "escape_char": esc,
        "numbers": _udl_as_bool(raw.get("numbers", raw.get("highlight_numbers", True)), True),
        "multiline_strings": _udl_as_bool(raw.get("multiline_strings", False)),
        "fold_brackets": _udl_as_bool(raw.get("fold_brackets", True), True),
    }
def default_udl_definition(name="My Language"):
    return {
        "name": name,
        "extensions": ["mylang"],
        "case_sensitive": False,
        "keywords": ["if", "else", "for", "while", "return"],
        "types": [],
        "builtins": [],
        "line_comments": ["//"],
        "block_comment_start": "/*",
        "block_comment_end": "*/",
        "string_delimiters": ['"', "'"],
        "escape_char": "\\",
        "numbers": True,
        "multiline_strings": False,
        "fold_brackets": True,
    }
def parse_udl_file(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception as e:
        raise ValueError(f"Invalid UDL file:\n{e}")
    raw_list = None
    if isinstance(data, dict):
        if isinstance(data.get("languages"), list):
            raw_list = data["languages"]
        elif isinstance(data.get("user_languages"), list):
            raw_list = data["user_languages"]
        else:
            raw_list = [data]
    elif isinstance(data, list):
        raw_list = data
    else:
        raise ValueError("Invalid UDL file: expected a JSON object or list.")
    if not raw_list:
        raise ValueError("No language definitions found in file.")
    defs = []
    skipped = 0
    for raw in raw_list:
        norm = normalize_udl_definition(raw)
        if norm is None:
            skipped += 1
        else:
            defs.append(norm)
    if not defs:
        raise ValueError("No valid language definitions found in file.")
    return defs, skipped
def merge_user_languages(existing, incoming):
    out = []
    index = {}
    for item in existing or []:
        norm = normalize_udl_definition(item)
        if norm is None:
            continue
        key = norm["name"].lower()
        if key in index:
            out[index[key]] = norm
        else:
            index[key] = len(out)
            out.append(norm)
    added = 0
    replaced = 0
    for item in incoming or []:
        norm = normalize_udl_definition(item)
        if norm is None:
            continue
        key = norm["name"].lower()
        if key in index:
            out[index[key]] = norm
            replaced += 1
        else:
            index[key] = len(out)
            out.append(norm)
            added += 1
    return out, added, replaced
PAIR_MAP = {'(': ')', '[': ']', '{': '}', '"': '"', "'": "'"}
_SYMBOL_SOURCE = [
    ("Math", """
∀ for all
∂ partial differential
∃ exists
∄ does not exist
∅ empty set
∆ increment
∇ nabla
∈ element of
∉ not an element of
∋ contains as member
∏ n-ary product
∑ n-ary summation
− minus sign
∓ minus-or-plus sign
∔ dot plus
∕ division slash
∖ set minus
∗ asterisk operator
√ square root
∛ cube root
∜ fourth root
∝ proportional to
∞ infinity
∠ angle
∧ logical and
∨ logical or
∩ intersection
∪ union
∫ integral
∬ double integral
∭ triple integral
∮ contour integral
∯ surface integral
∰ volume integral
∴ therefore
∵ because
∽ reverse tilde
≅ approximately equal to
≈ almost equal to
≠ not equal to
≡ identical to
≤ less-than or equal to
≥ greater-than or equal to
≪ much less-than
≫ much greater-than
⊂ subset of
⊃ superset of
⊄ not a subset of
⊆ subset of or equal to
⊇ superset of or equal to
⊊ proper subset of
⊋ proper superset of
⊕ circled plus
⊖ circled minus
⊗ circled times
⊘ circled division slash
⊥ perpendicular
⋅ dot operator
⋯ midline horizontal ellipsis
⋮ vertical ellipsis
⋱ down right diagonal ellipsis
ℵ alef symbol
ℏ planck constant
ℓ script small l
ℝ real numbers
ℤ integers
ℕ natural numbers
ℚ rational numbers
ℂ complex numbers
∎ end of proof
∟ right angle
⌊ left floor
⌋ right floor
⌈ left ceiling
⌉ right ceiling
⟨ left angle bracket
⟩ right angle bracket
‖ double vertical line
∥ parallel to
≃ asymptotically equal to
≄ not asymptotically equal to
≇ neither approximately nor equal to
≐ approaches the limit
≟ questioned equal to
≢ not identical to
≮ not less-than
≯ not greater-than
⊀ does not precede
⊁ does not succeed
⋆ star operator
∘ ring operator
∙ bullet operator
⊞ squared plus
⊟ squared minus
⊠ squared times
⊡ squared dot
⊢ right tack
⊣ left tack
⊤ down tack
⊦ assertion
⊧ models
⊨ true
⊩ forces
⊪ triple vertical bar right turnstile
⊫ double vertical bar double right turnstile
⊬ does not prove
⊭ not true
⊮ does not force
⊯ does not satisfy
⊰ precedes under relation
⊱ succeeds under relation
⊲ normal subgroup of
⊳ contains as normal subgroup
⊴ normal subgroup of or equal to
⊵ contains as normal subgroup or equal to
⊶ original of
⊷ image of
⊸ multimap
⊹ hermitian conjugate matrix
⊺ intercalate
⊻ xor
⋀ n-ary logical and
⋁ n-ary logical or
⋂ n-ary intersection
⋃ n-ary union
⋄ diamond operator
⋇ division times
⋈ bowtie
⋉ left normal factor semidirect product
⋊ right normal factor semidirect product
⋋ left semidirect product
⋌ right semidirect product
⋍ reversed tilde equals
⋎ curly logical or
⋏ curly logical and
⋐ double subset
⋑ double superset
⋒ double intersection
⋓ double union
⋔ pitchfork
⋕ equal and parallel to
⋖ less-than with dot
⋗ greater-than with dot
⋘ very much less-than
⋙ very much greater-than
⋚ less-than equal to or greater-than
⋛ greater-than equal to or less-than
⋜ equal to or less-than
⋝ equal to or greater-than
⋞ equal to or precedes
⋟ equal to or succeeds
⋠ does not precede or equal
⋡ does not succeed or equal
⋢ not square image of or equal to
⋣ not square original of or equal to
⋤ square image of or equal to
⋥ square original of or equal to
⋦ less-than but not equivalent to
⋧ greater-than but not equivalent to
⋨ precedes but not equivalent to
⋩ succeeds but not equivalent to
⋪ not normal subgroup of
⋫ does not contain as normal subgroup
⋬ not normal subgroup of or equal to
⋭ does not contain as normal subgroup or equal
∿ sine wave
"""),
    ("Greek", """
Α capital alpha
α alpha
Β capital beta
β beta
Γ capital gamma
γ gamma
Δ capital delta
δ delta
Ε capital epsilon
ε epsilon
Ζ capital zeta
ζ zeta
Η capital eta
η eta
Θ capital theta
θ theta
Ι capital iota
ι iota
Κ capital kappa
κ kappa
Λ capital lambda
λ lambda
Μ capital mu
μ mu
Ν capital nu
ν nu
Ξ capital xi
ξ xi
Ο capital omicron
ο omicron
Π capital pi
π pi
Ρ capital rho
ρ rho
Σ capital sigma
σ sigma
ς final sigma
Τ capital tau
τ tau
Υ capital upsilon
υ upsilon
Φ capital phi
φ phi
Χ capital chi
χ chi
Ψ capital psi
ψ psi
Ω capital omega
ω omega
ϑ theta symbol
ϖ pi symbol
ϱ rho symbol
ϕ phi symbol
ϵ lunate epsilon
ϐ beta symbol
ϒ upsilon with hook symbol
ϓ upsilon with acute and hook symbol
ϔ upsilon with diaeresis and hook symbol
Ϙ archaic koppa
ϙ small archaic koppa
Ϛ stigma
ϛ small stigma
Ϝ digamma
ϝ small digamma
Ϟ koppa
ϟ small koppa
Ϡ sampi
ϡ small sampi
Ͱ capital heta
ͱ small heta
"""),
    ("Arrows", """
← leftwards arrow
↑ upwards arrow
→ rightwards arrow
↓ downwards arrow
↔ left right arrow
↕ up down arrow
↖ up-left arrow
↗ up-right arrow
↘ down-right arrow
↙ down-left arrow
↚ leftwards arrow with stroke
↛ rightwards arrow with stroke
⇐ leftwards double arrow
⇑ upwards double arrow
⇒ rightwards double arrow
⇓ downwards double arrow
⇔ left right double arrow
⇕ up down double arrow
⇦ leftwards white arrow
⇧ upwards white arrow
⇨ rightwards white arrow
⇩ downwards white arrow
⇄ rightwards arrow over leftwards arrow
⇅ upwards arrow leftwards of downwards arrow
⇆ leftwards arrow over rightwards arrow
⇇ leftwards paired arrows
⇉ rightwards paired arrows
⇌ rightwards arrow over leftwards arrow
⟵ long leftwards arrow
⟶ long rightwards arrow
⟷ long left right arrow
⟹ long rightwards double arrow
⟸ long leftwards double arrow
⟺ long left right double arrow
➔ heavy round-tipped rightwards arrow
➜ heavy round-tipped rightwards arrow ornament
➝ heavy triangle-headed rightwards arrow
➞ heavy triangle-headed rightwards arrow ornament
➡ black rightwards arrow
⬅ leftwards black arrow
⬆ upwards black arrow
⬇ downwards black arrow
⬌ left right black arrow
↩ leftwards arrow with hook
↪ rightwards arrow with hook
↜ leftwards wave arrow
↝ rightwards wave arrow
↞ leftwards two headed arrow
↟ upwards two headed arrow
↠ rightwards two headed arrow
↡ downwards two headed arrow
↢ leftwards arrow with tail
↣ rightwards arrow with tail
↤ leftwards arrow from bar
↥ upwards arrow from bar
↦ rightwards arrow from bar
↧ downwards arrow from bar
↨ up down arrow with base
↵ downwards arrow with corner leftwards
↶ anticlockwise top semicircle arrow
↷ clockwise top semicircle arrow
↸ north west arrow to long bar
↹ leftwards arrow to bar over rightwards arrow to bar
↺ anticlockwise open circle arrow
↻ clockwise open circle arrow
↼ leftwards harpoon with barb upwards
↽ leftwards harpoon with barb downwards
↾ upwards harpoon with barb rightwards
↿ upwards harpoon with barb leftwards
⇀ rightwards harpoon with barb upwards
⇁ rightwards harpoon with barb downwards
⇂ downwards harpoon with barb rightwards
⇃ downwards harpoon with barb leftwards
⇋ leftwards harpoon over rightwards harpoon
⇍ leftwards double arrow with stroke
⇎ left right double arrow with stroke
⇏ rightwards double arrow with stroke
⇖ north west double arrow
⇗ north east double arrow
⇘ south east double arrow
⇙ south west double arrow
⇚ leftwards triple arrow
⇛ rightwards triple arrow
⇜ leftwards squiggle arrow
⇝ rightwards squiggle arrow
⇞ upwards arrow with double stroke
⇟ downwards arrow with double stroke
⇠ leftwards dashed arrow
⇡ upwards dashed arrow
⇢ rightwards dashed arrow
⇣ downwards dashed arrow
⇤ leftwards arrow to bar
⇥ rightwards arrow to bar
⇪ upwards arrow from bar
⇫ upwards arrow on pedestal
⇬ upwards arrow on pedestal with horizontal bar
⇭ upwards arrow on pedestal with vertical bar
⇮ upwards double arrow
⇯ upwards double arrow from bar
⇰ rightwards white arrow from bar
⇱ north west arrow to corner
⇲ south east arrow to corner
⇳ up down white arrow
⇴ right arrow with small circle
⇵ downwards arrow leftwards of upwards arrow
⇶ three rightwards arrows
⇷ leftwards arrow with vertical stroke
⇸ rightwards arrow with vertical stroke
⇹ left right arrow with vertical stroke
⇺ leftwards arrow with double vertical stroke
⇻ rightwards arrow with double vertical stroke
⇼ left right arrow with double vertical stroke
⇽ leftwards open-headed arrow
⇾ rightwards open-headed arrow
⇿ left right open-headed arrow
⤀ rightwards two-headed arrow with vertical stroke
⤁ rightwards two-headed arrow with double vertical stroke
⤂ leftwards double arrow with vertical stroke
⤃ rightwards double arrow with vertical stroke
⤄ left right double arrow with vertical stroke
⤅ rightwards two-headed arrow from bar
⤆ leftwards double arrow from bar
⤇ rightwards double arrow from bar
⤈ downwards arrow with horizontal stroke
⤉ upwards arrow with horizontal stroke
⤊ upwards triple arrow
⤋ downwards triple arrow
⤌ leftwards double dash arrow
⤍ rightwards double dash arrow
⤎ leftwards triple dash arrow
⤏ rightwards triple dash arrow
⤐ rightwards two-headed triple dash arrow
⤑ rightwards arrow with dotted stem
⤒ upwards arrow to bar
⤓ downwards arrow to bar
⤔ rightwards arrow with tail with vertical stroke
⤕ rightwards arrow with tail with double vertical stroke
⤖ rightwards two-headed arrow with tail
⤗ rightwards two-headed arrow with tail with vertical stroke
⤘ rightwards two-headed arrow with tail with double vertical stroke
⤙ leftwards arrow-tail
⤚ rightwards arrow-tail
⤛ leftwards double arrow-tail
⤜ rightwards double arrow-tail
⤝ leftwards arrow to black diamond
⤞ rightwards arrow to black diamond
⤟ leftwards arrow from bar to black diamond
⤠ rightwards arrow from bar to black diamond
⤡ north west and south east arrow
⤢ north east and south west arrow
⤣ north west arrow with hook
⤤ north east arrow with hook
⤥ south east arrow with hook
⤦ south west arrow with hook
⤧ north west arrow and north east arrow
⤨ north east and south east arrow
⤩ south east arrow and south west arrow
⤪ south west arrow and north west arrow
⤫ rising diagonal crossing falling diagonal
⤬ falling diagonal crossing rising diagonal
⤭ south east arrow crossing north east arrow
⤮ north east arrow crossing south east arrow
⤯ falling diagonal crossing north east arrow
⤰ rising diagonal crossing south east arrow
⤱ north east arrow crossing north west arrow
⤲ north west arrow crossing north east arrow
⤳ wave arrow pointing directly right
⤴ arrow pointing rightwards then curving upwards
⤵ arrow pointing rightwards then curving downwards
⤶ arrow pointing downwards then curving leftwards
⤷ arrow pointing downwards then curving rightwards
⤸ right-side arc clockwise arrow
⤹ left-side arc anticlockwise arrow
⤺ top arc anticlockwise arrow
⤻ bottom arc anticlockwise arrow
⤼ top arc clockwise arrow with minus
⤽ top arc anticlockwise arrow with plus
⤾ lower right semicircular clockwise arrow
⤿ lower left semicircular anticlockwise arrow
⥀ anticlockwise closed circle arrow
⥁ clockwise closed circle arrow
⥂ rightwards arrow above short leftwards arrow
⥃ leftwards arrow above short rightwards arrow
⥄ short rightwards arrow above leftwards arrow
⥅ rightwards arrow with plus below
⥆ leftwards arrow with plus below
⥇ rightwards arrow through x
⥈ left right arrow through small circle
⥉ upwards two-headed arrow from small circle
"""),
    ("Punctuation", """
• bullet
◦ white bullet
‣ triangular bullet
· middle dot
… horizontal ellipsis
‰ per mille sign
′ prime
″ double prime
‴ triple prime
§ section sign
¶ pilcrow sign
† dagger
‡ double dagger
‼ double exclamation mark
⁇ double question mark
⁈ question exclamation mark
⁉ exclamation question mark
« left guillemet
» right guillemet
‹ single left guillemet
› single right guillemet
“ left double quotation mark
” right double quotation mark
‘ left single quotation mark
’ right single quotation mark
„ double low quotation mark
‚ single low quotation mark
— em dash
– en dash
‒ figure dash
― horizontal bar
¡ inverted exclamation mark
¿ inverted question mark
⁃ hyphen bullet
※ reference mark
⁂ asterism
⁑ two asterisks aligned vertically
‱ per ten thousand sign
‵ reversed prime
‶ reversed double prime
‷ reversed triple prime
‸ caret
⁀ character tie
⁁ caret insertion point
⁒ commercial minus sign
⁓ swung dash
⁔ undertie
⁕ character tie
⁖ three dot punctuation
⁗ quadruple prime
⁘ four dot punctuation
⁙ five dot punctuation
⁚ two dot punctuation
⁛ four dot mark
⁜ dotted cross
⁝ tricolon
⁞ vertical four dots
⁊ tironian et
⁋ reversed pilcrow
⁌ black leftwards bullet
⁍ black rightwards bullet
⁎ low asterisk
⁏ reversed semicolon
"""),
    ("Currency", """
$ dollar sign
¢ cent sign
£ pound sign
¤ currency sign
¥ yen sign
€ euro sign
₹ indian rupee sign
₽ russian ruble sign
₩ won sign
₪ new shekel sign
₫ dong sign
₱ philippine peso sign
₦ naira sign
₴ hryvnia sign
₡ colon sign
₸ tenge sign
₺ turkish lira sign
₼ azerbaijani manat sign
₾ lari sign
₿ bitcoin sign
₠ euro-currency sign
₢ cruzeiro sign
₣ french franc sign
₤ lira sign
₧ peseta sign
₨ rupee sign
₭ kip sign
₮ tugrik sign
₯ drachma sign
₰ german penny sign
₲ guarani sign
₳ austral sign
₵ cedi sign
₶ livre tournois sign
₷ spesmilo sign
₻ nordic mark sign
"""),
    ("Fractions and Scripts", """
½ fraction one half
⅓ fraction one third
⅔ fraction two thirds
¼ fraction one quarter
¾ fraction three quarters
⅕ fraction one fifth
⅖ fraction two fifths
⅗ fraction three fifths
⅘ fraction four fifths
⅙ fraction one sixth
⅚ fraction five sixths
⅛ fraction one eighth
⅜ fraction three eighths
⅝ fraction five eighths
⅞ fraction seven eighths
⅐ fraction one seventh
⅑ fraction one ninth
⅒ fraction one tenth
⁰ superscript zero
¹ superscript one
² superscript two
³ superscript three
⁴ superscript four
⁵ superscript five
⁶ superscript six
⁷ superscript seven
⁸ superscript eight
⁹ superscript nine
⁺ superscript plus
⁻ superscript minus
⁼ superscript equals
⁽ superscript left parenthesis
⁾ superscript right parenthesis
ⁿ superscript n
₀ subscript zero
₁ subscript one
₂ subscript two
₃ subscript three
₄ subscript four
₅ subscript five
₆ subscript six
₇ subscript seven
₈ subscript eight
₉ subscript nine
₊ subscript plus
₋ subscript minus
₌ subscript equals
₍ subscript left parenthesis
₎ subscript right parenthesis
↉ fraction zero thirds
ᵃ superscript a
ᵇ superscript b
ᶜ superscript c
ᵈ superscript d
ᵉ superscript e
ᶠ superscript f
ᵍ superscript g
ʰ superscript h
ⁱ superscript i
ʲ superscript j
ᵏ superscript k
ˡ superscript l
ᵐ superscript m
ᵒ superscript o
ᵖ superscript p
ʳ superscript r
ˢ superscript s
ᵗ superscript t
ᵘ superscript u
ᵛ superscript v
ʷ superscript w
ˣ superscript x
ʸ superscript y
ᶻ superscript z
ₐ subscript a
ₑ subscript e
ₕ subscript h
ᵢ subscript i
ⱼ subscript j
ₖ subscript k
ₗ subscript l
ₘ subscript m
ₙ subscript n
ₒ subscript o
ₚ subscript p
ᵣ subscript r
ₛ subscript s
ₜ subscript t
ᵤ subscript u
ᵥ subscript v
ₓ subscript x
"""),
    ("Shapes and Music", """
★ black star
☆ white star
✦ black four-pointed star
✧ white four-pointed star
✩ stress outlined white star
✪ circled white star
✫ open centre black star
✮ heavy outlined black star
♠ spade suit
♣ club suit
♥ heart suit
♦ diamond suit
♤ white spade suit
♡ white heart suit
♢ white diamond suit
♧ white club suit
◆ black diamond
◇ white diamond
○ white circle
● black circle
◎ bullseye
◉ fisheye
■ black square
□ white square
▪ black small square
▫ white small square
▲ black up-pointing triangle
△ white up-pointing triangle
▼ black down-pointing triangle
▽ white down-pointing triangle
► black right-pointing pointer
◄ black left-pointing pointer
▶ black right-pointing triangle
◀ black left-pointing triangle
♀ female sign venus
♂ male sign mars
♪ eighth note
♫ beamed eighth notes
♬ beamed sixteenth notes
♩ quarter note
♭ flat
♮ natural
♯ sharp
☀ black sun
☁ cloud
☂ umbrella
☃ snowman
☺ white smiling face
☻ black smiling face
☼ white sun with rays
☾ last quarter moon
☽ first quarter moon
◐ circle left half black
◑ circle right half black
◒ circle lower half black
◓ circle upper half black
◔ circle upper right quadrant black
◕ circle all but upper left quadrant black
◖ left half black circle
◗ right half black circle
◘ inverse bullet
◙ inverse white circle
◚ upper half inverse white circle
◛ lower half inverse white circle
◜ upper left quadrant circular arc
◝ upper right quadrant circular arc
◞ lower right quadrant circular arc
◟ lower left quadrant circular arc
◠ upper half circle
◡ lower half circle
◢ black lower right triangle
◣ black lower left triangle
◤ black upper left triangle
◥ black upper right triangle
◧ square with left half black
◨ square with right half black
◩ square with upper left diagonal half black
◪ square with lower right diagonal half black
◫ white square with vertical bisecting line
◬ white up-pointing triangle with dot
◭ up-pointing triangle with left half black
◮ up-pointing triangle with right half black
◯ large circle
☰ trigram heaven
☱ trigram lake
☲ trigram fire
☳ trigram thunder
☴ trigram wind
☵ trigram water
☶ trigram mountain
☷ trigram earth
⚪ medium white circle
⚫ medium black circle
▣ white square containing small black square
▤ square with horizontal fill
▥ square with vertical fill
▦ square with orthogonal crosshatch fill
▧ square with upper left to lower right fill
▨ square with upper right to lower left fill
▩ square with diagonal crosshatch fill
"""),
    ("Technical", """
© copyright sign
® registered sign
™ trade mark sign
° degree sign
± plus-minus sign
× multiplication sign
÷ division sign
µ micro sign
№ numero sign
℡ telephone sign
⌘ place of interest sign
⌥ option key
⌃ up arrowhead control key
⌫ erase to the left
⌦ erase to the right
⏎ return symbol
⎋ escape
⇥ rightwards arrow to bar tab
¬ not sign
¦ broken bar
¨ diaeresis
¯ macron
˘ breve
˙ dot above
˚ ring above
˛ ogonek
˜ small tilde
˝ double acute accent
⌀ diameter sign
⌐ negation
⌂ house
⌛ hourglass
⏳ hourglass with flowing sand
⌚ watch
⏏ eject symbol
⚠ warning sign
⚡ high voltage sign
⚙ gear
☎ black telephone
☏ white telephone
⌨ keyboard
⏻ power symbol
⏪ fast reverse button
⏩ fast forward button
⏫ fast up button
⏬ fast down button
⏭ next track button
⏮ previous track button
⏯ play or pause button
⏸ pause button
⏹ stop button
⏺ record button
⌅ projective
⌆ perspective
⌇ wavy line
⌌ top left crop corner
⌍ top right crop corner
⌎ bottom right crop corner
⌏ bottom left crop corner
⌧ clear
"""),
    ("Box Drawing", """
─ box light horizontal
│ box light vertical
┌ box light down and right
┐ box light down and left
└ box light up and right
┘ box light up and left
├ box light vertical and right
┤ box light vertical and left
┬ box light down and horizontal
┴ box light up and horizontal
┼ box light vertical and horizontal
━ box heavy horizontal
┃ box heavy vertical
┏ box heavy down and right
┓ box heavy down and left
┗ box heavy up and right
┛ box heavy up and left
┣ box heavy vertical and right
┫ box heavy vertical and left
┳ box heavy down and horizontal
┻ box heavy up and horizontal
╋ box heavy vertical and horizontal
═ box double horizontal
║ box double vertical
╔ box double down and right
╗ box double down and left
╚ box double up and right
╝ box double up and left
╠ box double vertical and right
╣ box double vertical and left
╦ box double down and horizontal
╩ box double up and horizontal
╬ box double vertical and horizontal
╭ box light arc down and right
╮ box light arc down and left
╯ box light arc up and left
╰ box light arc up and right
╱ box light diagonal upper right to lower left
╲ box light diagonal upper left to lower right
╳ box light diagonal cross
░ light shade
▒ medium shade
▓ dark shade
█ full block
▄ lower half block
▀ upper half block
▌ left half block
▐ right half block
▁ lower one eighth block
▂ lower one quarter block
▃ lower three eighths block
▅ lower five eighths block
▆ lower three quarters block
▇ lower seven eighths block
╴ box light left
╵ box light up
╶ box light right
╷ box light down
╸ box heavy left
╹ box heavy up
╺ box heavy right
╻ box heavy down
╼ box light left and heavy right
╽ box light up and heavy down
╾ box heavy left and light right
╿ box heavy up and light down
▉ left seven eighths block
▊ left three quarters block
▋ left five eighths block
▍ left three eighths block
▎ left one quarter block
▏ left one eighth block
▔ upper one eighth block
▕ right one eighth block
▖ quadrant lower left
▗ quadrant lower right
▘ quadrant upper left
▙ quadrant upper left and lower left and lower right
▚ quadrant upper left and lower right
▛ quadrant upper left and upper right and lower left
▜ quadrant upper left and upper right and lower right
▝ quadrant upper right
▞ quadrant upper right and lower left
▟ quadrant upper right and lower right and lower left
"""),
    ("Checks and Symbols", """
✓ check mark
✔ heavy check mark
✕ multiplication x
✖ heavy multiplication x
✗ ballot x
✘ heavy ballot x
☑ ballot box with check
☒ ballot box with x
⏰ alarm clock
⏱ stopwatch
⏲ timer clock
⭐ white medium star
✨ sparkles
❄ snowflake
☕ hot beverage
♻ recycling symbol
⚓ anchor
✂ scissors
✈ airplane
✉ envelope
✏ pencil
✒ black nib
✍ writing hand
☘ shamrock
☝ white up pointing index
☞ white right pointing index
☜ white left pointing index
☟ white down pointing index
✿ black florette
❀ white florette
❁ eight petalled outlined black florette
❤ heavy black heart
❥ rotated heavy black heart bullet
❣ heavy heart exclamation mark ornament
☯ yin yang
☮ peace symbol
☣ biohazard sign
☢ radioactive sign
⚖ scales
☠ skull and crossbones
✁ upper blade scissors
✃ lower blade scissors
✄ white scissors
✎ lower right pencil
✐ upper right pencil
✑ white nib
✚ heavy greek cross
✛ open centre greek cross
✜ heavy open centre greek cross
✢ four teardrop-spoked asterisk
✣ four balloon-spoked asterisk
✤ heavy four balloon-spoked asterisk
✥ four club-spoked asterisk
✬ black four pointed star
✭ outlined white star
✯ pinwheel star
✰ glowing star
✱ heavy asterisk
✲ open centre asterisk
✳ eight spoked asterisk
✴ eight pointed black star
✵ eight pointed rectilinear black star
✶ heavy six pointed black star
✷ six pointed black star
✸ heavy eight pointed rectilinear black star
✹ twelve pointed black star
✺ sixteen pointed asterisk
✻ teardrop-spoked asterisk
✼ open centre teardrop-spoked asterisk
✽ heavy teardrop-spoked asterisk
✾ six petalled black and white florette
❂ circled open centre eight pointed star
❃ four club-spoked open centre asterisk
❅ tight trifoliate snowflake
❆ heavy chevron snowflake
❇ sparkle
❈ heavy sparkle
❉ balloon-spoked asterisk
❊ eight teardrop-spoked propeller asterisk
❋ heavy eight teardrop-spoked propeller asterisk
❢ heavy heart exclamation mark ornament
❦ floral heart
❧ rotated floral heart bullet
➤ black rightwards arrowhead
➥ three-d top-lighted rightwards arrowhead
➦ three-d bottom-lighted rightwards arrowhead
➧ stress outlined rightwards arrowhead
➨ heavy concave-pointed black rightwards arrowhead
➩ right-shaded white rightwards arrowhead
➪ left-shaded white rightwards arrowhead
➫ back-tilted shadowed white rightwards arrowhead
➬ front-tilted shadowed white rightwards arrowhead
➭ heavy lower right-shadowed white rightwards arrowhead
➮ heavy upper right-shadowed white rightwards arrowhead
➯ notched lower right-shadowed white rightwards arrowhead
➰ curly loop
☙ reversed rotated floral heart bullet
"""),
    ("Roman Numerals", """
Ⅰ roman numeral one
Ⅱ roman numeral two
Ⅲ roman numeral three
Ⅳ roman numeral four
Ⅴ roman numeral five
Ⅵ roman numeral six
Ⅶ roman numeral seven
Ⅷ roman numeral eight
Ⅸ roman numeral nine
Ⅹ roman numeral ten
Ⅺ roman numeral eleven
Ⅻ roman numeral twelve
Ⅼ roman numeral fifty
Ⅽ roman numeral one hundred
Ⅾ roman numeral five hundred
Ⅿ roman numeral one thousand
ⅰ small roman numeral one
ⅱ small roman numeral two
ⅲ small roman numeral three
ⅳ small roman numeral four
ⅴ small roman numeral five
ⅵ small roman numeral six
ⅶ small roman numeral seven
ⅷ small roman numeral eight
ⅸ small roman numeral nine
ⅹ small roman numeral ten
ⅺ small roman numeral eleven
ⅻ small roman numeral twelve
ⅼ small roman numeral fifty
ⅽ small roman numeral one hundred
ⅾ small roman numeral five hundred
ⅿ small roman numeral one thousand
ↀ roman numeral one thousand cd
ↁ roman numeral five thousand
ↂ roman numeral ten thousand
Ↄ roman numeral reversed one hundred
ↄ small roman numeral reversed one hundred
"""),
    ("Letterlike Symbols", """
℀ account of
℁ addressed to the subject
ℂ double-struck capital c
℃ degree celsius
℅ care of
℆ cada una
ℇ euler constant
℈ estimated symbol
℉ degree fahrenheit
ℊ script small g
ℋ script capital h
ℌ black-letter capital h
ℍ double-struck capital h
ℎ planck constant
ℐ script capital i
ℑ black-letter capital i
ℒ script capital l
℔ lb bar symbol
ℕ double-struck capital n
℗ sound recording copyright
℘ script capital p
ℙ double-struck capital p
ℚ double-struck capital q
ℛ script capital r
ℜ black-letter capital r
℞ prescription take
℟ response
℠ service mark
℣ versicle
ℤ double-struck capital z
℥ ounce sign
℧ inverted ohm sign
ℨ black-letter capital z
℩ turned greek small letter iota
K kelvin sign
Å angstrom sign
ℬ script capital b
ℭ black-letter capital c
℮ estimated symbol alternate
ℯ script small e
ℰ script capital e
ℱ script capital f
Ⅎ turned capital f
ℳ script capital m
ℴ script small o
ℶ bet symbol
ℷ gimel symbol
ℸ dalet symbol
ℼ double-struck small pi
ℽ double-struck small gamma
ℾ double-struck capital gamma
ℿ double-struck capital pi
⅀ double-struck n-ary summation
⅁ turned sans-serif capital g
⅂ turned sans-serif capital l
⅃ reversed sans-serif capital l
⅄ turned sans-serif capital y
ⅅ double-struck italic capital d
ⅆ double-struck italic small d
ⅇ double-struck italic small e
ⅈ double-struck italic small i
ⅉ double-struck italic small j
⅊ property line
⅋ turned ampersand
⅌ per sign
⅍ aktieselskab
ⅎ turned small f
"""),
    ("Zodiac and Planets", """
♈ aries
♉ taurus
♊ gemini
♋ cancer
♌ leo
♍ virgo
♎ libra
♏ scorpio
♐ sagittarius
♑ capricorn
♒ aquarius
♓ pisces
☉ sun
☿ mercury
♁ earth
♃ jupiter
♄ saturn
♅ uranus
♆ neptune
♇ pluto
⚷ chiron
⚸ black moon lilith
⚹ sextile
⚺ semisextile
⚻ quintile
⚼ biquintile
"""),
    ("Chess and Dice", """
♔ white chess king
♕ white chess queen
♖ white chess rook
♗ white chess bishop
♘ white chess knight
♙ white chess pawn
♚ black chess king
♛ black chess queen
♜ black chess rook
♝ black chess bishop
♞ black chess knight
♟ black chess pawn
⚀ die face one
⚁ die face two
⚂ die face three
⚃ die face four
⚄ die face five
⚅ die face six
"""),
]
def _symbol_enclosed_numbers():
    items = []
    for i in range(1, 21):
        items.append((chr(0x2460 + i - 1), f"circled number {i}"))
    for i in range(1, 21):
        items.append((chr(0x2474 + i - 1), f"parenthesized number {i}"))
    for i in range(1, 21):
        items.append((chr(0x2488 + i - 1), f"number {i} full stop"))
    for i in range(1, 11):
        items.append((chr(0x24F5 + i - 1), f"double circled number {i}"))
    for i in range(1, 11):
        items.append((chr(0x2776 + i - 1), f"dingbat negative circled number {i}"))
    for i in range(1, 11):
        items.append((chr(0x2780 + i - 1), f"dingbat circled sans-serif number {i}"))
    for i in range(1, 11):
        items.append((chr(0x278A + i - 1), f"dingbat negative circled sans-serif number {i}"))
    for i in range(11, 21):
        items.append((chr(0x24EB + i - 11), f"negative circled number {i}"))
    return items

def _symbol_enclosed_letters():
    items = []
    for i in range(26):
        items.append((chr(0x24B6 + i), f"circled capital letter {chr(65 + i)}"))
    for i in range(26):
        items.append((chr(0x24D0 + i), f"circled small letter {chr(97 + i)}"))
    for i in range(26):
        items.append((chr(0x249C + i), f"parenthesized small letter {chr(97 + i)}"))
    return items

def _symbol_braille_patterns():
    items = []
    dot_bits = [(0x01, "1"), (0x02, "2"), (0x04, "3"), (0x08, "4"), (0x10, "5"), (0x20, "6")]
    for i in range(64):
        ch = chr(0x2800 + i)
        if i == 0:
            name = "braille blank"
        else:
            name = "braille dots " + " ".join(d for bit, d in dot_bits if i & bit)
        items.append((ch, name))
    return items

def _load_symbol_groups():
    groups = []
    seen = set()
    source = list(_SYMBOL_SOURCE)
    source.extend([
        ("Enclosed Numbers", _symbol_enclosed_numbers()),
        ("Enclosed Letters", _symbol_enclosed_letters()),
        ("Braille Patterns", _symbol_braille_patterns()),
    ])
    for category, raw in source:
        items = []
        entries = raw if isinstance(raw, list) else None
        if entries is not None:
            parsed = entries
        else:
            parsed = []
            for line in raw.strip("\n").splitlines():
                s = line.strip()
                if not s:
                    continue
                parts = s.split(" ", 1)
                ch = parts[0]
                name = parts[1].strip() if len(parts) > 1 else ch
                parsed.append((ch, name))
        for ch, name in parsed:
            if ch in seen:
                continue
            seen.add(ch)
            items.append((ch, name))
        if items:
            groups.append((category, items))
    return groups
SYMBOL_GROUPS = _load_symbol_groups()
SYMBOL_SEARCH_PLACEHOLDER = "Search symbols..."
MACRO_INSERT = "insert"
MACRO_DELETE = "delete"
MACRO_REPLACE = "replace"
MACRO_SET_CURSOR = "set_cursor"
MACRO_SELECT = "select"
class MacroRecorder:
    def __init__(self, editor=None):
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
        if not self.core.macro_from_json(self._handle, js):
            raise ValueError("Invalid macro JSON file.")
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

def _apply_titlebar_theme(tk_win, is_dark: bool):
    if sys.platform != "win32":
        return
    try:
        if not tk_win.winfo_exists():
            return
    except Exception:
        return
    try:
        import ctypes
        from ctypes import wintypes
        dwmapi = ctypes.windll.dwmapi
        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
        ]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        child_hwnd = tk_win.winfo_id()
        hwnd = int(user32.GetAncestor(child_hwnd, 2) or child_hwnd)
        if not hwnd:
            return
        try:
            build = sys.getwindowsversion().build
        except Exception:
            build = 0
        theme = DARK if is_dark else LIGHT
        if build >= 22000:
            cap_color = theme.get("titlebar_bg") or theme.get("bg") or ("#1e1e1e" if is_dark else "#ffffff")
            txt_color = theme.get("titlebar_fg") or theme.get("fg") or ("#d4d4d4" if is_dark else "#1f2328")
            state = (bool(is_dark), str(cap_color), str(txt_color), build)
        else:
            cap_color = txt_color = None
            state = (bool(is_dark), build)
        if getattr(tk_win, "_titlebar_theme_state", None) == state:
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
        if build >= 22000:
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
        visible = bool(user32.IsWindowVisible(wintypes.HWND(hwnd)))
        if visible and build < 22000:
            _refresh_hwnd_titlebar(hwnd)
        tk_win._titlebar_theme_state = state
        tk_win._titlebar_theme_applied_visible = visible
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
    tk_win._titlebar_theme_dark = bool(is_dark)
    _apply_titlebar_theme(tk_win, is_dark)
    if not getattr(tk_win, "_titlebar_theme_map_bound", False):
        try:
            tk_win._titlebar_theme_map_bound = True
            def _on_titlebar_map(e, w=tk_win):
                if e.widget is not w:
                    return
                if not getattr(w, "_titlebar_theme_applied_visible", False):
                    w._titlebar_theme_state = None
                _apply_titlebar_theme(w, bool(getattr(w, "_titlebar_theme_dark", False)))
            tk_win.bind("<Map>", _on_titlebar_map, add="+")
        except Exception:
            pass

_TITLEBAR_HWND_STATES = {}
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
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        h = wintypes.HWND(int(hwnd))
        cap = cap_color or ("#1e1e1e" if is_dark else "#ffffff")
        txt = txt_color or ("#d4d4d4" if is_dark else "#1f2328")
        try:
            build = sys.getwindowsversion().build
        except Exception:
            build = 0
        state = (bool(is_dark), str(cap), str(txt), build)
        try:
            visible = bool(user32.IsWindowVisible(h))
        except Exception:
            visible = True
        if visible and _TITLEBAR_HWND_STATES.get(int(hwnd)) == state:
            return True
        dark_val = wintypes.DWORD(1 if is_dark else 0)
        for attr in (20, 19):
            try:
                dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(attr),
                                             ctypes.byref(dark_val),
                                             ctypes.sizeof(dark_val))
            except Exception:
                pass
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
                                0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
        except Exception:
            pass
        _refresh_hwnd_titlebar(hwnd)
        if visible:
            _TITLEBAR_HWND_STATES[int(hwnd)] = state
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

_TK_NAMED_COLORS = frozenset("""
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond
blue blueviolet brown burlywood cadetblue chartreuse chocolate coral
cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray
darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey
darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue
firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod
gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon
lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue
lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue
mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen
mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru
pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown
salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray
slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet
wheat white whitesmoke yellow yellowgreen
""".split())


def _named_color_fallback(name):
    lower = name.lower()
    if lower in _TK_NAMED_COLORS:
        return True
    if lower.startswith(("gray", "grey")):
        suffix = lower[4:]
        return suffix.isdigit() and 0 <= int(suffix) <= 100
    return False


def _is_valid_color(val):
    if not isinstance(val, str):
        return False
    v = val.strip()
    if not v:
        return False
    if v.startswith("#"):
        h = v[1:]
        return len(h) in (3, 4, 6, 8) and all(c in "0123456789abcdefABCDEF" for c in h)
    name = v.replace(" ", "")
    if not name or not name[0].isalpha():
        return False
    root = getattr(tk, "_default_root", None)
    if root is not None:
        try:
            if root.winfo_exists():
                try:
                    root.winfo_rgb(name)
                    return True
                except Exception:
                    return False
        except Exception:
            pass
    return _named_color_fallback(name)
def _parse_theme_data(data, base_dir=""):
    if not isinstance(data, dict):
        raise ValueError("Theme file must contain a JSON object.")
    base = str(data.get("base", data.get("mode", "both"))).lower()
    if base not in ("light", "dark", "both"):
        base = "both"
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
    if isinstance(data.get("light"), dict):
        theme["light"].update(_clean_colors(data["light"]))
    if isinstance(data.get("dark"), dict):
        theme["dark"].update(_clean_colors(data["dark"]))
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
def get_user_themes_dir():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    themes_dir = os.path.join(appdata, "Notepad", "themes")
    try:
        os.makedirs(themes_dir, exist_ok=True)
    except OSError:
        pass
    return themes_dir
def _theme_filename_for_name(name):
    base = str(name or "Theme").strip() or "Theme"
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", base).strip(" .")
    if not base:
        base = "Theme"
    if len(base) > 120:
        base = base[:120].rstrip(" .") or "Theme"
    if base.upper() in {"CON", "PRN", "AUX", "NUL",
                        "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
                        "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}:
        base = "_" + base
    return base + ".json"
def _theme_has_content(theme):
    if not isinstance(theme, dict):
        return False
    icon = theme.get("icon") or {}
    return bool(theme.get("light") or theme.get("dark") or icon.get("file")
                or icon.get("default") or icon.get("light") or icon.get("dark"))
def _load_theme_file(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return _parse_theme_data(data, base_dir=os.path.dirname(os.path.abspath(path)))
def _theme_to_file_payload(theme):
    return {
        "name": str(theme.get("name", "Imported Theme")),
        "base": str(theme.get("mode", "both")),
        "light": dict(theme.get("light") or {}),
        "dark": dict(theme.get("dark") or {}),
        "icon": {
            "file": (theme.get("icon") or {}).get("file"),
            "default": dict((theme.get("icon") or {}).get("default") or {}),
            "light": dict((theme.get("icon") or {}).get("light") or {}),
            "dark": dict((theme.get("icon") or {}).get("dark") or {}),
        },
    }
def save_theme_to_library(theme, filename=None):
    themes_dir = get_user_themes_dir()
    if not filename:
        filename = _theme_filename_for_name(theme.get("name"))
    filename = os.path.basename(filename)
    if not filename.lower().endswith(".json"):
        filename += ".json"
    path = os.path.join(themes_dir, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(_theme_to_file_payload(theme), f, ensure_ascii=False, indent=2)
    return filename
def list_user_theme_files():
    themes_dir = get_user_themes_dir()
    try:
        names = sorted(os.listdir(themes_dir), key=lambda s: s.lower())
    except OSError:
        return []
    out = []
    for fname in names:
        if not fname.lower().endswith(".json"):
            continue
        path = os.path.join(themes_dir, fname)
        if not os.path.isfile(path):
            continue
        try:
            theme = _load_theme_file(path)
        except Exception:
            continue
        if not _theme_has_content(theme):
            continue
        out.append({
            "file": fname,
            "path": path,
            "name": str(theme.get("name") or os.path.splitext(fname)[0]),
            "mode": str(theme.get("mode", "both")),
            "theme": theme,
        })
    return out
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
            "live_follow": True,
            "show_linenumber": True, "highlight_caret_line": False,
            "show_modified_markers": True, "font_family": "Consolas",
            "font_size": DEFAULT_FONT_SIZE, "window_geometry": "920x660",
            "show_whitespace": False,
            "auto_indent": False,
            "auto_indent_off_by_user": False,
            "autocomplete_enabled": True,
            "gplusplus_path": "g++",
            "compile_args": DEFAULT_COMPILE_ARGS,
            "run_timeout_seconds": DEFAULT_RUN_TIMEOUT,
            "compile_extra_sources": [],
            "tab_width": 4,
            "word_highlight": True,
            "fold_enabled": True,
            "zoom_percent": 100,
            "output_height": 180,
            "sync_scroll": True,
            "function_panel_visible": True,
            "function_panel_width": 250,
            "symbol_panel_visible": False,
            "symbol_panel_width": 280,
            "workspace_folder": "",
            "folder_panel_visible": False,
            "folder_panel_width": 240,
            "custom_theme": None,
            "theme_file": "",
            "recent_files": [],
            "external_tools": [],
            "plugins": {},
            "user_languages": [],
            "last_run_command": "",
            "last_run_command_cwd": "",
            "session": None}
def load_config():
    default_cfg = _default_config()
    def _load_merged(path):
        with open(path, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        for k, v in default_cfg.items():
            user_cfg.setdefault(k, v)
        return user_cfg
    cfg_path = get_config_path()
    if os.path.exists(cfg_path):
        try:
            return _load_merged(cfg_path)
        except Exception:
            return default_cfg
    old_path = os.path.join(os.environ.get("TEMP", os.environ.get("TMP", ".")), "notepad_config.json")
    if os.path.exists(old_path):
        try:
            user_cfg = _load_merged(old_path)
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
        if self.thumb is None: return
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
class ModernInputDialog(tk.Toplevel):
    def __init__(self, parent, title, prompt, initial="", dark=False, ok_text="OK"):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.result = None
        self.dark = dark
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        tk.Label(
            self, text=prompt, bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 10), anchor="w"
        ).pack(fill="x", padx=20, pady=(18, 8))
        self.var = tk.StringVar(value=initial)
        self.entry = tk.Entry(
            self, textvariable=self.var, bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], relief="flat", highlightthickness=1,
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
            font=("Segoe UI", 10)
        )
        self.entry.pack(fill="x", padx=20, ipady=5, pady=(0, 14))
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(0, 15), padx=15, fill="x")
        def get_c():
            return DARK if self.dark else LIGHT
        def confirm():
            self.result = self.var.get()
            self.destroy()
        def cancel():
            self.result = None
            self.destroy()
        btn_ok, _ = create_flat_button(btns, ok_text, confirm, get_c)
        btn_ok.pack(side="left", fill="x", expand=True, padx=3)
        btn_cancel, _ = create_flat_button(btns, "Cancel", cancel, get_c)
        btn_cancel.pack(side="left", fill="x", expand=True, padx=3)
        self.bind("<Return>", lambda e: confirm())
        self.bind("<Escape>", lambda e: cancel())
        self.update_idletasks()
        w = max(340, self.winfo_reqwidth())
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
        self.entry.focus_set()
        self.entry.selection_range(0, tk.END)
        self.wait_window()
class ThemeSelectorDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self._canvas = None
        try:
            scale = float(app.root.winfo_fpixels("1i")) / 96.0
        except Exception:
            scale = 1.0
        self._scale = max(1.0, min(3.0, scale))
        self._row_h = max(1, round(39 * self._scale))
        self._sw_size = max(8, round(13 * self._scale))
        self._sw_gap = max(2, round(3 * self._scale))
        self._box_size = max(14, round(14 * self._scale))
        self.title("Theme Selector")
        self.transient(app.root)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.bind("<MouseWheel>", self._on_mousewheel)
        self.withdraw()
        self._build()
        self.update_idletasks()
        width = max(round(600 * self._scale), self.winfo_reqwidth())
        height = self.winfo_reqheight()
        root = app.root
        x = root.winfo_rootx() + (root.winfo_width() - width) // 2
        y = root.winfo_rooty() + (root.winfo_height() - height) // 2
        self.geometry("%dx%d+%d+%d" % (width, height, max(x, 0), max(y, 0)))
        self._apply_title_theme()
        try:
            self.deiconify()
            self.lift()
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_set()
    def _colors(self):
        return DARK if self.app.dark_on else LIGHT
    def _accent(self, c):
        return c.get("modified_bar") or c.get("select_bg") or c.get("active_bg") or c["fg"]
    def _sub_color(self, c):
        return c.get("line_num_fg") or c.get("status_fg") or c["fg"]
    def _apply_title_theme(self):
        for modname in ("Notepad", "__main__"):
            mod = sys.modules.get(modname)
            fn = getattr(mod, "set_win_title_theme", None)
            if callable(fn):
                try:
                    fn(self, bool(self.app.dark_on))
                    return
                except Exception:
                    pass
    def _on_mousewheel(self, event):
        canvas = self._canvas
        if canvas is None:
            return
        try:
            delta = int(getattr(event, "delta", 0) or 0)
            if not delta:
                return
            steps = -1 if delta > 0 else 1
            if abs(delta) >= 120:
                steps = int(-delta / 120)
            canvas.yview_scroll(steps, "units")
        except Exception:
            pass
    def _mode_text(self, mode):
        mode = str(mode or "both").lower()
        if mode == "dark":
            return "Dark"
        if mode == "light":
            return "Light"
        return "Auto"
    def _preview_colors(self, entry):
        if entry.get("kind") == "builtin":
            kind = entry.get("id")
            if kind == "system":
                return [
                    _BASE_LIGHT["bg"], _BASE_LIGHT.get("modified_bar", "#4285d4"),
                    _BASE_DARK["bg"], _BASE_DARK.get("modified_bar", "#5899e2"),
                ]
            base = _BASE_LIGHT if kind == "light" else _BASE_DARK
            return [base["bg"], base.get("modified_bar", "#4285d4"),
                    base["fg"], base.get("cpp_keyword", "#0000ff")]
        theme = entry.get("theme") or {}
        c_light = dict(_BASE_LIGHT)
        c_light.update({k: v for k, v in (theme.get("light") or {}).items() if _is_valid_color(v)})
        c_dark = dict(_BASE_DARK)
        c_dark.update({k: v for k, v in (theme.get("dark") or {}).items() if _is_valid_color(v)})
        mode = str(entry.get("mode") or "both").lower()
        if mode == "light":
            c = c_light
        elif mode == "dark":
            c = c_dark
        else:
            c = c_dark if self.app.dark_on else c_light
        return [
            c.get("bg", _BASE_DARK["bg"]),
            c.get("modified_bar", c.get("select_bg", _BASE_DARK["select_bg"])),
            c.get("fg", _BASE_DARK["fg"]),
            c.get("cpp_keyword", c.get("lang_keyword", c.get("fg", _BASE_DARK["fg"]))),
        ]
    def _draw_check(self, canvas, checked, bg):
        draw_modern_checkbox(canvas, checked, self._colors(), bg, self._box_size)
    def _draw_swatches(self, canvas, colors, bg, border):
        s = self._sw_size
        gap = self._sw_gap
        count = max(1, len(colors))
        canvas.configure(bg=bg)
        canvas.delete("all")
        for i, col in enumerate(colors):
            x1 = 1 + i * (s + gap)
            y1 = 1
            fill = col if _is_valid_color(col) else border
            canvas.create_rectangle(x1, y1, x1 + s, y1 + s, fill=fill, outline=border)
    def _short_name(self, name):
        text = str(name or "")
        limit = 52
        if len(text) <= limit:
            return text
        return text[:limit - 1] + "…"
    def _build(self):
        c = self._colors()
        self.configure(bg=c["bg"])
        scale = self._scale
        self._apply_title_theme()
        outer = tk.Frame(self, bg=c["border"])
        outer.pack(fill="both", expand=True, padx=round(18 * scale), pady=(round(14 * scale), round(10 * scale)))
        body = tk.Frame(outer, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=1, pady=1)
        entries = self.app.theme_entries()
        canvas_h = int(min(max(round(140 * scale), len(entries) * self._row_h + round(10 * scale)),
                           round(430 * scale)))
        canvas = tk.Canvas(
            body, bg=c["bg"], highlightthickness=0, bd=0,
            width=round(520 * scale), height=canvas_h,
        )
        scroll = ModernScrollbar(body, orient=tk.VERTICAL, command=canvas.yview)
        scroll.configure(width=ModernScrollbar.THICKNESS)
        try:
            scroll.update_theme(c["bg"], c["border"], self._accent(c))
        except Exception:
            try:
                scroll.bg_color = c["bg"]
                scroll.thumb_color = c["border"]
                scroll.thumb_hover_color = self._accent(c)
                scroll.configure(bg=c["bg"])
                scroll._draw()
            except Exception:
                pass
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=scroll.set)
        inner = tk.Frame(canvas, bg=c["bg"])
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
        self._canvas = canvas
        sub = self._sub_color(c)
        for idx, entry in enumerate(entries):
            if idx:
                sep = tk.Frame(inner, bg=c["border"], height=1)
                sep.pack(fill="x", padx=round(12 * scale))
            active = self.app._is_theme_entry_active(entry)
            row_bg = c.get("caret_line", c["bg"]) if active else c["bg"]
            row_fg = c["fg"]
            row = tk.Frame(inner, bg=row_bg)
            row.pack(fill="x")
            row_inner = tk.Frame(row, bg=row_bg)
            row_inner.pack(fill="x", padx=round(12 * scale), pady=round(7 * scale))
            row_inner.grid_columnconfigure(1, weight=1)
            box = tk.Canvas(
                row_inner, width=self._box_size, height=self._box_size,
                bg=row_bg, highlightthickness=0, cursor="hand2",
            )
            self._draw_check(box, active, row_bg)
            box.grid(row=0, column=0, sticky="w")
            name_lbl = tk.Label(
                row_inner, text=self._short_name(entry.get("name") or "Theme"),
                bg=row_bg, fg=row_fg, font=("Segoe UI", 9, "bold"),
                anchor="w", cursor="hand2",
            )
            name_lbl.grid(row=0, column=1, sticky="w", padx=(round(7 * scale), round(8 * scale)))
            sw_w = len(self._preview_colors(entry)) * self._sw_size + 2 \
                + max(0, len(self._preview_colors(entry)) - 1) * self._sw_gap
            swatches = tk.Canvas(
                row_inner, width=sw_w, height=self._sw_size + 2,
                bg=row_bg, highlightthickness=0, cursor="hand2",
            )
            self._draw_swatches(swatches, self._preview_colors(entry), row_bg, c["border"])
            swatches.grid(row=0, column=2, sticky="e", padx=(0, round(12 * scale)))
            mode_lbl = tk.Label(
                row_inner, text=self._mode_text(entry.get("mode")),
                bg=row_bg, fg=sub if not active else row_fg,
                font=("Segoe UI", 8, "bold"), anchor="e", cursor="hand2",
            )
            mode_lbl.grid(row=0, column=3, sticky="e")

            def choose(event=None, ent=entry):
                if ent.get("kind") == "builtin":
                    self.app.select_builtin_theme(ent.get("id"))
                else:
                    if not self.app.select_user_theme(ent.get("file")):
                        return "break"
                self.refresh_theme()
                return "break"

            for widget in (row, row_inner, box, name_lbl, swatches, mode_lbl):
                widget.bind("<Button-1>", choose)
        footer = tk.Frame(self, bg=c["bg"])
        footer.pack(fill="x", padx=round(18 * scale), pady=(0, round(14 * scale)))
        for col in range(3):
            footer.grid_columnconfigure(col, weight=1, uniform="theme_footer")
        def get_c():
            return self._colors()
        import_btn, _ = create_flat_button(footer, "Import Theme...", self._import_theme, get_c)
        import_btn.grid(row=0, column=0, sticky="ew", padx=round(3 * scale))
        folder_btn, _ = create_flat_button(footer, "Open Themes Folder", self.app.open_themes_folder, get_c)
        folder_btn.grid(row=0, column=1, sticky="ew", padx=round(3 * scale))
        close_btn, _ = create_flat_button(footer, "Close", self.close, get_c)
        close_btn.grid(row=0, column=2, sticky="ew", padx=round(3 * scale))
    def _import_theme(self):
        self.app.import_theme_dialog()
        if self.winfo_exists():
            self.refresh_theme()
    def refresh_theme(self):
        if not self.winfo_exists():
            return
        geometry = self.geometry()
        for child in self.winfo_children():
            child.destroy()
        self._canvas = None
        self._build()
        self.update_idletasks()
        try:
            self.geometry(geometry)
        except tk.TclError:
            pass
        try:
            self.lift()
            self.grab_set()
            self.focus_set()
        except tk.TclError:
            pass
    def close(self):
        app = self.app
        try:
            self.grab_release()
        except tk.TclError:
            pass
        if getattr(app, "_theme_selector_dialog", None) is self:
            app._theme_selector_dialog = None
        try:
            self.destroy()
        except tk.TclError:
            pass
        focus_fn = getattr(app, "_focus_active_editor", None)
        if callable(focus_fn):
            try:
                focus_fn()
            except Exception:
                pass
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
        self.bind("<Escape>", lambda e: self._cancel())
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
    def _cancel(self):
        self.result = None
        self.destroy()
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
        try:
            self.attributes("-topmost", parent.attributes("-topmost"))
        except tk.TclError:
            pass
        self.resizable(False, False)
        self.result = None
        self.dark = dark
        max_line = max(1, int(max_line or 1))
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        lbl = tk.Label(self, text=f"Line number (1 - {max_line}):", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9))
        lbl.pack(padx=20, pady=(15, 5))
        self.entry = tk.Entry(self, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                              disabledbackground=c["entry_bg"], disabledforeground=c["line_num_fg"],
                              relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                              highlightcolor=c["active_bg"], font=("Segoe UI", 9))
        self.entry.pack(padx=20, pady=5, fill="x")
        self.entry.focus_set()
        btn_frame = tk.Frame(self, bg=c["bg"])
        btn_frame.pack(padx=20, pady=(10, 15), fill="x")
        def go():
            raw_line = self.entry.get().strip()
            if not raw_line or not raw_line.isdigit() or not (1 <= int(raw_line) <= max_line):
                ModernMessageBox(self, "Error", "Invalid line number.", dark=self.dark)
                try: self.grab_set()
                except tk.TclError: pass
                return
            self.result = int(raw_line)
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
class BookmarkListDialog(tk.Toplevel):
    def __init__(self, parent, get_entries, dark=False, on_remove=None, on_clear=None):
        super().__init__(parent)
        self.title("Bookmarks")
        self.transient(parent)
        try:
            self.attributes("-topmost", parent.attributes("-topmost"))
        except tk.TclError:
            pass
        self.resizable(True, True)
        self.minsize(420, 260)
        self.dark = dark
        self.result = None
        self.get_entries = get_entries
        self.on_remove = on_remove
        self.on_clear = on_clear
        self.entries = []
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        list_frame = tk.Frame(self, bg=c["bg"])
        list_frame.pack(padx=15, pady=(14, 4), fill="both", expand=True)
        self.lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Segoe UI", 9), activestyle="none", height=12,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=self.lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.pack(side="right", fill="y")
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True)
        self._reload()
        self.lb.bind("<Double-Button-1>", lambda e: self._go_selected())
        self.lb.bind("<Return>", lambda e: self._go_selected())
        self.lb.bind("<Delete>", lambda e: self._remove_selected())
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(padx=15, pady=(8, 15), fill="x")
        for i in range(4):
            btns.grid_columnconfigure(i, weight=1)
        def get_c(): return DARK if self.dark else LIGHT
        btn_go, _ = create_flat_button(btns, "Go to", self._go_selected, get_c)
        btn_go.grid(row=0, column=0, sticky="ew", padx=3)
        btn_remove, _ = create_flat_button(btns, "Remove", self._remove_selected, get_c)
        btn_remove.grid(row=0, column=1, sticky="ew", padx=3)
        btn_clear, _ = create_flat_button(btns, "Clear All", self._clear_all, get_c)
        btn_clear.grid(row=0, column=2, sticky="ew", padx=3)
        btn_close, _ = create_flat_button(btns, "Close", self.destroy, get_c)
        btn_close.grid(row=0, column=3, sticky="ew", padx=3)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = 680, max(320, self.winfo_height())
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        try:
            if self.entries:
                self.lb.selection_set(0)
                self.lb.activate(0)
            self.lb.focus_set()
        except tk.TclError:
            pass
        set_win_title_theme(self, dark)
        self.grab_set()
        self.wait_window()
    def _reload(self):
        c = DARK if self.dark else LIGHT
        self.lb.delete(0, tk.END)
        self.entries = list(self.get_entries() or [])
        if not self.entries:
            self.lb.insert(tk.END, "(No bookmarks)")
            try:
                self.lb.itemconfig(0, foreground=c["line_num_fg"])
            except tk.TclError:
                pass
            return
        for i, (line, preview) in enumerate(self.entries, start=1):
            text = f"{i}.   Line {line}"
            if preview:
                text += f"    {preview}"
            self.lb.insert(tk.END, text.rstrip())
    def _go_selected(self):
        sel = self.lb.curselection()
        if not sel or not self.entries:
            return
        idx = sel[0]
        if not (0 <= idx < len(self.entries)):
            return
        self.result = self.entries[idx][0]
        self.destroy()
    def _remove_selected(self):
        sel = self.lb.curselection()
        if not sel or not self.entries:
            return
        idx = sel[0]
        if not (0 <= idx < len(self.entries)):
            return
        line = self.entries[idx][0]
        if self.on_remove:
            self.on_remove(line)
        self._reload()
        if self.entries:
            new_idx = min(idx, len(self.entries) - 1)
            try:
                self.lb.selection_set(new_idx)
                self.lb.activate(new_idx)
                self.lb.see(new_idx)
            except tk.TclError:
                pass
        try:
            self.lb.focus_set()
        except tk.TclError:
            pass
    def _clear_all(self):
        if self.on_clear:
            self.on_clear()
        self._reload()
        try:
            self.lb.focus_set()
        except tk.TclError:
            pass
class ToolEditDialog(tk.Toplevel):
    def __init__(self, parent, dark=False, tool=None):
        super().__init__(parent)
        self.title("External Tool")
        self.transient(parent)
        self.resizable(False, False)
        self.dark = dark
        self.result = None
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        body = tk.Frame(self, bg=c["bg"])
        body.pack(padx=20, pady=(16, 8), fill="x")
        body.grid_columnconfigure(1, weight=1)
        tk.Label(body, text="Name:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9), anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.name_var = tk.StringVar(value=(tool or {}).get("name", ""))
        name_entry = tk.Entry(body, textvariable=self.name_var, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                              relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                              highlightcolor=c["active_bg"], font=("Segoe UI", 9), width=54)
        name_entry.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        tk.Label(body, text="Command:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9), anchor="w").grid(row=1, column=0, sticky="w", pady=(0, 8))
        self.cmd_var = tk.StringVar(value=(tool or {}).get("command", ""))
        cmd_entry = tk.Entry(body, textvariable=self.cmd_var, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                             relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                             highlightcolor=c["active_bg"], font=("Consolas", 9), width=54)
        cmd_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        tk.Label(body, text="Working directory:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9), anchor="w").grid(row=2, column=0, sticky="w", pady=(0, 8))
        self.cwd_var = tk.StringVar(value=(tool or {}).get("cwd", ""))
        cwd_entry = tk.Entry(body, textvariable=self.cwd_var, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                             relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                             highlightcolor=c["active_bg"], font=("Consolas", 9), width=54)
        cwd_entry.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        hint = tk.Label(body, text=TOOL_PLACEHOLDER_HINT, bg=c["bg"], fg=c["line_num_fg"], font=("Segoe UI", 8), anchor="w", justify="left")
        hint.grid(row=3, column=0, columnspan=2, sticky="w", pady=(0, 10))
        self.save_var = tk.BooleanVar(value=bool((tool or {}).get("save_before_run", True)))
        self.parse_var = tk.BooleanVar(value=bool((tool or {}).get("parse_diagnostics", True)))
        ModernCheckbox(body, "Save current file before running", self.save_var, dark=dark).grid(row=4, column=0, columnspan=2, sticky="w", pady=3)
        ModernCheckbox(body, "Parse file:line:col diagnostics from output", self.parse_var, dark=dark).grid(row=5, column=0, columnspan=2, sticky="w", pady=3)
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(padx=20, pady=(10, 16), fill="x")
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)
        def get_c(): return DARK if self.dark else LIGHT
        def ok():
            name = self.name_var.get().strip()
            cmd = self.cmd_var.get().strip()
            if not name or not cmd:
                ModernMessageBox(self, "External Tool", "Name and command are required.", dark=self.dark)
                try: self.grab_set()
                except tk.TclError: pass
                return
            self.result = {"name": name, "command": cmd, "cwd": self.cwd_var.get().strip(),
                           "save_before_run": bool(self.save_var.get()),
                           "parse_diagnostics": bool(self.parse_var.get())}
            self.destroy()
        def cancel():
            self.result = None
            self.destroy()
        btn_ok, _ = create_flat_button(btns, "Save", ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(btns, "Cancel", cancel, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        self.bind("<Return>", lambda e: ok())
        self.bind("<Escape>", lambda e: cancel())
        self.update_idletasks()
        w = max(600, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        self.grab_set()
        name_entry.focus_set()
        name_entry.selection_range(0, tk.END)
        self.wait_window()
class UserLanguageEditDialog(tk.Toplevel):
    def __init__(self, parent, dark=False, definition=None, existing_names=None, editing=False):
        super().__init__(parent)
        self.title("Edit User Defined Language" if editing else "Add User Defined Language")
        self.transient(parent)
        self.resizable(False, False)
        self.dark = dark
        self.result = None
        self.existing_names = {n.lower() for n in (existing_names or [])}
        d = normalize_udl_definition(definition) or default_udl_definition()
        c = DARK if dark else LIGHT
        self.configure(bg=c["bg"])
        body = tk.Frame(self, bg=c["bg"])
        body.pack(padx=20, pady=(16, 8), fill="both", expand=True)
        body.grid_columnconfigure(1, weight=1)
        entry_opts = dict(bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                          relief="flat", highlightthickness=1,
                          highlightbackground=c["entry_border"], highlightcolor=c["active_bg"],
                          font=("Segoe UI", 9))
        label_opts = dict(bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9), anchor="w")
        def add_label(text, row):
            tk.Label(body, text=text, **label_opts).grid(row=row, column=0, sticky="w", pady=(0, 8))
        def add_entry(var, row, width=46, mono=False):
            opts = dict(entry_opts)
            if mono:
                opts["font"] = ("Consolas", 9)
            ent = tk.Entry(body, textvariable=var, width=width, **opts)
            ent.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
            return ent
        add_label("Name:", 0)
        self.name_var = tk.StringVar(value=d["name"])
        self.name_entry = add_entry(self.name_var, 0)
        add_label("Extensions:", 1)
        self.ext_var = tk.StringVar(value=", ".join(d.get("extensions", [])))
        add_entry(self.ext_var, 1, mono=True)
        add_label("Line comments:", 2)
        self.lc_var = tk.StringVar(value=" ".join(d.get("line_comments", [])))
        add_entry(self.lc_var, 2, mono=True)
        add_label("Block comment start / end:", 3)
        bf = tk.Frame(body, bg=c["bg"])
        bf.grid(row=3, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        self.bstart_var = tk.StringVar(value=d.get("block_comment_start", ""))
        self.bend_var = tk.StringVar(value=d.get("block_comment_end", ""))
        b1 = tk.Entry(bf, textvariable=self.bstart_var, width=10, **entry_opts)
        b1.pack(side="left")
        tk.Label(bf, text=" to ", **label_opts).pack(side="left")
        b2 = tk.Entry(bf, textvariable=self.bend_var, width=10, **entry_opts)
        b2.pack(side="left")
        add_label("String delimiters:", 4)
        self.sd_var = tk.StringVar(value=" ".join(d.get("string_delimiters", [])))
        add_entry(self.sd_var, 4, mono=True)
        add_label("Escape char:", 5)
        self.esc_var = tk.StringVar(value=d.get("escape_char", ""))
        esc_entry = tk.Entry(body, textvariable=self.esc_var, width=8, **entry_opts)
        esc_entry.grid(row=5, column=1, sticky="w", padx=(10, 0), pady=(0, 8))
        self.case_var = tk.BooleanVar(value=bool(d.get("case_sensitive", False)))
        self.num_var = tk.BooleanVar(value=bool(d.get("numbers", True)))
        self.multi_var = tk.BooleanVar(value=bool(d.get("multiline_strings", False)))
        self.fold_var = tk.BooleanVar(value=bool(d.get("fold_brackets", True)))
        opts_frame = tk.Frame(body, bg=c["bg"])
        opts_frame.grid(row=6, column=0, columnspan=2, sticky="w", pady=(2, 10))
        ModernCheckbox(opts_frame, "Case-sensitive keywords", self.case_var, dark=dark).pack(side="left", padx=(0, 14))
        ModernCheckbox(opts_frame, "Numbers", self.num_var, dark=dark).pack(side="left", padx=(0, 14))
        ModernCheckbox(opts_frame, "Multiline strings", self.multi_var, dark=dark).pack(side="left", padx=(0, 14))
        ModernCheckbox(opts_frame, "Fold brackets", self.fold_var, dark=dark).pack(side="left")
        text_opts = dict(bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"], relief="flat",
                         highlightthickness=1, highlightbackground=c["entry_border"],
                         highlightcolor=c["active_bg"], font=("Consolas", 9), wrap="word",
                         padx=6, pady=4, undo=True)
        def add_text_box(label, row, value, height):
            add_label(label, row)
            t = tk.Text(body, height=height, width=46, **text_opts)
            t.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
            t.insert("1.0", "\n".join(value or []))
            return t
        self.kw_text = add_text_box("Keywords:", 7, d.get("keywords", []), 4)
        self.type_text = add_text_box("Types:", 8, d.get("types", []), 2)
        self.builtin_text = add_text_box("Built-ins:", 9, d.get("builtins", []), 2)
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(padx=20, pady=(8, 16), fill="x")
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)
        def get_c(): return DARK if self.dark else LIGHT
        btn_ok, _ = create_flat_button(btns, "Save", self._save, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(btns, "Cancel", self._cancel, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        self.bind("<Escape>", lambda e: self._cancel())
        self.update_idletasks()
        w = max(660, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(self, dark)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.name_entry.focus_set()
        self.name_entry.selection_range(0, tk.END)
        self.wait_window()
    def _show_error(self, message):
        ModernMessageBox(self, "User Defined Language", message, dark=self.dark)
        try:
            self.grab_set()
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass
    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            self._show_error("Name is required.")
            return
        if name.lower() in UDL_RESERVED_NAMES:
            self._show_error("This name is reserved by a built-in language.")
            return
        if name.lower() in self.existing_names:
            self._show_error("A user language with this name already exists.")
            return
        bstart = self.bstart_var.get().strip()
        bend = self.bend_var.get().strip()
        if bool(bstart) != bool(bend):
            self._show_error("Both block comment start and end must be set.")
            return
        raw = {
            "name": name,
            "extensions": self.ext_var.get(),
            "case_sensitive": bool(self.case_var.get()),
            "keywords": self.kw_text.get("1.0", "end-1c"),
            "types": self.type_text.get("1.0", "end-1c"),
            "builtins": self.builtin_text.get("1.0", "end-1c"),
            "line_comments": self.lc_var.get(),
            "block_comment_start": bstart,
            "block_comment_end": bend,
            "string_delimiters": self.sd_var.get(),
            "escape_char": self.esc_var.get(),
            "numbers": bool(self.num_var.get()),
            "multiline_strings": bool(self.multi_var.get()),
            "fold_brackets": bool(self.fold_var.get()),
        }
        norm = normalize_udl_definition(raw)
        if norm is None:
            self._show_error("Invalid language definition.")
            return
        self.result = norm
        self.destroy()
    def _cancel(self):
        self.result = None
        self.destroy()
class LanguageSelectDialog(tk.Toplevel):
    def __init__(self, parent, current_name="", dark=False, udl_names=None):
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
        self.items = ["Auto (by file extension)"] + [f"UDL: {name}" for name in (udl_names or [])] + POPULAR_LEXERS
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
        def _go_home(e=None):
            self.lb.selection_clear(0, tk.END)
            self.lb.selection_set(0)
            self.lb.activate(0)
            self.lb.see(0)
            return "break"
        def _go_end(e=None):
            last = max(0, len(self.items) - 1)
            self.lb.selection_clear(0, tk.END)
            self.lb.selection_set(last)
            self.lb.activate(last)
            self.lb.see(last)
            return "break"
        self.lb.bind("<Home>", _go_home)
        self.lb.bind("<End>", _go_end)
        self._initial_idx = 0
        if cur:
            try:
                self._initial_idx = self.items.index(cur)
            except ValueError:
                self._initial_idx = 0
        btns = tk.Frame(self, bg=c["bg"])
        btns.pack(pady=(12, 15), padx=15, fill="x")
        btns.grid_columnconfigure(0, weight=1)
        btns.grid_columnconfigure(1, weight=1)
        def get_c():
            return DARK if self.dark else LIGHT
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
        try:
            self.lb.selection_clear(0, tk.END)
            self.lb.selection_set(self._initial_idx)
            self.lb.activate(self._initial_idx)
            self.lb.yview_moveto(0.0)
            self.lb.see(self._initial_idx)
            self.lb.focus_set()
        except tk.TclError:
            pass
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
        list_frame = tk.Frame(self, bg=c["bg"])
        list_frame.pack(padx=15, pady=(12, 4), fill="both", expand=True)
        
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
        for box, getter, _dis_getter in self.state_items:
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
    def __init__(self, master, text_widget, dark=False, clear_hit_callback=None, prepare_edit_callback=None, close_callback=None):
        super().__init__(master)
        self.text = text_widget
        self.master_ref = master
        self.clear_hit_callback = clear_hit_callback
        self.prepare_edit_callback = prepare_edit_callback
        self.close_callback = close_callback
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
        self._collect_after = None
        self._pending_action = None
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
        for attr in ("_rebuild_after", "_poll_after", "_collect_after"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
        if self.clear_hit_callback:
            self.clear_hit_callback()
        if self.close_callback:
            self.close_callback(self)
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
            
        for label, cb in [
            ("Find Previous", self.find_previous),
            ("Find Next", self.find_next),
            ("Go to #", self.goto_match),
            ("Replace", self.replace),
            ("Replace All", self.replace_all),
            ("Close", self._on_close),
        ]:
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
        self._pending_action = None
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
        for attr in ("_poll_after", "_collect_after"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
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
    def _text_char_count(self):
        try:
            cnt = self.text.count("1.0", "end-1c", "chars")
            if isinstance(cnt, (tuple, list)):
                return int(cnt[0]) if cnt else 0
            return int(cnt or 0)
        except Exception:
            return 0

    def _launch_range_search(self, gen, full_text, needle, use_re, mc):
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

    def _collect_full_text_step(self, gen, needle, use_re, mc, start_idx, parts):
        self._collect_after = None
        if gen != self._search_gen or not self._searching:
            return
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        chunk_chars = 262144
        try:
            end_raw = f"{start_idx}+{chunk_chars}c"
            next_idx = self.text.index(end_raw)
            chunk_text = self.text.get(start_idx, end_raw)
        except tk.TclError:
            self._searching = False
            self._update_match_count()
            return
        if chunk_text:
            parts.append(chunk_text)
        if chunk_text and len(chunk_text) >= chunk_chars:
            try:
                self._collect_after = self.after(
                    1, lambda: self._collect_full_text_step(
                        gen, needle, use_re, mc, next_idx, parts))
            except tk.TclError:
                self._searching = False
            return
        full_text = "".join(parts)
        parts.clear()
        self._launch_range_search(gen, full_text, needle, use_re, mc)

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
        use_re = bool(self.use_regex.get())
        mc = bool(self.match_case.get())
        self._searching = True
        self._update_match_count()
        try:
            self._collect_after = self.after(
                1, lambda: self._collect_full_text_step(
                    gen, needle, use_re, mc, "1.0", []))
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
                act = getattr(self, "_pending_action", None)
                self._pending_action = None
                if act is not None:
                    try:
                        self.after_idle(act)
                    except tk.TclError:
                        pass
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
    def _defer_or_flush(self, action):
        if self._text_char_count() > STAGED_HIGHLIGHT_THRESHOLD:
            self._pending_action = action
            if self._rebuild_after is not None:
                try:
                    self.after_cancel(self._rebuild_after)
                except Exception:
                    pass
                self._rebuild_after = None
                self._start_async_rebuild()
            elif not getattr(self, "_searching", False):
                self._start_async_rebuild()
            return True
        self._flush_rebuild()
        return False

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
        if self._text_char_count() > STAGED_HIGHLIGHT_THRESHOLD:
            self._start_async_rebuild()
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
                unit = "match" if total == 1 else "matches"
                if 0 <= self._match_idx < total:
                    self.match_count_lbl.config(text=f"{self._match_idx + 1} of {total} {unit}")
                else:
                    self.match_count_lbl.config(text=f"{total} {unit}")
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
        if self._rebuild_after is not None or getattr(self, "_searching", False) or self._pending_action is not None:
            if self._pending_action is not None:
                return "break"
            if self._defer_or_flush(self.find_next):
                return "break"
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx + 1) % len(self._match_list))
        return "break"
    def find_previous(self, event=None):
        if self._rebuild_after is not None or getattr(self, "_searching", False) or self._pending_action is not None:
            if self._pending_action is not None:
                return "break"
            if self._defer_or_flush(self.find_previous):
                return "break"
        pat = self._try_compile_pattern()
        if pat is None:
            return "break"
        if not self._match_list:
            ModernMessageBox(self, "Find", "Not found", dark=self.dark)
            return "break"
        self._select_match((self._match_idx - 1) % len(self._match_list))
        return "break"
    def goto_match(self, event=None):
        if self._rebuild_after is not None or getattr(self, "_searching", False) or self._pending_action is not None:
            if self._pending_action is not None:
                return "break"
            if self._defer_or_flush(self.goto_match):
                return "break"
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
    def _atomic_replace(self, start, end, new_text):
        txt = self.text
        try:
            auto = bool(int(txt.cget("autoseparators")))
        except Exception:
            auto = True
        try:
            txt.edit_separator()
        except tk.TclError:
            pass
        try:
            txt.configure(autoseparators=False)
        except tk.TclError:
            auto = None
        try:
            txt.delete(start, end)
            if new_text:
                txt.insert(start, new_text)
        finally:
            try:
                if auto is not None:
                    txt.configure(autoseparators=auto)
                txt.edit_separator()
            except tk.TclError:
                pass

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
            self._select_match(0)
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
        if new_text != sel_txt:
            self._atomic_replace(first, last, new_text)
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
        if count > 0 and new_text != full_text:
            if self.prepare_edit_callback:
                self.prepare_edit_callback()
            self._atomic_replace("1.0", tk.END, new_text)
            self._rebuild_match_list()
        word = "occurrence" if count == 1 else "occurrences"
        ModernMessageBox(self, "Replace", f"Replaced {count} {word}.", dark=self.dark)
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
        mk_entry(self.types_var, 2)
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
        self.lb.bind("<Button-1>", self._on_result_click, add="+")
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
        self.status_lbl = tk.Label(self, text="", bg=c["bg"],
                                   fg=c["status_fg"], font=("Segoe UI", 9), anchor="w")
        self.status_lbl.grid(row=6, column=0, columnspan=2, sticky="we", padx=pad_x, pady=(0, pad_y * 2))
        self.update_idletasks()
        w = 820
        h = max(460, self.winfo_reqheight())
        x = self.master_ref.winfo_rootx() + (self.master_ref.winfo_width() - w) // 2
        y = self.master_ref.winfo_rooty() + (self.master_ref.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
    def _on_result_click(self, event=None):
        if event is None:
            return None
        try:
            idx = self.lb.nearest(event.y)
        except Exception:
            return None
        if idx is not None and idx >= 0:
            try:
                self.lb.selection_clear(0, tk.END)
                self.lb.selection_set(idx)
                self.lb.activate(idx)
                self.lb.focus_set()
            except tk.TclError:
                pass
        return None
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
        content = self.core.read_file(path)[0]
        if content is None:
            raise OSError(f"Failed to read file: {path}")
        content = content.replace("\r\n", "\n").replace("\r", "\n")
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
        self.stats_var.set("")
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
            ModernMessageBox(self, "Error", "Failed to compare files.", dark=self.dark)
            return
        self._apply_diff_view(view)


IGNORED_DIRS = {
    ".git", ".svn", ".hg", ".bzr",
    "__pycache__", "node_modules", ".venv", "venv",
    ".pytest_cache", ".mypy_cache", ".idea", ".vs",
}


BINARY_INSPECT_SPAN = 16
BINARY_MAGIC_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "PNG image"),
    (b"\xff\xd8\xff", "JPEG image"),
    (b"GIF87a", "GIF image"),
    (b"GIF89a", "GIF image"),
    (b"BM", "BMP image"),
    (b"II*\x00", "TIFF image"),
    (b"MM\x00*", "TIFF image"),
    (b"\x00\x00\x01\x00", "ICO icon"),
    (b"%PDF-", "PDF document"),
    (b"PK\x03\x04", "ZIP archive"),
    (b"PK\x05\x06", "ZIP archive (empty)"),
    (b"PK\x07\x08", "ZIP archive (spanned)"),
    (b"7z\xbc\xaf\x27\x1c", "7-Zip archive"),
    (b"Rar!\x1a\x07", "RAR archive"),
    (b"\x1f\x8b", "GZIP compressed"),
    (b"BZh", "BZIP2 compressed"),
    (b"\xfd7zXZ\x00", "XZ compressed"),
    (b"\x28\xb5\x2f\xfd", "Zstandard compressed"),
    (b"OggS", "OGG media"),
    (b"fLaC", "FLAC audio"),
    (b"ID3", "MP3 audio (ID3)"),
    (b"SQLite format 3\x00", "SQLite database"),
    (b"\x7fELF", "ELF executable"),
    (b"\xca\xfe\xba\xbe", "Java class / Mach-O fat binary"),
    (b"\xfe\xed\xfa\xce", "Mach-O executable"),
    (b"\xfe\xed\xfa\xcf", "Mach-O executable"),
    (b"\xce\xfa\xed\xfe", "Mach-O executable"),
    (b"\xcf\xfa\xed\xfe", "Mach-O executable"),
    (b"\x00asm", "WebAssembly module"),
    (b"regf", "Windows registry hive"),
    (b"L\x00\x00\x00\x01\x14\x02\x00", "Windows shortcut (.lnk)"),
    (b"wOFF", "WOFF font"),
    (b"wOF2", "WOFF2 font"),
    (b"OTTO", "OpenType font"),
    (b"\x00\x01\x00\x00\x00", "TrueType font"),
    (b"\x1aE\xdf\xa3", "Matroska / WebM media"),
)
def detect_binary_format(data):
    if not data:
        return "Empty file"
    head = bytes(data[:64])
    if head.startswith(b"\xef\xbb\xbf"):
        return "UTF-8 text (BOM)"
    if head.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return "UTF-32 text"
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "UTF-16 text"
    if head.startswith(b"MZ"):
        return "Windows executable (MZ/PE)"
    for sig, label in BINARY_MAGIC_SIGNATURES:
        if head.startswith(sig):
            return label
    if len(head) >= 12 and head[:4] == b"RIFF":
        kind = head[8:12]
        if kind == b"WEBP":
            return "WebP image"
        if kind == b"WAVE":
            return "WAV audio"
        if kind == b"AVI ":
            return "AVI video"
        return "RIFF container"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"msf1"):
            return "HEIF image"
        if brand in (b"avif", b"avis"):
            return "AVIF image"
        return "MP4 / ISO media"
    sample = head[:64]
    if sample:
        text_bytes = sum(1 for b in sample if 32 <= b < 127 or b in (9, 10, 13))
        if text_bytes / len(sample) >= 0.9:
            return "Text data"
    return "Binary data"
def binary_entropy(data):
    n = len(data)
    if n <= 0:
        return 0.0
    counts = [0] * 256
    for b in data:
        counts[b & 0xFF] += 1
    entropy = 0.0
    for count in counts:
        if count:
            p = count / n
            entropy -= p * math.log2(p)
    return entropy
def format_byte_size(size):
    size = max(0, int(size))
    if size < 1024:
        return f"{size:,} bytes"
    units = ("KB", "MB", "GB", "TB", "PB")
    value = float(size)
    index = -1
    while value >= 1024.0 and index < len(units) - 1:
        value /= 1024.0
        index += 1
    return f"{size:,} bytes ({value:.1f} {units[index]})"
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
    if not data:
        return "--"
    out = []
    for b in data:
        if 32 <= b < 127 or 160 <= b <= 255:
            out.append(chr(b))
        elif b == 9:
            out.append("\\t")
        elif b == 10:
            out.append("\\n")
        elif b == 13:
            out.append("\\r")
        else:
            out.append(f"\\x{b:02X}")
        if len(out) >= limit:
            out.append("…")
            break
    return "".join(out)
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
    if len(data) < 16:
        return "--"
    try:
        d1, d2, d3 = struct.unpack("<IHH", bytes(data[:8]))
    except struct.error:
        return "--"
    tail = bytes(data[8:16])
    return f"{{{d1:08X}-{d2:04X}-{d3:04X}-{tail[:2].hex().upper()}-{tail[2:].hex().upper()}}}"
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
    def __init__(self, parent, path=None, dark=False, on_close=None, on_saved=None):
        super().__init__(parent)
        self.parent = parent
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
        self._core = get_core()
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
        set_win_title_theme(self, self.dark)
        if path:
            if not self.load_path(path):
                self.load_ok = False
                self.after_idle(self.destroy)
        else:
            self._update_title()
            self._redraw()
            self._update_status()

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
            parent, text, command, lambda: DARK if self.dark else LIGHT
        )
        self._flat_buttons.append(apply_style)
        return btn

    def _build_ui(self):
        c = DARK if self.dark else LIGHT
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
            self.viewer, orient="v", dark=self.dark, bg=c["bg"],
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
        c = DARK if self.dark else LIGHT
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
        c = DARK if self.dark else LIGHT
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
            self.inspector_splitter.update_theme(self.dark, c["bg"])
            self._style_inspector(c)
            for style_fn in self._flat_buttons:
                try:
                    style_fn()
                except Exception:
                    pass
            set_win_title_theme(self, self.dark)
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
            c = DARK if self.dark else LIGHT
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

    def _event_save(self, event=None):
        self.save()
        return "break"

    def _event_save_as(self, event=None):
        self.save_as()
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
                ModernMessageBox(
                    self, "Binary Editor",
                    "Invalid hex pattern." if mode == 0 else "Invalid pattern.",
                    dark=self.dark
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
            ModernMessageBox(
                self, "Binary Editor",
                "Invalid hex pattern or replacement." if mode == 0 else "Invalid pattern or replacement.",
                dark=self.dark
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
        c = DARK if self.dark else LIGHT
        rows = self._collect_file_info()
        name = os.path.basename(self.path) if self.path else "Untitled.bin"
        dlg = tk.Toplevel(self)
        dlg.title(f"File Info - {name}")
        dlg.transient(self)
        dlg.configure(bg=c["bg"])
        dlg.resizable(True, True)
        dlg.minsize(540, 420)
        try:
            set_win_title_theme(dlg, self.dark)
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
                parent, text, command, lambda: DARK if self.dark else LIGHT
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
            ModernMessageBox(self, "Binary Editor", f"Open failed:\n{path}", dark=self.dark)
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
            ModernMessageBox(self, "Binary Editor", f"Save failed:\n{path}", dark=self.dark)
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
        dlg = ModernMessageBox(
            self, "Binary Editor", f"Save changes to {name}?",
            buttons=("Yes", "No", "Cancel"), dark=self.dark
        )
        if dlg.result == "Cancel" or dlg.result is None:
            return False
        if dlg.result == "Yes":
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
class FolderContextMenu(tk.Toplevel):
    def __init__(self, master, items, colors, dark=False):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.dark = dark
        self._after_id = None
        self._grab = False
        self.entry_info = []
        self.rows = {}
        c = colors
        disabled_fg = "#6f6f6f" if dark else "#9a9a9a"
        self.configure(bg=c["border"])
        try:
            top = master.winfo_toplevel()
            self.attributes("-topmost", top.attributes("-topmost"))
        except tk.TclError:
            pass
        self.container = tk.Frame(self, bg=c["menu_bg"])
        self.container.pack(fill="both", expand=True, padx=1, pady=1)
        for item in items:
            if item is None:
                tk.Frame(self.container, bg=c["border"], height=1).pack(fill="x", padx=4, pady=3)
                self.entry_info.append(None)
                continue
            label, command, enabled = item
            enabled = bool(enabled)
            self.entry_info.append((label, command, enabled))
            row = tk.Frame(
                self.container, bg=c["menu_bg"],
                cursor="hand2" if enabled else "arrow"
            )
            row.pack(fill="x")
            lbl = tk.Label(
                row, text=label, bg=c["menu_bg"],
                fg=c["menu_fg"] if enabled else disabled_fg,
                font=("Segoe UI", 9), anchor="w", padx=8, pady=4
            )
            lbl.pack(side="left", padx=(0, 0))
            self.rows[label] = (row, lbl)
            if enabled:
                def on_enter(e, r=row, l=lbl):
                    r.configure(bg=c["active_bg"])
                    l.configure(bg=c["active_bg"], fg=c["active_fg"])
                def on_leave(e, r=row, l=lbl):
                    r.configure(bg=c["menu_bg"])
                    l.configure(bg=c["menu_bg"], fg=c["menu_fg"])
                def on_click(e, cb=command):
                    self.destroy()
                    cb()
                    return "break"
                for w in (row, lbl):
                    w.bind("<Enter>", on_enter)
                    w.bind("<Leave>", on_leave)
                    w.bind("<Button-1>", on_click)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<ButtonPress-1>", self._on_grab_click, add="+")

    def entry_labels(self):
        return [None if e is None else e[0] for e in self.entry_info]

    def entry_state(self, label):
        for e in self.entry_info:
            if e is not None and e[0] == label:
                return "normal" if e[2] else "disabled"
        return None

    def entry_fg(self, label):
        row = self.rows.get(label)
        if row is None:
            return None
        try:
            return row[1].cget("fg")
        except tk.TclError:
            return None

    def invoke(self, label):
        for e in self.entry_info:
            if e is None or e[0] != label:
                continue
            if not e[2]:
                return False
            cb = e[1]
            self.destroy()
            cb()
            return True
        return False

    def show(self, x, y):
        self.update_idletasks()
        w = max(1, self.winfo_reqwidth())
        h = max(1, self.winfo_reqheight())
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = int(x)
        y = int(y)
        if x + w > sw - 4:
            x = max(4, sw - w - 4)
        if y + h > sh - 4:
            y = max(4, sh - h - 4)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except tk.TclError:
            pass
        try:
            self.grab_set()
            self._grab = True
        except tk.TclError:
            self._grab = False

    def _on_grab_click(self, event):
        try:
            x1 = self.winfo_rootx()
            y1 = self.winfo_rooty()
            x2 = x1 + self.winfo_width()
            y2 = y1 + self.winfo_height()
        except tk.TclError:
            return
        if event.x_root < x1 or event.x_root >= x2 or event.y_root < y1 or event.y_root >= y2:
            self.destroy()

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
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
        try:
            self._after_id = self.after(150, self._safe_close)
        except tk.TclError:
            self._after_id = None

    def _safe_close(self):
        self._after_id = None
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

    def destroy(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._grab:
            self._grab = False
            try:
                self.grab_release()
            except tk.TclError:
                pass
        try:
            super().destroy()
        except tk.TclError:
            pass


class FolderPanel(tk.Frame):
    def __init__(self, master, on_open_file, colors=None,
                 hidden_dirs=None, on_close=None, width=240, core=None,
                 dark=False, get_open_paths=None, on_path_renamed=None,
                 on_path_deleted=None):
        super().__init__(master, width=width, bd=0, highlightthickness=0)
        self.grid_propagate(False)
        self.pack_propagate(False)

        self.on_open_file = on_open_file
        self.on_close = on_close
        self.get_open_paths = get_open_paths
        self.on_path_renamed = on_path_renamed
        self.on_path_deleted = on_path_deleted
        self.dark = dark
        self.core = core if core is not None else get_core()
        self.hidden_dirs = set(IGNORED_DIRS if hidden_dirs is None else hidden_dirs)
        self._hidden_arg = ";".join(sorted(self.hidden_dirs))
        self.folder = None
        self._font = ("Segoe UI", 9)

        self._loaded = set()
        self._loading_paths = set()
        self._children_cache = {}
        self._nodes = {}
        self._expanded = set()
        self._dir_sigs = {}
        self._order = []
        self._filter_active = False
        self._filter_query = ""
        self._filter_matches = []
        self._filter_truncated = False
        self._filter_root_id = "__search_result_root__"
        self._scan_token = 0
        self._filter_job = None
        self._after_id = None
        self._refresh_after_id = None
        self._refresh_running = False
        self._refresh_seq = 0
        self._pending_select = None
        self._context_menu = None
        self._q = queue.Queue()

        self._build_ui()
        self.apply_theme(colors or {})
        self._poll_queue()
        self._schedule_auto_refresh()

    def _build_ui(self):
        self.header = tk.Frame(self)
        self.header.pack(fill="x", side="top")

        self.title_label = tk.Label(
            self.header, text="Folder", anchor="w", font=("Segoe UI", 9, "bold")
        )
        self.title_label.pack(side="left", fill="x", expand=True, padx=(8, 2), pady=4)

        self.close_btn = tk.Label(
            self.header, text="✕", cursor="hand2", font=("Segoe UI", 9)
        )
        self.close_btn.pack(side="right", padx=(2, 8), pady=4)
        self.close_btn.bind("<Button-1>", lambda e: self._on_close_click())

        self.search_wrap = tk.Frame(self)
        self.search_wrap.pack(fill="x", padx=8, pady=(0, 6))

        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(
            self.search_wrap, textvariable=self.search_var,
            font=("Segoe UI", 9), relief="flat", bd=0, highlightthickness=1
        )
        self.search_entry.pack(fill="x", ipady=3)
        self.search_entry.bind("<KeyRelease>", self._on_filter_key)
        self.search_entry.bind("<Escape>", lambda e: self._clear_filter())

        self.list_frame = tk.Frame(self)
        self.list_frame.pack(fill="both", expand=True)
        self.list_frame.rowconfigure(0, weight=1)
        self.list_frame.columnconfigure(0, weight=1)

        self.listbox = tk.Listbox(
            self.list_frame, activestyle="none", exportselection=False,
            selectmode=tk.BROWSE, relief="flat", bd=0, highlightthickness=0,
            font=self._font
        )
        self.listbox.grid(row=0, column=0, sticky="nsew")

        self.scroll = ModernScrollbar(
            self.list_frame, orient=tk.VERTICAL, command=self.listbox.yview
        )
        self.scroll.grid(row=0, column=1, sticky="ns")
        self.hscroll = ModernScrollbar(
            self.list_frame, orient=tk.HORIZONTAL, command=self.listbox.xview
        )
        self.hscroll.grid(row=1, column=0, sticky="ew")
        self.listbox.configure(yscrollcommand=self.scroll.set, xscrollcommand=self.hscroll.set)

        self.listbox.bind("<Double-Button-1>", self._on_double_click)
        self.listbox.bind("<Return>", self._on_return)
        self.listbox.bind("<Button-3>", self._on_context_menu)

    def apply_theme(self, colors):
        defaults = {
            "bg": "#1e1e1e",
            "fg": "#e6e6e6",
            "status_fg": "#9d9d9d",
            "active_bg": "#264f78",
            "active_fg": "#ffffff",
            "border": "#3c3c3c",
            "entry_bg": "#2d2d2d",
            "entry_border": "#3c3c3c",
        }
        c = {**defaults, **colors}
        self._c = c

        self.configure(bg=c["bg"])
        self.header.configure(bg=c["bg"])
        self.title_label.configure(bg=c["bg"], fg=c["fg"])
        self.close_btn.configure(bg=c["bg"], fg=c["status_fg"])
        self.search_wrap.configure(bg=c["bg"])
        self.search_entry.configure(
            bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
            highlightbackground=c["entry_border"], highlightcolor=c["active_bg"]
        )
        self.list_frame.configure(bg=c["bg"])
        self.listbox.configure(
            bg=c["bg"], fg=c["fg"], font=self._font,
            selectbackground=c["active_bg"], selectforeground=c["active_fg"]
        )
        for sb in (getattr(self, "scroll", None), getattr(self, "hscroll", None)):
            if sb is None:
                continue
            try:
                sb.update_theme(c["bg"], c["border"], c["active_bg"])
            except tk.TclError:
                pass

    def _selected_path(self):
        try:
            sel = self.listbox.curselection()
            if sel:
                idx = int(sel[0])
                if 0 <= idx < len(self._order):
                    return self._order[idx]
        except tk.TclError:
            pass
        return None

    def _set_list_rows(self, rows, selected=None):
        try:
            top = self.listbox.yview()[0]
        except tk.TclError:
            top = 0.0
        self.listbox.delete(0, tk.END)
        self._order = []
        for path, depth, name, is_dir in rows:
            self._order.append(path)
            self.listbox.insert(tk.END, ("    " * depth) + name)
        if selected in self._order:
            idx = self._order.index(selected)
            self.listbox.selection_set(idx)
            self.listbox.activate(idx)
            self.listbox.see(idx)
        elif top > 0.0 and self._order:
            try:
                self.listbox.yview_moveto(top)
            except tk.TclError:
                pass

    def _append_visible(self, path, depth, rows):
        node = self._nodes.get(path)
        if not node:
            return
        rows.append((path, depth, node["name"], node["is_dir"]))
        if not node["is_dir"] or path not in self._expanded:
            return
        children = self._children_cache.get(path)
        if not children:
            return
        for child in children:
            cpath = child.get("path")
            if not cpath:
                continue
            cnode = {
                "name": str(child.get("name") or ""),
                "path": cpath,
                "is_dir": bool(child.get("is_dir"))
            }
            self._nodes[cpath] = cnode
            self._append_visible(cpath, depth + 1, rows)

    def _render_tree(self, selected=None):
        if not self.folder:
            self._set_list_rows([], None)
            return
        rows = []
        self._append_visible(self.folder, 0, rows)
        self._set_list_rows(rows, selected)

    def _render_filter(self, selected=None):
        suffix = "+" if self._filter_truncated else ""
        rows = [(
            self._filter_root_id, 0,
            f"{self._filter_query} ({len(self._filter_matches)}{suffix})", False
        )]
        for item in self._filter_matches:
            path = item.get("path")
            if not path:
                continue
            name = str(item.get("name") or "")
            node = {"name": name, "path": path, "is_dir": bool(item.get("is_dir"))}
            self._nodes[path] = node
            rows.append((path, 1, name, node["is_dir"]))
        self._set_list_rows(rows, selected)

    def set_folder(self, folder):
        self._scan_token += 1
        self._refresh_seq += 1
        self._refresh_running = False
        self._loaded.clear()
        self._loading_paths.clear()
        self._children_cache.clear()
        self._nodes.clear()
        self._expanded.clear()
        self._dir_sigs.clear()
        self._pending_select = None
        self._filter_active = False
        self._filter_query = ""
        self._filter_matches = []
        self._filter_truncated = False
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except Exception:
                pass
            self._filter_job = None
        try:
            self.search_var.set("")
        except tk.TclError:
            pass
        self._set_list_rows([], None)

        self.folder = os.path.abspath(folder) if folder else None
        if not self.folder:
            self.title_label.configure(text="Folder")
            return

        name = os.path.basename(self.folder.rstrip("\\/")) or self.folder
        self.title_label.configure(text=name)
        self._nodes[self.folder] = {"name": name, "path": self.folder, "is_dir": True}
        self._expanded.add(self.folder)
        self._render_tree(None)
        self._ensure_dir_loaded(self.folder)

    def _on_close_click(self):
        if callable(self.on_close):
            self.on_close()
        else:
            self.set_folder(None)

    def _ensure_dir_loaded(self, path):
        if not path or path in self._loaded or path in self._loading_paths:
            return
        if self.core is None:
            return
        self._refresh_seq += 1
        self._refresh_running = False
        self._loading_paths.add(path)
        token = self._scan_token
        threading.Thread(
            target=self._dir_worker, args=(path, token), daemon=True
        ).start()

    def _dir_worker(self, path, token):
        try:
            result = self.core.folder_list(path, self._hidden_arg)
        except Exception:
            result = {"ok": False, "entries": []}
        self._q.put(("dir", token, path, result))

    @staticmethod
    def _dir_signature(path):
        try:
            st = os.stat(path)
            mtime = getattr(st, "st_mtime_ns", int(st.st_mtime * 1000000000))
            return (int(mtime), int(st.st_size))
        except OSError:
            return None

    def _handle_folder_missing(self):
        self.folder = None
        self._loaded.clear()
        self._loading_paths.clear()
        self._children_cache.clear()
        self._nodes.clear()
        self._expanded.clear()
        self._dir_sigs.clear()
        self._pending_select = None
        self.title_label.configure(text="Folder")
        self._set_list_rows([], None)

    def _parse_dir_entries(self, result):
        entries = []
        for item in result.get("entries") or []:
            if not isinstance(item, dict):
                continue
            ipath = item.get("path")
            if not ipath:
                continue
            entries.append({
                "name": str(item.get("name") or ""),
                "path": ipath,
                "is_dir": bool(item.get("is_dir"))
            })
        return entries

    def _commit_dir_result(self, path, result, entries, sig=None):
        for node in entries:
            self._nodes[node["path"]] = dict(node)
        self._children_cache[path] = entries
        self._loaded.add(path)
        self._loading_paths.discard(path)
        self._dir_sigs[path] = sig if sig is not None else self._dir_signature(path)
        if path == self.folder:
            rname = result.get("name")
            if rname and self.folder in self._nodes:
                self._nodes[self.folder]["name"] = str(rname)
                self.title_label.configure(text=str(rname))

    def _fill_dir(self, path, result):
        self._loading_paths.discard(path)
        if not isinstance(result, dict):
            result = {"ok": False, "entries": []}
        if path == self.folder and not result.get("ok"):
            self._handle_folder_missing()
            return
        entries = self._parse_dir_entries(result)
        self._commit_dir_result(path, result, entries)
        if self._filter_active:
            return
        if self._pending_select is not None:
            selected = self._pending_select
            self._pending_select = None
            self._render_tree(selected)
        else:
            self._render_tree(self._selected_path())

    def _activate_path(self, path):
        if not path or path == self._filter_root_id:
            return
        node = self._nodes.get(path)
        if not node:
            return
        if not node["is_dir"]:
            self.on_open_file(path)
            return
        if self._filter_active:
            return
        if path in self._expanded:
            self._expanded.discard(path)
            self._render_tree(path)
            return
        if path in self._loaded and path in self._dir_sigs:
            if self._dir_signature(path) != self._dir_sigs[path]:
                self._invalidate_dir(path)
        self._expanded.add(path)
        self._render_tree(path)
        if path not in self._loaded:
            self._ensure_dir_loaded(path)

    def _row_at_y(self, y):
        idx = self.listbox.nearest(y)
        if idx < 0 or idx >= len(self._order):
            return -1
        try:
            bb = self.listbox.bbox(idx)
        except tk.TclError:
            return -1
        if not bb:
            return -1
        if y < bb[1] or y >= bb[1] + bb[3]:
            return -1
        return idx

    def _on_double_click(self, event):
        idx = self._row_at_y(event.y)
        if idx < 0:
            return "break"
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(idx)
        self.listbox.activate(idx)
        self._activate_path(self._order[idx])
        return "break"

    def _on_return(self, event=None):
        path = self._selected_path()
        if path:
            self._activate_path(path)
            return "break"

    def _on_context_menu(self, event):
        idx = self._row_at_y(event.y)
        path = None
        is_dir = True
        is_root = False
        has_row = False
        if self.folder and 0 <= idx < len(self._order):
            p = self._order[idx]
            if p == self._filter_root_id:
                path = self.folder
                is_dir = True
                is_root = True
                has_row = True
            else:
                self.listbox.selection_clear(0, tk.END)
                self.listbox.selection_set(idx)
                self.listbox.activate(idx)
                path = p
                node = self._nodes.get(p) or {}
                is_dir = bool(node.get("is_dir"))
                is_root = (p == self.folder)
                has_row = True
        elif self.folder:
            path = self.folder
            is_dir = True
            is_root = True
        if not path:
            return "break"
        menu = self._build_context_menu(path, is_dir, is_root, has_row)
        try:
            menu.show(event.x_root, event.y_root)
        except tk.TclError:
            pass
        return "break"

    def _build_context_menu(self, path, is_dir, is_root, has_row):
        if self._context_menu is not None:
            try:
                self._context_menu.destroy()
            except tk.TclError:
                pass
            self._context_menu = None
        target_dir = path if is_dir else os.path.dirname(path)
        can_open = has_row and not (is_root and self._filter_active)
        can_modify = has_row and not is_root and path != self._filter_root_id
        items = [
            (
                "Open",
                lambda p=path, d=is_dir, r=is_root: self._ctx_open(p, d, r),
                can_open
            ),
            (
                "Reveal in Explorer",
                lambda p=path, d=is_dir: self._reveal_in_explorer(p, d),
                True
            ),
            (
                "Copy Path",
                lambda p=path: self._copy_path(p),
                True
            ),
            None,
            (
                "New File",
                lambda d=target_dir: self._ctx_new(False, d),
                True
            ),
            (
                "New Folder",
                lambda d=target_dir: self._ctx_new(True, d),
                True
            ),
            None,
            (
                "Rename",
                lambda p=path, d=is_dir: self._ctx_rename(p, d),
                can_modify
            ),
            (
                "Delete",
                lambda p=path, d=is_dir: self._ctx_delete(p, d),
                can_modify
            )
        ]
        menu = FolderContextMenu(self.listbox, items, self._c, dark=self.dark)
        self._context_menu = menu
        return menu

    def _ctx_open(self, path, is_dir, is_root):
        if is_root:
            if self._filter_active:
                return
            if path in self._expanded:
                self._expanded.discard(path)
                self._render_tree(path)
            else:
                self._expanded.add(path)
                self._render_tree(path)
                if path not in self._loaded:
                    self._ensure_dir_loaded(path)
            return
        self._activate_path(path)

    def _reveal_in_explorer(self, path, is_dir):
        if not path:
            return
        try:
            if not os.path.exists(path):
                ModernMessageBox(
                    self.winfo_toplevel(), "Reveal in Explorer",
                    f"Path no longer exists:\n{path}", dark=self.dark
                )
                return
            norm = os.path.normpath(path)
            parent = os.path.dirname(norm)
            if is_dir and (not parent or parent == norm):
                os.startfile(norm)
            else:
                subprocess.Popen(["explorer.exe", "/select,", norm])
        except Exception as e:
            ModernMessageBox(
                self.winfo_toplevel(), "Reveal in Explorer",
                f"Failed to open Explorer:\n{e}", dark=self.dark
            )

    def _copy_path(self, path):
        if not path:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(path)
            self.update()
        except tk.TclError:
            pass

    def _validate_entry_name(self, name):
        raw = (name or "")
        if not raw.strip():
            return "Name cannot be empty."
        if raw != raw.strip():
            return "Name cannot have leading or trailing spaces."
        name = raw
        if name in (".", ".."):
            return "Invalid name."
        if any(ch in name for ch in '<>:"/\\|?*'):
            return "Name contains invalid characters."
        if any(ord(ch) < 32 for ch in name):
            return "Name contains invalid characters."
        if name != name.rstrip(" ."):
            return "Name cannot end with a space or dot."
        stem = name.split(".")[0].upper()
        if stem in {"CON", "PRN", "AUX", "NUL"}:
            return "That name is reserved."
        if len(stem) == 4 and stem[:3] in {"COM", "LPT"} and stem[3].isdigit() and stem[3] != "0":
            return "That name is reserved."
        return None

    def _prompt_name(self, title, prompt, initial=""):
        parent = self.winfo_toplevel()
        while True:
            dlg = ModernInputDialog(parent, title, prompt, initial=initial, dark=self.dark)
            raw = dlg.result
            if raw is None:
                return None
            name = raw.strip()
            err = self._validate_entry_name(raw)
            if err:
                ModernMessageBox(parent, title, err, dark=self.dark)
                initial = raw
                continue
            return name

    def _show_fs_error(self, title, message):
        ModernMessageBox(self.winfo_toplevel(), title, message, dark=self.dark)

    def _invalidate_dir(self, path):
        if not path:
            return
        self._refresh_seq += 1
        self._refresh_running = False
        self._children_cache.pop(path, None)
        self._loaded.discard(path)
        self._loading_paths.discard(path)
        self._dir_sigs.pop(path, None)

    def _is_same_or_under(self, candidate, base):
        if not candidate or not base:
            return False
        try:
            c = os.path.normcase(os.path.abspath(candidate))
            b = os.path.normcase(os.path.abspath(base))
        except Exception:
            return False
        if c == b:
            return True
        if not b.endswith(os.sep):
            b += os.sep
        return c.startswith(b)

    def _invalidate_subtree(self, path):
        for key in list(self._children_cache):
            if self._is_same_or_under(key, path):
                self._children_cache.pop(key, None)
        for key in list(self._loaded):
            if self._is_same_or_under(key, path):
                self._loaded.discard(key)
        for key in list(self._loading_paths):
            if self._is_same_or_under(key, path):
                self._loading_paths.discard(key)
        for key in list(self._expanded):
            if self._is_same_or_under(key, path):
                self._expanded.discard(key)
        for key in list(self._nodes):
            if self._is_same_or_under(key, path):
                self._nodes.pop(key, None)
        for key in list(self._dir_sigs):
            if self._is_same_or_under(key, path):
                self._dir_sigs.pop(key, None)

    def _ctx_new(self, is_dir, target_dir):
        if not target_dir:
            return
        title = "New Folder" if is_dir else "New File"
        prompt = "Folder name:" if is_dir else "File name:"
        initial = "New Folder" if is_dir else "New File.txt"
        name = self._prompt_name(title, prompt, initial)
        if not name:
            return
        new_path = os.path.join(target_dir, name)
        rc = self.core.fs_create(new_path, is_dir)
        if rc != 0:
            msg = "An item with that name already exists." if rc == 2 else "Could not create item."
            self._show_fs_error(title, msg)
            return
        if self._filter_active:
            self._apply_filter(self._filter_query)
            return
        node = self._nodes.get(target_dir)
        if node is None:
            node = {
                "name": os.path.basename(target_dir.rstrip("\\/")) or target_dir,
                "path": target_dir, "is_dir": True
            }
            self._nodes[target_dir] = node
        self._expanded.add(target_dir)
        self._invalidate_dir(target_dir)
        self._pending_select = new_path
        self._render_tree(target_dir if target_dir in self._order else None)
        self._ensure_dir_loaded(target_dir)

    def _ctx_rename(self, old_path, is_dir):
        old_name = os.path.basename(old_path)
        new_name = self._prompt_name("Rename", "New name:", old_name)
        if not new_name or new_name == old_name:
            return
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        rc = self.core.fs_rename(old_path, new_path)
        if rc != 0:
            if rc == 2:
                msg = "An item with that name already exists."
            elif rc == 4:
                msg = "Path no longer exists."
            else:
                msg = "Could not rename item. Close any program using it."
            self._show_fs_error("Rename", msg)
            return
        if callable(self.on_path_renamed):
            try:
                self.on_path_renamed(old_path, new_path, is_dir)
            except Exception:
                pass
        if self._filter_active:
            self._apply_filter(self._filter_query)
            return
        parent = os.path.dirname(old_path)
        self._invalidate_subtree(old_path)
        self._invalidate_dir(parent)
        if parent in self._nodes:
            self._expanded.add(parent)
            self._pending_select = new_path
            self._render_tree(parent if parent in self._order else None)
            self._ensure_dir_loaded(parent)
        else:
            self._render_tree(None)

    def _ctx_delete(self, path, is_dir):
        open_paths = []
        if callable(self.get_open_paths):
            try:
                open_paths = list(self.get_open_paths(path, is_dir) or [])
            except Exception:
                open_paths = []
        if open_paths:
            preview = "\n".join(open_paths[:5])
            if len(open_paths) > 5:
                preview += "\n..."
            msg = (
                f"Move to Recycle Bin?\n{path}\n\n"
                f"Open tab(s) will be closed:\n{preview}\n\n"
                "Unsaved changes in those tabs will be lost."
            )
            title = "Delete Open File"
        else:
            msg = f"Move to Recycle Bin?\n{path}"
            title = "Delete"
        dlg = ModernMessageBox(
            self.winfo_toplevel(), title, msg,
            buttons=("Delete", "Cancel"), dark=self.dark
        )
        if dlg.result != "Delete":
            return
        rc = self.core.fs_delete_recycle(path)
        if rc != 0:
            if rc == 4:
                msg = "Path no longer exists."
            elif rc == 5:
                msg = "Delete was canceled."
            elif rc == 6:
                msg = "Recycle Bin is only available on local fixed drives."
            else:
                msg = f"Failed to move to Recycle Bin (code {rc})."
            self._show_fs_error("Delete", msg)
            return
        if callable(self.on_path_deleted):
            try:
                self.on_path_deleted(path, is_dir)
            except Exception:
                pass
        if self._filter_active:
            self._apply_filter(self._filter_query)
            return
        parent = os.path.dirname(path)
        self._invalidate_subtree(path)
        self._invalidate_dir(parent)
        if parent in self._nodes:
            self._expanded.add(parent)
            self._render_tree(parent if parent in self._order else None)
            self._ensure_dir_loaded(parent)
        else:
            self._render_tree(None)

    def _on_filter_key(self, event=None):
        if self._filter_job is not None:
            try:
                self.after_cancel(self._filter_job)
            except Exception:
                pass
        self._filter_job = self.after(180, self._apply_filter_from_entry)

    def _apply_filter_from_entry(self):
        self._filter_job = None
        self._apply_filter(self.search_var.get().strip())

    def _clear_filter(self):
        self.search_var.set("")
        self._apply_filter("")
        return "break"

    def _apply_filter(self, query):
        if not self.folder:
            return
        if not query:
            self.set_folder(self.folder)
            return
        self._scan_token += 1
        self._refresh_seq += 1
        self._refresh_running = False
        token = self._scan_token
        self._loading_paths.clear()
        self._filter_active = True
        self._filter_query = query
        self._filter_matches = []
        self._filter_truncated = False
        self._set_list_rows([(self._filter_root_id, 0, query, False)], None)
        threading.Thread(
            target=self._filter_worker,
            args=(self.folder, query, token),
            daemon=True
        ).start()

    def _filter_worker(self, folder, query, token):
        try:
            result = self.core.folder_search(folder, query, self._hidden_arg, 500)
        except Exception:
            result = {"ok": False, "matches": [], "truncated": False}
        self._q.put(("filter", token, query, result))

    def _fill_filter(self, query, result):
        if not isinstance(result, dict):
            result = {"ok": False, "matches": [], "truncated": False}
        matches = []
        for item in result.get("matches") or []:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            matches.append({
                "name": str(item.get("name") or ""),
                "path": item.get("path"),
                "is_dir": False
            })
        self._filter_matches = matches
        self._filter_truncated = bool(result.get("truncated"))
        self._render_filter(self._selected_path())

    def _schedule_auto_refresh(self, delay=600):
        if self._refresh_after_id is not None:
            return
        try:
            self._refresh_after_id = self.after(delay, self._auto_refresh_tick)
        except tk.TclError:
            self._refresh_after_id = None

    def _auto_refresh_tick(self):
        self._refresh_after_id = None
        try:
            if not self.winfo_exists():
                return
            if (self.folder and not self._filter_active and
                    not self._refresh_running and self.winfo_ismapped()):
                self._check_auto_refresh()
        except tk.TclError:
            return
        self._schedule_auto_refresh()

    def _check_auto_refresh(self):
        if not self.folder or not self._dir_sigs:
            return
        watched = [self.folder]
        for p in list(self._expanded):
            if p != self.folder and p in self._loaded and self._is_same_or_under(p, self.folder):
                watched.append(p)
        changed = []
        for p in watched:
            if p not in self._dir_sigs:
                continue
            if self._dir_signature(p) != self._dir_sigs[p]:
                changed.append(p)
        if changed:
            self._start_auto_refresh(changed)

    def _start_auto_refresh(self, changed):
        if self._refresh_running or not self.folder:
            return
        paths = []
        seen = set()
        for p in changed:
            if not p:
                continue
            candidates = [p]
            if self._dir_signature(p) is None:
                parent = os.path.dirname(p)
                if parent and self._is_same_or_under(parent, self.folder):
                    candidates.append(parent)
            for c in candidates:
                try:
                    key = os.path.normcase(os.path.abspath(c))
                except Exception:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                paths.append(c)
        if not paths:
            return
        self._refresh_running = True
        self._refresh_seq += 1
        seq = self._refresh_seq
        token = self._scan_token
        threading.Thread(
            target=self._refresh_worker, args=(token, seq, paths), daemon=True
        ).start()

    def _refresh_worker(self, token, seq, paths):
        results = {}
        for path in paths:
            pre_sig = self._dir_signature(path)
            try:
                result = self.core.folder_list(path, self._hidden_arg)
            except Exception:
                result = {"ok": False, "entries": []}
            results[path] = {"sig": pre_sig, "result": result}
        self._q.put(("refresh", token, seq, results))

    def _fill_refresh(self, seq, results):
        self._refresh_running = False
        if seq != self._refresh_seq:
            return
        if self._filter_active or not self.folder:
            return
        if not isinstance(results, dict) or not results:
            return
        root_entry = results.get(self.folder)
        if root_entry is not None:
            root_result = root_entry.get("result") if isinstance(root_entry, dict) and "result" in root_entry else root_entry
            if not isinstance(root_result, dict) or not root_result.get("ok"):
                self._handle_folder_missing()
                return
        selected = self._selected_path()
        any_changed = False
        for path, wrapped in results.items():
            pre_sig = None
            if isinstance(wrapped, dict) and "result" in wrapped:
                pre_sig = wrapped.get("sig")
                result = wrapped.get("result")
            else:
                result = wrapped
            if path == self.folder and (not isinstance(result, dict) or not result.get("ok")):
                self._handle_folder_missing()
                return
            if not isinstance(result, dict) or not result.get("ok"):
                under_selected = bool(selected and self._is_same_or_under(selected, path))
                if (path in self._dir_sigs or path in self._loaded or
                        path in self._children_cache or under_selected):
                    self._invalidate_subtree(path)
                    self._dir_sigs.pop(path, None)
                    any_changed = True
                continue
            entries = self._parse_dir_entries(result)
            old_entries = self._children_cache.get(path) or []
            old_sig = [(e.get("path"), e.get("name"), bool(e.get("is_dir"))) for e in old_entries]
            new_sig = [(e["path"], e["name"], e["is_dir"]) for e in entries]
            changed = old_sig != new_sig
            if changed:
                old_paths = {e.get("path") for e in old_entries if e.get("path")}
                new_paths = {e["path"] for e in entries}
                for removed in old_paths - new_paths:
                    self._invalidate_subtree(removed)
                    self._dir_sigs.pop(removed, None)
            self._commit_dir_result(path, result, entries, sig=pre_sig)
            if changed:
                any_changed = True
        if any_changed:
            self._render_tree(selected)

    def _poll_queue(self):
        try:
            if not self.winfo_exists():
                return
            while True:
                kind, token, a, b = self._q.get_nowait()
                if kind == "refresh":
                    if a != self._refresh_seq:
                        continue
                    if token != self._scan_token:
                        self._refresh_running = False
                        continue
                    self._fill_refresh(a, b)
                    continue
                if token != self._scan_token:
                    continue
                if kind == "dir":
                    self._fill_dir(a, b)
                elif kind == "filter":
                    self._fill_filter(a, b)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        try:
            self._after_id = self.after(50, self._poll_queue)
        except tk.TclError:
            self._after_id = None

    def destroy(self):
        if self._context_menu is not None:
            try:
                self._context_menu.destroy()
            except tk.TclError:
                pass
            self._context_menu = None
        if self._refresh_after_id is not None:
            try:
                self.tk.call("after", "cancel", self._refresh_after_id)
            except tk.TclError:
                pass
            self._refresh_after_id = None
        if self._after_id is not None:
            try:
                self.tk.call("after", "cancel", self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        cmds = getattr(self, "_tclCommands", None)
        if cmds is not None:
            for name in list(cmds):
                try:
                    self.tk.deletecommand(name)
                except tk.TclError:
                    pass
            self._tclCommands = None
        try:
            super().destroy()
        except tk.TclError:
            pass

def _on_toplevel_map_apply_icon(event):
    try:
        win = event.widget
        if not isinstance(win, tk.Toplevel) or win.overrideredirect():
            return
    except Exception:
        return
    cur = win
    while cur is not None:
        provider = getattr(cur, "_notepad_icon_provider", None)
        if provider is not None:
            provider._apply_window_icon(win)
            return
        try:
            parent_name = cur.winfo_parent()
            if not parent_name or parent_name == ".":
                return
            cur = cur.nametowidget(parent_name)
        except Exception:
            return


class Notepad:
    def __init__(self, root, restore_session=True):
        self.root = root
        self.root._notepad_icon_provider = self
        _tk_root = self.root._root()
        if not getattr(_tk_root, "_notepad_icon_map_bound", False):
            _tk_root._notepad_icon_map_bound = True
            _tk_root.bind_all("<Map>", _on_toplevel_map_apply_icon, add="+")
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
        self.live_follow = bool(self.cfg.get("live_follow", True))
        self.fullscreen_on = False
        self._pre_fullscreen_geometry = None
        self._pre_fullscreen_state = "normal"
        self.show_linenumber = self.cfg["show_linenumber"]
        self.highlight_caret_line = self.cfg["highlight_caret_line"]
        self.show_modified_markers = self.cfg["show_modified_markers"]
        self.show_whitespace = self.cfg.get("show_whitespace", False)
        self.auto_indent = self.cfg.get("auto_indent", False)
        self.modified_lines = set()
        self._diagnostics_by_file = {}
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
        self.gplusplus_path = self.cfg.get("gplusplus_path", "g++")
        raw_compile_args = self.cfg.get("compile_args", DEFAULT_COMPILE_ARGS)
        self.compile_args = DEFAULT_COMPILE_ARGS if raw_compile_args is None else str(raw_compile_args).strip()
        try:
            self.run_timeout_sec = max(0.0, float(self.cfg.get("run_timeout_seconds", DEFAULT_RUN_TIMEOUT)))
        except (TypeError, ValueError):
            self.run_timeout_sec = DEFAULT_RUN_TIMEOUT
        raw_extra_sources = self.cfg.get("compile_extra_sources", [])
        self.compile_extra_sources = []
        if isinstance(raw_extra_sources, list):
            for item in raw_extra_sources:
                if isinstance(item, str) and item.strip():
                    self.compile_extra_sources.append(item.strip())
        self._output_filter = "all"
        self._output_iid_tags = {}
        self._output_error_count = 0
        self._output_warning_count = 0
        self._output_status_kind = "normal"
        self._run_proc = None
        self._run_queue = None
        self._run_reader = None
        self._run_after_id = None
        self._run_decoder = None
        self._run_timed_out = False
        self._run_stopped = False
        self._run_finished = False
        self._run_start_time = 0.0
        self._run_timeout_sec = None if self.run_timeout_sec <= 0 else self.run_timeout_sec
        self._run_exe = ""
        self._run_cwd = ""
        self._run_stop_enabled = False
        self._run_output_chars = 0
        self.external_tools = self._normalize_external_tools(self.cfg.get("external_tools", []))
        self.last_run_command = str(self.cfg.get("last_run_command", "") or "")
        self.last_run_command_cwd = str(self.cfg.get("last_run_command_cwd", "") or "")
        try:
            tw = int(self.cfg.get("tab_width", 4))
        except (TypeError, ValueError):
            tw = 4
        if not (1 <= tw <= 10):
            tw = 4
        self.indent_size = tw
        self.syntax_enabled = bool(self.cfg.get("syntax_enabled", True))
        self._current_language = ""
        self._forced_lexer_name = None
        self.auto_indent_off_by_user = self.cfg.get("auto_indent_off_by_user", False)
        self.autocomplete_enabled = bool(self.cfg.get("autocomplete_enabled", True))
        self._cached_total_chars = 0
        self.word_highlight = bool(self.cfg.get("word_highlight", True))
        self._recount_id = None
        self._syntax_delay_id = None
        self._staged_highlight_jobs = []
        self._staged_highlight_current = None
        self._staged_highlight_token = 0
        self._ws_jobs = []
        self._ws_current = None
        self._ws_token = 0
        self._word_jobs = []
        self._word_current = None
        self._word_token = 0
        self._bracket_job = None
        self._bracket_token = 0
        self._fn_scan_token = 0
        self._fn_scan_job = None
        self._ac_job = None
        self._md_preview_layer_token = 0
        self._md_preview_job = None
        self._ac_job_token = 0
        self._highlight_progress_text = ""
        self.core = get_core()
        self.user_languages = []
        _raw_udls = self.cfg.get("user_languages", [])
        if not isinstance(_raw_udls, list):
            _raw_udls = []
        for _raw_udl in _raw_udls:
            _norm_udl = normalize_udl_definition(_raw_udl)
            if _norm_udl and all(existing["name"].lower() != _norm_udl["name"].lower()
                                 for existing in self.user_languages):
                self.user_languages.append(_norm_udl)
        self._register_user_languages()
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
        self.symbol_panel_visible = bool(self.cfg.get("symbol_panel_visible", False))
        try:
            self._symbol_panel_width = max(200, min(480, int(self.cfg.get("symbol_panel_width", 280))))
        except (TypeError, ValueError):
            self._symbol_panel_width = 280
        self._sym_drag_start_x = 0
        self._sym_drag_start_w = 280
        self._sym_drag_blanks = []
        self._sym_filter_id = None
        self._sym_search_placeholder = True
        self._sym_current_filter = ""
        self._sym_grid_built = False
        self._sym_visible_count = 0
        self._sym_item_data = {}
        self._sym_hover_info = None
        self._sym_layout_id = None
        self._sym_last_canvas_width = 0
        self.workspace_folder = ""
        self.folder_panel_visible = bool(self.cfg.get("folder_panel_visible", False))
        try:
            self._folder_panel_width = max(180, min(420, int(self.cfg.get("folder_panel_width", 240))))
        except (TypeError, ValueError):
            self._folder_panel_width = 240
        self._folder_drag_start_x = 0
        self._folder_drag_start_w = 240
        self._folder_drag_blanks = []
        self.workspace_frame = tk.Frame(self.root, bg=_init_c["bg"])
        self.workspace_frame.grid(row=1, column=0, sticky="nsew")
        self.workspace_frame.rowconfigure(0, weight=1)
        self.workspace_frame.columnconfigure(0, weight=0)
        self.workspace_frame.columnconfigure(1, weight=0)
        self.workspace_frame.columnconfigure(2, weight=0)
        self.workspace_frame.columnconfigure(3, weight=0)
        self.workspace_frame.columnconfigure(4, weight=1)
        self.workspace_frame.columnconfigure(5, weight=0)
        self.workspace_frame.columnconfigure(6, weight=0)
        self.editor_container = tk.Frame(self.workspace_frame, bg=_init_c["bg"])
        self.editor_container.grid(row=0, column=4, sticky="nsew")
        self.editor_container.rowconfigure(0, weight=1)
        self.editor_container.columnconfigure(0, weight=1)
        self.notebook = ttk.Notebook(self.editor_container)
        self.notebook.grid(row=0, column=0, columnspan=3, sticky="nsew")
        self._panes = [{"notebook": self.notebook, "tabs": self.tabs}]
        self._active_pane = self._panes[0]
        self._split_active = False
        self.editor_splitter = None
        try:
            self._split_ratio = max(0.15, min(0.85, float(self.cfg.get("split_ratio", 0.5))))
        except (TypeError, ValueError):
            self._split_ratio = 0.5
        self._split_drag_blanks = []
        self._pending_dirty_line = None
        self._pending_full_highlight = False
        self._fold_mark_seq = 0
        self._build_menubar()
        self._build_output()
        self._build_status()
        self._build_function_panel()
        self._build_symbol_panel()
        self._build_folder_panel()
        self.icon_config = _new_icon_config()
        self.app_icon_name = None
        self.app_icon_file = None
        _reset_base_theme_colors()
        self.theme_file = str(self.cfg.get("theme_file", "") or "")
        _startup_theme = None
        if self.theme_file:
            _theme_path = os.path.join(get_user_themes_dir(), os.path.basename(self.theme_file))
            try:
                _loaded_theme = _load_theme_file(_theme_path)
                if _theme_has_content(_loaded_theme):
                    _startup_theme = _loaded_theme
                else:
                    self.theme_file = ""
            except Exception:
                self.theme_file = ""
        custom_theme = self.cfg.get("custom_theme")
        if _startup_theme is None and isinstance(custom_theme, dict):
            _startup_theme = custom_theme
            if not self.theme_file:
                try:
                    _migrated = save_theme_to_library(custom_theme)
                    self.theme_file = _migrated
                    self.cfg["theme_file"] = _migrated
                except Exception:
                    self.theme_file = ""
        if isinstance(_startup_theme, dict):
            if self.theme_file:
                _mode = str(_startup_theme.get("mode", _startup_theme.get("base", "both"))).lower()
                if _mode == "dark":
                    self.dark_on = True
                    self.auto_theme = False
                elif _mode == "light":
                    self.dark_on = False
                    self.auto_theme = False
                self.cfg["custom_theme"] = _startup_theme
            self._merge_theme_data(_startup_theme)
        self.apply_theme()
        self._bind_events()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        if restore_session:
            self._restore_session()
            self._restore_workspace_folder()
        else:
            self._on_tab_changed()
        self.root.after(50, self._sync_scrollbars)
        self._check_theme()
        self._schedule_external_change_check()
        self.plugin_manager = PluginManager(self)
        self.plugin_manager.load_all()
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
        if getattr(self, "fullscreen_on", False):
            geo_val = self._pre_fullscreen_geometry or self.cfg.get("window_geometry", "920x660")
        elif win_state in ("zoomed", "iconified"):
            geo_val = self.cfg.get("window_geometry", "920x660")
        else:
            geo_val = self.root.geometry()
        _pm = getattr(self, "plugin_manager", None)
        _owned_tools = []
        if _pm is not None:
            try:
                _owned_tools = _pm.owned_external_tools()
            except Exception:
                _owned_tools = []
        _owned_ids = {id(o) for o in _owned_tools}
        _saved_external_tools = [
            t for t in getattr(self, "external_tools", [])
            if id(t) not in _owned_ids
        ]
        save_config({
            "dark_on": self.dark_on, "auto_theme": self.auto_theme, "wrap_on": self.wrap_on,
            "topmost": self.topmost, "live_follow": self.live_follow,
            "show_linenumber": self.show_linenumber,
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
            "symbol_panel_visible": getattr(self, "symbol_panel_visible", False),
            "symbol_panel_width": getattr(self, "_symbol_panel_width", 280),
            "workspace_folder": getattr(self, "workspace_folder", ""),
            "folder_panel_visible": getattr(self, "folder_panel_visible", False),
            "folder_panel_width": getattr(self, "_folder_panel_width", 240),
            "window_geometry": geo_val,
            "syntax_enabled": self.syntax_enabled,
            "auto_indent": self.auto_indent,
            "auto_indent_off_by_user": self.auto_indent_off_by_user,
            "autocomplete_enabled": getattr(self, "autocomplete_enabled", True),
            "gplusplus_path": self.gplusplus_path,
            "compile_args": getattr(self, "compile_args", DEFAULT_COMPILE_ARGS),
            "run_timeout_seconds": getattr(self, "run_timeout_sec", DEFAULT_RUN_TIMEOUT),
            "compile_extra_sources": list(getattr(self, "compile_extra_sources", [])),
            "external_tools": _saved_external_tools,
            "plugins": self.cfg.get("plugins", {}),
            "user_languages": getattr(self, "user_languages", []),
            "last_run_command": getattr(self, "last_run_command", ""),
            "last_run_command_cwd": getattr(self, "last_run_command_cwd", ""),
            "tab_width": self.indent_size,
            "word_highlight": self.word_highlight,
            "custom_theme": self.cfg.get("custom_theme"),
            "theme_file": getattr(self, "theme_file", "") or "",
            "recent_files": self.cfg.get("recent_files", []),
            "session": self.cfg.get("session"),
        })
    def _register_user_languages(self):
        try:
            self.core.udl_clear()
            for udl in getattr(self, "user_languages", []):
                self.core.udl_register(udl)
            self._udl_core_ready = True
        except Exception:
            self._udl_core_ready = False
    def _udl_def_for_context(self, filename=None, forced=None):
        fn = self.filename if filename is None else filename
        fo = self._forced_lexer_name if forced is None else forced
        try:
            lang_name = self.core.get_language_name(fn or "", fo or "")
        except Exception:
            lang_name = getattr(self, "_current_language", "") or ""
        if not lang_name or not lang_name.lower().startswith("udl:"):
            return None
        target = lang_name[4:].strip().lower()
        for udl in getattr(self, "user_languages", []):
            if udl["name"].lower() == target:
                return udl
        return None
    def _active_udl_def(self):
        return self._udl_def_for_context()
    def _can_comment_lines(self):
        if detect_cpp(self.filename):
            return True
        udl = self._active_udl_def()
        return bool(udl and udl.get("line_comments"))
    def _can_comment_block(self):
        if detect_cpp(self.filename):
            return True
        udl = self._active_udl_def()
        return bool(udl and udl.get("block_comment_start") and udl.get("block_comment_end"))
    def _set_user_languages(self, new_list):
        cleaned = []
        seen = set()
        for raw in new_list or []:
            norm = normalize_udl_definition(raw)
            if not norm:
                continue
            key = norm["name"].lower()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(norm)
        self.user_languages = cleaned
        self.cfg["user_languages"] = cleaned
        self._register_user_languages()
        valid_names = {udl["name"].lower() for udl in cleaned}
        for tab in self._all_tabs():
            forced = tab.get("forced_lexer_name")
            if forced and forced.lower().startswith("udl:"):
                if forced[4:].strip().lower() not in valid_names:
                    tab["forced_lexer_name"] = None
            tab["line_states"] = []
            tab["fold_starts"] = {}
        try:
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                self._forced_lexer_name = self.tabs[idx].get("forced_lexer_name")
        except Exception:
            pass
        try:
            self._dump_and_save_cfg()
        except Exception:
            pass
        try:
            self._highlight_all_visible_panes()
        except Exception:
            pass
        try:
            self._sync_language_dependent_panels()
        except Exception:
            pass
        try:
            self._update_status()
        except Exception:
            pass
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
    def show_user_language_manager(self, event=None):
        c = DARK if self.dark_on else LIGHT
        top = tk.Toplevel(self.root)
        top.title("User Defined Languages")
        top.transient(self.root)
        top.configure(bg=c["bg"])
        self._udl_manager = top
        top.grid_rowconfigure(1, weight=1)
        top.grid_columnconfigure(0, weight=1)
        list_frame = tk.Frame(top, bg=c["bg"])
        list_frame.grid(row=0, column=0, sticky="nsew", padx=15, pady=(14, 8))
        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)
        lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Segoe UI", 9), activestyle="none", height=13,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        lb.grid(row=0, column=0, sticky="nsew")
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.grid(row=0, column=1, sticky="ns")
        lb.configure(yscrollcommand=sb.set)
        langs = []
        for raw in getattr(self, "user_languages", []):
            norm = normalize_udl_definition(raw)
            if norm:
                langs.append(norm)
        def refresh(select_idx=None):
            lb.delete(0, tk.END)
            if not langs:
                lb.insert(tk.END, "(No user languages)")
                try:
                    lb.itemconfigure(0, foreground=c["line_num_fg"])
                except tk.TclError:
                    pass
                return
            for d in langs:
                ext = ", ".join(d.get("extensions", [])) or "(manual)"
                lb.insert(tk.END, f"{d['name']}    [{ext}]")
            if select_idx is None:
                select_idx = 0
            if langs:
                select_idx = max(0, min(int(select_idx), len(langs) - 1))
                try:
                    lb.selection_clear(0, tk.END)
                    lb.selection_set(select_idx)
                    lb.activate(select_idx)
                    lb.see(select_idx)
                except tk.TclError:
                    pass
        def selected_index():
            sel = lb.curselection()
            if not sel:
                return None
            i = sel[0]
            return i if 0 <= i < len(langs) else None
        def apply_new(new_langs, select_idx=None):
            nonlocal langs
            self._set_user_languages(new_langs)
            langs = []
            for raw in getattr(self, "user_languages", []):
                norm = normalize_udl_definition(raw)
                if norm:
                    langs.append(norm)
            refresh(select_idx)
        def regrab():
            try:
                top.grab_set()
            except tk.TclError:
                pass
        def add_language():
            existing = {d["name"].lower() for d in langs}
            n = 1
            while True:
                cand = "My Language" if n == 1 else f"My Language {n}"
                if cand.lower() not in existing and cand.lower() not in UDL_RESERVED_NAMES:
                    break
                n += 1
            dlg = UserLanguageEditDialog(top, dark=self.dark_on,
                                         definition=default_udl_definition(cand),
                                         existing_names=existing, editing=False)
            if dlg.result:
                new_list = list(langs) + [dlg.result]
                apply_new(new_list, len(new_list) - 1)
            regrab()
        def edit_language():
            i = selected_index()
            if i is None:
                return
            existing = {d["name"].lower() for j, d in enumerate(langs) if j != i}
            dlg = UserLanguageEditDialog(top, dark=self.dark_on, definition=langs[i],
                                         existing_names=existing, editing=True)
            if dlg.result:
                new_list = list(langs)
                new_list[i] = dlg.result
                apply_new(new_list, i)
            regrab()
        def remove_language():
            i = selected_index()
            if i is None:
                return
            name = langs[i]["name"]
            box = ModernMessageBox(top, "User Defined Languages",
                                   f'Remove user language "{name}"?',
                                   buttons=("Remove", "Cancel"), dark=self.dark_on)
            regrab()
            if box.result != "Remove" or not (0 <= i < len(langs)) or langs[i]["name"] != name:
                return
            new_list = list(langs)
            new_list.pop(i)
            apply_new(new_list, min(i, len(new_list) - 1))
        def import_languages():
            paths = filedialog.askopenfilenames(
                parent=top, title="Import User Defined Languages",
                filetypes=[("UDL JSON", "*.json"), ("All files", "*.*")])
            if not paths:
                return
            defs = []
            skipped = 0
            errors = []
            for p in paths:
                try:
                    got, bad = parse_udl_file(p)
                    defs.extend(got)
                    skipped += bad
                except ValueError as e:
                    errors.append(f"{os.path.basename(p)}: {e}")
            if not defs:
                box = ModernMessageBox(top, "User Defined Languages",
                                       "\n".join(errors) if errors else "No valid language definitions found.",
                                       dark=self.dark_on)
                regrab()
                return
            merged, added, replaced = merge_user_languages(langs, defs)
            apply_new(merged, len(merged) - 1)
            if errors or skipped:
                msg = f"Imported {added + replaced} language(s)"
                if skipped:
                    msg += f", skipped {skipped} invalid"
                if errors:
                    msg += ".\n" + "\n".join(errors[:4])
                box = ModernMessageBox(top, "User Defined Languages", msg, dark=self.dark_on)
                regrab()
        def export_language():
            i = selected_index()
            if i is None:
                box = ModernMessageBox(top, "User Defined Languages",
                                       "Select a language to export.", dark=self.dark_on)
                regrab()
                return
            d = langs[i]
            path = filedialog.asksaveasfilename(
                parent=top, title="Export User Defined Language",
                initialfile=f"{d['name']}.udl.json", defaultextension=".json",
                filetypes=[("UDL JSON", "*.json"), ("All files", "*.*")])
            if not path:
                return
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(d, f, ensure_ascii=False, indent=2)
                    f.write("\n")
            except OSError as e:
                box = ModernMessageBox(top, "User Defined Languages",
                                       f"Export failed:\n{e}", dark=self.dark_on)
                regrab()
        btns = tk.Frame(top, bg=c["bg"])
        btns.grid(row=1, column=0, sticky="ew", padx=15, pady=(6, 14))
        for col in range(6):
            btns.grid_columnconfigure(col, weight=1)
        def get_c():
            return DARK if self.dark_on else LIGHT
        for col, (label, cmd) in enumerate((
            ("Add...", add_language), ("Edit...", edit_language), ("Remove", remove_language),
            ("Import...", import_languages), ("Export...", export_language), ("Close", top.destroy),
        )):
            btn, _ = create_flat_button(btns, label, cmd, get_c)
            btn.grid(row=0, column=col, sticky="ew", padx=3)
        lb.bind("<Double-Button-1>", lambda e: edit_language())
        lb.bind("<Delete>", lambda e: remove_language())
        top.bind("<Escape>", lambda e: top.destroy())
        refresh(0)
        top.update_idletasks()
        w = max(740, top.winfo_reqwidth())
        h = max(400, top.winfo_reqheight())
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        top.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(top, self.dark_on)
        try:
            top.grab_set()
        except tk.TclError:
            pass
        top.wait_window()
        self._udl_manager = None
        self._focus_active_editor()
        return "break"
    def _apply_theme_switch(self, dark, clear_auto=True):
        self.dark_on = dark
        if clear_auto:
            self.auto_theme = False
        self.apply_theme()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.update_theme(self.dark_on)
        if getattr(self, "text", None) is not None:
            self._update_caret_line()
        self._dump_and_save_cfg()
    def _check_theme(self):
        if not self._app_running or not self.root.winfo_exists():
            return
        mode = self._theme_mode()
        if mode == "dark":
            if not self.dark_on or self.auto_theme:
                self._apply_theme_switch(True)
        elif mode == "light":
            if self.dark_on or self.auto_theme:
                self._apply_theme_switch(False)
        elif self.auto_theme:
            dark = get_system_dark_mode()
            if dark != self.dark_on:
                self._apply_theme_switch(dark, clear_auto=False)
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
        self._apply_theme_switch(self.dark_on, clear_auto=False)
    def toggle_auto_theme(self):
        if self._is_theme_single_mode():
            return
        self.auto_theme = not self.auto_theme
        if self.auto_theme:
            dark = get_system_dark_mode()
            if dark != self.dark_on:
                self._apply_theme_switch(dark, clear_auto=False)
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
    def toggle_live_follow(self, event=None):
        self.live_follow = not self.live_follow
        self.cfg["live_follow"] = self.live_follow
        if self.live_follow:
            self._schedule_external_change_check(150)
        if self.active_menu:
            self.active_menu.refresh_states()
        self._dump_and_save_cfg()
        return "break"
    def toggle_fullscreen(self, event=None):
        if not self.fullscreen_on:
            try:
                self._pre_fullscreen_state = self.root.state()
                self._pre_fullscreen_geometry = self.root.geometry()
            except tk.TclError:
                self._pre_fullscreen_state = "normal"
                self._pre_fullscreen_geometry = None
            try:
                self.root.attributes("-fullscreen", True)
                self.fullscreen_on = True
            except tk.TclError:
                self.fullscreen_on = False
        else:
            try:
                self.root.attributes("-fullscreen", False)
            except tk.TclError:
                pass
            self.fullscreen_on = False
            try:
                if self._pre_fullscreen_state == "zoomed":
                    self.root.state("zoomed")
                elif self._pre_fullscreen_geometry:
                    self.root.geometry(self._pre_fullscreen_geometry)
            except tk.TclError:
                pass
        if self.active_menu:
            self.active_menu.refresh_states()
        return "break"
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
            if new_text != content:
                self._atomic_replace_range("1.0", tk.END, new_text)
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
    def _clear_whitespace_tags(self, txt):
        if txt is None:
            return
        try:
            txt.tag_remove("ws_space", "1.0", tk.END)
            txt.tag_remove("ws_tab", "1.0", tk.END)
            txt.tag_remove("ws_newline", "1.0", tk.END)
        except tk.TclError:
            return

    def _apply_mapped_whitespace_widget(self, txt, ranges):
        if not ranges or txt is None:
            return
        tag_by_kind = ("ws_space", "ws_tab", "ws_newline")
        by_tag = {}
        for l1, c1, l2, c2, kind in ranges:
            if not (0 <= kind < len(tag_by_kind)):
                continue
            coords = by_tag.setdefault(tag_by_kind[kind], [])
            coords.append(f"{l1}.{c1}")
            coords.append(f"{l2}.{c2}")
        for tag_name, coords in by_tag.items():
            for k in range(0, len(coords), 1000):
                try:
                    txt.tag_add(tag_name, *coords[k:k + 1000])
                except tk.TclError:
                    pass

    def _cancel_ws_job_handle(self, job):
        if not job:
            return
        job["cancelled"] = True
        aid = job.get("after_id")
        if aid is not None:
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
            job["after_id"] = None

    def _cancel_whitespace_jobs(self, tab=None):
        if tab is None:
            self._ws_token = getattr(self, "_ws_token", 0) + 1
            jobs = list(getattr(self, "_ws_jobs", []) or [])
            cur = getattr(self, "_ws_current", None)
            if cur is not None:
                jobs.append(cur)
            for job in jobs:
                self._cancel_ws_job_handle(job)
            self._ws_jobs = []
            self._ws_current = None
            return
        cur = getattr(self, "_ws_current", None)
        canceled_current = False
        if cur is not None and cur.get("tab") is tab:
            self._cancel_ws_job_handle(cur)
            self._ws_current = None
            canceled_current = True
        keep = []
        for job in list(getattr(self, "_ws_jobs", []) or []):
            if job.get("tab") is tab:
                self._cancel_ws_job_handle(job)
            else:
                keep.append(job)
        self._ws_jobs = keep
        if canceled_current:
            self._run_next_staged_ws_job()

    def _apply_whitespace_to_tab(self, tab):
        txt = tab.get("text") if tab is not None else None
        if txt is None:
            return
        self._cancel_whitespace_jobs(tab)
        self._clear_whitespace_tags(txt)
        if not self.show_whitespace:
            return
        try:
            if not txt.winfo_exists():
                return
            total_lines = int(txt.index("end-1c").split(".")[0])
        except Exception:
            return
        total_chars = self._text_char_count(txt)
        if total_chars <= 0:
            return
        if total_chars <= STAGED_HIGHLIGHT_THRESHOLD:
            try:
                content = txt.get("1.0", "end-1c")
            except tk.TclError:
                return
            try:
                ranges = self.core.scan_whitespace_mapped(content, 1)
            except Exception:
                ranges = []
            self._apply_mapped_whitespace_widget(txt, ranges)
            return
        job = {
            "tab": tab, "widget": txt, "total_lines": total_lines,
            "total_chars": total_chars, "next_idx": "1.0", "chunk_chars": 32768,
            "edit_seq": tab.get("_edit_seq", 0), "after_id": None,
            "cancelled": False, "token": getattr(self, "_ws_token", 0),
        }
        self._ws_jobs.append(job)
        if self._ws_current is None:
            self._run_next_staged_ws_job()

    def _run_next_staged_ws_job(self):
        if not getattr(self, "_app_running", True):
            return
        jobs = list(getattr(self, "_ws_jobs", []) or [])
        while jobs:
            job = jobs.pop(0)
            if job.get("cancelled"):
                continue
            self._ws_jobs = jobs
            self._ws_current = job
            tab = job["tab"]
            txt = job["widget"]
            try:
                if (not self.root.winfo_exists() or not txt.winfo_exists() or
                        tab not in self._all_tabs() or not self.show_whitespace):
                    self._cancel_ws_job_handle(job)
                    self._ws_current = None
                    continue
            except Exception:
                self._cancel_ws_job_handle(job)
                self._ws_current = None
                continue
            try:
                job["after_id"] = self.root.after_idle(
                    lambda j=job, t=job["token"]: self._staged_ws_step(j, t)
                )
            except tk.TclError:
                self._cancel_ws_job_handle(job)
                self._ws_current = None
                continue
            return
        self._ws_jobs = []
        self._ws_current = None

    def _staged_ws_step(self, job, token):
        if token != getattr(self, "_ws_token", 0):
            return
        if job is not getattr(self, "_ws_current", None) or job.get("cancelled"):
            return
        job["after_id"] = None
        if not getattr(self, "_app_running", True):
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            return
        tab = job["tab"]
        txt = job["widget"]
        if not self.show_whitespace or job.get("tab") not in self._all_tabs():
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            self._run_next_staged_ws_job()
            return
        try:
            if not self.root.winfo_exists() or not txt.winfo_exists():
                self._cancel_ws_job_handle(job)
                self._ws_current = None
                self._run_next_staged_ws_job()
                return
            total_lines_now = int(txt.index("end-1c").split(".")[0])
        except Exception:
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            self._run_next_staged_ws_job()
            return
        if tab.get("_edit_seq", 0) != job["edit_seq"] or total_lines_now != job["total_lines"]:
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            self._run_next_staged_ws_job()
            return
        start_idx = job["next_idx"]
        req_chars = max(4096, int(job.get("chunk_chars", 32768)))
        t0 = time.perf_counter()
        try:
            end_raw = f"{start_idx}+{req_chars}c"
            next_idx = txt.index(end_raw)
            chunk_text = txt.get(start_idx, end_raw)
        except tk.TclError:
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            self._run_next_staged_ws_job()
            return
        if chunk_text:
            try:
                sp = start_idx.split(".")
                ranges = self.core.scan_whitespace_mapped(
                    chunk_text, int(sp[0]), int(sp[1])
                )
            except Exception:
                ranges = []
            self._apply_mapped_whitespace_widget(txt, ranges)
            job["next_idx"] = next_idx
        job["chunk_chars"] = req_chars
        dt = time.perf_counter() - t0
        if dt > 0.035:
            chunk_chars = max(4096, int(req_chars * (0.018 / max(dt, 0.001))))
        elif dt < 0.014:
            chunk_chars = min(131072, req_chars + max(8192, req_chars // 2))
        else:
            chunk_chars = req_chars
        job["chunk_chars"] = chunk_chars
        if not chunk_text or len(chunk_text) < req_chars or next_idx == start_idx:
            self._ws_current = None
            self._run_next_staged_ws_job()
            return
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=token: self._staged_ws_step(j, t)
            )
        except tk.TclError:
            self._cancel_ws_job_handle(job)
            self._ws_current = None
            self._run_next_staged_ws_job()

    def _update_whitespace_tags(self, event=None, all_tabs=False):
        if all_tabs:
            targets = list(self._all_tabs())
            visible_ids = {id(tab) for _pane, tab in self._pane_visible_tabs()}
            targets.sort(key=lambda t: 0 if id(t) in visible_ids else 1)
        else:
            targets = [tab for tab in self._all_tabs() if tab.get("text") is self.text]
        self._cancel_whitespace_jobs(None)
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
    def _end_bracket_job(self, job=None):
        if job is None:
            job = self._bracket_job
        if job is not None:
            job["cancelled"] = True
            if job is self._bracket_job:
                aid = job.get("after_id")
                if aid is not None:
                    try:
                        self.root.after_cancel(aid)
                    except Exception:
                        pass
                job["after_id"] = None
            session = job.get("session")
            if session:
                try:
                    self.core.bracket_session_destroy(session)
                except Exception:
                    pass
                job["session"] = None
        if job is self._bracket_job:
            self._bracket_job = None
            self._bracket_token = getattr(self, "_bracket_token", 0) + 1

    def _cancel_bracket_match(self):
        self._end_bracket_job(getattr(self, "_bracket_job", None))
        self._bracket_token = getattr(self, "_bracket_token", 0) + 1

    def _schedule_bracket_step(self, job, token):
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=token: self._staged_bracket_step(j, t)
            )
        except tk.TclError:
            self._end_bracket_job(job)

    def _staged_bracket_step(self, job, token):
        if token != getattr(self, "_bracket_token", 0):
            return
        if job is not getattr(self, "_bracket_job", None) or job.get("cancelled"):
            return
        job["after_id"] = None
        if not getattr(self, "_app_running", True):
            self._end_bracket_job(job)
            return
        t = job["widget"]
        try:
            alive = (self.root.winfo_exists() and t.winfo_exists() and
                     any(tab.get("text") is t for tab in self._all_tabs()))
        except Exception:
            alive = False
        if not alive:
            self._end_bracket_job(job)
            return
        session = job.get("session")
        if not session:
            self._end_bracket_job(job)
            return
        line = job["line"]
        col = job["col"]
        direction = job["direction"]
        chunk_chars = max(4096, int(job.get("chunk_chars", 32768)))
        req_chars = chunk_chars
        t0 = time.perf_counter()
        try:
            if direction > 0:
                start_idx = f"{line}.{col}"
                end_raw = f"{line}.{col}+{chunk_chars}c"
                next_idx = t.index(end_raw)
                chunk_text = t.get(start_idx, end_raw)
                start_l, start_c = line, col
                np = next_idx.split(".")
                next_l, next_c = int(np[0]), int(np[1])
            else:
                end_idx = f"{line}.{col}"
                start_raw = f"{line}.{col}-{chunk_chars}c"
                start_idx = t.index(start_raw)
                chunk_text = t.get(start_idx, end_idx)
                sp = start_idx.split(".")
                start_l, start_c = int(sp[0]), int(sp[1])
                next_l, next_c = start_l, start_c
        except Exception:
            self._end_bracket_job(job)
            return
        if not chunk_text:
            self._end_bracket_job(job)
            return
        try:
            match = self.core.bracket_session_feed(session, chunk_text, start_l, start_c)
        except Exception:
            match = None
        dt = time.perf_counter() - t0
        if match is not None:
            ml, mc = match
            try:
                c = DARK if self.dark_on else LIGHT
                t.tag_configure("bracket_match",
                                background=c.get("bracket_match_bg", "#b4d8ff"))
                tl, tc = job["target_line"], job["target_col"]
                t.tag_add("bracket_match", f"{tl}.{tc}", f"{tl}.{tc + 1}")
                t.tag_add("bracket_match", f"{ml}.{mc}", f"{ml}.{mc + 1}")
                t.tag_raise("bracket_match")
            except tk.TclError:
                pass
            self._end_bracket_job(job)
            return
        if dt > 0.03:
            chunk_chars = max(4096, int(chunk_chars * (0.015 / max(dt, 0.001))))
        elif dt < 0.012:
            chunk_chars = min(262144, chunk_chars + max(8192, chunk_chars // 2))
        job["chunk_chars"] = chunk_chars
        job["line"], job["col"] = next_l, next_c
        if direction > 0:
            if len(chunk_text) < req_chars:
                self._end_bracket_job(job)
                return
        else:
            if len(chunk_text) < req_chars or start_idx == "1.0":
                self._end_bracket_job(job)
                return
        self._schedule_bracket_step(job, token)

    def _update_bracket_match(self, event=None):
        t = getattr(self, "text", None)
        if t is None:
            return
        brackets = "()[]{}"
        target_idx = None
        ch = ""
        try:
            ins = t.index(tk.INSERT)
            ch_right = t.get(ins, f"{ins} + 1c")
            if ch_right in brackets:
                target_idx = ins
                ch = ch_right
            elif t.compare(ins, ">", "1.0"):
                prev = t.index(f"{ins} - 1c")
                ch_left = t.get(prev, ins)
                if ch_left in brackets:
                    target_idx = prev
                    ch = ch_left
        except tk.TclError:
            target_idx = None
        existing = getattr(self, "_bracket_job", None)
        if (existing is not None and target_idx is not None and
                existing.get("widget") is t and
                existing.get("target_idx") == target_idx and
                existing.get("ch") == ch and
                not existing.get("cancelled")):
            return
        self._cancel_bracket_match()
        try:
            t.tag_remove("bracket_match", "1.0", tk.END)
        except tk.TclError:
            return
        if target_idx is None or not ch:
            return
        try:
            tl, tc = map(int, target_idx.split("."))
            is_open = ch in "([{"
            if is_open:
                close_ch = {"(": ")", "[": "]", "{": "}"}[ch]
                open_ch = ch
                direction = 1
                scan_idx = t.index(f"{target_idx} + 1c")
                sp = scan_idx.split(".")
                line, col = int(sp[0]), int(sp[1])
            else:
                open_ch = {")": "(", "]": "[", "}": "{"}[ch]
                close_ch = ch
                direction = -1
                line, col = tl, tc
        except Exception:
            return
        session = self.core.bracket_session_create(open_ch, close_ch, direction)
        if not session:
            return
        token = getattr(self, "_bracket_token", 0)
        job = {
            "widget": t, "target_idx": target_idx, "target_line": tl,
            "target_col": tc, "ch": ch, "open_ch": open_ch,
            "close_ch": close_ch, "direction": direction, "line": line,
            "col": col, "chunk_chars": 32768, "session": session,
            "after_id": None, "cancelled": False,
        }
        self._bracket_job = job
        self._schedule_bracket_step(job, token)
    def _on_tab_motion(self, event):
        nb = getattr(event, "widget", None)
        if self._pane_for_notebook(nb) is None:
            return
        try:
            idx = nb.index(f"@{event.x},{event.y}")
            if idx >= 0:
                bbox = nb.bbox(idx)
                if bbox:
                    x, _y, w, _h = bbox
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
    def _apply_mapped_quad_widget(self, txt, ranges, tag_name):
        if not ranges or txt is None:
            return
        coords = []
        for l1, c1, l2, c2 in ranges:
            coords.append(f"{l1}.{c1}")
            coords.append(f"{l2}.{c2}")
        for k in range(0, len(coords), 1000):
            try:
                txt.tag_add(tag_name, *coords[k:k + 1000])
            except tk.TclError:
                pass

    def _release_word_session(self, job):
        if not job:
            return
        session = job.get("session")
        if session:
            try:
                self.core.word_session_destroy(session)
            except Exception:
                pass
            job["session"] = None

    def _cancel_word_job_handle(self, job):
        if not job:
            return
        job["cancelled"] = True
        aid = job.get("after_id")
        if aid is not None:
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
            job["after_id"] = None
        self._release_word_session(job)

    def _cancel_word_jobs(self, text=None):
        if text is None:
            self._word_token = getattr(self, "_word_token", 0) + 1
            jobs = list(getattr(self, "_word_jobs", []) or [])
            cur = getattr(self, "_word_current", None)
            if cur is not None:
                jobs.append(cur)
            for job in jobs:
                self._cancel_word_job_handle(job)
            self._word_jobs = []
            self._word_current = None
            return
        cur = getattr(self, "_word_current", None)
        canceled_current = False
        if cur is not None and cur.get("widget") is text:
            self._cancel_word_job_handle(cur)
            self._word_current = None
            canceled_current = True
        keep = []
        for job in list(getattr(self, "_word_jobs", []) or []):
            if job.get("widget") is text:
                self._cancel_word_job_handle(job)
            else:
                keep.append(job)
        self._word_jobs = keep
        if canceled_current:
            self._run_next_staged_word_job()

    def _apply_word_highlight_to_text(self, text):
        if text is None:
            return
        self._cancel_word_jobs(text)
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
            if not text.winfo_exists():
                return
            total_lines = int(text.index("end-1c").split(".")[0])
        except Exception:
            return
        total_chars = self._text_char_count(text)
        if total_chars <= 0:
            return
        session = self.core.word_session_create(sel)
        if not session:
            return
        if total_chars <= STAGED_HIGHLIGHT_THRESHOLD:
            try:
                content = text.get("1.0", "end-1c")
                ranges = self.core.word_session_feed(session, content, total_lines)
            except Exception:
                ranges = []
            finally:
                try:
                    self.core.word_session_destroy(session)
                except Exception:
                    pass
            self._apply_mapped_quad_widget(text, ranges, "word_highlight")
            return
        tab = self._tab_for_widget(text)
        if tab is None:
            try:
                self.core.word_session_destroy(session)
            except Exception:
                pass
            return
        job = {
            "tab": tab, "widget": text, "total_lines": total_lines,
            "total_chars": total_chars, "next_line": 1, "chunk_lines": 500,
            "edit_seq": tab.get("_edit_seq", 0), "sel_text": sel,
            "session": session, "after_id": None, "cancelled": False,
            "token": getattr(self, "_word_token", 0),
        }
        self._word_jobs.append(job)
        if self._word_current is None:
            self._run_next_staged_word_job()

    def _run_next_staged_word_job(self):
        if not getattr(self, "_app_running", True):
            return
        jobs = list(getattr(self, "_word_jobs", []) or [])
        while jobs:
            job = jobs.pop(0)
            if job.get("cancelled"):
                continue
            self._word_jobs = jobs
            self._word_current = job
            tab = job["tab"]
            text = job["widget"]
            try:
                alive = (self.root.winfo_exists() and text.winfo_exists() and
                         tab in self._all_tabs() and self.word_highlight)
            except Exception:
                alive = False
            if not alive:
                self._cancel_word_job_handle(job)
                self._word_current = None
                continue
            try:
                job["after_id"] = self.root.after_idle(
                    lambda j=job, t=job["token"]: self._staged_word_step(j, t)
                )
            except tk.TclError:
                self._cancel_word_job_handle(job)
                self._word_current = None
                continue
            return
        self._word_jobs = []
        self._word_current = None

    def _staged_word_step(self, job, token):
        if token != getattr(self, "_word_token", 0):
            return
        if job is not getattr(self, "_word_current", None) or job.get("cancelled"):
            return
        job["after_id"] = None
        if not getattr(self, "_app_running", True):
            self._cancel_word_job_handle(job)
            self._word_current = None
            return
        tab = job["tab"]
        text = job["widget"]
        if not self.word_highlight or tab not in self._all_tabs():
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        try:
            if not self.root.winfo_exists() or not text.winfo_exists():
                raise tk.TclError("closed")
            total_lines_now = int(text.index("end-1c").split(".")[0])
            try:
                sel_now = text.get("sel.first", "sel.last")
            except tk.TclError:
                sel_now = ""
        except Exception:
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        if (tab.get("_edit_seq", 0) != job["edit_seq"] or
                total_lines_now != job["total_lines"] or sel_now != job["sel_text"]):
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        session = job.get("session")
        if not session:
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        start_line = job["next_line"]
        end_line = min(job["total_lines"], start_line + max(10, int(job["chunk_lines"])) - 1)
        end_idx = f"{end_line + 1}.0" if end_line < job["total_lines"] else "end-1c"
        t0 = time.perf_counter()
        try:
            chunk_text = text.get(f"{start_line}.0", end_idx)
        except tk.TclError:
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        n_lines = end_line - start_line + 1
        try:
            ranges = self.core.word_session_feed(session, chunk_text, n_lines)
        except Exception:
            ranges = []
        self._apply_mapped_quad_widget(text, ranges, "word_highlight")
        job["next_line"] = end_line + 1
        dt = time.perf_counter() - t0
        chunk_lines = int(job["chunk_lines"])
        if dt > 0.035:
            chunk_lines = max(20, int(chunk_lines * (0.018 / max(dt, 0.001))))
        elif dt < 0.014:
            chunk_lines = min(1500, chunk_lines + max(150, chunk_lines // 2))
        job["chunk_lines"] = chunk_lines
        if job["next_line"] > job["total_lines"]:
            self._release_word_session(job)
            self._word_current = None
            self._run_next_staged_word_job()
            return
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=token: self._staged_word_step(j, t)
            )
        except tk.TclError:
            self._cancel_word_job_handle(job)
            self._word_current = None
            self._run_next_staged_word_job()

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
        widget = event.widget if event is not None else self.text
        if getattr(self, "_macro_applying", False):
            try:
                widget.edit_modified(False)
            except tk.TclError:
                pass
            return "break"
        if event is not None and widget is not self.text:
            pane, tab = self._pane_tab_for_widget(widget)
            if pane is not None and tab is not None:
                self._activate_tab_sync(pane, tab, focus=False)
            if widget is not self.text:
                try:
                    widget.edit_modified(False)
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
        for name in ("File", "Edit", "Format", "Tools", "View", "Plugins"):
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
                bx, _by, bw, _bh = bbox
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
                bx, _by, bw, _bh = bbox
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
            ("Comment/Uncomment Line", "Ctrl+/", self.toggle_comment_lines, None, lambda: self.read_only_mode or not self._can_comment_lines()),
            ("Comment/Uncomment Block", "Ctrl+Shift+/", self.toggle_block_comment_lines, None, lambda: self.read_only_mode or not self._can_comment_block()),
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
        canonical = name
        for menu_name in PLUGIN_MENU_NAMES:
            if str(name).strip().casefold() == menu_name.casefold():
                canonical = menu_name
                break
        items = self._get_builtin_menu_items(canonical)
        if canonical == "Plugins":
            return items
        pm = getattr(self, "plugin_manager", None)
        if pm is None:
            return items
        plugin_items = pm.menu_items_for(canonical)
        if not plugin_items:
            return items
        items = list(items)
        if items and items[-1] is not None:
            items.append(None)
        items.extend(plugin_items)
        return items
    def _get_builtin_menu_items(self, name):
        if name == "Plugins":
            pm = getattr(self, "plugin_manager", None)
            return pm.menu_items_for("Plugins") if pm is not None else []
        def no_sel():
            return not bool(self.text.tag_ranges("sel"))
        def _cur_tab():
            try:
                if self.tabs:
                    idx = self.notebook.index(self.notebook.select())
                    if 0 <= idx < len(self.tabs):
                        return self.tabs[idx]
            except Exception:
                pass
            return None
        def no_bookmarks():
            tab = _cur_tab()
            return not bool(self._bookmark_entries(tab)) if tab else True
        if name == "File":
            return [
                ("New Tab", "Ctrl+N", self.new_file),
                ("New Window", "Ctrl+Shift+N", self.new_app_window),
                ("Open Tab in New Window", "", self.open_current_tab_in_new_window),
                ("Open...", "Ctrl+O", self.open_file),
                ("Open Binary File...", "", self.open_binary_file_dialog),
                ("Open Folder...", "Ctrl+Alt+O", self.open_workspace_folder),
                ("Close Folder", "", self.close_workspace_folder, None, lambda: not self.workspace_folder),
                None,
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
                ("Find...", "Ctrl+F", self.show_find, None, lambda: self.read_only_mode),
                ("Replace...", "Ctrl+H", self.show_find, None, lambda: self.read_only_mode),
                ("Find in Files...", "Ctrl+Shift+F", self.show_find_in_files),
                ("Go to Line...", "Ctrl+G", self.show_goto_line),
                ("Bookmark List...", "Ctrl+Shift+G", self.show_bookmark_list),
                ("Search in Bing", "Ctrl+Shift+B", self.search_in_bing),
                None,
                ("Select All", "Ctrl+A", self.select_all, None, lambda: self.read_only_mode),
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
                ("Comment/Uncomment Line", "Ctrl+/", self.toggle_comment_lines, None, lambda: self.read_only_mode or not self._can_comment_lines()),
                ("Comment/Uncomment Block", "Ctrl+Shift+/", self.toggle_block_comment_lines, None, lambda: self.read_only_mode or not self._can_comment_block()),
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
            items = [
                ("Open Windows Run", "", self.open_windows_run),
                ("Open Command Prompt Here", "", self.open_cmd),
                None,
                ("Theme Selector...", "", self.show_theme_selector),
                ("Import Theme...", "", self.import_theme_dialog),
                None,
                ("Compare Two Files...", "", self.show_file_compare),
                None,
                ("Set g++ executable path...", "", self.set_gpp_path),
                ("Build Settings...", "", self.show_build_settings),
                None,
                ("Compile Current File", "Ctrl+B", self.compile_cpp_file, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
                ("Build & Run", "Ctrl+R", self.build_and_run_cpp_file, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
                ("Run Compiled Program (Console)", "", self.run_compiled_program, None, lambda: self.read_only_mode or not self.filename or not detect_cpp(self.filename)),
                ("Next Error/Warning", "F8", lambda: self.goto_output_diagnostic(1), None, lambda: not self._has_output_diagnostics()),
                ("Previous Error/Warning", "Shift+F8", lambda: self.goto_output_diagnostic(-1), None, lambda: not self._has_output_diagnostics()),
                None,
                ("Run Command...", "Ctrl+Alt+R", self.show_run_command_dialog),
                ("External Tools...", "", self.show_custom_tools_manager),
            ]
            tools = getattr(self, "external_tools", []) or []
            if tools:
                items.append(None)
                for tool in tools:
                    items.append((f"Run: {tool.get('name', 'Tool')}", "", lambda t=tool: self.run_external_tool(t)))
            items.extend([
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
            ])
            return items
        elif name == "View":
            return [
                ("Topmost", "Ctrl+T", self.toggle_topmost, lambda: self.topmost),
                ("Full Screen", "F11", self.toggle_fullscreen, lambda: self.fullscreen_on),
                ("Live Follow (Auto Reload)", "", self.toggle_live_follow, lambda: self.live_follow),
                None,
                ("Bookmark List...", "Ctrl+Shift+G", self.show_bookmark_list),
                ("Toggle Bookmark at Cursor", "Ctrl+F2", self.toggle_bookmark_at_cursor),
                ("Go to Next Bookmark", "F2", lambda: self._goto_relative_bookmark(1), None, no_bookmarks),
                ("Go to Previous Bookmark", "Shift+F2", lambda: self._goto_relative_bookmark(-1), None, no_bookmarks),
                ("Clear Bookmarks in Tab", "", self.clear_bookmarks_current_tab, None, no_bookmarks),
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
                ("Folder Sidebar", "Ctrl+Alt+B", self.toggle_folder_panel,
                 lambda: self.folder_panel_visible),
                ("Split Editor", "Ctrl+Alt+S", self.toggle_split_view, lambda: self._split_active),
                ("Synchronized Scrolling", "", self.toggle_sync_scroll, lambda: self.sync_scroll_enabled,
                 lambda: not self._split_active),
                ("Function List", "Ctrl+Shift+L", self.toggle_function_panel, lambda: self.function_panel_visible,
                 lambda: not self._language_capabilities().get("function_list", False)),
                ("Symbols Panel", "Ctrl+Shift+U", self.toggle_symbol_panel, lambda: self.symbol_panel_visible),
                ("Change Language...", "", self.change_language),
                ("User Defined Languages...", "", self.show_user_language_manager),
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
    def _reset_theme_defaults(self):
        _reset_base_theme_colors()
        self.icon_config = _new_icon_config()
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
    def _refresh_theme_dependents(self):
        self.apply_theme()
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.update_theme(self.dark_on)
        self._update_caret_line()
        self._update_title()
    def _apply_theme_data(self, theme, save=True, theme_file=None):
        if not isinstance(theme, dict):
            return
        mode = str(theme.get("mode", theme.get("base", "both"))).lower()
        if mode == "dark":
            self.dark_on = True
            self.auto_theme = False
        elif mode == "light":
            self.dark_on = False
            self.auto_theme = False
        self._reset_theme_defaults()
        self._merge_theme_data(theme)
        if save:
            self.cfg["custom_theme"] = theme
            if theme_file is not None:
                self.theme_file = os.path.basename(theme_file) if theme_file else ""
                self.cfg["theme_file"] = self.theme_file
            self._dump_and_save_cfg()
        self._refresh_theme_dependents()
    def select_builtin_theme(self, kind):
        kind = str(kind or "system").lower()
        if kind not in ("system", "light", "dark"):
            kind = "system"
        self._reset_theme_defaults()
        self.theme_file = ""
        self.cfg["theme_file"] = ""
        self.cfg["custom_theme"] = None
        if kind == "dark":
            self.dark_on = True
            self.auto_theme = False
        elif kind == "light":
            self.dark_on = False
            self.auto_theme = False
        else:
            self.auto_theme = True
            self.dark_on = get_system_dark_mode()
        self._dump_and_save_cfg()
        self._refresh_theme_dependents()
        return True
    def select_user_theme(self, filename):
        fname = os.path.basename(str(filename or ""))
        if not fname:
            return False
        path = os.path.join(get_user_themes_dir(), fname)
        try:
            theme = _load_theme_file(path)
        except Exception as e:
            ModernMessageBox(self.root, "Theme Error",
                             f"Failed to load theme:\n{e}", dark=self.dark_on)
            return False
        if not _theme_has_content(theme):
            ModernMessageBox(self.root, "Theme Error",
                             "Theme file contains no valid color or icon settings.",
                             dark=self.dark_on)
            return False
        self._apply_theme_data(theme, save=True, theme_file=fname)
        return True
    def theme_entries(self):
        entries = [
            {"kind": "builtin", "id": "system", "name": "Default (Follow System)",
             "mode": "auto"},
            {"kind": "builtin", "id": "light", "name": "Default Light",
             "mode": "light"},
            {"kind": "builtin", "id": "dark", "name": "Default Dark",
             "mode": "dark"},
        ]
        for item in list_user_theme_files():
            entries.append({
                "kind": "file",
                "file": item["file"],
                "name": item["name"],
                "mode": item["mode"],
                "theme": item["theme"],
            })
        return entries
    def _is_theme_entry_active(self, entry):
        if entry.get("kind") == "builtin":
            if self.theme_file or isinstance(self.cfg.get("custom_theme"), dict):
                return False
            kind = entry.get("id")
            if kind == "system":
                return bool(self.auto_theme)
            if kind == "dark":
                return (not self.auto_theme) and bool(self.dark_on)
            if kind == "light":
                return (not self.auto_theme) and (not self.dark_on)
            return False
        active = str(getattr(self, "theme_file", "") or "")
        return bool(active) and os.path.normcase(active) == os.path.normcase(str(entry.get("file") or ""))
    def open_themes_folder(self):
        target = get_user_themes_dir()
        try:
            os.makedirs(target, exist_ok=True)
            if hasattr(os, "startfile"):
                os.startfile(target)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", target])
        except Exception as e:
            ModernMessageBox(self.root, "Theme Error",
                             f"Failed to open themes folder:\n{e}", dark=self.dark_on)
    def show_theme_selector(self, event=None):
        dlg = getattr(self, "_theme_selector_dialog", None)
        if dlg is not None:
            try:
                if dlg.winfo_exists():
                    dlg.lift()
                    dlg.focus_set()
                    return "break"
            except tk.TclError:
                pass
        self._theme_selector_dialog = ThemeSelectorDialog(self)
        return "break"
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
        except json.JSONDecodeError:
            ModernMessageBox(self.root, "Theme Import Error",
                             "Failed to read theme file: file is not valid JSON.", dark=self.dark_on)
            return False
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
        if not _theme_has_content(theme):
            ModernMessageBox(self.root, "Theme Import Error",
                             "Theme file contains no valid color or icon settings.",
                             dark=self.dark_on)
            return False
        try:
            filename = save_theme_to_library(theme)
        except Exception as e:
            ModernMessageBox(self.root, "Theme Import Error",
                             f"Failed to save theme:\n{e}", dark=self.dark_on)
            return False
        self.theme_file = filename
        self._apply_theme_data(theme, save=True, theme_file=filename)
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
    def _normalize_external_tools(self, raw):
        tools = []
        if not isinstance(raw, list):
            return tools
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "") or "").strip()
            command = str(item.get("command", "") or "").strip()
            if not name or not command:
                continue
            tools.append({
                "name": name,
                "command": command,
                "cwd": str(item.get("cwd", "") or "").strip(),
                "save_before_run": bool(item.get("save_before_run", True)),
                "parse_diagnostics": bool(item.get("parse_diagnostics", True)),
            })
        return tools
    def _decode_process_output(self, data):
        if not data:
            return ""
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return data.decode(locale.getpreferredencoding(False) or "utf-8", errors="replace")
            except Exception:
                return data.decode("utf-8", errors="replace")
    def _run_capture_command(self, command, cwd=None):
        if isinstance(command, (list, tuple)):
            kwargs = {"cwd": cwd, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
            if sys.platform.startswith("win"):
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.Popen(list(command), **kwargs)
        elif sys.platform.startswith("win"):
            proc = subprocess.Popen(f"chcp 65001 >nul && {command}", shell=True, cwd=cwd,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            proc = subprocess.Popen(command, shell=True, cwd=cwd,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        stdout_bytes, stderr_bytes = proc.communicate()
        return proc.returncode, self._decode_process_output(stdout_bytes), self._decode_process_output(stderr_bytes)
    def _split_compile_args(self, text=None):
        raw = self.compile_args if text is None else text
        raw = str(raw or "").strip()
        if not raw:
            return []
        try:
            tokens = shlex.split(raw, posix=(os.name != "nt"))
        except ValueError:
            tokens = raw.split()
        out = []
        for tok in tokens:
            if os.name == "nt" and len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ('"', "'"):
                tok = tok[1:-1]
            if tok:
                out.append(tok)
        return out

    def _coerce_timeout_seconds(self, value, default=None):
        text = str(value).strip()
        if not text:
            return 0.0
        try:
            sec = float(text)
        except (TypeError, ValueError):
            return default
        if not math.isfinite(sec) or sec < 0 or sec > 3600:
            return default
        return sec

    def _format_timeout_seconds(self, value):
        try:
            sec = max(0.0, float(value))
        except (TypeError, ValueError):
            sec = 0.0
        if abs(sec - round(sec)) < 1e-9:
            return str(int(round(sec)))
        return f"{sec:g}"

    def _resolve_extra_source_item(self, item, base_dir):
        item = str(item or "").strip().strip('"')
        if not item:
            return ""
        expanded = os.path.expandvars(os.path.expanduser(item))
        path = expanded if os.path.isabs(expanded) else os.path.join(base_dir, expanded)
        try:
            return os.path.abspath(os.path.normpath(path))
        except Exception:
            return path

    def _resolve_build_sources(self, src):
        src = os.path.abspath(src)
        base_dir = os.path.dirname(src)
        sources = [src]
        seen = {self._diag_key(src)}
        missing = []
        for item in getattr(self, "compile_extra_sources", []):
            path = self._resolve_extra_source_item(item, base_dir)
            if not path:
                continue
            if not os.path.isfile(path):
                missing.append(str(item))
                continue
            key = self._diag_key(path)
            if key in seen:
                continue
            seen.add(key)
            sources.append(path)
        return sources, missing

    def _save_build_sources(self, sources):
        keys = {self._diag_key(path) for path in sources if path}
        for tab in list(self._all_tabs()):
            fn = tab.get("filename")
            if not fn or not tab.get("modified"):
                continue
            if self._diag_key(fn) in keys:
                if not self._save_tab_direct(tab):
                    return False
        return True

    def show_build_settings(self, event=None):
        dlg = tk.Toplevel(self.root)
        dlg.title("Build Settings")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        body = tk.Frame(dlg, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=18, pady=(14, 6))
        body.columnconfigure(0, weight=1)

        tk.Label(body, text="Compiler arguments:", bg=c["bg"], fg=c["fg"],
                 font=("Segoe UI", 9), anchor="w").grid(row=0, column=0, sticky="w")
        args_var = tk.StringVar(value=self.compile_args)
        args_entry = tk.Entry(body, textvariable=args_var, bg=c["entry_bg"], fg=c["fg"],
                              insertbackground=c["fg"], relief="flat", highlightthickness=1,
                              highlightbackground=c["entry_border"], font=("Consolas", 9))
        args_entry.grid(row=1, column=0, sticky="ew", pady=(4, 2))
        tk.Label(body,
                 text="Static-link flags and -fdiagnostics-color=never are added automatically.",
                 bg=c["bg"], fg=c["line_num_fg"], font=("Segoe UI", 8), anchor="w").grid(
            row=2, column=0, sticky="w", pady=(0, 10))

        timeout_row = tk.Frame(body, bg=c["bg"])
        timeout_row.grid(row=3, column=0, sticky="w", pady=(0, 10))
        tk.Label(timeout_row, text="Run timeout (seconds, 0 = no timeout):",
                 bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(side="left")
        timeout_var = tk.StringVar(value=self._format_timeout_seconds(self.run_timeout_sec))
        timeout_entry = tk.Entry(timeout_row, textvariable=timeout_var, width=8, bg=c["entry_bg"],
                                 fg=c["fg"], insertbackground=c["fg"], relief="flat",
                                 highlightthickness=1, highlightbackground=c["entry_border"],
                                 font=("Segoe UI", 9), justify="center")
        timeout_entry.pack(side="left", padx=(8, 0))

        tk.Label(body, text="Multi-file build — additional source files:",
                 bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9, "bold"), anchor="w").grid(
            row=4, column=0, sticky="w")
        tk.Label(body,
                 text="The current file is always compiled. Relative paths are resolved from its folder.",
                 bg=c["bg"], fg=c["line_num_fg"], font=("Segoe UI", 8), anchor="w").grid(
            row=5, column=0, sticky="w", pady=(2, 4))
        list_frame = tk.Frame(body, bg=c["bg"])
        list_frame.grid(row=6, column=0, sticky="ew")
        listbox = tk.Listbox(list_frame, height=6, bg=c["entry_bg"], fg=c["fg"],
                             selectbackground=c["select_bg"], selectforeground=c["select_fg"],
                             relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                             font=("Consolas", 9), activestyle="none")
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=listbox.yview)
        listbox.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        listbox.pack(side="left", fill="both", expand=True)

        base_dir = os.path.dirname(os.path.abspath(self.filename)) if self.filename else os.getcwd()
        extra_items = list(getattr(self, "compile_extra_sources", []))

        def redisplay():
            listbox.delete(0, tk.END)
            if not extra_items:
                listbox.insert(tk.END, "(No additional source files)")
                listbox.configure(fg=c["line_num_fg"])
            else:
                listbox.configure(fg=c["fg"])
                for item in extra_items:
                    listbox.insert(tk.END, item)

        redisplay()

        def add_files():
            start_dir = base_dir if os.path.isdir(base_dir) else None
            paths = filedialog.askopenfilenames(
                parent=dlg, title="Add Source Files", initialdir=start_dir,
                filetypes=[("C/C++ Source Files", "*.c;*.cc;*.cpp;*.cxx;*.h;*.hpp"),
                           ("All Files", "*.*")])
            if not paths:
                return
            existing = set()
            for item in extra_items:
                p = self._resolve_extra_source_item(item, base_dir)
                if p:
                    existing.add(self._diag_key(p))
            for selected in paths:
                ap = os.path.abspath(selected)
                key = self._diag_key(ap)
                if key in existing:
                    continue
                existing.add(key)
                try:
                    rel = os.path.relpath(ap, base_dir)
                    item = rel if not (rel == ".." or rel.startswith(".." + os.sep) or os.path.isabs(rel)) else ap
                except ValueError:
                    item = ap
                extra_items.append(item)
            redisplay()

        def remove_selected():
            sel = listbox.curselection()
            if not sel or not extra_items:
                return
            for idx in sorted(sel, reverse=True):
                if 0 <= idx < len(extra_items):
                    del extra_items[idx]
            redisplay()

        def clear_all():
            extra_items.clear()
            redisplay()

        tools_row = tk.Frame(body, bg=c["bg"])
        tools_row.grid(row=7, column=0, sticky="ew", pady=(6, 4))
        def get_c():
            return DARK if self.dark_on else LIGHT
        for text_label, cmd in (("Add Files...", add_files), ("Remove", remove_selected), ("Clear", clear_all)):
            btn, _ = create_flat_button(tools_row, text_label, cmd, get_c)
            btn.pack(side="left", padx=(0, 6))

        def ok(event=None):
            val = self._coerce_timeout_seconds(timeout_var.get(), default=None)
            if val is None:
                ModernMessageBox(
                    dlg, "Build Settings",
                    "Invalid timeout. Enter a number of seconds (0 = no timeout).",
                    dark=self.dark_on)
                return
            self.compile_args = args_var.get().strip()
            self.run_timeout_sec = val
            self.compile_extra_sources = list(extra_items)
            self.cfg["compile_args"] = self.compile_args
            self.cfg["run_timeout_seconds"] = val
            self.cfg["compile_extra_sources"] = list(self.compile_extra_sources)
            self._run_timeout_sec = None if val <= 0 else val
            try:
                if getattr(self, "output_timeout_var", None) is not None:
                    self.output_timeout_var.set(self._format_timeout_seconds(val))
            except tk.TclError:
                pass
            self._dump_and_save_cfg()
            dlg.destroy()

        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(10, 14), padx=18, fill="x")
        frm.grid_columnconfigure(0, weight=1)
        frm.grid_columnconfigure(1, weight=1)
        btn_ok, _ = create_flat_button(frm, "OK", ok, get_c)
        btn_ok.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", dlg.destroy, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        dlg.update_idletasks()
        w = max(560, dlg.winfo_reqwidth())
        h = dlg.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        set_win_title_theme(dlg, self.dark_on)
        args_entry.focus_set()
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()
        dlg.wait_window()
        return "break"

    def compile_cpp_file(self, event=None):
        self._stop_running_program(silent=True)
        if not self.filename or not detect_cpp(self.filename):
            ModernMessageBox(self.root, "Warning", "Please save the file as C/C++ first.", dark=self.dark_on)
            return False
        if self.modified:
            if not self.save_file():
                return False
        src = os.path.abspath(self.filename)
        base_dir = os.path.dirname(src)
        sources, missing = self._resolve_build_sources(src)
        if missing:
            self._update_diagnostics_from_rows([])
            rows = [
                self._output_row(f"[Error] Additional source file not found: {item}", "diag_error", file=item)
                for item in missing
            ]
            self._show_output_list(rows)
            return False
        out_exe = os.path.splitext(src)[0] + (".exe" if sys.platform.startswith("win") else ".out")
        if not self._save_build_sources(sources):
            return False
        cmd = [self.gplusplus_path, *sources, "-o", out_exe,
               "-static", "-static-libgcc", "-static-libstdc++",
               "-fdiagnostics-color=never", *self._split_compile_args()]
        try:
            ret_code, stdout, stderr = self._run_capture_command(cmd, cwd=base_dir)
        except FileNotFoundError:
            self._update_diagnostics_from_rows([])
            self._show_output(f"Cannot find g++!\nPath: {self.gplusplus_path}")
            return False
        except Exception as e:
            self._update_diagnostics_from_rows([])
            self._show_output(f"Compile Failed:\n{str(e)}")
            return False
        self._last_build_out_exe = out_exe
        self._last_build_base_dir = base_dir
        full_output = (stdout + "\n" + stderr).strip()
        if ret_code == 0:
            rows = self._parse_compiler_rows(full_output, base_dir) if full_output else []
            rows.insert(0, self._output_row("Compiled OK!", "diag_success"))
            self._update_diagnostics_from_rows(rows)
            self._show_output_list(rows)
            return True
        rows = self._parse_compiler_rows(full_output, base_dir) if full_output else []
        self._update_diagnostics_from_rows(rows)
        if rows:
            self._show_output_list(rows)
        else:
            self._show_output_text(full_output if full_output else f"Compile failed (exit code {ret_code})")
        return False

    def build_and_run_cpp_file(self, event=None):
        if not self.filename or not detect_cpp(self.filename):
            ModernMessageBox(self.root, "Warning", "Please save the file as C/C++ first.", dark=self.dark_on)
            return False
        if not self.compile_cpp_file():
            return False
        src = os.path.abspath(self.filename)
        out_exe = getattr(self, "_last_build_out_exe", None) or (
            os.path.splitext(src)[0] + (".exe" if sys.platform.startswith("win") else ".out"))
        base_dir = os.path.dirname(src)
        if not os.path.isfile(out_exe):
            self._show_output_text(f"Executable not found:\n{out_exe}")
            return False
        return self._start_program_in_output(out_exe, base_dir)

    def _running_status_text(self):
        timeout = getattr(self, "_run_timeout_sec", None)
        if timeout:
            return f"Running... (timeout {self._format_timeout_seconds(timeout)}s)"
        return "Running..."

    def _set_run_input_enabled(self, enabled):
        try:
            if getattr(self, "output_input_entry", None) is None:
                return
            self.output_input_entry.configure(state="normal" if enabled else "disabled")
            self._set_output_button_enabled(self.output_send_btn, enabled)
        except tk.TclError:
            pass

    def _set_run_stop_enabled(self, enabled):
        self._run_stop_enabled = bool(enabled)
        try:
            if getattr(self, "output_stop_btn", None) is not None:
                self._set_output_button_enabled(self.output_stop_btn, enabled)
        except tk.TclError:
            pass

    def _set_output_button_enabled(self, btn, enabled):
        c = DARK if self.dark_on else LIGHT
        try:
            btn.configure(
                fg=c["btn_fg"] if enabled else c["line_num_fg"],
                bg=c["btn_bg"] if enabled else c["status_bg"],
                cursor="hand2" if enabled else "",
            )
        except tk.TclError:
            pass

    def _commit_output_timeout(self):
        if getattr(self, "output_timeout_var", None) is None:
            return
        raw = self.output_timeout_var.get()
        val = self._coerce_timeout_seconds(raw, default=None)
        if val is None:
            try:
                self.output_timeout_var.set(self._format_timeout_seconds(self.run_timeout_sec))
            except tk.TclError:
                pass
            return
        old = getattr(self, "run_timeout_sec", DEFAULT_RUN_TIMEOUT)
        self.run_timeout_sec = val
        self.cfg["run_timeout_seconds"] = val
        self._run_timeout_sec = None if val <= 0 else val
        try:
            self.output_timeout_var.set(self._format_timeout_seconds(val))
        except tk.TclError:
            pass
        if abs(val - old) > 1e-9:
            try:
                self._dump_and_save_cfg()
            except Exception:
                pass

    def _start_program_in_output(self, exe_path, cwd):
        self._stop_running_program(silent=True)
        self._commit_output_timeout()
        timeout_limit = None if self.run_timeout_sec <= 0 else self.run_timeout_sec
        self._run_timeout_sec = timeout_limit
        self._run_timed_out = False
        self._run_stopped = False
        self._run_finished = False
        self._run_exe = exe_path
        self._run_cwd = cwd
        self._show_run_view()
        self._run_queue = queue.Queue()
        self._run_decoder = codecs.getincrementaldecoder("utf-8")("replace")
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0
        try:
            proc = subprocess.Popen(
                [exe_path], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, bufsize=0, creationflags=creationflags)
        except Exception as e:
            self._run_queue = None
            self._run_decoder = None
            self._set_output_run_status("Launch failed", "error")
            self._append_run_output(f"[Launch failed] {e}\n")
            self._set_run_input_enabled(False)
            self._set_run_stop_enabled(False)
            return False
        self._run_proc = proc
        self._run_start_time = time.monotonic()
        self._set_output_run_status(self._running_status_text(), "running")
        self._set_run_input_enabled(True)
        self._set_run_stop_enabled(True)
        self._run_reader = threading.Thread(
            target=self._run_reader_loop, args=(proc, self._run_queue), daemon=True)
        self._run_reader.start()
        try:
            self._run_after_id = self.root.after(25, self._poll_run_output)
        except tk.TclError:
            self._run_after_id = None
        try:
            self.output_input_entry.focus_set()
        except tk.TclError:
            pass
        return True

    def _run_reader_loop(self, proc, q):
        try:
            fd = proc.stdout.fileno()
            while True:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                q.put(("out", chunk))
        except Exception:
            pass
        finally:
            try:
                q.put(("eof", None))
            except Exception:
                pass
            try:
                proc.stdout.close()
            except Exception:
                pass

    def _append_run_output(self, text):
        if not text:
            return
        text = ANSI_RE.sub("", text)
        if not text:
            return
        widget = getattr(self, "output_text", None)
        if widget is None:
            return
        try:
            widget.configure(state="normal")
            widget.insert("end", text)
            self._run_output_chars = int(getattr(self, "_run_output_chars", 0)) + len(text)
            if self._run_output_chars > 300000:
                widget.delete("1.0", "500.0")
                self._run_output_chars = len(widget.get("1.0", "end-1c"))
            widget.see("end")
            widget.configure(state="disabled")
        except tk.TclError:
            pass

    def _send_run_input(self, event=None):
        proc = getattr(self, "_run_proc", None)
        if proc is None or getattr(proc, "stdin", None) is None:
            return "break"
        line = self.output_input_entry.get()
        try:
            proc.stdin.write((line + "\n").encode("utf-8", errors="replace"))
            proc.stdin.flush()
        except Exception:
            pass
        try:
            self.output_input_entry.delete(0, tk.END)
        except tk.TclError:
            pass
        return "break"

    def _cancel_run_poll(self):
        tid = getattr(self, "_run_after_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
            self._run_after_id = None

    def _kill_run_process(self, proc):
        if proc is None:
            return
        try:
            if proc.poll() is not None:
                return
        except Exception:
            pass
        if sys.platform.startswith("win"):
            try:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                return
            except Exception:
                pass
        try:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except Exception:
                proc.kill()
        except Exception:
            pass

    def _detach_run_process(self):
        self._run_proc = None
        self._run_queue = None
        self._run_decoder = None
        self._run_reader = None
        self._cancel_run_poll()

    def _stop_running_program(self, silent=False, event=None):
        proc = getattr(self, "_run_proc", None)
        if proc is None:
            if not silent:
                self._set_run_input_enabled(False)
                self._set_run_stop_enabled(False)
            return "break" if event is not None else None
        self._run_stopped = not silent
        self._cancel_run_poll()
        self._kill_run_process(proc)
        try:
            if getattr(proc, "stdin", None) is not None:
                proc.stdin.close()
        except Exception:
            pass
        self._detach_run_process()
        if not silent:
            self._append_run_output("\n[Stopped]\n")
            self._set_output_run_status("Stopped", "warning")
        try:
            self._set_run_input_enabled(False)
            self._set_run_stop_enabled(False)
        except Exception:
            pass
        return "break" if event is not None else None

    def _poll_run_output(self):
        self._run_after_id = None
        proc = getattr(self, "_run_proc", None)
        q = getattr(self, "_run_queue", None)
        if proc is None or q is None:
            return
        eof = False
        processed = 0
        decoder = self._run_decoder
        try:
            while processed < 300:
                kind, payload = q.get_nowait()
                processed += 1
                if kind == "out":
                    if decoder is not None:
                        text = decoder.decode(payload, final=False)
                        if text:
                            self._append_run_output(text)
                elif kind == "eof":
                    eof = True
                    break
        except queue.Empty:
            pass
        except Exception:
            pass
        if eof and decoder is not None:
            try:
                tail = decoder.decode(b"", final=True)
            except Exception:
                tail = ""
            if tail:
                self._append_run_output(tail)
        try:
            rc = proc.poll()
        except Exception:
            rc = None
        now = time.monotonic()
        timeout = getattr(self, "_run_timeout_sec", None)
        if rc is None and timeout and (now - self._run_start_time) >= timeout and not self._run_timed_out:
            self._run_timed_out = True
            self._append_run_output(f"\n[Timeout after {self._format_timeout_seconds(timeout)}s]\n")
            self._cancel_run_poll()
            self._kill_run_process(proc)
            try:
                if getattr(proc, "stdin", None) is not None:
                    proc.stdin.close()
            except Exception:
                pass
            self._detach_run_process()
            self._set_output_run_status(
                f"Timeout ({self._format_timeout_seconds(timeout)}s)", "warning")
            self._set_run_input_enabled(False)
            self._set_run_stop_enabled(False)
            return
        if rc is not None and eof:
            elapsed = max(0.0, time.monotonic() - self._run_start_time)
            self._run_finished = True
            try:
                if getattr(proc, "stdin", None) is not None:
                    proc.stdin.close()
            except Exception:
                pass
            self._detach_run_process()
            self._set_run_input_enabled(False)
            self._set_run_stop_enabled(False)
            status = f"Finished (exit {rc}) · {elapsed:.2f}s"
            self._set_output_run_status(status, "success" if rc == 0 else "error")
            return
        try:
            self._run_after_id = self.root.after(25, self._poll_run_output)
        except tk.TclError:
            self._run_after_id = None

    def run_compiled_program(self, event=None):
        if not self.filename or not detect_cpp(self.filename): return
        src = os.path.abspath(self.filename)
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
    def _tool_placeholder_values(self, file_path=None):
        path = file_path if file_path is not None else getattr(self, "filename", None)
        abs_file = os.path.abspath(path) if path else ""
        file_dir = os.path.dirname(abs_file) if abs_file else ""
        workspace = getattr(self, "workspace_folder", "") or ""
        if not file_dir:
            if workspace and os.path.isdir(workspace):
                file_dir = os.path.abspath(workspace)
            else:
                file_dir = os.getcwd()
        if not workspace or not os.path.isdir(workspace):
            workspace = file_dir
        else:
            workspace = os.path.abspath(workspace)
        file_name = os.path.basename(abs_file) if abs_file else ""
        file_stem, file_ext = os.path.splitext(file_name)
        line_no, col_no = 1, 1
        try:
            pos = self.text.index(tk.INSERT)
            line_no = int(pos.split(".")[0])
            col_no = int(pos.split(".")[1]) + 1
        except Exception:
            pass
        return {
            "file": abs_file,
            "file_dir": file_dir,
            "dir": file_dir,
            "file_name": file_name,
            "name": file_name,
            "file_stem": file_stem,
            "stem": file_stem,
            "file_ext": file_ext,
            "workspace": workspace,
            "line": str(line_no),
            "col": str(col_no),
        }
    def _expand_tool_text(self, text, values=None):
        vals = values if values is not None else self._tool_placeholder_values()
        def repl(m):
            token = m.group(1).lower()
            return str(vals.get(token, m.group(0)))
        return TOOL_PLACEHOLDER_RE.sub(repl, str(text or ""))
    def _expand_tool_command(self, template, file_path=None):
        return self._expand_tool_text(template, self._tool_placeholder_values(file_path))
    def _command_uses_file(self, template):
        toks = {m.group(1).lower() for m in TOOL_PLACEHOLDER_RE.finditer(template or "")}
        return bool(toks & {"file", "file_name", "name", "file_stem", "stem", "file_ext", "line", "col"})
    def _resolve_tool_cwd(self, cwd_text, values=None, title="Run Command"):
        vals = values if values is not None else self._tool_placeholder_values()
        raw = self._expand_tool_text(cwd_text, vals).strip()
        if not raw:
            return vals.get("file_dir") or os.getcwd()
        raw = raw.strip('"').strip("'")
        expanded = os.path.expandvars(os.path.expanduser(raw))
        if os.path.isdir(expanded):
            return os.path.abspath(expanded)
        ModernMessageBox(self.root, title, f"Working directory not found:\n{expanded}", dark=self.dark_on)
        return None
    def _run_command_with_output(self, command, base_dir=None, parse_diagnostics=True,
                                 success_label="Completed successfully", fail_label="Command failed"):
        try:
            ret_code, stdout, stderr = self._run_capture_command(command, cwd=base_dir)
        except Exception as e:
            self._show_output_text(f"{fail_label}:\n{e}")
            return False
        full_output = (stdout + "\n" + stderr).strip()
        rows = []
        if parse_diagnostics and base_dir and full_output:
            rows = self._parse_compiler_rows(full_output, base_dir)
        diag_rows = [r for r in rows if r.get("jump")]
        if parse_diagnostics and diag_rows:
            if ret_code == 0:
                rows.insert(0, self._output_row(success_label, "diag_success"))
            else:
                rows.insert(0, self._output_row(
                    f"{fail_label} (exit code {ret_code})", "diag_error"
                ))
            self._update_diagnostics_from_rows(rows)
            self._show_output_list(rows)
            return ret_code == 0
        if full_output:
            if ret_code != 0 and "exit code" not in full_output.lower():
                full_output = f"{full_output}\n\nExit code: {ret_code}"
            self._show_output_text(full_output)
            return ret_code == 0
        if ret_code == 0:
            self._show_output_list([self._output_row(success_label, "diag_success")])
        else:
            self._show_output_list([self._output_row(f"{fail_label} (exit code {ret_code})", "diag_error")])
        return ret_code == 0
    def run_external_tool(self, tool, event=None):
        if not isinstance(tool, dict):
            return False
        template = str(tool.get("command", "") or "").strip()
        if not template:
            ModernMessageBox(self.root, "External Tool", "Command is empty.", dark=self.dark_on)
            return False
        if self._command_uses_file(template) and not self.filename:
            ModernMessageBox(self.root, "External Tool", "Save the current file first to use file placeholders.", dark=self.dark_on)
            return False
        if tool.get("save_before_run", True) and self.filename and self.modified:
            if not self.save_file():
                return False
        values = self._tool_placeholder_values(self.filename)
        expanded = self._expand_tool_text(template, values).strip()
        if not expanded:
            ModernMessageBox(self.root, "External Tool", "Command is empty.", dark=self.dark_on)
            return False
        workdir = self._resolve_tool_cwd(str(tool.get("cwd", "") or ""), values, title="External Tool")
        if workdir is None:
            return False
        return self._run_command_with_output(
            expanded, base_dir=workdir,
            parse_diagnostics=bool(tool.get("parse_diagnostics", True)),
            success_label="Completed successfully",
            fail_label="Command failed",
        )
    def show_run_command_dialog(self, event=None):
        dlg = tk.Toplevel(self.root)
        dlg.title("Run Command")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.result = None
        dlg.cwd = ""
        dlg.save_before = False
        c = DARK if self.dark_on else LIGHT
        dlg.configure(bg=c["bg"])
        tk.Label(dlg, text="Command:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=18, pady=(14, 6), anchor="w")
        cmd_var = tk.StringVar(value=getattr(self, "last_run_command", "") or "")
        entry = tk.Entry(dlg, textvariable=cmd_var, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                         relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                         highlightcolor=c["active_bg"], font=("Consolas", 9), width=72)
        entry.pack(padx=18, pady=4, fill="x")
        tk.Label(dlg, text="Working directory:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9)).pack(padx=18, pady=(6, 4), anchor="w")
        cwd_var = tk.StringVar(value=getattr(self, "last_run_command_cwd", "") or "")
        cwd_entry = tk.Entry(dlg, textvariable=cwd_var, bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                             relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
                             highlightcolor=c["active_bg"], font=("Consolas", 9), width=72)
        cwd_entry.pack(padx=18, pady=4, fill="x")
        tk.Label(dlg, text=TOOL_PLACEHOLDER_HINT, bg=c["bg"], fg=c["line_num_fg"], font=("Segoe UI", 8),
                 anchor="w", justify="left").pack(padx=18, pady=(4, 8), fill="x")
        save_var = tk.BooleanVar(value=True)
        ModernCheckbox(dlg, "Save current file before running", save_var, dark=self.dark_on).pack(anchor="w", padx=18, pady=(0, 10))
        frm = tk.Frame(dlg, bg=c["bg"])
        frm.pack(pady=(8, 15), padx=18, fill="x")
        frm.grid_columnconfigure(0, weight=1)
        frm.grid_columnconfigure(1, weight=1)
        def get_c(): return DARK if self.dark_on else LIGHT
        def ok():
            cmd = cmd_var.get().strip()
            if not cmd:
                ModernMessageBox(dlg, "Run Command", "Please enter a command.", dark=self.dark_on)
                try: dlg.grab_set()
                except tk.TclError: pass
                return
            if self._command_uses_file(cmd) and not self.filename:
                ModernMessageBox(dlg, "Run Command", "Save the current file first to use file placeholders.", dark=self.dark_on)
                try: dlg.grab_set()
                except tk.TclError: pass
                return
            dlg.result = cmd
            dlg.cwd = cwd_var.get().strip()
            dlg.save_before = bool(save_var.get())
            dlg.destroy()
        def cancel():
            dlg.result = None
            dlg.destroy()
        btn_run, _ = create_flat_button(frm, "Run", ok, get_c)
        btn_run.grid(row=0, column=0, sticky="ew", padx=4)
        btn_cancel, _ = create_flat_button(frm, "Cancel", cancel, get_c)
        btn_cancel.grid(row=0, column=1, sticky="ew", padx=4)
        dlg.bind("<Return>", lambda e: ok())
        dlg.bind("<Escape>", lambda e: cancel())
        dlg.update_idletasks()
        w = max(700, dlg.winfo_reqwidth())
        h = dlg.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        entry.focus_set()
        entry.select_range(0, tk.END)
        dlg.wait_window()
        if not dlg.result:
            return "break"
        self.last_run_command = dlg.result
        self.last_run_command_cwd = dlg.cwd
        self.cfg["last_run_command"] = self.last_run_command
        self.cfg["last_run_command_cwd"] = self.last_run_command_cwd
        self._dump_and_save_cfg()
        if dlg.save_before and self.filename and self.modified:
            if not self.save_file():
                return "break"
        values = self._tool_placeholder_values(self.filename)
        expanded = self._expand_tool_text(self.last_run_command, values).strip()
        workdir = self._resolve_tool_cwd(self.last_run_command_cwd, values, title="Run Command")
        if workdir is None:
            return "break"
        self._run_command_with_output(expanded, base_dir=workdir, parse_diagnostics=True,
                                      success_label="Completed successfully", fail_label="Command failed")
        return "break"
    def show_custom_tools_manager(self, event=None):
        owned_ids = set()
        pm = getattr(self, "plugin_manager", None)
        if pm is not None:
            try:
                owned_ids = {id(t) for t in pm.owned_external_tools()}
            except Exception:
                owned_ids = set()
        tools = [t if id(t) in owned_ids else dict(t)
                 for t in getattr(self, "external_tools", [])]
        c = DARK if self.dark_on else LIGHT
        dlg = tk.Toplevel(self.root)
        dlg.title("External Tools")
        dlg.transient(self.root)
        dlg.resizable(True, True)
        dlg.minsize(520, 300)
        dlg.configure(bg=c["bg"])
        dlg.result = None
        list_frame = tk.Frame(dlg, bg=c["bg"])
        list_frame.pack(padx=15, pady=(14, 4), fill="both", expand=True)
        lb = tk.Listbox(
            list_frame, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            font=("Consolas", 9), activestyle="none", height=10,
            relief="flat", highlightthickness=1, highlightbackground=c["entry_border"],
        )
        sb = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=lb.yview)
        sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        sb.pack(side="right", fill="y")
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True)
        def populate(select_idx=None):
            lb.delete(0, tk.END)
            if not tools:
                lb.insert(tk.END, "(No external tools)")
                lb.itemconfig(0, foreground=c["line_num_fg"])
                return
            for t in tools:
                command = str(t.get("command", "") or "").replace("\t", " ")
                if len(command) > 90:
                    command = command[:87] + "..."
                lb.insert(tk.END, f"{t.get('name', '')}    {command}")
            if select_idx is not None and 0 <= select_idx < len(tools):
                lb.selection_set(select_idx)
                lb.activate(select_idx)
                lb.see(select_idx)
                lb.focus_set()
        def save_tools():
            self.external_tools = [t if id(t) in owned_ids else dict(t) for t in tools]
            self.cfg["external_tools"] = self.external_tools
            self._dump_and_save_cfg()
        def selected_index():
            sel = lb.curselection()
            if not sel or not tools:
                return None
            idx = sel[0]
            if not (0 <= idx < len(tools)):
                return None
            return idx
        def run_tool():
            idx = selected_index()
            if idx is None:
                return
            dlg.result = ("run", dict(tools[idx]))
            dlg.destroy()
        def add_tool():
            edit = ToolEditDialog(dlg, dark=self.dark_on)
            try: dlg.grab_set()
            except tk.TclError: pass
            if edit.result:
                tools.append(edit.result)
                save_tools()
                populate(len(tools) - 1)
        def edit_tool():
            idx = selected_index()
            if idx is None:
                return
            edit = ToolEditDialog(dlg, dark=self.dark_on, tool=tools[idx])
            try: dlg.grab_set()
            except tk.TclError: pass
            if edit.result:
                tools[idx] = edit.result
                save_tools()
                populate(idx)
        def delete_tool():
            idx = selected_index()
            if idx is None:
                return
            name = tools[idx].get("name", "")
            box = ModernMessageBox(dlg, "Delete Tool", f"Delete external tool \"{name}\"?", buttons=("Yes", "No"), dark=self.dark_on)
            try: dlg.grab_set()
            except tk.TclError: pass
            if box.result != "Yes":
                return
            tools.pop(idx)
            save_tools()
            populate(min(idx, len(tools) - 1) if tools else None)
        populate(0 if tools else None)
        lb.bind("<Double-Button-1>", lambda e: run_tool())
        lb.bind("<Return>", lambda e: run_tool())
        lb.bind("<Delete>", lambda e: delete_tool())
        btns = tk.Frame(dlg, bg=c["bg"])
        btns.pack(padx=15, pady=(8, 15), fill="x")
        for i in range(5):
            btns.grid_columnconfigure(i, weight=1)
        def get_c(): return DARK if self.dark_on else LIGHT
        btn_run, _ = create_flat_button(btns, "Run", run_tool, get_c)
        btn_run.grid(row=0, column=0, sticky="ew", padx=3)
        btn_add, _ = create_flat_button(btns, "Add...", add_tool, get_c)
        btn_add.grid(row=0, column=1, sticky="ew", padx=3)
        btn_edit, _ = create_flat_button(btns, "Edit...", edit_tool, get_c)
        btn_edit.grid(row=0, column=2, sticky="ew", padx=3)
        btn_del, _ = create_flat_button(btns, "Remove", delete_tool, get_c)
        btn_del.grid(row=0, column=3, sticky="ew", padx=3)
        btn_close, _ = create_flat_button(btns, "Close", dlg.destroy, get_c)
        btn_close.grid(row=0, column=4, sticky="ew", padx=3)
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.update_idletasks()
        w = max(700, dlg.winfo_reqwidth())
        h = max(340, dlg.winfo_height())
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        dlg.geometry(f"{w}x{h}+{max(x,0)}+{max(y,0)}")
        set_win_title_theme(dlg, self.dark_on)
        dlg.grab_set()
        lb.focus_set()
        dlg.wait_window()
        if dlg.result and dlg.result[0] == "run":
            self.run_external_tool(dlg.result[1])
        return "break"
    def unlock_editing(self):
        dlg = ModernMessageBox(self.root, APP_NAME, "File is large, enable editing may use lots of memory.\nContinue?", buttons=("Yes", "No"), dark=self.dark_on)
        if dlg.result == "Yes":
            self._set_read_only(False)
            self.text.edit_reset()
            self.text.edit_modified(False)
            try:
                idx_unlock = self.notebook.index(self.notebook.select())
                if 0 <= idx_unlock < len(self.tabs):
                    self.tabs[idx_unlock]["clean_text"] = self.text.get("1.0", "end-1c")
            except Exception:
                pass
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
            "_current_language", "_forced_lexer_name", "read_only_mode",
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
            self.read_only_mode = bool(tab.get("read_only", False))
            self.modified_lines = tab.get("modified_lines", set())
            self._cached_total_chars = tab.get("cached_total_chars", 0)
            fn()
        finally:
            for a, v in saved.items():
                setattr(self, a, v)

    def _highlight_all_visible_panes(self, only_tabs=None):
        self._cancel_staged_highlight(clear_states=True)
        orig_pane = getattr(self, "_active_pane", None)
        orig_tab = None
        try:
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                orig_tab = self.tabs[idx]
        except Exception:
            orig_tab = None
        only_ids = None if only_tabs is None else {id(t) for t in only_tabs}
        staged_specs = []
        for pane, tab in self._pane_visible_tabs():
            if only_ids is not None and id(tab) not in only_ids:
                continue
            txt = tab.get("text")
            if txt is None or not self.syntax_enabled:
                self._run_pane_highlight_sync(pane, tab, orig_pane, orig_tab)
                continue
            try:
                if not txt.winfo_exists():
                    continue
            except Exception:
                continue
            chars = self._text_char_count(txt)
            if chars <= 0:
                self._run_pane_highlight_sync(pane, tab, orig_pane, orig_tab)
            elif chars > STAGED_HIGHLIGHT_THRESHOLD:
                staged_specs.append((pane, tab))
            else:
                self._run_pane_highlight_sync(pane, tab, orig_pane, orig_tab)
        if staged_specs:
            self._start_staged_highlight(staged_specs)
        try:
            self._update_status()
        except Exception:
            pass
        self._refresh_visible_gutters()

    def _run_pane_highlight_sync(self, pane, tab, orig_pane, orig_tab):
        if pane is orig_pane and tab is orig_tab:
            self._highlight_code()
        else:
            self._run_in_tab_context(pane, tab, self._highlight_code)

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

    def _pane_tab_for_widget(self, widget):
        if widget is None:
            return None, None
        for p in getattr(self, "_panes", []):
            for t in p.get("tabs", []):
                if widget is t.get("text") or widget is t.get("line_numbers"):
                    return p, t
        return None, None

    def _focus_active_editor(self):
        txt = getattr(self, "text", None)
        if txt is None:
            return
        try:
            if not txt.winfo_exists():
                return
            txt.focus_set()
        except Exception:
            pass

    def _activate_tab_sync(self, pane=None, tab=None, focus=True):
        if pane is None:
            pane = getattr(self, "_active_pane", None)
        if pane is None:
            return False
        tabs = pane.get("tabs", [])
        nb = pane.get("notebook")
        if nb is None or not tabs:
            return False
        idx = -1
        if tab is not None and tab in tabs:
            idx = tabs.index(tab)
        else:
            try:
                idx = nb.index(nb.select())
            except Exception:
                idx = -1
        if idx < 0 or idx >= len(tabs):
            return False
        target = tabs[idx]
        self._make_pane_active(pane)
        try:
            nb.select(target["frame"])
        except Exception:
            try:
                nb.select(idx)
            except Exception:
                return False
        self._on_tab_changed()
        if focus:
            self._focus_active_editor()
        return True

    def _ensure_widget_pane_active(self, widget, focus=False):
        pane, tab = self._pane_tab_for_widget(widget)
        if pane is None:
            return
        changed = False
        if pane is not self._active_pane:
            self._make_pane_active(pane)
            changed = True
        if tab is not None:
            try:
                idx = pane["tabs"].index(tab)
                nb = pane["notebook"]
                if nb.index(nb.select()) != idx:
                    nb.select(tab["frame"])
                    changed = True
            except Exception:
                pass
        if changed:
            self._on_tab_changed()
        elif tab is not None and getattr(self, "text", None) is not tab.get("text"):
            self._on_tab_changed()
        if focus:
            txt = tab.get("text") if tab is not None else self.text
            if txt is not None:
                try:
                    txt.focus_set()
                except Exception:
                    pass

    def _on_notebook_button_release(self, event=None):
        nb = event.widget if event is not None else None
        pane = self._pane_for_notebook(nb)
        if pane is None:
            return
        try:
            if pane is not self._active_pane:
                self._make_pane_active(pane)
            self._on_tab_changed()
            self._focus_active_editor()
        except Exception:
            pass

    def _bind_notebook_events(self, nb):
        nb.bind("<<NotebookTabChanged>>", lambda e, n=nb: self._on_notebook_tab_changed_event(n))
        nb.bind("<Motion>", self._on_tab_motion)
        nb.bind("<Leave>", self._on_tab_leave)
        nb.bind("<Button-1>", self._on_tab_click)
        nb.bind("<ButtonRelease-1>", self._on_notebook_button_release, add="+")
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
        self._focus_active_editor()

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
        tab["clean_text"] = content if not payload.get("modified") else None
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
                for cancel_fn in ("_cancel_whitespace_jobs", "_cancel_word_jobs",
                                  "_cancel_function_scan", "_cancel_bracket_match", "_cancel_ac_job",
                                  "_cancel_md_preview_scan"):
                    try:
                        getattr(a, cancel_fn)()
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
                pm = getattr(a, "plugin_manager", None)
                if pm is not None:
                    try:
                        pm.shutdown()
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
            self._cancel_whitespace_jobs(tab)
        except Exception:
            pass
        try:
            if tab.get("text") is not None:
                self._cancel_word_jobs(tab.get("text"))
            bj = getattr(self, "_bracket_job", None)
            if bj is not None and bj.get("widget") is tab.get("text"):
                self._cancel_bracket_match()
            fj = getattr(self, "_fn_scan_job", None)
            if fj is not None and fj.get("tab") is tab:
                self._cancel_function_scan()
        except Exception:
            pass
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
            tab["_split_mirror_source"] = src_tab
            tab["_split_mirror_snapshot"] = payload.get("content") or ""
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
        left_tabs = list(left_pane.get("tabs", []))
        self._make_pane_active(left_pane)
        appended_any = False
        skipped_source = None
        for rtab in right_tabs:
            payload = self._capture_tab_payload(rtab)
            if payload is None:
                continue
            src = rtab.get("_split_mirror_source")
            snap = rtab.get("_split_mirror_snapshot")
            if (src is not None and snap is not None and
                    payload.get("content", "") == snap and
                    src in left_tabs):
                if skipped_source is None:
                    skipped_source = src
                continue
            tab = self.add_new_tab()
            self._fill_tab_from_payload(tab, payload)
            try:
                self.notebook.select(tab["frame"])
            except tk.TclError:
                pass
            self._on_tab_changed()
            self._apply_tab_restore_state(tab, cursor=payload.get("cursor"), scroll=payload.get("scroll"))
            appended_any = True
        self._teardown_right_pane()
        if not self.tabs:
            self.add_new_tab()
        else:
            try:
                if appended_any:
                    sel = len(self.tabs) - 1
                elif skipped_source is not None and skipped_source in self.tabs:
                    sel = self.tabs.index(skipped_source)
                else:
                    sel = 0
                self.notebook.select(sel)
            except Exception:
                pass
            self._on_tab_changed()
            self._focus_active_editor()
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
                    try:
                        content = txt.get("1.0", "end-1c")
                    except tk.TclError:
                        content = ""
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
        pane_now = self._pane_for_notebook(self.notebook)
        tab_data = {
            "frame": frame, "text": text, "line_numbers": line_numbers,
            "vbar": vbar, "hbar": hbar, "filename": None, "modified": False,
            "encoding": "utf-8", "encoding_display": "UTF-8", "line_ending": "LF",
            "current_language": "", "forced_lexer_name": None,
            "read_only": False, "modified_lines": set(), "cached_total_chars": 0,
            "line_states": [], "fold_starts": {}, "folded_starts": set(),
            "folded_marks": [],
            "bookmarks": [], "clean_text": "",
        }
        self.tabs.append(tab_data)
        self._bind_text_events(text)
        self.notebook.select(frame)
        self._on_tab_changed()
        self._focus_active_editor()

        if filename:
            self._do_open(filename, tab_data)
            if pane_now is not None and tab_data in pane_now.get("tabs", []):
                try:
                    sel_idx = pane_now["notebook"].index(pane_now["notebook"].select())
                except Exception:
                    sel_idx = -1
                if sel_idx == pane_now["tabs"].index(tab_data):
                    if pane_now is self._active_pane:
                        self._on_tab_changed()
                    self._focus_active_editor()
        self.apply_theme()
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
        loading_async = bool(tab.get("_loading_async"))
        if not loading_async:
            self._apply_diagnostic_tags(tab)
            self._update_line_numbers()
            self._apply_bookmark_tags(tab)
            self._update_caret_line()
        self._sync_scrollbars()
        if not loading_async:
            self._highlight_code()
            self._cancel_whitespace_jobs(None)
            self._apply_whitespace_to_tab(tab)
        if self.find_dialog and self.find_dialog.winfo_exists():
            if self.read_only_mode:
                try:
                    self.find_dialog.destroy()
                except Exception:
                    pass
                self.find_dialog = None
            else:
                self.find_dialog.text = self.text
                self.find_dialog._rebuild_match_list()
        try:
            self._sync_other_pane_scroll(self._active_pane)
        except Exception:
            pass
        self._sync_language_dependent_panels()
        self._focus_active_editor()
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
        text.bind("<Button-1>", lambda e, t=text: self._ensure_widget_pane_active(t, focus=True), add="+")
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
        pm = getattr(self, "plugin_manager", None)
        if pm is not None:
            try:
                pm.bind_shortcuts_to_widget(text)
            except Exception:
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

        self.output_diag_controls = tk.Frame(self.output_header)
        self.output_error_count_label = tk.Label(
            self.output_diag_controls, text="Errors: 0", font=("Segoe UI", 9), padx=4)
        self.output_error_count_label.pack(side="left")
        self.output_warning_count_label = tk.Label(
            self.output_diag_controls, text="Warnings: 0", font=("Segoe UI", 9), padx=4)
        self.output_warning_count_label.pack(side="left")
        self.output_filter_label = tk.Label(
            self.output_diag_controls, text="Filter:", font=("Segoe UI", 9), padx=2)
        self.output_filter_label.pack(side="left", padx=(8, 2))
        self.output_filter_buttons = {}
        for _mode, _label in (("all", "All"), ("error", "Errors"), ("warning", "Warnings")):
            btn = self._make_output_button(
                self.output_diag_controls, _label,
                lambda m=_mode: self.set_output_filter(m))
            btn.pack(side="left", padx=1)
            self.output_filter_buttons[_mode] = btn

        self.output_run_controls = tk.Frame(self.output_header)
        self.output_run_status = tk.Label(
            self.output_run_controls, text="", font=("Segoe UI", 9), anchor="w")
        self.output_run_status.pack(side="left", padx=(2, 10))
        self.output_timeout_label = tk.Label(
            self.output_run_controls, text="Timeout:", font=("Segoe UI", 9))
        self.output_timeout_label.pack(side="left", padx=(0, 4))
        self.output_timeout_var = tk.StringVar(
            value=self._format_timeout_seconds(self.run_timeout_sec))
        self.output_timeout_entry = tk.Entry(
            self.output_run_controls, textvariable=self.output_timeout_var, width=5,
            font=("Segoe UI", 9), relief="flat", highlightthickness=1, justify="center")
        self.output_timeout_entry.pack(side="left")
        self.output_timeout_entry.bind("<Return>", lambda e: self._commit_output_timeout())
        self.output_timeout_entry.bind("<FocusOut>", lambda e: self._commit_output_timeout())
        self.output_timeout_suffix = tk.Label(
            self.output_run_controls, text="s", font=("Segoe UI", 9))
        self.output_timeout_suffix.pack(side="left", padx=(3, 8))
        self.output_stop_btn = self._make_output_button(
            self.output_run_controls, "Stop", self._stop_running_program)
        self.output_stop_btn.pack(side="left", padx=(0, 8))

        self.output_text = tk.Text(self.output_frame, wrap="none", font=("Consolas", 9), relief="flat", borderwidth=0, highlightthickness=0, padx=10, pady=5)
        self.output_text.pack(fill="both", expand=True)
        self._diag_map = {}
        self._output_iid_tags = {}
        self._output_rows = []
        self.output_text.configure(state="disabled")
        self.output_tree_frame = tk.Frame(self.output_frame)
        self.output_tree = ttk.Treeview(
            self.output_tree_frame,
            columns=("line", "col", "file", "msg"),
            show="headings",
            selectmode="browse",
            style="Output.Treeview",
        )
        self.output_tree.heading("line", text="Line")
        self.output_tree.heading("col", text="Col")
        self.output_tree.heading("file", text="File")
        self.output_tree.heading("msg", text="Message")
        self.output_tree.column("line", width=58, minwidth=44, stretch=False, anchor="center")
        self.output_tree.column("col", width=58, minwidth=44, stretch=False, anchor="center")
        self.output_tree.column("file", width=280, minwidth=120, stretch=True, anchor="w")
        self.output_tree.column("msg", width=520, minwidth=180, stretch=True, anchor="w")
        self.output_tree_scroll = ModernScrollbar(
            self.output_tree_frame, orient=tk.VERTICAL, command=self.output_tree.yview
        )
        self.output_tree.configure(yscrollcommand=self.output_tree_scroll.set)
        self.output_tree_scroll.pack(side="right", fill="y")
        self.output_tree.pack(side="left", fill="both", expand=True)
        self.output_tree.bind("<ButtonRelease-1>", self._on_output_tree_click)
        self.output_tree.bind("<Return>", self._on_output_tree_activate)
        self.output_tree.bind("<Motion>", self._on_output_tree_motion)
        self.output_tree.bind("<Leave>", self._on_output_tree_leave)
        self.output_input_bar = tk.Frame(self.output_frame)
        self.output_input_label = tk.Label(
            self.output_input_bar, text="Input:", font=("Segoe UI", 9))
        self.output_input_label.pack(side="left", padx=(10, 6), pady=4)
        self.output_send_btn = self._make_output_button(
            self.output_input_bar, "Send", self._send_run_input)
        self.output_send_btn.pack(side="right", padx=(6, 10), pady=4)
        self.output_input_entry = tk.Entry(
            self.output_input_bar, font=("Consolas", 9), relief="flat", highlightthickness=1)
        self.output_input_entry.pack(side="left", fill="x", expand=True, pady=4)
        self.output_input_entry.bind("<Return>", self._send_run_input)
        self.output_input_entry.bind("<KP_Enter>", self._send_run_input)
        self.output_input_entry.configure(state="disabled")
        self._style_output_controls(c)
    def _hide_output(self):
        if getattr(self, "_run_proc", None) is not None:
            try:
                self._stop_running_program(silent=True)
            except Exception:
                pass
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
        for b in getattr(self, "_output_blanks", []):
            try:
                b.destroy()
            except Exception:
                pass
        self._output_blanks = []
        parents = [p["notebook"] for p in getattr(self, "_panes", []) if p.get("notebook") is not None]
        for extra in (getattr(self, "folder_panel", None),
                      getattr(self, "symbol_panel", None),
                      getattr(self, "function_panel", None)):
            if extra is None:
                continue
            try:
                if extra.winfo_manager():
                    parents.append(extra)
            except tk.TclError:
                pass
        parents.append(self.output_frame)
        for parent in parents:
            try:
                blank = tk.Frame(parent, bg=c["bg"], bd=0, highlightthickness=0)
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
    def _build_folder_panel(self):
        c = DARK if self.dark_on else LIGHT
        self.folder_splitter = Splitter(
            self.workspace_frame, orient="v", dark=self.dark_on,
            on_drag_start=self._on_folder_drag_start,
            on_drag=self._on_folder_drag,
            on_drag_end=self._on_folder_drag_end,
            bg=c["bg"]
        )
        self.folder_splitter.bind(
            "<Double-Button-1>", lambda e: self._reset_folder_panel_width()
        )
        self.folder_splitter.grid(row=0, column=1, sticky="ns")

        self.folder_panel = FolderPanel(
            self.workspace_frame,
            on_open_file=self._activate_existing_or_open,
            colors=c,
            hidden_dirs=IGNORED_DIRS,
            on_close=self.close_workspace_folder,
            width=self._folder_panel_width,
            core=self.core,
            dark=self.dark_on,
            get_open_paths=self._sidebar_get_open_paths,
            on_path_renamed=self._sidebar_path_renamed,
            on_path_deleted=self._sidebar_path_deleted
        )
        self.folder_panel.grid(row=0, column=0, sticky="nsew", padx=(8, 0))
        self.folder_panel.configure(width=self._folder_panel_width)

        if not self.folder_panel_visible:
            self.folder_splitter.grid_remove()
            self.folder_panel.grid_remove()

    def _apply_folder_panel_theme(self, c=None):
        if c is None:
            c = DARK if self.dark_on else LIGHT
        if getattr(self, "folder_splitter", None) is not None:
            try:
                self.folder_splitter.update_theme(self.dark_on, c["bg"])
            except tk.TclError:
                pass
        if getattr(self, "folder_panel", None) is not None:
            try:
                self.folder_panel.dark = self.dark_on
                self.folder_panel.apply_theme(c)
            except tk.TclError:
                pass

    def _sidebar_all_open_filenames(self):
        out = []
        panes = getattr(self, "_panes", None)
        if panes:
            for pane in panes:
                for tab in pane.get("tabs", []):
                    fn = tab.get("filename")
                    if fn:
                        out.append(fn)
        else:
            for tab in getattr(self, "tabs", []) or []:
                fn = tab.get("filename")
                if fn:
                    out.append(fn)
        return out

    def _sidebar_path_matches(self, path, base, is_dir):
        if not path or not base:
            return False
        try:
            p = os.path.normcase(os.path.abspath(path))
            b = os.path.normcase(os.path.abspath(base))
        except Exception:
            return False
        if is_dir:
            if not b.endswith(os.sep):
                b += os.sep
            return p.startswith(b)
        return p == b

    def _sidebar_get_open_paths(self, path, is_dir):
        out = []
        seen = set()
        for fn in self._sidebar_all_open_filenames():
            if self._sidebar_path_matches(fn, path, is_dir):
                key = self._file_key(fn)
                if key not in seen:
                    seen.add(key)
                    out.append(fn)
        return out

    def _sidebar_rebase_path(self, fn, old_path, new_path, is_dir):
        if not fn or not old_path or not new_path:
            return fn
        try:
            fn_abs = os.path.abspath(fn)
            old_abs = os.path.abspath(old_path)
            fn_norm = os.path.normcase(fn_abs)
            old_norm = os.path.normcase(old_abs)
        except Exception:
            return fn
        if not is_dir:
            if fn_norm == old_norm:
                return new_path
            return fn
        if fn_norm == old_norm:
            return new_path
        prefix = old_norm if old_norm.endswith(os.sep) else old_norm + os.sep
        if fn_norm.startswith(prefix):
            rel = os.path.relpath(fn_abs, old_abs)
            return os.path.join(new_path, rel)
        return fn

    def _sidebar_path_renamed(self, old_path, new_path, is_dir):
        if not old_path or not new_path:
            return
        renamed_keys = {}
        affected_tabs = []
        changed_recent = False
        recent = self._get_recent_files()
        for pane in getattr(self, "_panes", []) or []:
            tabs = pane.get("tabs", [])
            for idx, tab in enumerate(list(tabs)):
                fn = tab.get("filename")
                if not fn:
                    continue
                if is_dir:
                    matched = self._sidebar_path_matches(fn, old_path, True)
                else:
                    matched = self._file_key(fn) == self._file_key(old_path)
                if not matched:
                    continue
                old_key = self._file_key(fn)
                new_fn = self._sidebar_rebase_path(fn, old_path, new_path, is_dir)
                if not new_fn or new_fn == fn:
                    continue
                forced = _normalize_forced_lexer(tab.get("forced_lexer_name"))
                old_lang = self.core.get_language_name(fn or "", forced) or ""
                new_lang = self.core.get_language_name(new_fn or "", forced) or ""
                tab["filename"] = new_fn
                if old_lang != new_lang:
                    tab["line_states"] = []
                    tab["fold_starts"] = {}
                    tab["folded_starts"].clear()
                    tab["current_language"] = ""
                    tab["_edit_seq"] = tab.get("_edit_seq", 0) + 1
                    affected_tabs.append(tab)
                elif new_lang:
                    tab["current_language"] = new_lang
                renamed_keys[old_key] = new_fn
                self._update_tab_label(idx, pane=pane)
                if self._file_key(self.filename or "") == old_key:
                    self.filename = new_fn
        for old_key, new_fn in renamed_keys.items():
            if hasattr(self, "_file_sigs"):
                self._file_sigs.pop(old_key, None)
                self._remember_current_file_signature(new_fn)
            for i, rp in enumerate(recent):
                if self._file_key(rp) == old_key:
                    recent[i] = new_fn
                    changed_recent = True
        if changed_recent:
            self.cfg["recent_files"] = recent[:20]
        if renamed_keys:
            self._update_title()
            self._update_status()
        if affected_tabs:
            if any(tab in affected_tabs for _pane, tab in self._pane_visible_tabs()):
                self._highlight_all_visible_panes(only_tabs=affected_tabs)
            if self._current_tab_data() in affected_tabs:
                self._sync_language_dependent_panels()
        if changed_recent:
            self._dump_and_save_cfg()

    def _sidebar_path_deleted(self, path, is_dir):
        if not path:
            return
        while True:
            found = None
            for pane in list(getattr(self, "_panes", []) or []):
                for tab in list(pane.get("tabs", [])):
                    fn = tab.get("filename")
                    if not fn:
                        continue
                    if is_dir:
                        matched = self._sidebar_path_matches(fn, path, True)
                    else:
                        matched = self._file_key(fn) == self._file_key(path)
                    if matched:
                        found = (pane, tab)
                        break
                if found is not None:
                    break
            if found is None:
                break
            pane, tab = found
            tabs = pane.get("tabs", [])
            if tab not in tabs:
                continue
            idx = tabs.index(tab)
            is_right = len(self._panes) > 1 and pane is not self._panes[0]
            self._make_pane_active(pane)
            self._remove_tab_at(pane, idx, ensure_nonempty=not is_right)
            if len(self._panes) == 1 and self.tabs:
                try:
                    sel = min(idx, len(self.tabs) - 1)
                    self.notebook.select(sel)
                except Exception:
                    pass
        if self.tabs:
            try:
                self._on_tab_changed()
            except Exception:
                pass
        old_path_key = self._file_key(path)
        if not is_dir and hasattr(self, "_file_sigs"):
            self._file_sigs.pop(old_path_key, None)
        if is_dir and hasattr(self, "_file_sigs"):
            for key in list(self._file_sigs):
                if self._sidebar_path_matches(key, path, True):
                    self._file_sigs.pop(key, None)
        recent = self._get_recent_files()
        kept = []
        changed = False
        for rp in recent:
            if is_dir:
                matched = self._sidebar_path_matches(rp, path, True)
            else:
                matched = self._file_key(rp) == old_path_key
            if matched:
                changed = True
            else:
                kept.append(rp)
        if changed:
            self.cfg["recent_files"] = kept
            try:
                self._dump_and_save_cfg()
            except Exception:
                pass

    def _refresh_after_sidebar_layout(self):
        if not getattr(self, "tabs", None):
            return
        try:
            self._update_line_numbers()
        except Exception:
            pass

    def _show_folder_panel_widgets(self):
        try:
            if not self.folder_splitter.winfo_manager():
                self.folder_splitter.grid()
            if not self.folder_panel.winfo_manager():
                self.folder_panel.grid()
            self.folder_panel.configure(width=self._folder_panel_width)
        except tk.TclError:
            pass

    def _hide_folder_panel_widgets(self):
        try:
            self.folder_splitter.grid_remove()
            self.folder_panel.grid_remove()
        except tk.TclError:
            pass

    def open_workspace_folder(self, event=None, folder=None, persist=True, show=True):
        if folder is None:
            folder = filedialog.askdirectory(title="Open Folder", parent=self.root)
        if not folder:
            return "break"

        folder = os.path.abspath(folder)
        if not os.path.isdir(folder):
            ModernMessageBox(
                self.root, "Open Folder",
                f"Folder no longer exists:\n{folder}", dark=self.dark_on
            )
            return "break"

        self.workspace_folder = folder
        self.folder_panel.set_folder(folder)

        if show:
            self.folder_panel_visible = True
            self._show_folder_panel_widgets()
            try:
                self.root.after_idle(self._refresh_after_sidebar_layout)
            except tk.TclError:
                pass
        self.cfg["workspace_folder"] = folder
        self.cfg["folder_panel_visible"] = self.folder_panel_visible
        if persist:
            self._dump_and_save_cfg()

        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"

    def close_workspace_folder(self, event=None):
        self.workspace_folder = ""
        self.folder_panel.set_folder(None)
        self.folder_panel_visible = False
        self._hide_folder_panel_widgets()
        self.cfg["workspace_folder"] = ""
        self.cfg["folder_panel_visible"] = False
        self._dump_and_save_cfg()
        try:
            self.root.after_idle(self._refresh_after_sidebar_layout)
        except tk.TclError:
            pass
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"

    def toggle_folder_panel(self, event=None):
        visible = not getattr(self, "folder_panel_visible", False)
        self.folder_panel_visible = visible
        if visible:
            self._show_folder_panel_widgets()
        else:
            self._hide_folder_panel_widgets()

        self.cfg["folder_panel_visible"] = visible
        self._dump_and_save_cfg()
        try:
            self.root.after_idle(self._refresh_after_sidebar_layout)
        except tk.TclError:
            pass
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"

    def _restore_workspace_folder(self):
        folder = self.cfg.get("workspace_folder", "")
        if folder and os.path.isdir(folder):
            self.workspace_folder = os.path.abspath(folder)
            self.folder_panel.set_folder(self.workspace_folder)
        else:
            self.workspace_folder = ""
            self.cfg["workspace_folder"] = ""
            self.folder_panel.set_folder(None)

    def _on_folder_drag_start(self, event):
        self._folder_drag_start_x = event.x_root
        try:
            self._folder_drag_start_w = (
                self.folder_panel.winfo_width() or self._folder_panel_width
            )
        except tk.TclError:
            self._folder_drag_start_w = self._folder_panel_width
        c = DARK if self.dark_on else LIGHT
        self._folder_drag_blanks = []
        parents = [p["notebook"] for p in getattr(self, "_panes", []) if p.get("notebook") is not None]
        for extra in (getattr(self, "folder_panel", None),
                      getattr(self, "symbol_panel", None),
                      getattr(self, "function_panel", None)):
            if extra is not None:
                parents.append(extra)
        for parent in parents:
            try:
                blank = tk.Frame(parent, bg=c["bg"], bd=0, highlightthickness=0)
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._folder_drag_blanks.append(blank)
            except tk.TclError:
                pass

    def _on_folder_drag(self, event):
        dx = event.x_root - self._folder_drag_start_x
        new_w = self._folder_drag_start_w + dx
        try:
            ws_w = self.workspace_frame.winfo_width()
        except tk.TclError:
            ws_w = 920
        max_w = max(180, min(420, ws_w - 320))
        new_w = max(180, min(max_w, int(new_w)))
        if new_w != self._folder_panel_width:
            self._folder_panel_width = new_w
            try:
                self.folder_panel.configure(width=new_w)
            except tk.TclError:
                pass

    def _on_folder_drag_end(self, event):
        for b in getattr(self, "_folder_drag_blanks", []):
            try:
                b.destroy()
            except Exception:
                pass
        self._folder_drag_blanks = []
        try:
            w = self.folder_panel.winfo_width()
            if w > 1:
                self._folder_panel_width = int(w)
        except tk.TclError:
            pass
        self.cfg["folder_panel_width"] = self._folder_panel_width
        self._dump_and_save_cfg()
        try:
            self.workspace_frame.update_idletasks()
            self._refresh_after_sidebar_layout()
        except tk.TclError:
            pass
        self._ac_close()

    def _reset_folder_panel_width(self):
        self._folder_panel_width = 240
        try:
            self.folder_panel.configure(width=240)
            self.workspace_frame.update_idletasks()
            self._refresh_after_sidebar_layout()
        except tk.TclError:
            pass
        self.cfg["folder_panel_width"] = 240
        self._dump_and_save_cfg()
        return "break"

    def _build_function_panel(self):
        c = DARK if self.dark_on else LIGHT
        self.fn_splitter = Splitter(self.workspace_frame, orient="v", dark=self.dark_on,
                                    on_drag_start=self._on_fn_drag_start,
                                    on_drag=self._on_fn_drag,
                                    on_drag_end=self._on_fn_drag_end, bg=c["bg"])
        self.fn_splitter.bind("<Double-Button-1>", lambda e: self._reset_function_panel_width())
        self.fn_splitter.grid(row=0, column=5, sticky="ns")
        self.function_panel = tk.Frame(self.workspace_frame, bg=c["bg"], width=self._function_panel_width)
        self.function_panel.grid(row=0, column=6, sticky="nsew")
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
        try:
            self._cancel_function_scan()
        except Exception:
            pass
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
    def _cancel_function_scan(self):
        self._fn_scan_token = getattr(self, "_fn_scan_token", 0) + 1
        job = getattr(self, "_fn_scan_job", None)
        self._fn_scan_job = None
        if not job:
            return
        job["cancelled"] = True
        for key in ("after_id", "poll_id"):
            aid = job.get(key)
            if aid is not None:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
                job[key] = None

    def _display_function_list(self, symbols, tab, empty_msg, prev_top, same_tab):
        if getattr(self, "fn_listbox", None) is None:
            return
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

    def _show_function_scanning(self):
        lb = getattr(self, "fn_listbox", None)
        if lb is None:
            return
        c = DARK if self.dark_on else LIGHT
        try:
            lb.delete(0, tk.END)
            lb.insert(tk.END, "  Scanning...")
            lb.itemconfigure(0, foreground=c["status_fg"])
            lb.selection_clear(0, tk.END)
        except tk.TclError:
            pass
        self._fn_symbols = []

    def _start_function_scan(self, tab, txt, total_lines, total_chars, filename, forced, prev_top, same_tab):
        self._cancel_function_scan()
        token = getattr(self, "_fn_scan_token", 0)
        job = {
            "tab": tab, "widget": txt, "total_lines": total_lines,
            "edit_seq": tab.get("_edit_seq", 0), "filename": filename,
            "forced": forced, "parts": [], "next_idx": "1.0",
            "phase": "read", "prev_top": prev_top, "same_tab": same_tab,
            "after_id": None, "poll_id": None, "cancelled": False,
            "thread": None, "queue": None,
        }
        self._fn_scan_job = job
        self._show_function_scanning()
        self._schedule_function_read_step(job, token)

    def _schedule_function_read_step(self, job, token):
        try:
            job["after_id"] = self.root.after(1, lambda: self._function_read_step(job, token))
        except tk.TclError:
            self._cancel_function_scan()

    def _function_scan_job_alive(self, job):
        if job.get("cancelled") or job is not getattr(self, "_fn_scan_job", None):
            return False
        if not getattr(self, "_app_running", True):
            return False
        if not getattr(self, "function_panel_visible", False):
            return False
        if getattr(self, "_function_panel_suspended", False):
            return False
        if getattr(self, "fn_listbox", None) is None:
            return False
        tab = job["tab"]
        txt = job["widget"]
        try:
            if not self.root.winfo_exists() or not txt.winfo_exists() or tab not in self._all_tabs():
                return False
            total_lines_now = int(txt.index("end-1c").split(".")[0])
        except Exception:
            return False
        if tab.get("_edit_seq", 0) != job["edit_seq"] or total_lines_now != job["total_lines"]:
            return False
        return True

    def _function_read_step(self, job, token):
        if token != getattr(self, "_fn_scan_token", 0):
            return
        if job is not getattr(self, "_fn_scan_job", None) or job.get("cancelled"):
            return
        job["after_id"] = None
        if not self._function_scan_job_alive(job):
            self._cancel_function_scan()
            return
        txt = job["widget"]
        chunk_chars = 98304
        start_idx = job["next_idx"]
        t0 = time.perf_counter()
        try:
            end_raw = f"{start_idx}+{chunk_chars}c"
            next_idx = txt.index(end_raw)
            chunk_text = txt.get(start_idx, end_raw)
        except Exception:
            self._cancel_function_scan()
            return
        if chunk_text:
            job["parts"].append(chunk_text)
            job["next_idx"] = next_idx
        dt = time.perf_counter() - t0
        if chunk_text and len(chunk_text) >= chunk_chars and dt < 0.05:
            self._schedule_function_read_step(job, token)
            return
        if chunk_text and len(chunk_text) >= chunk_chars:
            job["after_id"] = None
            try:
                job["after_id"] = self.root.after(12, lambda: self._function_read_step(job, token))
            except tk.TclError:
                self._cancel_function_scan()
            return
        self._finish_function_read(job, token)

    def _finish_function_read(self, job, token):
        if token != getattr(self, "_fn_scan_token", 0):
            return
        if job is not getattr(self, "_fn_scan_job", None) or job.get("cancelled"):
            return
        try:
            content = "".join(job.get("parts") or [])
        except Exception:
            content = ""
        job["parts"] = []
        job["phase"] = "scan"
        q = queue.Queue()
        job["queue"] = q
        filename = job.get("filename") or ""
        forced = job.get("forced") or ""

        def worker():
            try:
                symbols = self.core.scan_symbols(content, filename, forced)
            except Exception:
                symbols = []
            q.put(symbols)

        th = threading.Thread(target=worker, daemon=True)
        job["thread"] = th
        th.start()
        try:
            job["poll_id"] = self.root.after(15, lambda: self._poll_function_scan(job, token))
        except tk.TclError:
            self._cancel_function_scan()

    def _poll_function_scan(self, job, token):
        if token != getattr(self, "_fn_scan_token", 0):
            return
        if job is not getattr(self, "_fn_scan_job", None) or job.get("cancelled"):
            return
        job["poll_id"] = None
        if not self._function_scan_job_alive(job):
            self._cancel_function_scan()
            return
        result = None
        got = False
        q = job.get("queue")
        if q is not None:
            try:
                result = q.get_nowait()
                got = True
            except queue.Empty:
                got = False
            except Exception:
                got = False
        if got:
            symbols = result if isinstance(result, list) else []
            tab = job["tab"]
            prev_top = job.get("prev_top", 0.0)
            same_tab = job.get("same_tab", False)
            self._fn_scan_job = None
            self._fn_scan_token = getattr(self, "_fn_scan_token", 0) + 1
            job["cancelled"] = True
            self._display_function_list(symbols, tab, "No functions or classes found", prev_top, same_tab)
            return
        th = job.get("thread")
        if th is not None and not th.is_alive():
            try:
                result = q.get(timeout=0.1) if q is not None else []
                got = True
            except Exception:
                got = True
                result = []
        if got:
            symbols = result if isinstance(result, list) else []
            tab = job["tab"]
            prev_top = job.get("prev_top", 0.0)
            same_tab = job.get("same_tab", False)
            self._fn_scan_job = None
            self._fn_scan_token = getattr(self, "_fn_scan_token", 0) + 1
            job["cancelled"] = True
            self._display_function_list(symbols, tab, "No functions or classes found", prev_top, same_tab)
            return
        try:
            job["poll_id"] = self.root.after(20, lambda: self._poll_function_scan(job, token))
        except tk.TclError:
            self._cancel_function_scan()

    def _refresh_function_list(self, force=False):
        self._fn_refresh_id = None
        if not getattr(self, "function_panel_visible", False):
            self._cancel_function_scan()
            return
        if getattr(self, "_function_panel_suspended", False):
            self._cancel_function_scan()
            return
        if getattr(self, "fn_listbox", None) is None:
            self._cancel_function_scan()
            return
        txt = getattr(self, "text", None)
        if txt is None:
            self._cancel_function_scan()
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
        if not self._language_capabilities().get("function_list", False):
            self._cancel_function_scan()
            self._display_function_list([], tab, "Not supported for this language", prev_top, same_tab)
            return
        try:
            total_chars = self._text_char_count(txt)
            total_lines = int(txt.index("end-1c").split(".")[0])
        except Exception:
            return
        if total_chars <= 0:
            self._cancel_function_scan()
            self._display_function_list([], tab, "No functions or classes found", prev_top, same_tab)
            return
        filename = getattr(self, "filename", "") or ""
        forced = getattr(self, "_forced_lexer_name", None) or ""
        if total_chars > STAGED_HIGHLIGHT_THRESHOLD and tab is not None:
            self._start_function_scan(tab, txt, total_lines, total_chars, filename, forced, prev_top, same_tab)
            return
        self._cancel_function_scan()
        try:
            content = txt.get("1.0", "end-1c")
        except tk.TclError:
            return
        try:
            symbols = self.core.scan_symbols(content, filename, forced)
        except Exception:
            symbols = []
        self._display_function_list(symbols, tab, "No functions or classes found", prev_top, same_tab)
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
    def _build_symbol_panel(self):
        c = DARK if self.dark_on else LIGHT
        self.sym_splitter = Splitter(self.workspace_frame, orient="v", dark=self.dark_on,
                                     on_drag_start=self._on_sym_drag_start,
                                     on_drag=self._on_sym_drag,
                                     on_drag_end=self._on_sym_drag_end, bg=c["bg"])
        self.sym_splitter.bind("<Double-Button-1>", lambda e: self._reset_symbol_panel_width())
        self.sym_splitter.grid(row=0, column=3, sticky="ns")
        self.symbol_panel = tk.Frame(self.workspace_frame, bg=c["bg"], width=self._symbol_panel_width)
        self.symbol_panel.grid(row=0, column=2, sticky="nsew")
        self.symbol_panel.grid_propagate(False)
        self.symbol_panel.pack_propagate(False)
        self.sym_header = tk.Frame(self.symbol_panel, bg=c["bg"], height=30)
        self.sym_header.pack(fill="x", side="top")
        self.sym_header.pack_propagate(False)
        self.sym_title = tk.Label(self.sym_header, text="Symbols", anchor="w",
                                  font=("Segoe UI", 9, "bold"), bg=c["bg"], fg=c["fg"])
        self.sym_title.pack(side="left", padx=(10, 4), pady=5)
        self.sym_close = tk.Label(self.sym_header, text="✕", font=("Segoe UI", 9), cursor="hand2",
                                  bg=c["bg"], fg=c["status_fg"])
        self.sym_close.pack(side="right", padx=(4, 8), pady=5)
        self.sym_close.bind("<Button-1>", lambda e: self.toggle_symbol_panel())
        self.sym_border = tk.Frame(self.symbol_panel, height=1, bg=c["border"])
        self.sym_border.pack(fill="x", side="top")
        self.sym_body = tk.Frame(self.symbol_panel, bg=c["bg"])
        self.sym_body.pack(fill="both", expand=True)
        self.sym_search_wrap = tk.Frame(self.sym_body, bg=c["bg"])
        self.sym_search_wrap.pack(fill="x", padx=8, pady=(8, 4))
        self.sym_search_wrap.columnconfigure(0, weight=1)
        self.sym_search = tk.Entry(self.sym_search_wrap, font=("Segoe UI", 9), relief="flat", bd=0,
                                   highlightthickness=1, bg=c["entry_bg"], fg=c["status_fg"],
                                   insertbackground=c["insert"], highlightbackground=c["entry_border"],
                                   highlightcolor=c["active_bg"])
        self.sym_search.grid(row=0, column=0, sticky="ew", ipady=3)
        self.sym_search.insert(0, SYMBOL_SEARCH_PLACEHOLDER)
        self._sym_search_placeholder = True
        self.sym_search.bind("<FocusIn>", self._on_sym_search_focus_in)
        self.sym_search.bind("<FocusOut>", self._on_sym_search_focus_out)
        self.sym_search.bind("<KeyRelease>", self._on_sym_search_changed)
        self.sym_search.bind("<Escape>", self._on_sym_search_escape)
        self.sym_canvas_frame = tk.Frame(self.sym_body, bg=c["bg"])
        self.sym_canvas_frame.pack(fill="both", expand=True, padx=(4, 0), pady=(0, 2))
        self.sym_canvas_frame.rowconfigure(0, weight=1)
        self.sym_canvas_frame.columnconfigure(0, weight=1)
        self.sym_canvas = tk.Canvas(self.sym_canvas_frame, bg=c["bg"], bd=0, highlightthickness=0,
                                    yscrollincrement=44)
        self.sym_canvas.grid(row=0, column=0, sticky="nsew")
        self.sym_scroll = ModernScrollbar(self.sym_canvas_frame, orient=tk.VERTICAL, command=self.sym_canvas.yview)
        self.sym_scroll.grid(row=0, column=1, sticky="ns", pady=2)
        self.sym_canvas.configure(yscrollcommand=self._on_sym_canvas_scroll)
        self.sym_canvas.bind("<Configure>", self._on_sym_canvas_configure)
        self.sym_canvas.bind("<MouseWheel>", self._on_sym_mousewheel)
        self.sym_canvas.bind("<Button-4>", lambda e: self._sym_scroll_units(-3))
        self.sym_canvas.bind("<Button-5>", lambda e: self._sym_scroll_units(3))
        self.sym_canvas.bind("<Motion>", self._on_sym_hover_motion)
        self.sym_canvas.bind("<Leave>", self._on_sym_hover_leave)
        self.sym_canvas.bind("<Button-1>", self._on_sym_canvas_click)
        self.sym_status = tk.Label(self.sym_body, text="", anchor="w",
                                   font=("Segoe UI", 8), bg=c["bg"], fg=c["status_fg"])
        self.sym_status.pack(fill="x", padx=10, pady=(0, 6))
        self._apply_symbol_panel_theme(c)
        if self.symbol_panel_visible:
            self.sym_splitter.grid()
            self.symbol_panel.grid()
            self.symbol_panel.configure(width=self._symbol_panel_width)
        else:
            self.sym_splitter.grid_remove()
            self.symbol_panel.grid_remove()
    def _apply_symbol_panel_theme(self, c=None):
        if c is None:
            c = DARK if self.dark_on else LIGHT
        if getattr(self, "sym_splitter", None) is not None:
            try:
                self.sym_splitter.update_theme(self.dark_on, c["bg"])
            except tk.TclError:
                pass
        if getattr(self, "symbol_panel", None) is None:
            return
        try:
            for w in (self.symbol_panel, self.sym_header, self.sym_body, self.sym_search_wrap,
                      self.sym_canvas_frame, self.sym_canvas):
                w.configure(bg=c["bg"])
            self.sym_title.configure(bg=c["bg"], fg=c["fg"])
            self.sym_border.configure(bg=c["border"])
            self.sym_close.configure(bg=c["bg"], fg=c["status_fg"])
            self.sym_search.configure(bg=c["entry_bg"],
                                      fg=(c["status_fg"] if self._sym_search_placeholder else c["fg"]),
                                      insertbackground=c["insert"],
                                      highlightbackground=c["entry_border"],
                                      highlightcolor=c["active_bg"])
            self.sym_status.configure(bg=c["bg"], fg=c["status_fg"])
            self.sym_scroll.update_theme(c["bg"], c["border"], c["active_bg"])
            if getattr(self, "symbol_panel_visible", False):
                query = self._current_symbol_query()
                self._render_symbol_grid(query, preserve_scroll=True)
        except tk.TclError:
            pass
    def _current_symbol_query(self):
        entry = getattr(self, "sym_search", None)
        if entry is None or getattr(self, "_sym_search_placeholder", True):
            return ""
        try:
            return entry.get().strip()
        except tk.TclError:
            return ""
    def _render_symbol_grid(self, query="", preserve_scroll=False):
        canvas = getattr(self, "sym_canvas", None)
        if canvas is None:
            return
        c = DARK if self.dark_on else LIGHT
        query = (query or "").strip()
        old_top = 0.0
        if preserve_scroll:
            try:
                old_top = canvas.yview()[0]
            except (tk.TclError, IndexError):
                old_top = 0.0
        self._sym_hover_info = None
        self._sym_item_data = {}
        self._sym_current_filter = query
        self._sym_grid_built = True
        try:
            canvas.configure(bg=c["bg"], cursor="")
            canvas.delete("all")
            cw = canvas.winfo_width()
            ch_h = canvas.winfo_height()
        except tk.TclError:
            return
        if cw <= 10:
            cw = max(180, int(self._symbol_panel_width) - 28)
        cols = max(3, min(8, int(cw // 52)))
        self._sym_last_canvas_width = cw
        terms = [t for t in query.lower().split() if t]
        cell_w = cw / float(cols)
        row_h = 50
        tile_h = 44
        y = 4
        total = 0
        sym_font = ("Segoe UI Symbol", 12)
        for category, items in SYMBOL_GROUPS:
            if terms:
                filtered = [(ch, name) for ch, name in items
                            if all(t in f"{ch} {name} {category}".lower() for t in terms)]
            else:
                filtered = list(items)
            if not filtered:
                continue
            try:
                canvas.create_text(8, y + 11, text=f"{category}  {len(filtered)}", anchor="w",
                                   font=("Segoe UI", 8, "bold"), fill=c["status_fg"])
            except tk.TclError:
                return
            y += 24
            start_y = y
            for i, (ch, name) in enumerate(filtered):
                r = i // cols
                col = i % cols
                x0 = col * cell_w + 2
                x1 = (col + 1) * cell_w - 2
                yy0 = start_y + r * row_h + 2
                yy1 = yy0 + tile_h
                cx = (x0 + x1) / 2.0
                cy = (yy0 + yy1) / 2.0
                try:
                    rid = canvas.create_rectangle(x0, yy0, x1, yy1, fill=c["btn_bg"], outline="")
                    tid = canvas.create_text(cx, cy, text=ch, font=sym_font, fill=c["fg"])
                except tk.TclError:
                    return
                info = (ch, name, rid, tid)
                self._sym_item_data[rid] = info
                self._sym_item_data[tid] = info
                total += 1
            rows = (len(filtered) + cols - 1) // cols
            y = start_y + rows * row_h + 6
        if total == 0:
            try:
                canvas.create_text(cw / 2.0, 42, text="No symbols match your search",
                                   font=("Segoe UI", 9), fill=c["status_fg"])
            except tk.TclError:
                return
            y = 76
        height = max(y + 6, ch_h if ch_h > 10 else 0)
        self._sym_visible_count = total
        try:
            canvas.configure(scrollregion=(0, 0, cw, height))
            canvas.yview_moveto(old_top if preserve_scroll else 0.0)
            self._on_sym_canvas_scroll(*canvas.yview())
        except tk.TclError:
            pass
        self._update_symbol_status_summary()
    def _update_symbol_status_summary(self):
        total = getattr(self, "_sym_visible_count", 0)
        query = getattr(self, "_sym_current_filter", "")
        if not query:
            self._set_symbol_status("")
        elif total > 0:
            self._set_symbol_status(f"{total} symbols found")
        else:
            self._set_symbol_status("No symbols found")
    def _set_symbol_status(self, text):
        label = getattr(self, "sym_status", None)
        if label is None:
            return
        try:
            label.configure(text=text)
        except tk.TclError:
            pass
    def _clear_symbol_hover(self):
        info = getattr(self, "_sym_hover_info", None)
        canvas = getattr(self, "sym_canvas", None)
        if info is not None and canvas is not None:
            c = DARK if self.dark_on else LIGHT
            try:
                canvas.itemconfigure(info[2], fill=c["btn_bg"])
                canvas.itemconfigure(info[3], fill=c["fg"])
            except tk.TclError:
                pass
        self._sym_hover_info = None
    def _on_sym_hover_motion(self, event=None):
        canvas = getattr(self, "sym_canvas", None)
        if canvas is None:
            return
        info = None
        try:
            cur = canvas.find_withtag("current")
            if cur:
                info = self._sym_item_data.get(cur[0])
        except tk.TclError:
            return
        if info is self._sym_hover_info:
            return
        self._clear_symbol_hover()
        if info is None:
            try:
                canvas.configure(cursor="")
            except tk.TclError:
                pass
            self._update_symbol_status_summary()
            return
        c = DARK if self.dark_on else LIGHT
        self._sym_hover_info = info
        try:
            canvas.itemconfigure(info[2], fill=c["active_bg"])
            canvas.itemconfigure(info[3], fill=c["active_fg"])
            canvas.configure(cursor="hand2")
        except tk.TclError:
            pass
        self._set_symbol_status(f"{info[0]}  {info[1]}  U+{ord(info[0]):04X}")
    def _on_sym_hover_leave(self, event=None):
        self._clear_symbol_hover()
        canvas = getattr(self, "sym_canvas", None)
        if canvas is not None:
            try:
                canvas.configure(cursor="")
            except tk.TclError:
                pass
        self._update_symbol_status_summary()
    def _on_sym_canvas_click(self, event):
        canvas = getattr(self, "sym_canvas", None)
        if canvas is None:
            return "break"
        info = None
        try:
            for item in canvas.find_withtag("current"):
                info = self._sym_item_data.get(item)
                if info is not None:
                    break
            if info is None:
                for item in canvas.find_overlapping(event.x, event.y, event.x, event.y):
                    info = self._sym_item_data.get(item)
                    if info is not None:
                        break
        except tk.TclError:
            info = None
        if info is not None:
            self._insert_symbol_char(info[0])
        return "break"
    def _insert_symbol_char(self, ch):
        if self.read_only_mode or not ch:
            return "break"
        t = getattr(self, "text", None)
        if t is None:
            return "break"
        try:
            if not t.winfo_exists() or str(t.cget("state")) == "disabled":
                return "break"
        except tk.TclError:
            return "break"
        if self._mc_has_extras(t):
            self._mc_insert_char(ch)
        else:
            self._ac_close()
            self._expand_folds_for_edit()
            self._mc_run("insert", arg=ch, see=True)
        try:
            t.focus_set()
        except tk.TclError:
            pass
        return "break"
    def _on_sym_search_focus_in(self, event=None):
        if getattr(self, "_sym_search_placeholder", False):
            c = DARK if self.dark_on else LIGHT
            try:
                self.sym_search.delete(0, tk.END)
                self.sym_search.configure(fg=c["fg"])
            except tk.TclError:
                pass
            self._sym_search_placeholder = False
    def _on_sym_search_focus_out(self, event=None):
        entry = getattr(self, "sym_search", None)
        if entry is None:
            return
        try:
            empty = not entry.get().strip()
        except tk.TclError:
            return
        if empty:
            c = DARK if self.dark_on else LIGHT
            try:
                entry.delete(0, tk.END)
                entry.insert(0, SYMBOL_SEARCH_PLACEHOLDER)
                entry.configure(fg=c["status_fg"])
            except tk.TclError:
                pass
            self._sym_search_placeholder = True
    def _on_sym_search_changed(self, event=None):
        if getattr(self, "_sym_search_placeholder", False):
            return
        tid = getattr(self, "_sym_filter_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
        try:
            self._sym_filter_id = self.root.after(120, self._apply_symbol_filter)
        except tk.TclError:
            self._sym_filter_id = None
    def _apply_symbol_filter(self):
        self._sym_filter_id = None
        self._render_symbol_grid(self._current_symbol_query())
    def _on_sym_search_escape(self, event=None):
        entry = getattr(self, "sym_search", None)
        if entry is not None and not getattr(self, "_sym_search_placeholder", False):
            try:
                entry.delete(0, tk.END)
            except tk.TclError:
                pass
        self._render_symbol_grid("")
        return "break"
    def _on_sym_canvas_scroll(self, first, last):
        try:
            self.sym_scroll.set(first, last)
        except (tk.TclError, ValueError):
            pass
    def _on_sym_canvas_configure(self, event):
        if not getattr(self, "symbol_panel_visible", False):
            return
        if not getattr(self, "_sym_grid_built", False):
            return
        if abs(event.width - getattr(self, "_sym_last_canvas_width", 0)) <= 3:
            return
        tid = getattr(self, "_sym_layout_id", None)
        if tid is not None:
            try:
                self.root.after_cancel(tid)
            except Exception:
                pass
        try:
            self._sym_layout_id = self.root.after(60, self._apply_sym_relayout)
        except tk.TclError:
            self._sym_layout_id = None
    def _apply_sym_relayout(self):
        self._sym_layout_id = None
        if not getattr(self, "symbol_panel_visible", False):
            return
        canvas = getattr(self, "sym_canvas", None)
        if canvas is None:
            return
        try:
            w = canvas.winfo_width()
        except tk.TclError:
            return
        if w <= 10:
            return
        if abs(w - getattr(self, "_sym_last_canvas_width", 0)) <= 2:
            return
        self._render_symbol_grid(self._current_symbol_query(), preserve_scroll=True)
    def _sym_scroll_units(self, steps):
        canvas = getattr(self, "sym_canvas", None)
        if canvas is None:
            return "break"
        try:
            canvas.yview_scroll(int(steps), "units")
        except tk.TclError:
            pass
        return "break"
    def _on_sym_mousewheel(self, event):
        d = int(getattr(event, "delta", 0) or 0)
        if d == 0:
            return "break"
        steps = -3 if d > 0 else 3
        if abs(d) >= 240:
            steps = (steps // 3) * max(1, abs(d) // 120)
        self._sym_scroll_units(steps)
        return "break"
    def _show_symbol_panel_widgets(self):
        if getattr(self, "sym_splitter", None) is None or getattr(self, "symbol_panel", None) is None:
            return
        try:
            if not self.sym_splitter.winfo_manager():
                self.sym_splitter.grid()
            if not self.symbol_panel.winfo_manager():
                self.symbol_panel.grid()
            self.symbol_panel.configure(width=self._symbol_panel_width)
        except tk.TclError:
            pass
    def _hide_symbol_panel_widgets(self):
        if getattr(self, "sym_splitter", None) is None or getattr(self, "symbol_panel", None) is None:
            return
        try:
            self.sym_splitter.grid_remove()
            self.symbol_panel.grid_remove()
        except tk.TclError:
            pass
    def toggle_symbol_panel(self, event=None):
        visible = not getattr(self, "symbol_panel_visible", False)
        self.symbol_panel_visible = visible
        if visible:
            self._show_symbol_panel_widgets()
            try:
                self.root.update_idletasks()
            except tk.TclError:
                pass
            self._render_symbol_grid(self._current_symbol_query())
        else:
            tid = getattr(self, "_sym_layout_id", None)
            if tid is not None:
                try:
                    self.root.after_cancel(tid)
                except Exception:
                    pass
                self._sym_layout_id = None
            self._on_sym_hover_leave()
            self._hide_symbol_panel_widgets()
        self.cfg["symbol_panel_visible"] = self.symbol_panel_visible
        self._dump_and_save_cfg()
        if self.active_menu:
            try:
                self.active_menu.refresh_states()
            except Exception:
                pass
        return "break"
    def _on_sym_drag_start(self, event):
        self._sym_drag_start_x = event.x_root
        try:
            self._sym_drag_start_w = self.symbol_panel.winfo_width() or self._symbol_panel_width
        except tk.TclError:
            self._sym_drag_start_w = self._symbol_panel_width
        c = DARK if self.dark_on else LIGHT
        self._sym_drag_blanks = []
        parents = [p["notebook"] for p in getattr(self, "_panes", []) if p.get("notebook") is not None]
        for extra in (getattr(self, "function_panel", None), getattr(self, "symbol_panel", None)):
            if extra is not None:
                parents.append(extra)
        for parent in parents:
            try:
                blank = tk.Frame(parent, bg=c["bg"], bd=0, highlightthickness=0)
                blank.place(x=0, y=0, relwidth=1, relheight=1)
                blank.lift()
                self._sym_drag_blanks.append(blank)
            except tk.TclError:
                pass
    def _on_sym_drag(self, event):
        dx = event.x_root - self._sym_drag_start_x
        new_w = self._sym_drag_start_w + dx
        try:
            ws_w = self.workspace_frame.winfo_width()
        except tk.TclError:
            ws_w = 920
        max_w = max(200, min(480, ws_w - 300))
        new_w = max(200, min(max_w, int(new_w)))
        if new_w != self._symbol_panel_width:
            self._symbol_panel_width = int(new_w)
            try:
                self.symbol_panel.configure(width=self._symbol_panel_width)
            except tk.TclError:
                pass
    def _on_sym_drag_end(self, event):
        for b in getattr(self, "_sym_drag_blanks", []):
            try:
                b.destroy()
            except Exception:
                pass
        self._sym_drag_blanks = []
        try:
            w = self.symbol_panel.winfo_width()
            if w > 1:
                self._symbol_panel_width = int(w)
        except tk.TclError:
            pass
        self.cfg["symbol_panel_width"] = self._symbol_panel_width
        self._dump_and_save_cfg()
        try:
            self.workspace_frame.update_idletasks()
            self._update_line_numbers()
        except tk.TclError:
            pass
        self._ac_close()
    def _reset_symbol_panel_width(self):
        self._symbol_panel_width = 280
        try:
            self.symbol_panel.configure(width=self._symbol_panel_width)
            self.workspace_frame.update_idletasks()
            self._update_line_numbers()
        except tk.TclError:
            pass
        self.cfg["symbol_panel_width"] = self._symbol_panel_width
        self._dump_and_save_cfg()
        return "break"
    def _output_row(self, message, tag="diag_context", line="", col="", file="", jump=None):
        return {"line": line, "col": col, "file": file, "message": message, "tag": tag, "jump": jump}
    def _normalize_diag_path(self, raw_path, base_dir):
        path = (raw_path or "").strip().strip('"')
        if not path:
            return ""
        try:
            if os.path.isabs(path) or not base_dir:
                return os.path.normpath(path)
            return os.path.normpath(os.path.join(base_dir, path))
        except Exception:
            return path
    def _display_diag_path(self, abs_path, base_dir):
        if not abs_path:
            return ""
        if base_dir:
            try:
                base_abs = os.path.abspath(base_dir)
                rel = os.path.relpath(abs_path, base_abs)
                if rel != ".." and not rel.startswith(".." + os.sep) and not os.path.isabs(rel):
                    return rel
            except Exception:
                pass
        return abs_path
    def _parse_compiler_rows(self, text, base_dir):
        text = ANSI_RE.sub("", str(text or ""))
        rows = []
        for raw in text.splitlines():
            line = raw.rstrip()
            stripped = line.strip()
            if not stripped:
                continue
            m = COMPILER_DIAG_RE.match(line)
            if m:
                abs_path = self._normalize_diag_path(m.group("file"), base_dir)
                try:
                    src_line = max(1, int(m.group("line")))
                    raw_col = m.group("col")
                    src_col = max(1, int(raw_col or "1"))
                except ValueError:
                    continue
                level = m.group("level")
                if level in ("error", "fatal error"):
                    tag = "diag_error"
                    label = "Error"
                elif level == "warning":
                    tag = "diag_warning"
                    label = "Warning"
                else:
                    tag = "diag_note"
                    label = "Note"
                rows.append(self._output_row(
                    f"[{label}] {m.group('msg').strip()}", tag,
                    line=str(src_line), col=str(src_col) if raw_col else "",
                    file=self._display_diag_path(abs_path, base_dir),
                    jump=(abs_path, src_line, src_col),
                ))
                continue
            if COMPILER_SNIPPET_RE.match(line):
                continue
            if all(ch in "|^~; \t" for ch in stripped):
                continue
            if COMPILER_CONTEXT_FILE_RE.match(line) or COMPILER_CONTEXT_LINE_RE.match(line):
                continue
            if re.match(r"^(?:In file included from|from)\b", stripped):
                continue
            if stripped == "compilation terminated.":
                continue
            lower = stripped.lower()
            if ("error" in lower or "undefined reference" in lower or "ld returned" in lower
                    or "cannot find" in lower or "no such file" in lower):
                rows.append(self._output_row(stripped, "diag_error"))
        return rows
    def _diag_key(self, path):
        if not path:
            return ""
        try:
            return os.path.normcase(os.path.normpath(path))
        except Exception:
            return str(path)
    def _diag_colors(self):
        if self.dark_on:
            return {
                "diag_error": ("#f48771", "#41201f"),
                "diag_warning": ("#e2c07a", "#3a331f"),
                "diag_note": ("#9d9d9d", "#282c31"),
            }
        return {
            "diag_error": ("#c62828", "#ffebe9"),
            "diag_warning": ("#8a6d00", "#fff6d5"),
            "diag_note": ("#666666", "#eef2f7"),
        }
    def _get_file_diagnostics(self, path):
        if not path:
            return []
        return list(getattr(self, "_diagnostics_by_file", {}).get(self._diag_key(path), []))
    def _clear_diag_marks(self, tab):
        txt = tab.get("text") if tab else None
        if txt is None:
            return
        for info in tab.get("_diag_marks", []) or []:
            try:
                txt.mark_unset(info.get("mark"))
            except Exception:
                pass
        tab["_diag_marks"] = []
    def _apply_diagnostic_tags(self, tab):
        if not tab:
            return
        txt = tab.get("text")
        if txt is None:
            return
        all_tags = (
            "diag_line_error", "diag_line_warning", "diag_line_note",
            "diag_col_error", "diag_col_warning", "diag_col_note",
        )
        try:
            for tag_name in all_tags:
                txt.tag_remove(tag_name, "1.0", tk.END)
        except tk.TclError:
            return
        self._clear_diag_marks(tab)
        entries = self._get_file_diagnostics(tab.get("filename"))
        if not entries:
            return
        colors = self._diag_colors()
        for sev, (fg, bg) in colors.items():
            suffix = sev.split("_", 1)[1]
            try:
                txt.tag_configure("diag_line_" + suffix, background=bg)
                txt.tag_configure("diag_col_" + suffix, foreground=fg, underline=True)
            except tk.TclError:
                pass
        try:
            max_line = int(txt.index("end-1c").split(".")[0])
        except (tk.TclError, ValueError):
            max_line = 1
        marks = []
        for idx, entry in enumerate(entries):
            sev = entry.get("tag", "diag_error")
            if sev not in colors:
                sev = "diag_error"
            suffix = sev.split("_", 1)[1]
            try:
                line = max(1, min(int(entry.get("line", 1)), max_line))
                col = max(1, int(entry.get("col", 1) or 1))
                mark_name = f"diag_mark_{idx}"
                txt.mark_set(mark_name, f"{line}.0")
                txt.mark_gravity(mark_name, "left")
                marks.append({"mark": mark_name, "tag": sev, "col": col})
                txt.tag_add("diag_line_" + suffix, f"{line}.0", f"{line}.end")
                line_text = txt.get(f"{line}.0", f"{line}.end")
                if line_text:
                    c0 = max(0, min(col - 1, len(line_text) - 1))
                    txt.tag_add("diag_col_" + suffix, f"{line}.{c0}", f"{line}.{c0 + 1}")
            except (tk.TclError, ValueError):
                continue
        tab["_diag_marks"] = marks
        for tag_name in (
            "diag_line_note", "diag_line_warning", "diag_line_error",
            "diag_col_note", "diag_col_warning", "diag_col_error",
        ):
            try:
                txt.tag_raise(tag_name)
            except tk.TclError:
                pass
        try:
            txt.tag_raise("sel")
        except tk.TclError:
            pass
    def _diag_marks_by_line(self, tab):
        out = {}
        if not tab:
            return out
        txt = tab.get("text")
        if txt is None:
            return out
        prio = {"diag_note": 1, "diag_warning": 2, "diag_error": 3}
        for info in tab.get("_diag_marks", []) or []:
            mark = info.get("mark")
            try:
                line = int(txt.index(mark).split(".")[0])
            except (tk.TclError, ValueError):
                continue
            sev = info.get("tag", "diag_error")
            prev = out.get(line)
            if prev is None or prio.get(sev, 0) > prio.get(prev, 0):
                out[line] = sev
        return out
    def _update_diagnostics_from_rows(self, rows):
        by_file = {}
        for row in rows or []:
            jump = row.get("jump")
            if not jump:
                continue
            tag = row.get("tag")
            if tag not in ("diag_error", "diag_warning", "diag_note"):
                continue
            try:
                path, line, col = jump
                line = int(line)
                col = int(col or 1)
            except (TypeError, ValueError):
                continue
            key = self._diag_key(path)
            by_file.setdefault(key, []).append({
                "line": line,
                "col": col,
                "tag": tag,
                "message": row.get("message", ""),
            })
        self._diagnostics_by_file = by_file
        for tab in self._all_tabs():
            self._apply_diagnostic_tags(tab)
        try:
            self._refresh_visible_gutters()
        except Exception:
            pass
    def _configure_output_tree_style(self, c=None):
        if getattr(self, "output_tree", None) is None:
            return
        c = c or (DARK if self.dark_on else LIGHT)
        if self.dark_on:
            error_fg = "#f48771"
            warning_fg = "#e2c07a"
            note_fg = "#9d9d9d"
            success_fg = "#89d185"
        else:
            error_fg = "#c62828"
            warning_fg = "#8a6d00"
            note_fg = "#666666"
            success_fg = "#1e7e34"
        try:
            style = ttk.Style(self.root)
            for style_name in ("Output.Treeview", "Output.Treeview.Heading", "Treeview.Heading"):
                if style_name.endswith("Heading"):
                    style.configure(
                        style_name, background=c["status_bg"], foreground=c["status_fg"],
                        relief="flat", borderwidth=0, font=("Segoe UI", 9),
                        bordercolor=c["border"], lightcolor=c["status_bg"], darkcolor=c["status_bg"],
                    )
                    style.map(
                        style_name,
                        background=[("active", c["btn_active"])],
                        foreground=[("active", c["status_fg"])],
                    )
                else:
                    style.configure(
                        style_name, background=c["bg"], fieldbackground=c["bg"], foreground=c["fg"],
                        borderwidth=0, relief="flat", rowheight=23, font=("Segoe UI", 9),
                        bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"],
                    )
                    style.map(
                        style_name,
                        background=[("selected", c["active_bg"])],
                        foreground=[("selected", c["active_fg"])],
                    )
            self.output_tree_frame.configure(bg=c["bg"])
            self.output_tree.tag_configure("diag_error", foreground=error_fg)
            self.output_tree.tag_configure("diag_warning", foreground=warning_fg)
            self.output_tree.tag_configure("diag_note", foreground=note_fg)
            self.output_tree.tag_configure("diag_success", foreground=success_fg)
            self.output_tree.tag_configure("diag_context", foreground=c["fg"])
            self.output_tree_scroll.update_theme(c["bg"], c["border"], c["active_bg"])
        except tk.TclError:
            return
    def _make_output_button(self, parent, text, command):
        btn = tk.Label(parent, text=text, font=("Segoe UI", 9), padx=7, pady=2,
                       cursor="hand2", bd=0)
        btn.bind("<Button-1>", lambda e, cmd=command: cmd())
        return btn

    def _style_output_controls(self, c=None):
        if not hasattr(self, "output_header"):
            return
        c = c or (DARK if self.dark_on else LIGHT)
        diag_colors = self._diag_colors()
        bg = c["status_bg"]
        try:
            for w in (self.output_header, self.output_title, self.output_close,
                      self.output_diag_controls, self.output_filter_label,
                      self.output_run_controls, self.output_timeout_label,
                      self.output_timeout_suffix, self.output_error_count_label,
                      self.output_warning_count_label):
                w.configure(bg=bg)
            for w in (self.output_title, self.output_close, self.output_filter_label,
                      self.output_timeout_label, self.output_timeout_suffix):
                w.configure(fg=c["status_fg"])
            self.output_error_count_label.configure(fg=diag_colors["diag_error"][0])
            self.output_warning_count_label.configure(fg=diag_colors["diag_warning"][0])
            for mode, btn in getattr(self, "output_filter_buttons", {}).items():
                active = mode == getattr(self, "_output_filter", "all")
                btn.configure(bg=c["active_bg"] if active else bg,
                              fg=c["active_fg"] if active else c["status_fg"])
            self.output_timeout_entry.configure(
                bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                highlightbackground=c["entry_border"], highlightcolor=c["active_bg"])
            if getattr(self, "output_input_bar", None) is not None:
                self.output_input_bar.configure(bg=bg)
                self.output_input_label.configure(bg=bg, fg=c["status_fg"])
                self.output_input_entry.configure(
                    bg=c["entry_bg"], fg=c["fg"], insertbackground=c["fg"],
                    disabledbackground=c["entry_bg"], disabledforeground=c["line_num_fg"],
                    highlightbackground=c["entry_border"], highlightcolor=c["active_bg"])
                self._set_output_button_enabled(
                    self.output_send_btn, getattr(self, "_run_proc", None) is not None)
            self._style_output_run_status(c)
            self._set_output_button_enabled(
                self.output_stop_btn, getattr(self, "_run_stop_enabled", False))
        except tk.TclError:
            pass

    def _style_output_run_status(self, c=None):
        if not hasattr(self, "output_run_status"):
            return
        c = c or (DARK if self.dark_on else LIGHT)
        kind = getattr(self, "_output_status_kind", "normal")
        if kind == "error":
            fg = self._diag_colors()["diag_error"][0]
        elif kind == "warning":
            fg = self._diag_colors()["diag_warning"][0]
        elif kind == "success":
            fg = "#89d185" if self.dark_on else "#2e7d32"
        elif kind == "running":
            fg = c["modified_bar"]
        else:
            fg = c["status_fg"]
        try:
            self.output_run_status.configure(bg=c["status_bg"], fg=fg)
        except tk.TclError:
            pass

    def _set_output_run_status(self, text, kind="normal"):
        self._output_status_kind = kind
        try:
            if getattr(self, "output_run_status", None) is not None:
                self.output_run_status.configure(text=text)
        except tk.TclError:
            pass
        self._style_output_run_status()

    def _update_output_counts(self, rows):
        err = sum(1 for r in rows if r.get("tag") == "diag_error")
        warn = sum(1 for r in rows if r.get("tag") == "diag_warning")
        self._output_error_count = err
        self._output_warning_count = warn
        try:
            self.output_error_count_label.configure(text=f"Errors: {err}")
            self.output_warning_count_label.configure(text=f"Warnings: {warn}")
        except tk.TclError:
            pass

    def _populate_output_tree(self, rows, preserve_selection=False, select_first=False):
        tree = self.output_tree
        prev_sel = ()
        if preserve_selection:
            try:
                prev_sel = tree.selection()
            except tk.TclError:
                prev_sel = ()
        for iid in tree.get_children():
            tree.delete(iid)
        self._diag_map = {}
        self._output_iid_tags = {}
        filter_mode = getattr(self, "_output_filter", "all")
        first_error = None
        first_diag = None
        for idx, row in enumerate(rows, start=1):
            tag = row.get("tag")
            if filter_mode == "error" and tag != "diag_error":
                continue
            if filter_mode == "warning" and tag != "diag_warning":
                continue
            iid = str(idx)
            tree.insert(
                "", "end", iid=iid,
                values=(row["line"], row["col"], row["file"], row["message"]),
                tags=(tag,),
            )
            self._output_iid_tags[iid] = tag
            if row.get("jump"):
                self._diag_map[iid] = row["jump"]
                if first_diag is None:
                    first_diag = iid
                if first_error is None and tag == "diag_error":
                    first_error = iid
        target = None
        if prev_sel:
            existing = set(tree.get_children())
            for iid in prev_sel:
                if iid in existing:
                    target = iid
                    break
        if select_first or (preserve_selection and target is None):
            target = target or first_error or first_diag
        if target:
            try:
                tree.selection_set(target)
                tree.focus(target)
                tree.see(target)
            except tk.TclError:
                pass

    def set_output_filter(self, mode):
        if mode not in ("all", "error", "warning"):
            return "break"
        self._output_filter = mode
        c = DARK if self.dark_on else LIGHT
        self._style_output_controls(c)
        self._populate_output_tree(self._output_rows or [], preserve_selection=True, select_first=False)
        return "break"

    def _has_output_diagnostics(self):
        if not hasattr(self, "output_tree"):
            return False
        for iid in self._diag_map:
            if self._output_iid_tags.get(iid) in ("diag_error", "diag_warning"):
                return True
        return False

    def goto_output_diagnostic(self, step=1, event=None):
        tree = getattr(self, "output_tree", None)
        if tree is None:
            return "break"
        try:
            children = list(tree.get_children())
        except tk.TclError:
            return "break"
        iids = [
            iid for iid in children
            if iid in self._diag_map
            and self._output_iid_tags.get(iid) in ("diag_error", "diag_warning")
        ]
        if not iids:
            return "break"
        try:
            sel = tree.selection()
        except tk.TclError:
            sel = ()
        current = sel[0] if sel and sel[0] in iids else None
        if current is None:
            idx = 0 if step > 0 else len(iids) - 1
        else:
            delta = 1 if step > 0 else -1
            idx = (iids.index(current) + delta) % len(iids)
        iid = iids[idx]
        try:
            tree.selection_set(iid)
            tree.focus(iid)
            tree.see(iid)
        except tk.TclError:
            pass
        info = self._diag_map.get(iid)
        if info:
            path, line, col = info
            self._open_diagnostic_location(path, line, col)
        return "break"

    def _show_output_list(self, rows):
        self.output_visible = True
        self._output_suspended = False
        self._output_rows = list(rows)
        c = DARK if self.dark_on else LIGHT
        self.output_frame.configure(bg=c["status_bg"], height=self.output_height)
        self.output_title.configure(text="Output")
        try:
            self.output_diag_controls.pack_forget()
            self.output_run_controls.pack_forget()
            self.output_diag_controls.pack(side="right", padx=(0, 2))
        except tk.TclError:
            pass
        self._style_output_controls(c)
        self._update_output_counts(self._output_rows)
        self._configure_output_tree_style(c)
        self.output_text.pack_forget()
        if getattr(self, "output_input_bar", None) is not None:
            self.output_input_bar.pack_forget()
        if not self.output_tree_frame.winfo_manager():
            self.output_tree_frame.pack(fill="both", expand=True)
        self._populate_output_tree(self._output_rows, preserve_selection=False, select_first=True)
        self.output_splitter.update_theme(self.dark_on, c["bg"])
        self.output_splitter.grid()
        self.output_frame.grid()

    def _show_output_text(self, msg):
        msg = ANSI_RE.sub("", str(msg or ""))
        self.output_visible = True
        self._output_suspended = False
        self._diag_map = {}
        self._output_iid_tags = {}
        self._output_rows = []
        self._output_error_count = 0
        self._output_warning_count = 0
        c = DARK if self.dark_on else LIGHT
        self.output_frame.configure(bg=c["status_bg"], height=self.output_height)
        self.output_title.configure(text="Output")
        try:
            self.output_diag_controls.pack_forget()
            self.output_run_controls.pack_forget()
            if getattr(self, "output_tree", None) is not None:
                for iid in self.output_tree.get_children():
                    self.output_tree.delete(iid)
        except tk.TclError:
            pass
        self._style_output_controls(c)
        self.output_text.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"])
        if getattr(self, "output_tree_frame", None) is not None:
            self.output_tree_frame.pack_forget()
        if getattr(self, "output_input_bar", None) is not None:
            self.output_input_bar.pack_forget()
        if not self.output_text.winfo_manager():
            self.output_text.pack(fill="both", expand=True)
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", tk.END)
        self.output_text.insert("1.0", msg)
        self.output_text.configure(state="disabled")
        self.output_splitter.update_theme(self.dark_on, c["bg"])
        self.output_splitter.grid()
        self.output_frame.grid()

    def _show_run_view(self):
        self.output_visible = True
        self._output_suspended = False
        c = DARK if self.dark_on else LIGHT
        self.output_frame.configure(bg=c["status_bg"], height=self.output_height)
        self.output_title.configure(text="Build & Run")
        try:
            self.output_diag_controls.pack_forget()
            self.output_run_controls.pack_forget()
            self.output_run_controls.pack(side="right", padx=(0, 2))
            self.output_timeout_var.set(self._format_timeout_seconds(self.run_timeout_sec))
        except tk.TclError:
            pass
        self._output_status_kind = "normal"
        self._style_output_controls(c)
        if getattr(self, "output_tree_frame", None) is not None:
            self.output_tree_frame.pack_forget()
        self.output_text.pack_forget()
        if getattr(self, "output_input_bar", None) is not None:
            self.output_input_bar.pack_forget()
            self.output_input_bar.pack(side="bottom", fill="x")
        self.output_text.configure(bg=c["bg"], fg=c["fg"], insertbackground=c["insert"])
        self.output_text.pack(fill="both", expand=True)
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", tk.END)
        self.output_text.configure(state="disabled")
        self._run_output_chars = 0
        self._set_output_run_status("Ready", "normal")
        self._set_run_input_enabled(False)
        self._set_run_stop_enabled(False)
        self.output_splitter.update_theme(self.dark_on, c["bg"])
        self.output_splitter.grid()
        self.output_frame.grid()
    def _on_output_tree_click(self, event):
        tree = self.output_tree
        try:
            if tree.identify_region(event.x, event.y) in ("heading", "separator"):
                return
            iid = tree.identify_row(event.y)
        except tk.TclError:
            return
        if not iid:
            return
        info = getattr(self, "_diag_map", {}).get(iid)
        if not info:
            return
        path, line, col = info
        self._open_diagnostic_location(path, line, col)
        return "break"
    def _on_output_tree_activate(self, event=None):
        tree = self.output_tree
        try:
            sel = tree.selection()
        except tk.TclError:
            return "break"
        if not sel:
            return "break"
        info = getattr(self, "_diag_map", {}).get(sel[0])
        if info:
            path, line, col = info
            self._open_diagnostic_location(path, line, col)
        return "break"
    def _on_output_tree_motion(self, event):
        tree = self.output_tree
        try:
            iid = tree.identify_row(event.y)
            cursor = "hand2" if iid in getattr(self, "_diag_map", {}) else ""
            tree.configure(cursor=cursor)
        except tk.TclError:
            return
    def _on_output_tree_leave(self, event):
        try:
            self.output_tree.configure(cursor="")
        except tk.TclError:
            return
    def _open_diagnostic_location(self, path, line, col=1):
        if not path or not os.path.isfile(path):
            ModernMessageBox(
                self.root, "Compiler Output", f"File not found:\n{path}", dark=self.dark_on
            )
            return
        tab = self._activate_existing_or_open(path)
        if tab is not None and tab.get("_loading_async"):
            self.root.after(120, lambda p=path, l=line, c=col: self._open_diagnostic_location(p, l, c))
            return
        try:
            txt = self.text
            end_line = int(txt.index("end-1c").split(".")[0])
            line = max(1, min(int(line), end_line))
            try:
                if self.fold_enabled:
                    self._expand_folds_for_lines(line, line)
            except Exception:
                pass
            line_text = txt.get(f"{line}.0", f"{line}.end")
            char_col = max(0, min(int(col) - 1, len(line_text)))
            idx = f"{line}.{char_col}"
            txt.mark_set("insert", idx)
            txt.see(idx)
            txt.tag_remove("sel", "1.0", tk.END)
            txt.focus_set()
            self._update_status()
            self._update_caret_line()
            self._update_line_numbers()
            self._sync_scrollbars()
        except Exception:
            pass
    def _show_output(self, msg, base_dir=None):
        msg = ANSI_RE.sub("", str(msg or ""))
        if base_dir:
            rows = self._parse_compiler_rows(msg, base_dir)
            if rows:
                self._show_output_list(rows)
                return
        self._show_output_text(msg)
    def _apply_window_icon(self, win):
        version = getattr(self, "_app_icon_version", 0)
        if getattr(win, "_app_icon_version", None) == version:
            return
        try:
            if win is not self.root and win.overrideredirect():
                return
        except tk.TclError:
            return
        try:
            if getattr(self, "app_icon_file", None):
                win.iconbitmap(self.app_icon_file)
            elif getattr(self, "app_icon_name", None):
                win.tk.call("wm", "iconphoto", win._w, self.app_icon_name)
            else:
                return
            win._app_icon_version = version
        except tk.TclError:
            pass
    def _refresh_open_window_icons(self):
        stack = list(self.root.winfo_children())
        while stack:
            w = stack.pop()
            try:
                if isinstance(w, tk.Toplevel):
                    self._apply_window_icon(w)
                stack.extend(w.winfo_children())
            except tk.TclError:
                continue
    def create_app_icon(self):
        old_image = self.app_icon_name
        new_image = None
        icon_file = None
        file_path = self.icon_config.get("file")
        if file_path and os.path.exists(file_path):
            if file_path.lower().endswith(".ico"):
                try:
                    self.root.iconbitmap(file_path)
                    self.root.iconbitmap(default=file_path)
                    icon_file = file_path
                except tk.TclError:
                    pass
            else:
                try:
                    img = self.root.tk.call("image", "create", "photo", "-file", file_path)
                    new_image = str(img)
                except tk.TclError:
                    new_image = None
        if icon_file is None and new_image is None:
            mode_key = "dark" if self.dark_on else "light"
            cfg = self.icon_config.get(mode_key, {})
            bg_color = cfg.get("bg_color") or ("#4daafc" if self.dark_on else "#0078d7")
            paper_color = cfg.get("paper_color") or ("#1e1e1e" if self.dark_on else "#ffffff")
            line_color = cfg.get("line_color") or ("#4daafc" if self.dark_on else "#0078d7")
            new_image = str(self.root.tk.call("image", "create", "photo", "-width", 32, "-height", 32))
            self.root.tk.call(new_image, "put", bg_color, "-to", 2, 2, 30, 30)
            self.root.tk.call(new_image, "put", paper_color, "-to", 6, 6, 26, 26)
            self.root.tk.call(new_image, "put", line_color, "-to", 10, 10, 22, 12)
            self.root.tk.call(new_image, "put", line_color, "-to", 10, 15, 22, 17)
            self.root.tk.call(new_image, "put", line_color, "-to", 10, 20, 16, 22)
        self.app_icon_name = new_image
        self.app_icon_file = icon_file
        if new_image:
            self.root.tk.call("wm", "iconphoto", self.root._w, new_image)
            self.root.tk.call("wm", "iconphoto", self.root._w, "-default", new_image)
        self._app_icon_version = getattr(self, "_app_icon_version", 0) + 1
        self._apply_window_icon(self.root)
        self._refresh_open_window_icons()
        if old_image and old_image != new_image:
            try:
                self.root.tk.call("image", "delete", old_image)
            except tk.TclError:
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
        self._apply_symbol_panel_theme(c)

        style = ttk.Style()
        style.theme_use('clam')
        self._apply_folder_panel_theme(c)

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
            ws_mark_fg = c.get("line_num_fg", c["fg"])
            t.tag_configure("ws_space", foreground=ws_mark_fg, underline=True)
            t.tag_configure("ws_tab", foreground=ws_mark_fg, underline=True)
            t.tag_configure("ws_newline", foreground=ws_mark_fg)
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
            if getattr(self, "output_tree", None) is not None:
                self._configure_output_tree_style(c)
            try:
                self._style_output_controls(c)
            except Exception:
                pass
        if hasattr(self, "output_splitter") and self.output_splitter is not None:
            self.output_splitter.update_theme(self.dark_on, c["bg"])
        if self._ac_popup is not None:
            try:
                if self._ac_popup.winfo_exists():
                    self._ac_popup.update_theme(self.dark_on)
            except tk.TclError:
                pass
        if self._all_tabs():
            for _tab in self._all_tabs():
                self._apply_diagnostic_tags(_tab)
            self._refresh_visible_gutters()
            self._apply_tab_width()
            self._highlight_code()
        for win in list(getattr(self, "_binary_windows", {}).values()):
            try:
                if win.winfo_exists():
                    win.apply_theme(self.dark_on)
            except tk.TclError:
                pass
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
            _idx, tab = self._active_tab_for_folds()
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
    def _cancel_ac_job(self):
        self._ac_job_token = getattr(self, "_ac_job_token", 0) + 1
        job = getattr(self, "_ac_job", None)
        self._ac_job = None
        if not job:
            return
        job["cancelled"] = True
        aid = job.get("after_id")
        if aid is not None:
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
            job["after_id"] = None
        session = job.get("session")
        if session:
            try:
                self.core.auto_session_destroy(session)
            except Exception:
                pass
            job["session"] = None

    def _ac_show_items(self, items):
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

    def _ac_scan_alive(self, job):
        if job.get("cancelled") or job is not getattr(self, "_ac_job", None):
            return False
        if not getattr(self, "_app_running", True):
            return False
        if not getattr(self, "autocomplete_enabled", True):
            return False
        if self._mc_has_extras():
            return False
        if self.read_only_mode or getattr(self, "text", None) is None:
            return False
        txt = job["widget"]
        tab = job["tab"]
        try:
            if not self.root.winfo_exists() or not txt.winfo_exists() or tab not in self._all_tabs():
                return False
            if self.text is not txt:
                return False
            if txt.index(tk.INSERT) != job["cursor"]:
                return False
            if tab.get("_edit_seq", 0) != job["edit_seq"]:
                return False
            total_lines_now = int(txt.index("end-1c").split(".")[0])
            if total_lines_now != job["total_lines"]:
                return False
        except Exception:
            return False
        return True

    def _schedule_ac_scan(self, job, token):
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=token: self._ac_scan_step(j, t)
            )
        except tk.TclError:
            self._cancel_ac_job()

    def _ac_scan_step(self, job, token):
        if token != getattr(self, "_ac_job_token", 0):
            return
        if job is not getattr(self, "_ac_job", None) or job.get("cancelled"):
            return
        job["after_id"] = None
        if not self._ac_scan_alive(job):
            self._cancel_ac_job()
            return
        txt = job["widget"]
        start_line = job["next_line"]
        end_line = min(job["total_lines"], start_line + max(10, int(job["chunk_lines"])) - 1)
        end_idx = f"{end_line + 1}.0" if end_line < job["total_lines"] else "end-1c"
        t0 = time.perf_counter()
        try:
            chunk_text = txt.get(f"{start_line}.0", end_idx)
        except tk.TclError:
            self._cancel_ac_job()
            return
        session = job.get("session")
        if session:
            try:
                self.core.auto_session_feed(session, chunk_text)
            except Exception:
                pass
        job["next_line"] = end_line + 1
        dt = time.perf_counter() - t0
        chunk_lines = int(job["chunk_lines"])
        if dt > 0.035:
            chunk_lines = max(20, int(chunk_lines * (0.018 / max(dt, 0.001))))
        elif dt < 0.014:
            chunk_lines = min(1500, chunk_lines + max(150, chunk_lines // 2))
        job["chunk_lines"] = chunk_lines
        if job["next_line"] > job["total_lines"]:
            items = []
            if session:
                try:
                    items = self.core.auto_session_finish(session, 80)
                except Exception:
                    items = []
            self._cancel_ac_job()
            self._ac_show_items(items)
            return
        self._schedule_ac_scan(job, token)

    def _ac_close(self):
        if getattr(self, "_ac_after_id", None) is not None:
            try:
                self.root.after_cancel(self._ac_after_id)
            except Exception:
                pass
            self._ac_after_id = None
        try:
            self._cancel_ac_job()
        except Exception:
            pass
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
            before_idx = self.text.index(f"{ins} - 128c")
            before = self.text.get(before_idx, ins)
        except tk.TclError:
            self._ac_close()
            return
        p = len(before)
        while p > 0:
            ch = before[p - 1]
            if ch.isalnum() or ch == "_" or ord(ch) >= 128:
                p -= 1
            else:
                break
        prefix = before[p:]
        if not prefix or len(prefix) > 64:
            self._ac_close()
            return
        forced = self._forced_lexer_name or ""
        if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
            forced = ""
        self._cancel_ac_job()
        total_chars = self._text_char_count(self.text)
        if total_chars > STAGED_HIGHLIGHT_THRESHOLD:
            tab = self._tab_for_widget(self.text)
            if tab is None:
                self._ac_close()
                return
            try:
                total_lines = int(self.text.index("end-1c").split(".")[0])
            except tk.TclError:
                self._ac_close()
                return
            session = self.core.auto_session_create(prefix, self.filename or "", forced)
            if not session:
                self._ac_close()
                return
            popup = getattr(self, "_ac_popup", None)
            if popup is not None and popup.is_visible():
                try:
                    popup.hide()
                except tk.TclError:
                    pass
            token = getattr(self, "_ac_job_token", 0)
            job = {
                "tab": tab, "widget": self.text, "total_lines": total_lines,
                "next_line": 1, "chunk_lines": 400, "edit_seq": tab.get("_edit_seq", 0),
                "cursor": ins, "session": session, "after_id": None,
                "cancelled": False,
            }
            self._ac_job = job
            self._schedule_ac_scan(job, token)
            return
        try:
            content = self.text.get("1.0", "end-1c")
            cursor_pos = len(self.text.get("1.0", ins))
            items = self.core.autocomplete(content, self.filename or "", forced, cursor_pos, 80)
        except Exception:
            items = []
        self._ac_show_items(items)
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
            start_idx = self.text.index(f"{ins} - 128c")
            before = self.text.get(start_idx, ins)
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
            if virtual_event == "<<Undo>>":
                try:
                    self.text.edit_undo()
                except tk.TclError:
                    return "break"
                self._refresh_after_history()
            elif virtual_event == "<<Redo>>":
                try:
                    self.text.edit_redo()
                except tk.TclError:
                    return "break"
                self._refresh_after_history()
            else:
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
            "<F8>": lambda e=None: self.goto_output_diagnostic(1, e),
            "<Shift-F8>": lambda e=None: self.goto_output_diagnostic(-1, e),
            "<F5>": self.insert_datetime,
            "<F2>": lambda e=None: self._goto_relative_bookmark(1, e),
            "<Shift-F2>": lambda e=None: self._goto_relative_bookmark(-1, e),
            "<Control-F2>": self.toggle_bookmark_at_cursor,
            "<Control-Shift-G>": self.show_bookmark_list,
            "<Control-Shift-g>": self.show_bookmark_list,
            "<Control-t>": self.toggle_topmost,
            "<F11>": self.toggle_fullscreen,
            "<Control-b>": self.compile_cpp_file,
            "<Control-r>": self.build_and_run_cpp_file,
            "<Control-Alt-r>": self.show_run_command_dialog,
            "<Control-Alt-R>": self.show_run_command_dialog,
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
            "<Control-Alt-o>": self.open_workspace_folder,
            "<Control-Alt-O>": self.open_workspace_folder,
            "<Control-Alt-b>": self.toggle_folder_panel,
            "<Control-Alt-B>": self.toggle_folder_panel,
            "<Control-Shift-L>": self.toggle_function_panel,
            "<Control-Shift-l>": self.toggle_function_panel,
            "<Control-Shift-U>": self.toggle_symbol_panel,
            "<Control-Shift-u>": self.toggle_symbol_panel,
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
        _idx, tab = self._active_tab_for_folds()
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
        marker_rail = 20
        marker_gap = 4
        req_width = max(44, fold_area + marker_rail + marker_gap + line_text_width + 8)
        if int(ln.cget("width")) != req_width:
            ln.configure(width=req_width)

        c = DARK if self.dark_on else LIGHT
        rail_x = fold_area
        diag_x = rail_x + 3
        bookmark_x = rail_x + 10
        modified_x = rail_x + 17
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
        diag_by_line = self._diag_marks_by_line(tab) if tab else {}
        diag_colors = self._diag_colors()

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
                    font=(self.font_family, self.font_size, "bold"),
                    tags=("fold_mark", f"gutter_line_{linenum}")
                )
            line_number_x = req_width - 8
            is_bookmark = linenum in bookmark_lines
            diag_sev = diag_by_line.get(linenum)
            diag_color = diag_colors.get(diag_sev, (c["line_num_fg"], ""))[0] if diag_sev else None
            if diag_sev:
                ln.create_line(
                    diag_x, y + 2, diag_x, y + height - 2,
                    fill=diag_color, width=3,
                    tags=("gutter_diag", f"gutter_line_{linenum}")
                )
            if is_bookmark:
                ln.create_line(
                    bookmark_x, y + 2, bookmark_x, y + height - 2,
                    fill=bookmark_color, width=3,
                    tags=("gutter_bookmark", f"gutter_line_{linenum}")
                )
            if diag_sev:
                num_color = diag_color
            elif is_bookmark:
                num_color = bookmark_color
            else:
                num_color = c["line_num_fg"]
            ln.create_text(
                line_number_x, y + height // 2,
                anchor="e", text=str(linenum),
                fill=num_color,
                font=(self.font_family, self.font_size),
                tags=("line_number", f"gutter_line_{linenum}")
            )
            if self.show_modified_markers and linenum in modified_lines:
                ln.create_line(
                    modified_x, y, modified_x, y + height,
                    fill=c["modified_bar"], width=2,
                    tags=("gutter_modified", f"gutter_line_{linenum}")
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
    def _atomic_replace_range(self, start, end, new_text, text_widget=None):
        txt = text_widget if text_widget is not None else self.text
        try:
            auto = bool(int(txt.cget("autoseparators")))
        except Exception:
            auto = True
        try:
            txt.edit_separator()
        except tk.TclError:
            pass
        try:
            txt.configure(autoseparators=False)
        except tk.TclError:
            auto = None
        try:
            txt.delete(start, end)
            if new_text:
                txt.insert(start, new_text)
        finally:
            try:
                if auto is not None:
                    txt.configure(autoseparators=auto)
                txt.edit_separator()
            except tk.TclError:
                pass

    def _restore_selection_after_replace(self, start, new_text, had_sel):
        if not had_sel:
            return
        try:
            end = self.text.index(f"{start} + {len(new_text)}c")
            self.text.tag_remove("sel", "1.0", tk.END)
            self.text.tag_add("sel", start, end)
            self.text.mark_set(tk.INSERT, start)
            self.text.see(start)
        except tk.TclError:
            pass

    def _sync_modified_from_clean(self):
        if getattr(self, "read_only_mode", False):
            return
        try:
            idx = self.notebook.index(self.notebook.select())
        except Exception:
            return
        if not (0 <= idx < len(self.tabs)):
            return
        tab = self.tabs[idx]
        clean = tab.get("clean_text")
        if clean is None:
            return
        try:
            cur = self.text.get("1.0", "end-1c")
        except tk.TclError:
            return
        is_mod = cur != clean
        try:
            self.text.edit_modified(False)
        except tk.TclError:
            pass
        if self.modified != is_mod:
            self._set_modified(is_mod)
        elif tab.get("modified") != is_mod:
            tab["modified"] = is_mod
            self._update_tab_label(idx)
            self._update_title()

    def _cancel_pending_recount(self):
        rid = getattr(self, "_recount_id", None)
        if rid is not None:
            try:
                self.root.after_cancel(rid)
            except Exception:
                pass
            self._recount_id = None
    def _refresh_after_history(self):
        self._sync_modified_from_clean()
        if not self._app_running:
            return
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        self._trigger_syntax_highlight(dirty_line=None, full=True)
        self._update_word_highlight()
        try:
            self._cancel_pending_recount()
            self._recount_total_chars()
        except Exception:
            try:
                self._update_status()
            except Exception:
                pass
        for fn_name in ("_update_line_numbers", "_update_caret_line", "_sync_scrollbars"):
            try:
                getattr(self, fn_name)()
            except Exception:
                pass
        try:
            if getattr(self, "show_whitespace", False):
                wid = getattr(self, "_ws_rebuild_id", None)
                if wid is not None:
                    try:
                        self.root.after_cancel(wid)
                    except Exception:
                        pass
                self._ws_rebuild_id = self.root.after_idle(self._update_whitespace_tags)
        except Exception:
            pass
        try:
            self._schedule_function_list_refresh()
        except Exception:
            pass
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
        if sel_rng:
            try:
                cnt = self.text.count(sel_rng[0], sel_rng[1], "chars")
                if isinstance(cnt, (tuple, list)):
                    sel_len = int(cnt[0]) if cnt else 0
                else:
                    sel_len = int(cnt or 0)
            except Exception:
                sel_len = len(self.text.get(sel_rng[0], sel_rng[1]))
        enc_display = self.file_encoding_display if self.filename is not None else "Not saved"
        ro_status = "[READ-ONLY LARGE FILE] " if self.read_only_mode else ""
        lang_display = self._current_language or ""
        progress_text = getattr(self, "_highlight_progress_text", "")
        if progress_text:
            lang_display = (lang_display + "  " if lang_display else "") + progress_text
        self.status_left.config(text=f"{ro_status}Line {line}, Col {int(col)+1}     {self.line_ending}     {lang_display}")
        right_text = f"Total: {total} chars   Encoding: {enc_display}   Zoom: {self.zoom_percent}%"
        if sel_len > 0: right_text += f"       Selected: {sel_len}"
        try:
            mc_extras = len(getattr(self.text, "_mc_extra", []) or [])
        except Exception:
            mc_extras = 0
        if mc_extras > 0:
            right_text += f"       Cursors: {mc_extras + 1}"
        if getattr(self.macro_recorder, "recording", False):
            right_text = "● REC       " + right_text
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
            if getattr(self, "live_follow", False) and not any(t.get("modified") for t in tabs):
                self._file_sigs[key] = sig
                self._reload_tabs_from_disk(tabs)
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
    def show_goto_line(self, event=None):
        if self._mc_has_extras():
            self._mc_clear()
        max_line = int(self.text.index("end-1c").split(".")[0])
        dlg = GoToLineDialog(self.root, max_line, dark=self.dark_on)
        if dlg.result is not None:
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
        tab_data["clean_text"] = content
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
        self._clear_diag_marks(tab_data)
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
                    self._apply_diagnostic_tags(tab_data)
                    self._refresh_tab_gutter(tab_data)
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
                prev_state = None
                try:
                    prev_state = str(widget.cget("state"))
                    if prev_state == "disabled":
                        widget.configure(state="normal")
                    widget.insert(tk.END, content[pos:end])
                except tk.TclError:
                    stop_loading()
                    return
                finally:
                    if prev_state == "disabled":
                        try:
                            widget.configure(state="disabled")
                        except tk.TclError:
                            pass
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
    def _find_existing_tab_for_path(self, path):
        if not path:
            return None, None
        try:
            key = os.path.normcase(os.path.abspath(path))
        except Exception:
            key = path
        for pane in getattr(self, "_panes", []):
            for tab in pane.get("tabs", []):
                fn = tab.get("filename")
                if not fn:
                    continue
                try:
                    fn_key = os.path.normcase(os.path.abspath(fn))
                except Exception:
                    fn_key = fn
                if fn_key == key:
                    return pane, tab
        if not getattr(self, "_panes", None):
            for tab in getattr(self, "tabs", []):
                fn = tab.get("filename")
                if fn and os.path.normcase(os.path.abspath(fn)) == key:
                    return None, tab
        return None, None

    def _activate_existing_or_open(self, path):
        if is_binary_file(path):
            self.open_binary_file(path)
            return None
        pane, tab = self._find_existing_tab_for_path(path)
        if tab is not None:
            if pane is not None:
                self._activate_tab_sync(pane, tab, focus=True)
            else:
                try:
                    idx = self.tabs.index(tab)
                    self.notebook.select(idx)
                except Exception:
                    idx = -1
                if 0 <= idx < len(self.tabs):
                    self.notebook.select(idx)
                    self._on_tab_changed()
                    self._focus_active_editor()
            return tab
        return self.add_new_tab(filename=path)

    def new_file(self, event=None):
        self.add_new_tab()
        return "break"
    def open_file(self, event=None):
        path = filedialog.askopenfilename(title="Open File", filetypes=FILE_TYPES)
        if not path:
            return "break"
        self._activate_existing_or_open(path)
        return "break"
    def open_binary_file_dialog(self, event=None):
        path = filedialog.askopenfilename(
            parent=self.root, title="Open Binary File", filetypes=BINARY_FILE_TYPES
        )
        if path:
            self.open_binary_file(path)
        return "break"
    def open_binary_file(self, path):
        try:
            norm = os.path.normcase(os.path.abspath(path))
        except Exception:
            norm = path
        wins = getattr(self, "_binary_windows", None)
        if wins is None:
            wins = {}
            self._binary_windows = wins
        existing = wins.get(norm)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.deiconify()
                    existing.lift()
                    existing.focus_force()
                    return existing
            except tk.TclError:
                pass
            wins.pop(norm, None)
        def on_close(win):
            for k, v in list(wins.items()):
                if v is win:
                    wins.pop(k, None)
        def on_saved(win, new_path):
            for k, v in list(wins.items()):
                if v is win:
                    wins.pop(k, None)
            try:
                wins[os.path.normcase(os.path.abspath(new_path))] = win
                self._add_recent_file(new_path)
            except Exception:
                pass
        win = BinaryEditorWindow(
            self.root, path=path, dark=self.dark_on,
            on_close=on_close, on_saved=on_saved
        )
        if win.load_ok:
            wins[norm] = win
            try:
                self._add_recent_file(os.path.abspath(path))
            except Exception:
                pass
        return win

    def _open_recent_path(self, path):
        if is_binary_file(path):
            self.open_binary_file(path)
            return
        pane, tab = self._find_existing_tab_for_path(path)
        if tab is not None:
            self._activate_existing_or_open(path)
            return
        if not self._confirm_discard(): return
        if self.find_dialog and self.find_dialog.winfo_exists():
            self.find_dialog.destroy()
            self.find_dialog = None
        self._activate_existing_or_open(path)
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
        try:
            idx_clean = self.notebook.index(self.notebook.select())
            if 0 <= idx_clean < len(self.tabs):
                self.tabs[idx_clean]["clean_text"] = self.text.get("1.0", "end-1c")
        except Exception:
            pass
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
        for win in list(getattr(self, "_binary_windows", {}).values()):
            try:
                if win.winfo_exists() and not win.maybe_close():
                    return
            except tk.TclError:
                pass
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
            self._stop_running_program(silent=True)
        except Exception:
            pass
        try:
            self._cancel_pending_loads()
        except Exception:
            pass
        for cancel_fn in ("_cancel_whitespace_jobs", "_cancel_word_jobs",
                          "_cancel_function_scan", "_cancel_bracket_match", "_cancel_ac_job",
                          "_cancel_md_preview_scan"):
            try:
                getattr(self, cancel_fn)()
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
        pm = getattr(self, "plugin_manager", None)
        if pm is not None:
            try:
                pm.shutdown()
            except Exception:
                pass
        finish = getattr(self, "_host_close_finish", None)
        if callable(finish):
            finish()
        else:
            self.root.destroy()
    def _edit_cmd_undo(self):
        self._prepare_edit_for_replace()
        try:
            self.text.edit_undo()
        except tk.TclError:
            return
        self._refresh_after_history()
    def _edit_cmd_redo(self):
        self._prepare_edit_for_replace()
        try:
            self.text.edit_redo()
        except tk.TclError:
            return
        self._refresh_after_history()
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
        if self.read_only_mode:
            return "break"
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
    def _toggle_comment_prefix_text(self, text, prefix):
        lines = text.split("\n")
        nonblank = [ln for ln in lines if ln.strip()]
        if not nonblank or not prefix:
            return text
        def _is_commented(ln):
            return ln.lstrip(" \t").startswith(prefix)
        if all(_is_commented(ln) for ln in nonblank):
            out = []
            for ln in lines:
                s = ln.lstrip(" \t")
                indent = ln[:len(ln) - len(s)]
                if s.startswith(prefix):
                    rest = s[len(prefix):]
                    if rest.startswith(" "):
                        rest = rest[1:]
                    out.append(indent + rest)
                else:
                    out.append(ln)
            return "\n".join(out)
        indents = [len(ln) - len(ln.lstrip(" \t")) for ln in nonblank]
        min_indent = min(indents) if indents else 0
        out = []
        for ln in lines:
            if ln.strip():
                out.append(ln[:min_indent] + prefix + " " + ln[min_indent:])
            else:
                out.append(ln)
        return "\n".join(out)
    def _toggle_block_markers_text(self, text, start_marker, end_marker):
        if not text or not start_marker or not end_marker:
            return text
        lead_len = len(text) - len(text.lstrip())
        trail_len = len(text) - len(text.rstrip())
        core_end = len(text) - trail_len if trail_len else len(text)
        core_text = text[lead_len:core_end]
        if (len(core_text) >= len(start_marker) + len(end_marker)
                and core_text.startswith(start_marker) and core_text.endswith(end_marker)):
            inner = core_text[len(start_marker):len(core_text) - len(end_marker)]
            if len(inner) >= 2 and inner.startswith(" ") and inner.endswith(" "):
                inner = inner[1:-1]
            new_core = inner
        else:
            new_core = start_marker + " " + core_text + " " + end_marker
        return text[:lead_len] + new_core + text[core_end:]
    def toggle_comment_lines(self, event=None):
        if self.read_only_mode:
            return "break"
        is_cpp = detect_cpp(self.filename)
        prefix = None
        if is_cpp:
            pass
        else:
            udl = self._active_udl_def()
            if not udl or not udl.get("line_comments"):
                return "break"
            prefix = udl["line_comments"][0]
        if self._mc_has_extras():
            self._mc_clear()
        self._reveal_folds_for_selection()
        start_line, end_line = self._get_selection_or_cursor_lines()
        self._expand_folds_for_lines(start_line, end_line, include_start=True)
        original_text = self.text.get(f"{start_line}.0", f"{end_line}.end")
        if is_cpp:
            new_text = self.core.toggle_comment(original_text)
        else:
            new_text = self._toggle_comment_prefix_text(original_text, prefix)
        had_sel = bool(self.text.tag_ranges("sel"))
        if new_text != original_text:
            self._atomic_replace_range(f"{start_line}.0", f"{end_line}.end", new_text)
            self._restore_selection_after_replace(f"{start_line}.0", new_text, had_sel)
        self._highlight_code()
        self._update_line_numbers()
        self._update_caret_line()
        self._recount_total_chars()
        self._macro_record_cursor_state()
        self._focus_active_editor()
        return "break"
    def toggle_block_comment_lines(self, event=None):
        if self.read_only_mode:
            return "break"
        is_cpp = detect_cpp(self.filename)
        bstart = bend = None
        if not is_cpp:
            udl = self._active_udl_def()
            if not udl or not udl.get("block_comment_start") or not udl.get("block_comment_end"):
                return "break"
            bstart = udl["block_comment_start"]
            bend = udl["block_comment_end"]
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
        if is_cpp:
            new_text = self.core.toggle_block_comment(original_text)
        else:
            new_text = self._toggle_block_markers_text(original_text, bstart, bend)
        try:
            if new_text != original_text:
                self._atomic_replace_range(start, end, new_text)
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
        self._recount_total_chars()
        self._macro_record_cursor_state()
        self._focus_active_editor()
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
        had_sel = bool(self.text.tag_ranges("sel"))
        self._suppress_modified = True
        self._atomic_replace_range(f"{start_line}.0", f"{end_line}.end", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._restore_selection_after_replace(f"{start_line}.0", new_text, had_sel)
        self._update_line_numbers()
        self._update_status()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        self._focus_active_editor()
        return "break"
    def remove_duplicate_lines(self, event=None):
        if self.read_only_mode: return "break"
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line <= start_line: return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.remove_duplicate_lines(original)
        if new_text == original: return "break"
        had_sel = bool(self.text.tag_ranges("sel"))
        self._suppress_modified = True
        self._atomic_replace_range(f"{start_line}.0", f"{end_line}.end", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._restore_selection_after_replace(f"{start_line}.0", new_text, had_sel)
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._update_line_numbers()
        self._recount_total_chars()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        self._focus_active_editor()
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
            self._atomic_replace_range("1.0", tk.END, new_text)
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
        self._recount_total_chars()
        self._update_caret_line()
        self._trigger_syntax_highlight()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        self._focus_active_editor()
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
        if self.read_only_mode:
            return "break"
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
                                                prepare_edit_callback=prepare,
                                                close_callback=self._on_find_dialog_closed)
        return "break"
    def _on_find_dialog_closed(self, dlg):
        if getattr(self, "find_dialog", None) is dlg:
            self.find_dialog = None
    def show_find_in_files(self, event=None):
        if self._mc_has_extras():
            self._mc_clear()
        folder = getattr(self, "workspace_folder", "") or ""
        if not folder or not os.path.isdir(folder):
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
        txt = self.text
        if txt is None:
            return "break"
        self._cancel_md_preview_scan()
        try:
            cnt = txt.count("1.0", "end-1c", "chars")
            if isinstance(cnt, (tuple, list)):
                total_chars = int(cnt[0]) if cnt else 0
            else:
                total_chars = int(cnt or 0)
        except Exception:
            total_chars = len(txt.get("1.0", "end-1c"))
        if total_chars <= 0:
            return "break"
        if total_chars > STAGED_HIGHLIGHT_THRESHOLD:
            self._md_preview_layer_token += 1
            token = self._md_preview_layer_token
            job = {
                "widget": txt,
                "token": token,
                "next_idx": "1.0",
                "chunk_chars": 262144,
                "parts": [],
                "after_id": None,
                "poll_id": None,
                "cancelled": False,
            }
            self._md_preview_job = job
            self._md_preview_read_step(job, token)
            return "break"
        content = txt.get("1.0", "end-1c")
        if not content.strip(): return "break"
        try:
            html_body = self.core.markdown_to_html(content)
        except Exception as e:
            ModernMessageBox(self.root, "Preview Error", f"Render failed:\n{e}", dark=self.dark_on)
            return "break"
        if html_body is None:
            ModernMessageBox(self.root, "Preview Error", "Markdown rendering failed.", dark=self.dark_on)
            return "break"
        self._launch_markdown_preview(html_body)
        return "break"
    def _cancel_md_preview_scan(self):
        self._md_preview_layer_token = getattr(self, "_md_preview_layer_token", 0) + 1
        job = getattr(self, "_md_preview_job", None)
        self._md_preview_job = None
        if not job:
            return
        job["cancelled"] = True
        for key in ("after_id", "poll_id"):
            aid = job.get(key)
            if aid:
                job[key] = None
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
    def _md_preview_read_step(self, job, token):
        if job.get("cancelled") or self._md_preview_job is not job or self._md_preview_layer_token != token:
            return
        job["after_id"] = None
        if not self._app_running or not self.root.winfo_exists():
            self._cancel_md_preview_scan()
            return
        txt = job["widget"]
        try:
            if not txt.winfo_exists():
                self._cancel_md_preview_scan()
                return
        except tk.TclError:
            self._cancel_md_preview_scan()
            return
        req = job["chunk_chars"]
        start = job["next_idx"]
        end_raw = f"{start}+{req}c"
        try:
            actual_end = txt.index(end_raw)
            chunk = txt.get(start, end_raw)
        except tk.TclError:
            self._cancel_md_preview_scan()
            return
        if chunk:
            job["parts"].append(chunk)
            job["next_idx"] = actual_end
        if len(chunk) < req:
            self._md_preview_finish_read(job, token)
            return
        job["after_id"] = self.root.after(1, lambda: self._md_preview_read_step(job, token))
    def _md_preview_finish_read(self, job, token):
        if job.get("cancelled") or self._md_preview_job is not job or self._md_preview_layer_token != token:
            return
        content = "".join(job.get("parts") or [])
        job["parts"] = None
        if not content.strip():
            self._cancel_md_preview_scan()
            return
        q = queue.Queue()
        job["queue"] = q
        core = self.core
        def worker():
            try:
                res = core.markdown_to_html(content)
                q.put((True, res))
            except Exception as exc:
                q.put((False, exc))
        th = threading.Thread(target=worker, daemon=True)
        job["thread"] = th
        th.start()
        self._md_preview_poll_render(job, token)
    def _md_preview_poll_render(self, job, token):
        if job.get("cancelled") or self._md_preview_job is not job or self._md_preview_layer_token != token:
            return
        job["poll_id"] = None
        try:
            ok, payload = job["queue"].get_nowait()
        except queue.Empty:
            job["poll_id"] = self.root.after(20, lambda: self._md_preview_poll_render(job, token))
            return
        self._md_preview_job = None
        if not self._app_running or not self.root.winfo_exists():
            return
        if not ok:
            ModernMessageBox(self.root, "Preview Error", f"Render failed:\n{payload}", dark=self.dark_on)
            return
        if payload is None:
            ModernMessageBox(self.root, "Preview Error", "Markdown rendering failed.", dark=self.dark_on)
            return
        self._launch_markdown_preview(payload)
    def _launch_markdown_preview(self, html_body):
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

    def _cancel_pending_syntax_delay(self):
        sid = self._syntax_delay_id
        if sid is not None:
            try:
                self.root.after_cancel(sid)
            except tk.TclError:
                pass
            self._syntax_delay_id = None

    def _highlight_code(self):
        self._cancel_pending_syntax_delay()
        self._highlight_code_incremental(full=True)

    def _run_pending_syntax_highlight(self):
        self._syntax_delay_id = None
        full = self._pending_full_highlight
        dirty = self._pending_dirty_line
        self._pending_full_highlight = False
        self._pending_dirty_line = None
        if not self._app_running:
            return
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        self._highlight_code_incremental(dirty_line=dirty, full=full)

    def _trigger_syntax_highlight(self, dirty_line=None, full=False):
        if not full and self._syntax_delay_id is not None and self._pending_full_highlight:
            full = True
        self._pending_dirty_line = dirty_line
        self._pending_full_highlight = bool(full)
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            tab = self.tabs[idx]
            tab["_edit_seq"] = tab.get("_edit_seq", 0) + 1
        self._cancel_staged_highlight(clear_states=True)
        self._cancel_pending_syntax_delay()
        self._syntax_delay_id = self.root.after(180, self._run_pending_syntax_highlight)

    def _text_char_count(self, txt):
        try:
            res = txt.count("1.0", "end-1c", "chars")
            if isinstance(res, (tuple, list)):
                return int(res[0]) if res else 0
            if res is None:
                return 0
            return int(res)
        except Exception:
            try:
                return len(txt.get("1.0", "end-1c"))
            except tk.TclError:
                return 0

    def _apply_syntax_ranges_widget(self, txt, ranges, start_line, use_text, line_starts=None):
        if not ranges:
            return
        mapped = self.core.map_syntax_ranges(use_text, ranges, start_line)
        self._apply_mapped_syntax_ranges_widget(txt, mapped)

    def _apply_mapped_syntax_ranges_widget(self, txt, ranges):
        if not ranges:
            return
        by_tag = {}
        for l1, c1, l2, c2, tid in ranges:
            tag_name = TAG_BY_ID.get(tid)
            if not tag_name:
                continue
            lst = by_tag.setdefault(tag_name, [])
            lst.append(f"{l1}.{c1}")
            lst.append(f"{l2}.{c2}")
        for tag_name, coords in by_tag.items():
            for k in range(0, len(coords), 1000):
                try:
                    txt.tag_add(tag_name, *coords[k:k + 1000])
                except tk.TclError:
                    pass
            try:
                txt.tag_raise(tag_name)
            except tk.TclError:
                pass

    def _staged_highlight_active(self):
        return bool(getattr(self, "_staged_highlight_current", None) or getattr(self, "_staged_highlight_jobs", None))

    def _release_staged_session(self, job):
        if not job:
            return
        session = job.get("session")
        if session:
            try:
                self.core.highlight_session_destroy(session)
            except Exception:
                pass
            job["session"] = None

    def _clear_staged_progress(self):
        if getattr(self, "_highlight_progress_text", ""):
            self._highlight_progress_text = ""
            try:
                self._update_status()
            except Exception:
                pass

    def _cancel_staged_highlight(self, clear_states=True):
        self._staged_highlight_token = getattr(self, "_staged_highlight_token", 0) + 1
        cur = getattr(self, "_staged_highlight_current", None)
        jobs = list(getattr(self, "_staged_highlight_jobs", []) or [])
        if cur is not None:
            jobs.append(cur)
        for job in jobs:
            aid = job.get("after_id")
            if aid is not None:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
                job["after_id"] = None
            session = job.get("session")
            if session:
                try:
                    self.core.highlight_session_destroy(session)
                except Exception:
                    pass
                job["session"] = None
            if clear_states:
                tab = job.get("tab")
                if tab is not None:
                    tab["line_states"] = []
                    tab["fold_starts"] = {}
                    tab["_highlighting_partial"] = False
        self._staged_highlight_current = None
        self._staged_highlight_jobs = []
        self._clear_staged_progress()

    def _make_staged_highlight_job(self, tab):
        txt = tab.get("text")
        if txt is None or not self.syntax_enabled:
            return None
        try:
            if not txt.winfo_exists():
                return None
            total_lines = int(txt.index("end-1c").split(".")[0])
        except Exception:
            return None
        total_chars = self._text_char_count(txt)
        if total_chars <= 0:
            return None
        filename = tab.get("filename") or ""
        forced = _normalize_forced_lexer(tab.get("forced_lexer_name"))
        lang_name = self.core.get_language_name(filename, forced) or ""
        session = self.core.highlight_session_create(filename, forced)
        if not session:
            return None
        return {
            "tab": tab, "widget": txt, "total_lines": total_lines, "total_chars": total_chars,
            "next_line": 1, "chunk_lines": 500, "session": session,
            "lang_name": lang_name, "filename": filename, "forced": forced,
            "edit_seq": tab.get("_edit_seq", 0), "after_id": None,
            "last_pct": -1, "started": time.perf_counter(),
        }

    def _start_staged_highlight(self, specs):
        self._cancel_staged_highlight(clear_states=True)
        jobs = []
        for _pane, tab in specs:
            if tab not in self._all_tabs():
                continue
            job = self._make_staged_highlight_job(tab)
            if job is not None:
                jobs.append(job)
        if not jobs:
            return False
        self._staged_highlight_jobs = jobs
        self._run_next_staged_job()
        return True

    def _start_staged_for_visible_panes(self):
        specs = []
        for pane, tab in self._pane_visible_tabs():
            txt = tab.get("text")
            if txt is None or not self.syntax_enabled:
                continue
            try:
                if not txt.winfo_exists():
                    continue
            except Exception:
                continue
            chars = self._text_char_count(txt)
            if chars <= 0:
                continue
            if chars > STAGED_HIGHLIGHT_THRESHOLD:
                specs.append((pane, tab))
        if specs:
            return self._start_staged_highlight(specs)
        return False

    def _run_next_staged_job(self):
        if not getattr(self, "_app_running", True):
            return
        jobs = getattr(self, "_staged_highlight_jobs", None) or []
        if not jobs:
            self._staged_highlight_current = None
            self._clear_staged_progress()
            return
        job = jobs.pop(0)
        self._staged_highlight_jobs = jobs
        self._staged_highlight_current = job
        tab = job["tab"]
        txt = job["widget"]
        try:
            if not self.root.winfo_exists() or not txt.winfo_exists() or tab not in self._all_tabs():
                self._release_staged_session(job)
                self._staged_highlight_current = None
                self._run_next_staged_job()
                return
        except Exception:
            self._release_staged_session(job)
            self._staged_highlight_current = None
            self._run_next_staged_job()
            return
        for tag_name in set(TAG_BY_ID.values()):
            try:
                txt.tag_remove(tag_name, "1.0", tk.END)
            except tk.TclError:
                pass
        tab["line_states"] = []
        tab["fold_starts"] = {}
        tab["_highlighting_partial"] = True
        lang = job["lang_name"]
        tab["current_language"] = lang
        if txt is getattr(self, "text", None):
            self._current_language = lang
        self._set_staged_progress(job, 0)
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=self._staged_highlight_token: self._staged_highlight_step(j, t)
            )
        except tk.TclError:
            self._release_staged_session(job)
            self._staged_highlight_current = None

    def _set_staged_progress(self, job, pct):
        last = job.get("last_pct", -1)
        if pct == last:
            return
        if last >= 0 and pct < 100 and pct - last < 5:
            return
        job["last_pct"] = pct
        if job["widget"] is getattr(self, "text", None):
            self._highlight_progress_text = f"Highlighting {pct}%"
            try:
                self._update_status()
            except Exception:
                pass

    def _finish_staged_job(self, job):
        tab = job["tab"]
        txt = job["widget"]
        job["after_id"] = None
        self._staged_highlight_current = None
        self._clear_staged_progress()
        session = job.get("session")
        states = []
        folds = {}
        if session:
            try:
                states = self.core.highlight_session_states(session)
                folds = self.core.highlight_session_folds(session)
            except Exception:
                states = []
                folds = {}
            try:
                self.core.highlight_session_destroy(session)
            except Exception:
                pass
            job["session"] = None
        try:
            alive = txt.winfo_exists() and tab in self._all_tabs()
        except Exception:
            alive = False
        if not alive:
            self._run_next_staged_job()
            return
        total = job["total_lines"]
        if len(states) < total:
            pad = states[-1] if states else NpLexerState()
            states.extend([pad] * (total - len(states)))
        elif len(states) > total:
            states = states[:total]
        tab["line_states"] = states
        tab["fold_starts"] = folds
        tab["_highlighting_partial"] = False
        tab["current_language"] = job["lang_name"]
        if txt is getattr(self, "text", None):
            self._current_language = job["lang_name"]
            try:
                self._update_status()
            except Exception:
                pass
        try:
            self._sync_folded_from_marks(tab)
            self._apply_fold_tags(tab)
        except Exception:
            pass
        self._refresh_tab_gutter(tab)
        self._run_next_staged_job()

    def _staged_highlight_step(self, job, token):
        if token != getattr(self, "_staged_highlight_token", 0):
            return
        if job is not getattr(self, "_staged_highlight_current", None):
            return
        job["after_id"] = None
        if not getattr(self, "_app_running", True):
            self._cancel_staged_highlight(clear_states=False)
            return
        tab = job["tab"]
        txt = job["widget"]
        try:
            if not self.root.winfo_exists() or not txt.winfo_exists() or tab not in self._all_tabs():
                self._cancel_staged_highlight(clear_states=False)
                return
            total_lines_now = int(txt.index("end-1c").split(".")[0])
        except Exception:
            self._cancel_staged_highlight(clear_states=False)
            return
        if tab.get("_edit_seq", 0) != job["edit_seq"] or total_lines_now != job["total_lines"]:
            self._cancel_staged_highlight(clear_states=True)
            return
        if not self.syntax_enabled:
            self._cancel_staged_highlight(clear_states=True)
            return
        session = job.get("session")
        if not session:
            self._cancel_staged_highlight(clear_states=True)
            return
        start_line = job["next_line"]
        end_line = min(job["total_lines"], start_line + max(10, int(job["chunk_lines"])) - 1)
        end_idx = f"{end_line + 1}.0" if end_line < job["total_lines"] else "end-1c"
        t0 = time.perf_counter()
        try:
            chunk_text = txt.get(f"{start_line}.0", end_idx)
        except tk.TclError:
            self._cancel_staged_highlight(clear_states=False)
            return
        n_lines = end_line - start_line + 1
        mapped_ranges = self.core.highlight_session_feed(session, chunk_text, n_lines)
        self._apply_mapped_syntax_ranges_widget(txt, mapped_ranges)
        job["next_line"] = end_line + 1
        dt = time.perf_counter() - t0
        chunk_lines = int(job["chunk_lines"])
        if dt > 0.035:
            chunk_lines = max(20, int(chunk_lines * (0.018 / max(dt, 0.001))))
        elif dt < 0.014:
            chunk_lines = min(1500, chunk_lines + max(150, chunk_lines // 2))
        job["chunk_lines"] = chunk_lines
        pct = int(job["next_line"] * 100 / max(1, job["total_lines"]))
        self._set_staged_progress(job, pct)
        if job["next_line"] > job["total_lines"]:
            self._finish_staged_job(job)
            return
        try:
            job["after_id"] = self.root.after_idle(
                lambda j=job, t=token: self._staged_highlight_step(j, t)
            )
        except tk.TclError:
            self._cancel_staged_highlight(clear_states=False)
    def _compute_highlight_folds(self, start_line, end_line, use_text, ranges_use,
                                 lang_name, old_folds, delta, old_k, total_lines,
                                 full, reached_end):
        return self.core.compute_folds(
            start_line, end_line, use_text, ranges_use, lang_name,
            old_folds, delta, old_k, total_lines, full, reached_end
        )

    def _highlight_code_incremental(self, dirty_line=None, full=False):
        self._cancel_staged_highlight(clear_states=True)
        if not getattr(self, "text", None):
            self._update_status()
            return
        if not self.syntax_enabled:
            self._clear_syntax_tags()
            self._current_language = ""
            idx = self.notebook.index(self.notebook.select())
            if 0 <= idx < len(self.tabs):
                tab = self.tabs[idx]
                tab["current_language"] = ""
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
        total_chars = self._text_char_count(self.text)
        total_lines = int(self.text.index("end-1c").split(".")[0])

        if total_chars <= 0:
            self._clear_syntax_tags()
            tab["line_states"] = []
            tab["fold_starts"] = {}
            tab["folded_starts"].clear()
            self._current_language = ""
            tab["current_language"] = ""
            self._update_status()
            self._update_line_numbers()
            return
        old_states_check = list(tab.get("line_states") or [])
        full_needed = bool(full or not old_states_check)
        if not full_needed:
            dl = dirty_line
            if dl is None:
                try:
                    dl = int(self.text.index(tk.INSERT).split(".")[0])
                except Exception:
                    dl = 1
            dl = max(1, min(int(dl), total_lines))
            if max(1, dl - 1) - 1 > len(old_states_check):
                full_needed = True
        if full_needed and total_chars > STAGED_HIGHLIGHT_THRESHOLD:
            if self._start_staged_for_visible_panes():
                return
        content = self.text.get("1.0", "end-1c")

        forced = _normalize_forced_lexer(self._forced_lexer_name)

        lang_name = self.core.get_language_name(self.filename or "", forced) or ""
        self._current_language = lang_name
        tab["current_language"] = lang_name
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

        if ranges_use:
            self._apply_syntax_ranges_widget(
                self.text, ranges_use, start_line, use_text
            )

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
    def _clear_bookmarks_in_tab(self, tab):
        if not tab:
            return
        txt = tab.get("text")
        if txt is None:
            return
        for mark_name in list(tab.get("bookmarks", [])):
            try:
                txt.mark_unset(mark_name)
            except tk.TclError:
                pass
        tab["bookmarks"] = []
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
        if self.active_menu:
            self.active_menu.destroy()
            self.active_menu = None
            self.current_menu_btn = None
            self._highlight_btn(None)
        before = {ln for ln, _m in self._bookmark_entries(tab)}
        is_bookmarked = line in before
        def toggle_this(t=tab, l=line):
            self._toggle_bookmark_at_line(t, l)
        def no_marks(t=tab):
            return not bool(self._bookmark_entries(t))
        items = [
            ("Remove Bookmark" if is_bookmarked else "Add Bookmark", "", toggle_this),
            None,
            ("Bookmark List...", "Ctrl+Shift+G", self.show_bookmark_list),
            ("Go to Next Bookmark", "F2", lambda: self._goto_relative_bookmark(1), None, lambda t=tab: no_marks(t)),
            ("Go to Previous Bookmark", "Shift+F2", lambda: self._goto_relative_bookmark(-1), None, lambda t=tab: no_marks(t)),
            ("Clear Bookmarks", "", lambda t=tab: self._clear_bookmarks_in_tab(t), None, lambda t=tab: no_marks(t)),
        ]
        x, y = int(getattr(event, "x_root", 0)), int(getattr(event, "y_root", 0))
        try:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            x = min(max(0, x), max(0, sw - 280))
            y = min(max(0, y), max(0, sh - 260))
        except tk.TclError:
            pass
        self.active_menu = CustomMenu(self.root, items, dark=self.dark_on, x=x, y=y, owner=self)
        self.current_menu_btn = None
        return "break"
    def _current_tab_data(self):
        try:
            if self.tabs:
                idx = self.notebook.index(self.notebook.select())
                if 0 <= idx < len(self.tabs):
                    return self.tabs[idx]
        except Exception:
            pass
        return None
    def _bookmark_preview(self, tab, line):
        txt = tab.get("text") if tab else None
        if txt is None:
            return ""
        try:
            text = txt.get(f"{line}.0", f"{line}.end")
        except tk.TclError:
            return ""
        text = text.strip().replace("\t", "    ")
        if len(text) > 110:
            text = text[:107] + "..."
        return text
    def show_bookmark_list(self, event=None):
        if self._mc_has_extras():
            self._mc_clear()
        tab = self._current_tab_data()
        if tab is None:
            return "break"
        def collect_entries():
            entries = self._bookmark_entries(tab)
            return [(line, self._bookmark_preview(tab, line)) for line, _mark in entries]
        dlg = BookmarkListDialog(
            self.root, collect_entries, dark=self.dark_on,
            on_remove=lambda line: self._remove_bookmark_at_line(tab, line),
            on_clear=lambda: self._clear_bookmarks_in_tab(tab),
        )
        if dlg.result is not None:
            self._jump_to_bookmark_line(tab, dlg.result)
        return "break"
    def toggle_bookmark_at_cursor(self, event=None):
        tab = self._current_tab_data()
        if tab is None or tab.get("text") is None:
            return "break"
        try:
            line = int(tab["text"].index(tk.INSERT).split(".")[0])
        except tk.TclError:
            return "break"
        self._toggle_bookmark_at_line(tab, line)
        return "break"
    def clear_bookmarks_current_tab(self, event=None):
        tab = self._current_tab_data()
        if tab is not None:
            self._clear_bookmarks_in_tab(tab)
        return "break"
    def _remove_bookmark_at_line(self, tab, line):
        if not tab or tab.get("text") is None:
            return
        txt = tab.get("text")
        keep = []
        for ln, mark in self._bookmark_entries(tab):
            if ln == line:
                try:
                    txt.mark_unset(mark)
                except tk.TclError:
                    pass
            else:
                keep.append(mark)
        tab["bookmarks"] = keep
        self._apply_bookmark_tags(tab)
        self._refresh_tab_gutter(tab)
    def _jump_to_bookmark_line(self, tab, line):
        if not tab:
            return "break"
        txt = tab.get("text")
        if txt is None:
            return "break"
        pane = self._pane_for_tab(tab)
        if pane is not None and (pane is not self._active_pane or getattr(self, "text", None) is not txt):
            try:
                self._activate_tab_sync(pane, tab, focus=False)
            except Exception:
                pass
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
    def _goto_bookmark(self, index, event=None):
        tab = self._current_tab_data()
        entries = self._bookmark_entries(tab)
        if not (0 <= index < len(entries)):
            return "break"
        return self._jump_to_bookmark_line(tab, entries[index][0])
    def _goto_relative_bookmark(self, direction, event=None):
        tab = self._current_tab_data()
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
        udl_names = [d["name"] for d in getattr(self, "user_languages", [])]
        dlg = LanguageSelectDialog(self.root, current_name=cur, dark=self.dark_on, udl_names=udl_names)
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
                "padding:16px;white-space:pre-wrap;}</style>"
                f"</head><body>{body}</body></html>"
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(full_html)
        except Exception as e:
            ModernMessageBox(self.root, "Export Failed", f"Failed to export:\n{e}", dark=self.dark_on)
            return "break"
        ModernMessageBox(self.root, "Export HTML", f"Exported to:\n{path}", dark=self.dark_on)
        return "break"
    def add_line_numbers(self, event=None):
        if self.read_only_mode:
            return "break"
        self._prepare_edit_for_replace()
        start_line, end_line = self._get_selection_or_all_lines()
        if end_line < start_line:
            return "break"
        original = self.text.get(f"{start_line}.0", f"{end_line}.end")
        new_text = self.core.add_line_numbers(original, 1)
        had_sel = bool(self.text.tag_ranges("sel"))
        self._suppress_modified = True
        self._atomic_replace_range(f"{start_line}.0", f"{end_line}.end", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._restore_selection_after_replace(f"{start_line}.0", new_text, had_sel)
        self._recount_total_chars()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._update_line_numbers()
        self._focus_active_editor()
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
        had_sel = bool(self.text.tag_ranges("sel"))
        self._suppress_modified = True
        self._atomic_replace_range(f"{start_line}.0", f"{end_line}.end", new_text)
        self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        self._restore_selection_after_replace(f"{start_line}.0", new_text, had_sel)
        self._recount_total_chars()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._update_line_numbers()
        self._focus_active_editor()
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
            self._atomic_replace_range(s, e, new)
        finally:
            self._suppress_modified = False
        self.text.edit_modified(False)
        self._set_modified(True)
        if has_sel:
            try:
                self.text.tag_remove("sel", "1.0", tk.END)
                self.text.tag_add("sel", s, f"{s}+{len(new)}c")
            except tk.TclError: pass
        self._update_status()
        self._macro_refresh_snapshot()
        self._macro_record_cursor_state()
        idx = self.notebook.index(self.notebook.select())
        if 0 <= idx < len(self.tabs):
            self._clear_all_folds(self.tabs[idx])
        self._focus_active_editor()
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
    app._activate_existing_or_open(path)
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
    def finish_host_window(win, app):
        try:
            win.destroy()
        except Exception:
            pass
        if app in window_list:
            window_list.remove(app)
        if len(window_list) == 0:
            try:
                dummy_root.quit()
            except Exception:
                pass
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
        pm = getattr(app, "plugin_manager", None)
        if pm is not None:
            try:
                pm.shutdown()
            except Exception:
                pass
        finish_host_window(win, app)
    def create(filename=None, restore_session=True, payload=None):
        win = tk.Toplevel(dummy_root)
        win.withdraw() 
        app = Notepad(win, restore_session=restore_session)
        window_list.append(app)
        app._host_close_finish = lambda w=win, a=app: finish_host_window(w, a)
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
