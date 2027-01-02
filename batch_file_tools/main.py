import os
import tkinter as tk
from tkinter import filedialog
from .batch_core import (
    ENCODINGS,
    LINE_ENDINGS,
    OPERATIONS,
    BatchError,
    apply_batch,
    plan_batch,
)
from .ui import (
    BaseDialog,
    ModernCheckbox,
    ModernScrollbar,
    create_dropdown,
    create_entry,
    create_flat_button,
)

_api = None


class BatchFileToolsDialog(BaseDialog):
    def __init__(self, parent, api):
        super().__init__(parent, "Batch File Tools", api, dark=bool(api.app.dark_on),
                         modal=False, resizable=True, grab=True)
        self._parent = parent
        self._op_labels = [label for _key, label in OPERATIONS]
        self._op_map = {label: key for key, label in OPERATIONS}
        self._eol_map = {label: key for label, key in LINE_ENDINGS}
        self._encoding_map = {label: key for label, key in ENCODINGS}
        self._control_vars = {}
        self._folder_var = tk.StringVar(value="")
        self._patterns_var = tk.StringVar(value="*.*")
        self._recursive_var = tk.BooleanVar(value=True)
        self._backup_var = tk.BooleanVar(value=True)
        self._operation_var = tk.StringVar(value=self._op_labels[0])
        self._status_var = tk.StringVar(value="Ready.")
        self._build()
        self._build_options()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda e: self._close())
        self._show(width=900, height=650, min_width=700, min_height=460,
                   modal=False, grab=True)

    def _get_color(self):
        return self.c

    def _sub_color(self):
        return self.c.get("status_fg") or self.c["fg"]

    def _add_dropdown(self, parent, values, variable, command=None, width=24):
        return create_dropdown(parent, variable, values, self._get_color,
                               command=command, width=width)

    def _add_checkbox(self, parent, label, variable, command=None):
        cb = ModernCheckbox(parent, label, variable, dark=self.dark,
                            command=command, get_color=self._get_color)
        cb.pack(side="left", padx=(0, 14))
        return cb

    def _build(self):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            header, text="Batch File Tools", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")

        config = tk.Frame(self, bg=c["bg"])
        config.pack(fill="x", padx=12, pady=(0, 4))

        row_folder = tk.Frame(config, bg=c["bg"])
        row_folder.pack(fill="x", pady=3)
        tk.Label(
            row_folder, text="Folder:", width=9, anchor="w", bg=c["bg"],
            fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_folder, textvariable=self._folder_var, c=c).pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=2)
        btn_browse, _ = create_flat_button(row_folder, "Browse...", self._browse_folder, self._get_color)
        btn_browse.pack(side="left")

        row_files = tk.Frame(config, bg=c["bg"])
        row_files.pack(fill="x", pady=3)
        tk.Label(
            row_files, text="Files:", width=9, anchor="w", bg=c["bg"],
            fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_files, textvariable=self._patterns_var, c=c, width=24).pack(side="left", ipady=2)
        tk.Label(
            row_files, text="e.g. *.txt;*.py;*.md", bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(8, 0))
        self._add_checkbox(row_files, "Include subfolders", self._recursive_var)
        self._add_checkbox(row_files, "Create .bak backups", self._backup_var)

        row_op = tk.Frame(config, bg=c["bg"])
        row_op.pack(fill="x", pady=3)
        tk.Label(
            row_op, text="Operation:", width=9, anchor="w", bg=c["bg"],
            fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        self._add_dropdown(
            row_op, self._op_labels, self._operation_var,
            command=lambda _value=None: self._build_options(), width=24,
        ).pack(side="left")

        self.options_frame = tk.Frame(self, bg=c["bg"])
        self.options_frame.pack(fill="x", padx=12, pady=(2, 4))

        log_header = tk.Frame(self, bg=c["bg"])
        log_header.pack(fill="x", padx=12)
        tk.Label(
            log_header, text="Preview / Log", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self.status_label = tk.Label(
            log_header, textvariable=self._status_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="right")

        log_frame = tk.Frame(self, bg=c["entry_border"])
        log_frame.pack(fill="both", expand=True, padx=12, pady=(2, 8))
        self.log_text = tk.Text(
            log_frame, wrap="none", bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], selectbackground=c["select_bg"],
            selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
            bd=0, padx=6, pady=5, font=("Consolas", 9), state="disabled",
            undo=False,
        )
        self.log_sb = ModernScrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.log_sb.pack(side="right", fill="y")
        self.log_text.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.log_text.configure(yscrollcommand=self.log_sb.set)
        self.log_text.tag_configure("ok", foreground="#3fb950" if self.dark else "#1a7f37")
        self.log_text.tag_configure("err", foreground="#f85149" if self.dark else "#cf222e")
        self.log_text.tag_configure("dim", foreground=c["line_num_fg"])
        self.log_text.bind("<MouseWheel>", self._on_log_wheel)

        self._build_button_bar(
            [("Preview", self._run_preview), ("Apply", self._run_apply), ("Close", self._close)],
            pady=(0, 10), padx=12,
        )

    def _build_options(self):
        for child in list(self.options_frame.winfo_children()):
            child.destroy()
        self._control_vars = {}
        c = self.c
        op = self._op_map.get(self._operation_var.get(), "replace")
        if op == "replace":
            row1 = tk.Frame(self.options_frame, bg=c["bg"])
            row1.pack(fill="x", pady=2)
            tk.Label(
                row1, text="Find:", width=9, anchor="w", bg=c["bg"], fg=c["fg"],
                font=("Segoe UI", 9),
            ).pack(side="left")
            find_var = tk.StringVar(value="")
            create_entry(row1, textvariable=find_var, c=c, width=28).pack(side="left", padx=(0, 10), ipady=2)
            tk.Label(
                row1, text="Replace:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
            ).pack(side="left")
            replace_var = tk.StringVar(value="")
            create_entry(row1, textvariable=replace_var, c=c, width=28).pack(side="left", padx=(6, 0), ipady=2)
            self._control_vars["find"] = find_var
            self._control_vars["replace"] = replace_var
            row2 = tk.Frame(self.options_frame, bg=c["bg"])
            row2.pack(fill="x", pady=2)
            tk.Label(
                row2, text="Options:", width=9, anchor="w", bg=c["bg"], fg=c["fg"],
                font=("Segoe UI", 9),
            ).pack(side="left")
            regex_var = tk.BooleanVar(value=False)
            case_var = tk.BooleanVar(value=True)
            self._add_checkbox(row2, "Regular expression", regex_var)
            self._add_checkbox(row2, "Case sensitive", case_var)
            self._control_vars["regex"] = regex_var
            self._control_vars["case_sensitive"] = case_var
        elif op == "eol":
            row = tk.Frame(self.options_frame, bg=c["bg"])
            row.pack(fill="x", pady=2)
            tk.Label(
                row, text="Convert to:", width=9, anchor="w", bg=c["bg"], fg=c["fg"],
                font=("Segoe UI", 9),
            ).pack(side="left")
            eol_var = tk.StringVar(value=LINE_ENDINGS[0][0])
            self._add_dropdown(
                row, [label for label, _key in LINE_ENDINGS], eol_var, width=22,
            ).pack(side="left")
            self._control_vars["eol"] = eol_var
        elif op == "encoding":
            row = tk.Frame(self.options_frame, bg=c["bg"])
            row.pack(fill="x", pady=2)
            tk.Label(
                row, text="Convert to:", width=9, anchor="w", bg=c["bg"], fg=c["fg"],
                font=("Segoe UI", 9),
            ).pack(side="left")
            enc_var = tk.StringVar(value=ENCODINGS[0][0])
            self._add_dropdown(
                row, [label for label, _key in ENCODINGS], enc_var, width=22,
            ).pack(side="left")
            self._control_vars["encoding"] = enc_var
        else:
            tk.Label(
                self.options_frame, text="Strips spaces and tabs from line ends.",
                bg=c["bg"], fg=self._sub_color(), font=("Segoe UI", 9),
            ).pack(side="left", pady=2)

    def _browse_folder(self):
        initial = self._folder_var.get().strip() or None
        path = filedialog.askdirectory(parent=self, title="Choose Folder", initialdir=initial)
        if path:
            self._folder_var.set(path)

    def _current_options(self):
        op = self._op_map.get(self._operation_var.get(), "replace")
        opts = {"backup": bool(self._backup_var.get())}
        if op == "replace":
            opts["find"] = self._control_vars["find"].get()
            opts["replace"] = self._control_vars["replace"].get()
            opts["regex"] = bool(self._control_vars["regex"].get())
            opts["case_sensitive"] = bool(self._control_vars["case_sensitive"].get())
        elif op == "eol":
            opts["eol"] = self._eol_map.get(self._control_vars["eol"].get(), "lf")
        elif op == "encoding":
            opts["encoding"] = self._encoding_map.get(self._control_vars["encoding"].get(), "utf-8")
        return opts

    def _set_log(self, text, tag=None):
        try:
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.insert("1.0", text, tag or "")
            self.log_text.configure(state="disabled")
            self.log_text.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _format_path(self, path, folder):
        try:
            return os.path.relpath(path, folder)
        except Exception:
            return path

    def _operation_summary(self, op, plan):
        lines = []
        if op == "replace":
            lines.append(f"Total replacements: {plan['total_matches']}")
        lines.append(f"Files matched: {plan['total_files']}")
        lines.append(f"Files to change: {len(plan['changed'])}")
        if plan["changed"]:
            lines.append("")
            limit = 200
            for entry in plan["changed"][:limit]:
                rel = self._format_path(entry["path"], plan["folder"])
                if op == "replace":
                    lines.append(f"  {rel} ({entry['matches']} match(es))")
                else:
                    old_codec = entry["old_codec"]
                    new_codec = entry["new_codec"]
                    if old_codec != new_codec:
                        lines.append(f"  {rel} ({old_codec} -> {new_codec})")
                    else:
                        lines.append(f"  {rel}")
            rest = len(plan["changed"]) - limit
            if rest > 0:
                lines.append(f"  ... and {rest} more file(s)")
        else:
            lines.append("")
            lines.append("No files need changes.")
        if plan["errors"]:
            lines.append("")
            lines.append(f"Skipped {len(plan['errors'])} file(s):")
            for path, reason in plan["errors"][:20]:
                lines.append(f"  {self._format_path(path, plan['folder'])}: {reason}")
            rest = len(plan["errors"]) - 20
            if rest > 0:
                lines.append(f"  ... and {rest} more skipped file(s)")
        return "\n".join(lines)

    def _collect_input(self):
        folder = self._folder_var.get().strip()
        if not folder:
            raise BatchError("Choose a folder first.")
        if not os.path.isdir(folder):
            raise BatchError("Folder does not exist.")
        patterns = self._patterns_var.get().strip() or "*.*"
        recursive = bool(self._recursive_var.get())
        op = self._op_map.get(self._operation_var.get(), "replace")
        opts = self._current_options()
        return folder, patterns, recursive, op, opts

    def _run_preview(self):
        try:
            folder, patterns, recursive, op, opts = self._collect_input()
            plan = plan_batch(folder, patterns, recursive, op, opts)
        except Exception as exc:
            self._set_log(f"Error: {exc}", "err")
            self._status_var.set("Error")
            return
        lines = ["Preview - no files were changed.", ""]
        lines.append(self._operation_summary(op, plan))
        self._set_log("\n".join(lines))
        self._status_var.set(f"{len(plan['changed'])} file(s) would change")

    def _run_apply(self):
        try:
            folder, patterns, recursive, op, opts = self._collect_input()
            plan = plan_batch(folder, patterns, recursive, op, opts)
        except Exception as exc:
            self._set_log(f"Error: {exc}", "err")
            self._status_var.set("Error")
            return
        if not plan["changed"]:
            self._set_log("No files need changes.")
            self._status_var.set("Nothing to do")
            return
        backup_note = "Backups (.bak) will be created." if opts.get("backup") else "No backups will be created."
        message = (
            f"Modify {len(plan['changed'])} file(s) in:\n{plan['folder']}\n\n"
            f"{backup_note}\n\nContinue?"
        )
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            choice = self._api.show_message(
                "Batch File Tools", message, buttons=("Apply", "Cancel"),
                parent=self, dark=self.dark,
            )
        finally:
            try:
                self.grab_set()
            except tk.TclError:
                pass
        if choice != "Apply":
            self._status_var.set("Cancelled")
            return
        try:
            applied_plan, results = apply_batch(folder, patterns, recursive, op, opts)
        except Exception as exc:
            self._set_log(f"Error: {exc}", "err")
            self._status_var.set("Error")
            return
        ok_count = sum(1 for _path, ok, _err in results if ok)
        failures = [(path, error) for path, ok, error in results if not ok]
        lines = [f"Applied changes to {ok_count} file(s)."]
        if op == "replace":
            lines.append(f"Total replacements: {applied_plan['total_matches']}")
        if applied_plan["errors"]:
            lines.append(f"Skipped {len(applied_plan['errors'])} matched file(s).")
        if failures:
            lines.append("")
            lines.append(f"Failed to update {len(failures)} file(s):")
            for path, error in failures[:50]:
                lines.append(f"  {self._format_path(path, applied_plan['folder'])}: {error}")
            rest = len(failures) - 50
            if rest > 0:
                lines.append(f"  ... and {rest} more failure(s)")
        self._set_log("\n".join(lines), None if not failures else "err")
        if failures:
            self._status_var.set(f"Done with {len(failures)} error(s)")
        else:
            self._status_var.set(f"Done: {ok_count} file(s) updated")

    def _on_log_wheel(self, event):
        delta = int(getattr(event, "delta", 0) or 0)
        if delta:
            steps = -1 if delta > 0 else 1
            if abs(delta) >= 120:
                steps = int(-delta / 120)
            try:
                self.log_text.yview_scroll(steps, "units")
            except tk.TclError:
                pass
        return "break"

    def _close(self):
        BaseDialog._close(self)


def show_dialog(event=None):
    if _api is None:
        return "break"
    dlg = BatchFileToolsDialog(_api.app.root, _api)
    _api.app.root.wait_window(dlg)
    return "break"


def activate(api):
    global _api
    _api = api
    api.register_menu_item("batch_file_tools", "Batch File Tools...", show_dialog, menu="Plugins")


def deactivate(api):
    global _api
    _api = None
