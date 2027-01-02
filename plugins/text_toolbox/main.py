import tkinter as tk
from .toolbox_core import (
    CASE_STYLES,
    HASH_ALGORITHMS,
    OPERATIONS,
    apply_operation,
)
from .ui import (
    BaseDialog,
    ModernCheckbox,
    ModernScrollbar,
    create_dropdown,
)

_api = None


class TextToolboxDialog(BaseDialog):
    def __init__(self, parent, api):
        super().__init__(parent, "Text Toolbox", api, dark=bool(api.app.dark_on),
                         modal=False, resizable=True, grab=True)
        self._result = ""
        self._result_error = False
        self._control_vars = {}
        self._source_selection = api.get_selection()
        self._source_is_selection = bool(self._source_selection)
        self._source_text = self._source_selection if self._source_is_selection else api.get_text()
        self._build()
        self._build_options()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda e: self._close())
        self._show(width=860, height=620, min_width=660, min_height=420,
                   modal=False, grab=True)
        self._refresh_preview()

    def _get_color(self):
        return self.c

    def _sub_color(self):
        return self.c.get("status_fg") or self.c["fg"]

    def _selected_index(self):
        try:
            sel = self.ops_list.curselection()
            if sel:
                return int(sel[0])
        except tk.TclError:
            pass
        return 0

    def _build(self):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(
            header, text="Text Toolbox", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")
        if self._source_is_selection:
            source_text = f"Source: Selection ({len(self._source_text)} chars)"
        else:
            source_text = f"Source: Whole document ({len(self._source_text)} chars)"
        self.source_var = tk.StringVar(value=source_text)
        tk.Label(
            header, textvariable=self.source_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="right")

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        left = tk.Frame(body, bg=c["bg"])
        left.pack(side="left", fill="y")
        list_frame = tk.Frame(left, bg=c["entry_border"])
        list_frame.pack(fill="both", expand=True)
        self.ops_list = tk.Listbox(
            list_frame, width=26, height=len(OPERATIONS), activestyle="none",
            exportselection=False, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            highlightthickness=0, bd=0, font=("Segoe UI", 9),
            relief="flat",
        )
        self.ops_list.pack(fill="both", expand=True, padx=1, pady=1)
        for _key, label in OPERATIONS:
            self.ops_list.insert("end", label)
        self.ops_list.selection_set(0)
        self.ops_list.bind("<<ListboxSelect>>", self._on_select)

        right = tk.Frame(body, bg=c["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.options_frame = tk.Frame(right, bg=c["bg"])
        self.options_frame.pack(fill="x", pady=(0, 6))

        preview_header = tk.Frame(right, bg=c["bg"])
        preview_header.pack(fill="x")
        tk.Label(
            preview_header, text="Result Preview", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self.status_var = tk.StringVar(value="")
        tk.Label(
            preview_header, textvariable=self.status_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="right")

        preview_frame = tk.Frame(right, bg=c["entry_border"])
        preview_frame.pack(fill="both", expand=True, pady=2)
        self.preview = tk.Text(
            preview_frame, wrap="word", bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], selectbackground=c["select_bg"],
            selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
            bd=0, padx=6, pady=5, font=("Consolas", 10), state="disabled",
            undo=False,
        )
        self.preview_sb = ModernScrollbar(preview_frame, orient=tk.VERTICAL, command=self.preview.yview)
        self.preview_sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.preview_sb.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.preview.configure(yscrollcommand=self.preview_sb.set)
        self.preview.bind("<MouseWheel>", self._on_preview_wheel)

        self.footer_status = tk.StringVar(value="")
        tk.Label(
            self, textvariable=self.footer_status, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9), anchor="w",
        ).pack(fill="x", padx=12)
        self._build_button_bar(
            [("Copy Result", self._copy_result), ("Apply to Editor", self._apply_result),
             ("Close", self._close)],
            pady=(0, 10), padx=12,
        )

    def _on_select(self, event=None):
        self._build_options()
        self._refresh_preview()

    def _add_dropdown(self, parent, label, values, default, key):
        c = self.c
        frame = tk.Frame(parent, bg=c["bg"])
        frame.pack(side="left", padx=(0, 14))
        tk.Label(
            frame, text=label, bg=c["bg"], fg=self._sub_color(), font=("Segoe UI", 9),
        ).pack(side="left")
        var = tk.StringVar(value=default)
        dropdown = create_dropdown(frame, var, values, self._get_color, width=12)
        dropdown.pack(side="left", padx=(6, 0))
        var.trace_add("write", lambda *args: self._refresh_preview())
        self._control_vars[key] = var

    def _add_checkbox(self, parent, label, default, key):
        var = tk.BooleanVar(value=bool(default))
        cb = ModernCheckbox(parent, label, var, dark=self.dark,
                            command=self._refresh_preview, get_color=self._get_color)
        cb.pack(side="left", padx=(0, 12))
        self._control_vars[key] = var

    def _build_options(self):
        for child in list(self.options_frame.winfo_children()):
            child.destroy()
        self._control_vars = {}
        op = OPERATIONS[self._selected_index()][0]
        c = self.c
        if op in ("json_format", "xml_format"):
            self._add_dropdown(
                self.options_frame, "Indent", ["2 spaces", "4 spaces"],
                "2 spaces", "indent",
            )
        elif op == "sort_lines":
            self._add_dropdown(
                self.options_frame, "Order", ["Ascending", "Descending"],
                "Ascending", "order",
            )
            self._add_checkbox(self.options_frame, "Ignore case", False, "ignore_case")
            self._add_checkbox(self.options_frame, "Remove duplicates", False, "remove_duplicates")
        elif op == "convert_case":
            self._add_dropdown(
                self.options_frame, "Style", list(CASE_STYLES),
                CASE_STYLES[0], "case_style",
            )
        elif op == "hash":
            self._add_dropdown(
                self.options_frame, "Algorithm", list(HASH_ALGORITHMS),
                HASH_ALGORITHMS[0], "algorithm",
            )
        else:
            tk.Label(
                self.options_frame, text="No options.", bg=c["bg"],
                fg=self._sub_color(), font=("Segoe UI", 9),
            ).pack(side="left")

    def _current_options(self):
        op = OPERATIONS[self._selected_index()][0]
        opts = {}
        if op in ("json_format", "xml_format"):
            opts["indent"] = 4 if self._control_vars["indent"].get() == "4 spaces" else 2
        elif op == "sort_lines":
            opts["descending"] = self._control_vars["order"].get() == "Descending"
            opts["ignore_case"] = bool(self._control_vars["ignore_case"].get())
            opts["remove_duplicates"] = bool(self._control_vars["remove_duplicates"].get())
        elif op == "convert_case":
            opts["case_style"] = self._control_vars["case_style"].get()
        elif op == "hash":
            opts["algorithm"] = self._control_vars["algorithm"].get()
        return opts

    def _refresh_preview(self):
        if not hasattr(self, "preview"):
            return
        op = OPERATIONS[self._selected_index()][0]
        try:
            result = apply_operation(op, self._source_text, self._current_options())
            self._result = result
            self._result_error = False
            self.status_var.set(f"{len(result)} chars")
        except Exception as exc:
            self._result = f"Error: {exc}"
            self._result_error = True
            self.status_var.set("Error")
        try:
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", self._result)
            self.preview.configure(state="disabled")
            self.preview.yview_moveto(0.0)
        except tk.TclError:
            pass
        self.footer_status.set("")

    def _copy_result(self):
        if self._result_error:
            self.footer_status.set("Fix the input before copying.")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._result)
            self.update_idletasks()
        except tk.TclError:
            pass
        self.footer_status.set("Copied to clipboard.")

    def _apply_result(self):
        if self._result_error:
            self._api.show_message(
                "Text Toolbox", self._result, parent=self, dark=self.dark,
            )
            return
        try:
            if self._source_is_selection:
                ok = self._api.replace_selection(self._result)
            else:
                ok = self._api.set_text(self._result)
        except Exception as exc:
            self._api.show_message(
                "Text Toolbox", f"Failed to apply:\n{exc}", parent=self, dark=self.dark,
            )
            return
        if ok:
            self._close()
        else:
            self.footer_status.set("No active editor.")
    def _on_preview_wheel(self, event):
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            steps = -1 if delta > 0 else 1
            if abs(delta) >= 120:
                steps = int(-delta / 120)
            try:
                self.preview.yview_scroll(steps, "units")
            except tk.TclError:
                pass
        return "break"

    def _close(self):
        BaseDialog._close(self)


def show_toolbox(event=None):
    if _api is None:
        return "break"
    if _api.current_tab() is None:
        _api.show_message(
            "Text Toolbox", "No active document.", parent=_api.app.root,
            dark=bool(_api.app.dark_on),
        )
        return "break"
    dlg = TextToolboxDialog(_api.app.root, _api)
    _api.app.root.wait_window(dlg)
    return "break"


def activate(api):
    global _api
    _api = api
    api.register_menu_item("text_toolbox", "Text Toolbox...", show_toolbox, menu="Plugins")


def deactivate(api):
    global _api
    _api = None
