import ctypes
import json
import os
import subprocess
import sys
import time
import webbrowser
from ctypes import wintypes


def _refresh_hwnd_titlebar(hwnd):
    if not hwnd:
        return
    user32 = ctypes.windll.user32
    user32.SendMessageW.argtypes = [
        wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ]
    user32.SendMessageW.restype = wintypes.LPARAM
    user32.GetForegroundWindow.restype = wintypes.HWND
    h = wintypes.HWND(int(hwnd))
    active = int(user32.GetForegroundWindow() or 0) == int(hwnd)
    user32.SendMessageW(h, 0x0086, 0, 0)
    user32.SendMessageW(h, 0x0086, 1, 0)
    if not active:
        user32.SendMessageW(h, 0x0086, 0, 0)

_TITLEBAR_HWND_STATES = {}
def apply_hwnd_titlebar_theme(hwnd, is_dark: bool, cap_color=None, txt_color=None):
    if not hwnd:
        return False
    dwmapi = ctypes.windll.dwmapi
    user32 = ctypes.windll.user32
    dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
    ]
    dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT
    ]
    h = wintypes.HWND(int(hwnd))
    cap = cap_color or ("#1e1e1e" if is_dark else "#ffffff")
    txt = txt_color or ("#d4d4d4" if is_dark else "#1f2328")
    build = sys.getwindowsversion().build
    state = (bool(is_dark), str(cap), str(txt), build)
    visible = bool(user32.IsWindowVisible(h))
    if visible and _TITLEBAR_HWND_STATES.get(int(hwnd)) == state:
        return True
    dark_val = wintypes.DWORD(1 if is_dark else 0)
    for attr in (20, 19):
        dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(attr),
                                     ctypes.byref(dark_val),
                                     ctypes.sizeof(dark_val))
    if build >= 22000:
        backdrop = wintypes.DWORD(1)
        dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(38),
                                     ctypes.byref(backdrop),
                                     ctypes.sizeof(backdrop))
        cap_val = wintypes.DWORD(_hex_to_colorref(cap))
        txt_val = wintypes.DWORD(_hex_to_colorref(txt))
        for attr, val in ((35, cap_val), (36, txt_val)):
            dwmapi.DwmSetWindowAttribute(h, wintypes.DWORD(attr),
                                         ctypes.byref(val),
                                         ctypes.sizeof(val))
    user32.SetWindowPos(h, wintypes.HWND(0), 0, 0, 0, 0,
                        0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)
    _refresh_hwnd_titlebar(hwnd)
    if visible:
        _TITLEBAR_HWND_STATES[int(hwnd)] = state
    return True

def _find_window_by_pid_title(pid, title):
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
        return True
    cb_ref = EnumProc(_cb)
    user32.EnumWindows(cb_ref, 0)
    return found[0] if found else None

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

def _run_preview(data):

    try:
        import webview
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
            try:
                os.startfile(url)
            except OSError:
                try:
                    subprocess.Popen(["msedge.exe", url])
                except OSError:
                    webbrowser.open(url)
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
            user32 = ctypes.windll.user32
            user32.IsWindowVisible.argtypes = [wintypes.HWND]
            def _is_visible(h):
                return bool(user32.IsWindowVisible(wintypes.HWND(int(h))))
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


def main():
    payload_path = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        with open(payload_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    finally:
        if payload_path:
            try:
                os.unlink(payload_path)
            except OSError:
                pass
    _run_preview(data)


if __name__ == "__main__":
    main()
