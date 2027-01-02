import json
import os
import queue
import sys
import threading
import tkinter as tk
from .markdown_core import get_markdown_core

_HERE = os.path.dirname(os.path.abspath(__file__))
_VENDOR = os.path.join(_HERE, "vendor")
_VENDOR_ZIP = os.path.join(_VENDOR, "lib.zip")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)
if os.path.isfile(_VENDOR_ZIP) and _VENDOR_ZIP not in sys.path:
    sys.path.insert(0, _VENDOR_ZIP)
import tempfile

STAGED_HIGHLIGHT_THRESHOLD = 128 * 1024
_api = None
_controller = None


class PreviewController:

    def __init__(self, api):
        self.api = api
        self.root = api.app.root
        self.core = get_markdown_core()
        self._md_preview_layer_token = 0
        self._md_preview_job = None
        self._workers = []

    @property
    def _app_running(self):
        try:
            return bool(self.root.winfo_exists())
        except Exception:
            return False

    def _cleanup_workers(self):
        alive = []
        for proc in self._workers:
            try:
                if proc.poll() is None:
                    alive.append(proc)
            except Exception:
                pass
        self._workers = alive

    def preview_markdown(self, event=None):
        txt = self.api.current_text_widget()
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
            self.api.show_message("Preview Error", f"Render failed:\n{e}", parent=self.root, dark=self.api.app.dark_on)
            return "break"
        if html_body is None:
            self.api.show_message("Preview Error", "Markdown rendering failed.", parent=self.root, dark=self.api.app.dark_on)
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
            self.api.show_message("Preview Error", f"Render failed:\n{payload}", parent=self.root, dark=self.api.app.dark_on)
            return
        if payload is None:
            self.api.show_message("Preview Error", "Markdown rendering failed.", parent=self.root, dark=self.api.app.dark_on)
            return
        self._launch_markdown_preview(payload)

    def _launch_markdown_preview(self, html_body):
        dark = bool(self.api.app.dark_on)
        if dark:
            css = "body{background:#1e1e1e;color:#d4d4d4;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#fff;}pre{background:#2d2d2d;padding:12px;border-radius:6px;overflow:auto;}code{background:#2d2d2d;}table{border-collapse:collapse;}th,td{border:1px solid #444;padding:6px 10px;}a{color:#5899e2;}blockquote{border-left:4px solid #555;padding-left:12px;color:#aaa;}img{max-width:100%;}.task-list-item{list-style:none;}"
        else:
            css = "body{background:#fff;color:#222;font-family:Segoe UI,Consolas;padding:24px;}h1,h2,h3,h4{color:#000;}pre{background:#f3f3f3;padding:12px;border-radius:6px;overflow:auto;}code{background:#f3f3f3;}table{border-collapse:collapse;}th,td{border:1px solid #ccc;padding:6px 10px;}a{color:#0066cc;}blockquote{border-left:4px solid #ccc;padding-left:12px;color:#666;}img{max-width:100%;}.task-list-item{list-style:none;}"
        theme = self.api.get_theme_colors(dark)
        sb_track = theme.get("bg") or ("#1e1e1e" if dark else "#ffffff")
        sb_thumb = theme.get("border") or ("#3c3c3c" if dark else "#e0e0e0")
        sb_hover = theme.get("active_bg") or ("#094771" if dark else "#e5f3ff")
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
        title_bg = theme.get("titlebar_bg") or theme.get("bg") or ("#1e1e1e" if dark else "#ffffff")
        title_fg = theme.get("titlebar_fg") or theme.get("fg") or ("#d4d4d4" if dark else "#1f2328")
        payload = {
            "html": full_html,
            "dark": dark,
            "title_bg": title_bg,
            "title_fg": title_fg,
            "page_bg": "#1e1e1e" if dark else "#ffffff",
        }
        fd, payload_path = tempfile.mkstemp(prefix="litenotepad_md_preview_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f)
        except Exception as exc:
            try:
                os.unlink(payload_path)
            except OSError:
                pass
            self.api.show_message("Preview Error", f"Render failed:\n{exc}", parent=self.root, dark=dark)
            return "break"
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py")
        try:
            self._cleanup_workers()
            proc = self.api.spawn_script(worker, [payload_path])
            self._workers.append(proc)
        except Exception as exc:
            try:
                os.unlink(payload_path)
            except OSError:
                pass
            self.api.show_message("Preview Error", f"Could not open preview:\n{exc}", parent=self.root, dark=dark)
        return "break"

    def close(self):
        self._cancel_md_preview_scan()
        self._cleanup_workers()
        for proc in self._workers:
            try:
                proc.terminate()
            except Exception:
                pass
        self._workers.clear()
        return True


def preview_markdown(event=None):
    if _controller is None:
        return "break"
    return _controller.preview_markdown(event)


def _on_close():
    if _controller is not None:
        _controller.close()
    return True


def activate(api):
    global _api, _controller
    _api = api
    _controller = PreviewController(api)
    api.register_menu_item(
        "markdown_preview", "Preview Markdown", preview_markdown,
        shortcut="Ctrl+Shift+P", menu="Plugins"
    )
    api.register_close_handler(_on_close)


def deactivate(api):
    global _api, _controller
    _on_close()
    _controller = None
    _api = None
    if _VENDOR in sys.path:
        sys.path.remove(_VENDOR)
    if _VENDOR_ZIP in sys.path:
        sys.path.remove(_VENDOR_ZIP)
