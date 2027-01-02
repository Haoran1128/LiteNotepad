import os
import tkinter as tk
from tkinter import filedialog
from .rename_core import (
    CASE_MODES,
    RenameError,
    SEQ_POSITIONS,
    TARGET_MODES,
    apply_plan,
    build_plan,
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
TARGET_MAP = {label: key for key, label in TARGET_MODES}
CASE_MAP = {label: key for key, label in CASE_MODES}
POS_MAP = {label: key for key, label in SEQ_POSITIONS}


class BatchRenameDialog(BaseDialog):
    def __init__(self, parent, api):
        super().__init__(parent, "Batch Rename", api, dark=bool(api.app.dark_on),
                         modal=False, resizable=True, grab=True)
        self._after_id = None
        self._current_plan = None
        self._can_apply = False
        self._folder_var = tk.StringVar(value="")
        try:
            current = api.current_file()
        except Exception:
            current = None
        if current and os.path.isfile(current):
            self._folder_var.set(os.path.dirname(os.path.abspath(current)))
        self._patterns_var = tk.StringVar(value="*")
        self._recursive_var = tk.BooleanVar(value=False)
        self._find_var = tk.StringVar(value="")
        self._replace_var = tk.StringVar(value="")
        self._regex_var = tk.BooleanVar(value=False)
        self._case_sensitive_var = tk.BooleanVar(value=True)
        self._target_var = tk.StringVar(value=TARGET_MODES[0][1])
        self._case_var = tk.StringVar(value=CASE_MODES[0][1])
        self._prefix_var = tk.StringVar(value="")
        self._suffix_var = tk.StringVar(value="")
        self._seq_var = tk.BooleanVar(value=False)
        self._seq_pos_var = tk.StringVar(value=SEQ_POSITIONS[0][1])
        self._start_var = tk.StringVar(value="1")
        self._step_var = tk.StringVar(value="1")
        self._digits_var = tk.StringVar(value="3")
        self._sep_var = tk.StringVar(value="_")
        self._status_var = tk.StringVar(value="Ready.")
        self._vars = [
            self._folder_var, self._patterns_var, self._recursive_var,
            self._find_var, self._replace_var, self._regex_var,
            self._case_sensitive_var, self._target_var, self._case_var,
            self._prefix_var, self._suffix_var, self._seq_var,
            self._seq_pos_var, self._start_var, self._step_var,
            self._digits_var, self._sep_var,
        ]
        self._build()
        for var in self._vars:
            var.trace_add("write", self._on_var_changed)
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda e: self._close())
        self._show(width=920, height=680, min_width=760, min_height=520,
                   modal=False, grab=True)
        self._refresh_preview()

    def _get_color(self):
        return self.c

    def _sub_color(self):
        return self.c.get("status_fg") or self.c["fg"]

    def _add_option_menu(self, parent, values, variable, width=None):
        return create_dropdown(parent, variable, values, self._get_color,
                               width=width or 12)

    def _add_checkbox(self, parent, label, variable):
        cb = ModernCheckbox(parent, label, variable, dark=self.dark,
                            get_color=self._get_color)
        cb.pack(side="left", padx=(0, 12))
        return cb

    def _build(self):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            header, text="Batch Rename", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")

        config = tk.Frame(self, bg=c["bg"])
        config.pack(fill="x", padx=12, pady=(0, 4))

        row_folder = tk.Frame(config, bg=c["bg"])
        row_folder.pack(fill="x", pady=3)
        tk.Label(
            row_folder, text="Folder:", width=10, anchor="w", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_folder, textvariable=self._folder_var, c=c).pack(side="left", fill="x", expand=True, padx=(0, 6), ipady=2)
        btn_browse, _ = create_flat_button(row_folder, "Browse...", self._browse_folder, self._get_color)
        btn_browse.pack(side="left")

        row_files = tk.Frame(config, bg=c["bg"])
        row_files.pack(fill="x", pady=3)
        tk.Label(
            row_files, text="Files:", width=10, anchor="w", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_files, textvariable=self._patterns_var, c=c, width=18).pack(side="left", ipady=2)
        tk.Label(
            row_files, text="e.g. *.txt;*.log", bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(8, 0))
        self._add_checkbox(row_files, "Include subfolders", self._recursive_var)

        rules_wrap = tk.Frame(self, bg=c["entry_border"])
        rules_wrap.pack(fill="x", padx=12, pady=(2, 6))
        rules = tk.Frame(rules_wrap, bg=c["bg"])
        rules.pack(fill="x", padx=1, pady=4)

        row_find = tk.Frame(rules, bg=c["bg"])
        row_find.pack(fill="x", padx=6, pady=3)
        tk.Label(
            row_find, text="Find:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_find, textvariable=self._find_var, c=c).pack(side="left", fill="x", expand=True, padx=(6, 12), ipady=2)
        tk.Label(
            row_find, text="Replace:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_find, textvariable=self._replace_var, c=c).pack(side="left", fill="x", expand=True, padx=(6, 0), ipady=2)

        row_match = tk.Frame(rules, bg=c["bg"])
        row_match.pack(fill="x", padx=6, pady=3)
        self._add_checkbox(row_match, "Regular expression", self._regex_var)
        self._add_checkbox(row_match, "Case sensitive", self._case_sensitive_var)
        tk.Label(
            row_match, text="Match in:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left", padx=(8, 0))
        self._add_option_menu(
            row_match, [label for _key, label in TARGET_MODES], self._target_var, width=26,
        ).pack(side="left", padx=(6, 0))

        row_affix = tk.Frame(rules, bg=c["bg"])
        row_affix.pack(fill="x", padx=6, pady=3)
        tk.Label(
            row_affix, text="Prefix:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_affix, textvariable=self._prefix_var, c=c, width=18).pack(side="left", padx=(6, 12), ipady=2)
        tk.Label(
            row_affix, text="Suffix:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        create_entry(row_affix, textvariable=self._suffix_var, c=c, width=18).pack(side="left", padx=(6, 12), ipady=2)
        tk.Label(
            row_affix, text="Case:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        self._add_option_menu(
            row_affix, [label for _key, label in CASE_MODES], self._case_var, width=10,
        ).pack(side="left", padx=(6, 0))

        row_seq = tk.Frame(rules, bg=c["bg"])
        row_seq.pack(fill="x", padx=6, pady=3)
        self._add_checkbox(row_seq, "Numbering", self._seq_var)
        tk.Label(
            row_seq, text="Position:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        self._add_option_menu(
            row_seq, [label for _key, label in SEQ_POSITIONS], self._seq_pos_var, width=7,
        ).pack(side="left", padx=(6, 10))
        for label, var, width in (
            ("Start:", self._start_var, 4),
            ("Step:", self._step_var, 4),
            ("Digits:", self._digits_var, 3),
            ("Separator:", self._sep_var, 3),
        ):
            tk.Label(
                row_seq, text=label, bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
            ).pack(side="left", padx=(6, 0))
            create_entry(row_seq, textvariable=var, c=c, width=width).pack(side="left", padx=(4, 0), ipady=2)

        preview_header = tk.Frame(self, bg=c["bg"])
        preview_header.pack(fill="x", padx=12)
        tk.Label(
            preview_header, text="Preview", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self.status_label = tk.Label(
            preview_header, textvariable=self._status_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        )
        self.status_label.pack(side="right")

        preview_frame = tk.Frame(self, bg=c["entry_border"])
        preview_frame.pack(fill="both", expand=True, padx=12, pady=(2, 8))
        self.preview = tk.Text(
            preview_frame, wrap="none", bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], selectbackground=c["select_bg"],
            selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
            bd=0, padx=6, pady=5, font=("Consolas", 9), state="disabled", undo=False,
        )
        self.preview_sb = ModernScrollbar(preview_frame, orient=tk.VERTICAL, command=self.preview.yview)
        self.preview_sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.preview_sb.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.preview.configure(yscrollcommand=self.preview_sb.set)
        self.preview.tag_configure("ok", foreground="#3fb950" if self.dark else "#1a7f37")
        self.preview.tag_configure("err", foreground="#f85149" if self.dark else "#cf222e")
        self.preview.tag_configure("dim", foreground=c["line_num_fg"])
        self.preview.bind("<MouseWheel>", self._on_preview_wheel)

        self._build_button_bar(
            [("Refresh", self._manual_refresh), ("Rename", self._run_apply),
             ("Close", self._close)],
            pady=(0, 10), padx=12,
        )

    def _on_var_changed(self, *args):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        try:
            self._after_id = self.after(180, self._refresh_preview)
        except tk.TclError:
            pass

    def _manual_refresh(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._refresh_preview()

    def _browse_folder(self):
        initial = self._folder_var.get().strip() or None
        path = filedialog.askdirectory(parent=self, title="Choose Folder", initialdir=initial)
        if path:
            self._folder_var.set(path)

    def _collect_options(self):
        seq_enabled = bool(self._seq_var.get())
        if seq_enabled:
            try:
                start = int(self._start_var.get().strip() or "1")
                step = int(self._step_var.get().strip() or "1")
                digits = int(self._digits_var.get().strip() or "3")
            except ValueError:
                raise RenameError("Sequence start, step and digits must be integers.")
            if digits < 1 or digits > 12:
                raise RenameError("Sequence digits must be between 1 and 12.")
            if step == 0:
                raise RenameError("Sequence step cannot be 0.")
        else:
            start, step, digits = 1, 1, 3
        return {
            "find": self._find_var.get(),
            "replace": self._replace_var.get(),
            "regex": bool(self._regex_var.get()),
            "case_sensitive": bool(self._case_sensitive_var.get()),
            "target": TARGET_MAP.get(self._target_var.get(), "stem"),
            "case": CASE_MAP.get(self._case_var.get(), "keep"),
            "prefix": self._prefix_var.get(),
            "suffix": self._suffix_var.get(),
            "seq_enabled": seq_enabled,
            "seq_pos": POS_MAP.get(self._seq_pos_var.get(), "suffix"),
            "seq_start": start,
            "seq_step": step,
            "seq_digits": digits,
            "seq_sep": self._sep_var.get(),
        }

    def _set_preview(self, text, tag=None):
        try:
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            self.preview.insert("1.0", text, tag or "")
            self.preview.configure(state="disabled")
            self.preview.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _refresh_preview(self, reset_status=True):
        self._after_id = None
        if reset_status:
            self._status_var.set("")
        self._current_plan = None
        self._can_apply = False
        if not self.winfo_exists():
            return
        folder = self._folder_var.get().strip()
        if not folder:
            self._set_preview("Choose a folder to preview files.", "dim")
            self._status_var.set("Choose a folder.")
            return
        if not os.path.isdir(folder):
            self._set_preview(f"Folder not found: {folder}", "err")
            self._status_var.set("Folder not found.")
            return
        try:
            options = self._collect_options()
            plan = build_plan(
                folder, self._patterns_var.get(), bool(self._recursive_var.get()), options,
            )
        except Exception as exc:
            self._set_preview(f"Error: {exc}", "err")
            self._status_var.set("Error")
            return
        self._current_plan = plan
        changes = len(plan["changes"])
        errors = len(plan["errors"])
        total = plan["total"]
        self._can_apply = bool(changes and not errors)
        try:
            self.preview.configure(state="normal")
            self.preview.delete("1.0", "end")
            limit = 500
            shown = 0
            for entry in plan["entries"]:
                if shown >= limit:
                    break
                if entry["error"]:
                    line = f"ERROR   {entry['rel']}  ->  {entry['new_name']}   [{entry['error']}]"
                    tag = "err"
                elif entry["changed"]:
                    line = f"RENAME  {entry['rel']}  ->  {entry['new_name']}"
                    tag = "ok"
                else:
                    line = f"KEEP    {entry['rel']}"
                    tag = "dim"
                self.preview.insert("end", line + "\n", tag)
                shown += 1
            if total == 0:
                self.preview.insert("end", "No files match the pattern.", "dim")
            elif total > shown:
                self.preview.insert("end", f"... and {total - shown} more file(s)\n", "dim")
            self.preview.configure(state="disabled")
            self.preview.yview_moveto(0.0)
        except tk.TclError:
            pass
        if errors:
            self._status_var.set(f"{total} matched, {changes} to rename, {errors} problem(s)")
        elif changes:
            self._status_var.set(f"{total} matched, {changes} to rename")
        else:
            self._status_var.set(f"{total} matched, nothing to rename")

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

    def _run_apply(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
            self._refresh_preview(reset_status=False)
        plan = self._current_plan
        if plan is None:
            return
        if plan["errors"]:
            self._api.show_message(
                "Batch Rename", "Resolve the conflicts in the preview before renaming.",
                parent=self, dark=self.dark,
            )
            return
        if not plan["changes"]:
            self._api.show_message(
                "Batch Rename", "Nothing to rename.", parent=self, dark=self.dark,
            )
            return
        message = f"Rename {len(plan['changes'])} file(s) in:\n{plan['folder']}\n\nContinue?"
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            choice = self._api.show_message(
                "Batch Rename", message, buttons=("Rename", "Cancel"),
                parent=self, dark=self.dark,
            )
        finally:
            try:
                self.grab_set()
            except tk.TclError:
                pass
        if choice != "Rename":
            return
        try:
            pairs = apply_plan(plan)
        except Exception as exc:
            self._refresh_preview(reset_status=False)
            self._api.show_message(
                "Batch Rename", f"Rename failed:\n{exc}", parent=self, dark=self.dark,
            )
            return
        _notify_renamed(self._api.app, pairs)
        self._refresh_preview(reset_status=False)
        self._status_var.set(f"Renamed {len(pairs)} file(s).")

    def _close(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        BaseDialog._close(self)


def _notify_renamed(app, pairs):
    fn = getattr(app, "_sidebar_path_renamed", None)
    if not callable(fn):
        return
    file_key = getattr(app, "_file_key", None)
    if not callable(file_key):
        def file_key(path):
            return os.path.normcase(os.path.abspath(str(path)))
    try:
        open_keys = {
            file_key(tab.get("filename"))
            for tab in app._all_tabs()
            if tab.get("filename")
        }
    except Exception:
        open_keys = set()
    try:
        recent = app._get_recent_files() or []
    except Exception:
        recent = []
    recent_keys = {file_key(path) for path in recent}
    watch_keys = open_keys | recent_keys
    pending = {}
    for old_path, new_path in pairs:
        if file_key(old_path) in watch_keys:
            pending[old_path] = new_path
    while pending:
        pending_keys = {file_key(key) for key in pending}
        progressed = False
        for old_path in list(pending.keys()):
            new_path = pending[old_path]
            if file_key(new_path) not in pending_keys:
                try:
                    fn(old_path, new_path, False)
                except Exception:
                    pass
                del pending[old_path]
                progressed = True
        if not progressed:
            old_path = next(iter(pending))
            new_path = pending.pop(old_path)
            dirpath = os.path.dirname(old_path)
            ext = os.path.splitext(old_path)[1]
            idx = 0
            while True:
                temp = os.path.join(dirpath, f".litenotepad_tab_{os.getpid()}_{idx}{ext}")
                if file_key(temp) not in pending_keys and file_key(temp) not in watch_keys:
                    break
                idx += 1
            try:
                fn(old_path, temp, False)
            except Exception:
                pass
            pending[temp] = new_path


def show_dialog(event=None):
    if _api is None:
        return "break"
    dlg = BatchRenameDialog(_api.app.root, _api)
    _api.app.root.wait_window(dlg)
    return "break"


def activate(api):
    global _api
    _api = api
    api.register_menu_item(
        "batch_rename", "Batch Rename...", show_dialog,
        shortcut="Ctrl+Alt+N", menu="Plugins",
    )


def deactivate(api):
    global _api
    _api = None
