import os
import tkinter as tk
from tkinter import filedialog
from .binary_core import get_binary_core
from .binary_window import BinaryEditorWindow, BINARY_FILE_TYPES, is_binary_file

_api = None
_windows = {}


def _norm(path):
    try:
        return os.path.normcase(os.path.abspath(path))
    except Exception:
        return path


def _sync_windows():
    for key, win in list(_windows.items()):
        try:
            if not win.winfo_exists():
                _windows.pop(key, None)
        except tk.TclError:
            _windows.pop(key, None)


def open_file(path):
    _sync_windows()
    key = _norm(path)
    existing = _windows.get(key)
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.deiconify()
                existing.lift()
                existing.focus_force()
                return existing
        except tk.TclError:
            pass
        _windows.pop(key, None)

    def on_close(win):
        for k, v in list(_windows.items()):
            if v is win:
                _windows.pop(k, None)

    def on_saved(win, new_path):
        for k, v in list(_windows.items()):
            if v is win:
                _windows.pop(k, None)
        try:
            _windows[_norm(new_path)] = win
        except Exception:
            pass
        _api.add_recent_file(new_path)

    win = BinaryEditorWindow(
        _api.app.root, path=path, dark=bool(_api.app.dark_on),
        on_close=on_close, on_saved=on_saved, api=_api
    )
    if win.load_ok:
        _windows[key] = win
        try:
            _api.add_recent_file(os.path.abspath(path))
        except Exception:
            pass
    return win


def open_dialog(event=None):
    path = filedialog.askopenfilename(
        parent=_api.app.root, title="Open Binary File", filetypes=BINARY_FILE_TYPES
    )
    if path:
        open_file(path)
    return "break"


def _try_open(path):
    if not is_binary_file(path):
        return False
    open_file(path)
    return True


def _on_theme(dark):
    _sync_windows()
    for win in list(_windows.values()):
        try:
            if win.winfo_exists():
                win.apply_theme(dark)
        except tk.TclError:
            pass


def _on_close():
    _sync_windows()
    for win in list(_windows.values()):
        try:
            if win.winfo_exists() and not win.maybe_close():
                return False
        except tk.TclError:
            pass
    for win in list(_windows.values()):
        try:
            if win.winfo_exists():
                win.destroy()
        except tk.TclError:
            pass
    _windows.clear()
    return True


def activate(api):
    global _api
    _api = api
    get_binary_core()
    api.register_menu_item(
        "binary_open", "Open Binary File...", open_dialog, menu="Plugins"
    )
    api.register_file_opener(_try_open)
    api.register_theme_listener(_on_theme)
    api.register_close_handler(_on_close)


def deactivate(api):
    global _api
    _sync_windows()
    for win in list(_windows.values()):
        try:
            if win.winfo_exists() and win.maybe_close():
                win.destroy()
        except tk.TclError:
            pass
    _windows.clear()
    _api = None
