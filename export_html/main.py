import os
from tkinter import filedialog

_api = None


def build_html_body(text, ranges, colors):
    if text is None:
        return ""
    n = len(text)
    best = [-1] * n
    for cs, ce, tid in ranges:
        if tid < 0 or tid >= len(colors):
            continue
        col = colors[tid]
        if not col:
            continue
        cs = max(0, cs)
        ce = min(n, ce)
        for k in range(cs, ce):
            if tid >= best[k]:
                best[k] = tid

    def esc(seg):
        return (seg.replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#x27;"))

    out = []
    k = 0
    while k < n:
        tid = best[k]
        kk = k
        while kk < n and best[kk] == tid:
            kk += 1
        col = colors[tid] if 0 <= tid < len(colors) else None
        seg = esc(text[k:kk])
        if col:
            style = "color:" + col + ";"
            if tid in (21, 22, 25):
                style += "font-weight:bold;"
            elif tid == 23:
                style += "font-style:italic;"
            out.append('<span style="' + style + '">' + seg + '</span>')
        else:
            out.append(seg)
        k = kk
    return "".join(out)


def export_html(event=None):
    if _api is None:
        return "break"
    content = _api.get_text()
    if not content.strip():
        _api.show_message("Export HTML", "Nothing to export.")
        return "break"
    filename = _api.current_file()
    initial = (os.path.splitext(os.path.basename(filename))[0] + ".html"
               if filename else "Untitled.html")
    path = filedialog.asksaveasfilename(
        parent=_api.app.root, title="Export to HTML", defaultextension=".html",
        filetypes=[("HTML Files (*.html)", "*.html"), ("All Files (*.*)", "*.*")],
        initialfile=initial
    )
    if not path:
        return "break"
    try:
        theme = _api.get_theme_colors()
        forced = _api.get_forced_language()
        if forced.lower() in ("auto", "auto (by file extension)", "text_only"):
            forced = ""
        colors = _api.get_syntax_colors()
        ranges = _api.syntax_highlight(content, filename or "", forced)
        body = build_html_body(content, ranges, colors)
        if not body:
            raise RuntimeError("Native HTML export failed")
        full_html = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<style>body{{background:{theme['bg']};color:{theme['fg']};"
            f"font-family:Consolas,monospace;font-size:{_api.get_font_size()}pt;"
            "padding:16px;white-space:pre-wrap;}</style>"
            f"</head><body>{body}</body></html>"
        )
        with open(path, "w", encoding="utf-8") as f:
            f.write(full_html)
    except Exception as e:
        _api.show_message("Export Failed", f"Failed to export:\n{e}")
        return "break"
    return "break"


def activate(api):
    global _api
    _api = api
    api.register_menu_item(
        "export_html", "Export HTML...", export_html,
        shortcut="Ctrl+Shift+E", menu="Plugins"
    )


def deactivate(api):
    global _api
    _api = None