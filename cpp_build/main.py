import os
import subprocess
import tkinter as tk
from tkinter import filedialog

from .build_core import (
    DEFAULT_COMPILE_ARGS,
    DEFAULT_COMPILE_ARGS_MSVC,
    DEFAULT_GPP,
    build_compile_command,
    build_msvc_command,
    coerce_timeout,
    detect_msvc,
    format_build_result,
    format_timeout,
    is_cpp_file,
    make_relative_item,
    normalize_extra_sources,
    normalize_path_key,
    output_row,
    parse_msvc_diagnostics,
    resolve_build_sources,
    resolve_extra_source,
    run_compile,
)
from .ui import BaseDialog, ModernScrollbar, create_dropdown, create_entry, create_flat_button

_plugin = None


class CppBuildPlugin:
    def __init__(self, api):
        self.api = api
        self.last_out_exe = None

    def gpp_path(self):
        value = str(self.api.get_setting("gplusplus_path", DEFAULT_GPP) or "").strip()
        return value or DEFAULT_GPP

    def compiler(self):
        value = str(self.api.get_setting("compiler", "g++") or "").strip().lower()
        return "msvc" if value == "msvc" else "g++"

    def compile_args(self, compiler=None):
        compiler = compiler or self.compiler()
        if compiler == "msvc":
            value = self.api.get_setting("compile_args_msvc", DEFAULT_COMPILE_ARGS_MSVC)
            return DEFAULT_COMPILE_ARGS_MSVC if value is None else str(value).strip()
        value = self.api.get_setting("compile_args", DEFAULT_COMPILE_ARGS)
        return DEFAULT_COMPILE_ARGS if value is None else str(value).strip()

    def msvc_env_script(self):
        value = str(self.api.get_setting("msvc_env_script", "") or "").strip()
        if value:
            return value
        return detect_msvc()

    def extra_sources(self):
        return normalize_extra_sources(self.api.get_setting("compile_extra_sources", []))

    def can_build(self):
        tab = self.api.current_tab()
        if not tab:
            return False
        filename = tab.get("filename")
        return bool(filename and is_cpp_file(filename) and not tab.get("read_only"))

    def compile_current_file(self, event=None):
        self.api.stop_running_program(silent=True)
        tab = self.api.current_tab()
        filename = tab.get("filename") if tab else None
        if not filename or not is_cpp_file(filename):
            self.api.show_message("Warning", "Please save the file as C/C++ first.")
            return False
        if tab.get("read_only"):
            return False
        if tab.get("modified") and not self.api.save_document():
            return False
        src = os.path.abspath(filename)
        base_dir = os.path.dirname(src)
        sources, missing = resolve_build_sources(src, self.extra_sources())
        if missing:
            self.api.set_diagnostics([])
            rows = [
                output_row(f"[Error] Additional source file not found: {item}", "diag_error", file=item)
                for item in missing
            ]
            self.api.show_output_rows(rows)
            return False
        out_exe = os.path.splitext(src)[0] + ".exe"
        for path in sources:
            if not self.api.save_document(path):
                return False
        compiler = self.compiler()
        env_script = ""
        if compiler == "msvc":
            env_script = self.msvc_env_script()
            if not env_script or not os.path.isfile(env_script):
                self.api.set_diagnostics([])
                if env_script:
                    self.api.write_output(f"MSVC environment script not found!\nPath: {env_script}")
                else:
                    self.api.write_output(
                        "Cannot find MSVC!\nInstall Visual Studio Build Tools with the C++ workload "
                        "or set vcvars64.bat in Build Settings."
                    )
                return False
            command = build_msvc_command(
                env_script, sources, out_exe,
                self.api.split_args(self.compile_args("msvc")),
            )
        else:
            command = build_compile_command(
                self.gpp_path(), sources, out_exe,
                self.api.split_args(self.compile_args("g++")),
            )
        try:
            ret_code, stdout, stderr = run_compile(command, cwd=base_dir)
        except FileNotFoundError:
            self.api.set_diagnostics([])
            if compiler == "msvc":
                self.api.write_output(f"Cannot find MSVC!\nPath: {env_script}")
            else:
                self.api.write_output(f"Cannot find g++!\nPath: {self.gpp_path()}")
            return False
        except Exception as exc:
            self.api.set_diagnostics([])
            self.api.write_output(f"Compile Failed:\n{exc}")
            return False
        self.last_out_exe = out_exe
        full_output = (stdout + "\n" + stderr).strip()
        if full_output:
            parsed = parse_msvc_diagnostics(full_output, base_dir) if compiler == "msvc" else self.api.parse_diagnostics(full_output, base_dir)
        else:
            parsed = []
        ok, rows, text = format_build_result(parsed, ret_code, full_output)
        self.api.set_diagnostics(rows)
        if text is not None:
            self.api.write_output(text)
        else:
            self.api.show_output_rows(rows)
        return ok

    def build_and_run(self, event=None):
        tab = self.api.current_tab()
        filename = tab.get("filename") if tab else None
        if not filename or not is_cpp_file(filename):
            self.api.show_message("Warning", "Please save the file as C/C++ first.")
            return False
        if tab.get("read_only"):
            return False
        if not self.compile_current_file():
            return False
        src = os.path.abspath(filename)
        out_exe = self.last_out_exe or os.path.splitext(src)[0] + ".exe"
        base_dir = os.path.dirname(src)
        if not os.path.isfile(out_exe):
            self.api.write_output(f"Executable not found:\n{out_exe}")
            return False
        return self.api.run_in_output(out_exe, base_dir)

    def run_compiled_console(self, event=None):
        tab = self.api.current_tab()
        filename = tab.get("filename") if tab else None
        if not filename or not is_cpp_file(filename) or tab.get("read_only"):
            return False
        src = os.path.abspath(filename)
        out_exe = os.path.splitext(src)[0] + ".exe"
        if not os.path.exists(out_exe):
            if not self.compile_current_file():
                return False
        try:
            subprocess.Popen(["cmd", "/k", out_exe], cwd=os.path.dirname(out_exe))
        except Exception as exc:
            self.api.show_message("Run Error", f"Failed to run executable:\n{exc}")
            return False
        return True

    def show_build_settings(self, event=None):
        root = self.api.app.root
        dlg = BaseDialog(root, "Build Settings", self.api,
                         dark=bool(self.api.app.dark_on), modal=True,
                         resizable=False, grab=True)
        colors = dlg._get_cur_color()

        def get_colors():
            return colors

        body = tk.Frame(dlg, bg=colors["bg"])
        body.pack(fill="both", expand=True, padx=18, pady=(14, 6))
        body.columnconfigure(0, weight=1)

        tk.Label(
            body, text="Compiler:", bg=colors["bg"], fg=colors["fg"],
            font=("Segoe UI", 9), anchor="w",
        ).grid(row=0, column=0, sticky="w")
        selected_comp = self.compiler()
        args_cache = {
            "g++": self.compile_args("g++"),
            "msvc": self.compile_args("msvc"),
        }
        current_comp = [selected_comp]
        comp_var = tk.StringVar(value="MSVC" if selected_comp == "msvc" else "g++")
        args_var = tk.StringVar(value=args_cache[selected_comp])

        def on_comp_change(value):
            new = "msvc" if value == "MSVC" else "g++"
            if new == current_comp[0]:
                return
            args_cache[current_comp[0]] = args_var.get().strip()
            current_comp[0] = new
            args_var.set(args_cache[new])

        comp_dropdown = create_dropdown(
            body, comp_var, ("g++", "MSVC"), get_colors,
            command=on_comp_change, width=14,
        )
        comp_dropdown.grid(row=1, column=0, sticky="w", pady=(4, 10))

        tk.Label(
            body, text="g++ executable path:", bg=colors["bg"], fg=colors["fg"],
            font=("Segoe UI", 9), anchor="w",
        ).grid(row=4, column=0, sticky="w")
        gpp_row = tk.Frame(body, bg=colors["bg"])
        gpp_row.grid(row=5, column=0, sticky="ew", pady=(4, 10))
        gpp_row.columnconfigure(0, weight=1)
        gpp_var = tk.StringVar(value=self.gpp_path())
        gpp_entry = create_entry(gpp_row, textvariable=gpp_var, c=colors,
                                 font=("Consolas", 9))
        gpp_entry.grid(row=0, column=0, sticky="ew")

        def browse_gpp():
            current = gpp_var.get().strip()
            init_dir = os.path.dirname(current) if os.path.isfile(current) else None
            selected = filedialog.askopenfilename(
                parent=dlg, title="Select g++.exe", initialdir=init_dir,
                filetypes=[("Executable (*.exe)", "*.exe"), ("All files", "*.*")],
            )
            if selected:
                gpp_var.set(os.path.normpath(selected))

        btn_gpp, _ = create_flat_button(gpp_row, "Browse", browse_gpp, get_colors)
        btn_gpp.grid(row=0, column=1, padx=(8, 0))

        tk.Label(
            body, text="Compiler arguments:", bg=colors["bg"], fg=colors["fg"],
            font=("Segoe UI", 9), anchor="w",
        ).grid(row=2, column=0, sticky="w")
        args_entry = create_entry(body, textvariable=args_var, c=colors,
                                  font=("Consolas", 9))
        args_entry.grid(row=3, column=0, sticky="ew", pady=(4, 10))

        tk.Label(
            body, text="MSVC environment script (vcvars64.bat, blank = auto-detect):",
            bg=colors["bg"], fg=colors["fg"], font=("Segoe UI", 9), anchor="w",
        ).grid(row=6, column=0, sticky="w")
        script_row = tk.Frame(body, bg=colors["bg"])
        script_row.grid(row=7, column=0, sticky="ew", pady=(4, 10))
        script_row.columnconfigure(0, weight=1)
        script_value = str(self.api.get_setting("msvc_env_script", "") or "").strip()
        if not script_value:
            try:
                script_value = detect_msvc()
            except Exception:
                script_value = ""
        script_var = tk.StringVar(value=script_value)
        script_entry = create_entry(script_row, textvariable=script_var, c=colors,
                                    font=("Consolas", 9))
        script_entry.grid(row=0, column=0, sticky="ew")

        def browse_msvc():
            current = script_var.get().strip()
            init_dir = os.path.dirname(current) if os.path.isfile(current) else None
            selected = filedialog.askopenfilename(
                parent=dlg, title="Select vcvars64.bat", initialdir=init_dir,
                filetypes=[("Batch script (*.bat)", "*.bat"), ("All files", "*.*")],
            )
            if selected:
                script_var.set(os.path.normpath(selected))

        btn_script, _ = create_flat_button(script_row, "Browse", browse_msvc, get_colors)
        btn_script.grid(row=0, column=1, padx=(8, 0))

        timeout_row = tk.Frame(body, bg=colors["bg"])
        timeout_row.grid(row=8, column=0, sticky="w", pady=(0, 10))
        tk.Label(
            timeout_row, text="Run timeout (seconds, 0 = no timeout):",
            bg=colors["bg"], fg=colors["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        timeout_var = tk.StringVar(value=format_timeout(self.api.get_run_timeout()))
        timeout_entry = create_entry(timeout_row, textvariable=timeout_var, c=colors,
                                     width=8, font=("Segoe UI", 9), justify="center")
        timeout_entry.pack(side="left", padx=(8, 0))

        tk.Label(
            body, text="Additional source files:", bg=colors["bg"], fg=colors["fg"],
            font=("Segoe UI", 9, "bold"), anchor="w",
        ).grid(row=9, column=0, sticky="w")
        list_frame = tk.Frame(body, bg=colors["bg"])
        list_frame.grid(row=10, column=0, sticky="ew")
        listbox = tk.Listbox(
            list_frame, height=6, bg=colors["entry_bg"], fg=colors["fg"],
            selectbackground=colors["select_bg"], selectforeground=colors["select_fg"],
            relief="flat", highlightthickness=1, highlightbackground=colors["entry_border"],
            font=("Consolas", 9), activestyle="none",
        )
        scrollbar = ModernScrollbar(list_frame, orient=tk.VERTICAL, command=listbox.yview)
        scrollbar.update_theme(colors["entry_bg"], colors["border"], colors["active_bg"])
        listbox.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        listbox.pack(side="left", fill="both", expand=True)

        current_file = self.api.current_file()
        base_dir = os.path.dirname(os.path.abspath(current_file)) if current_file else os.getcwd()
        extra_items = list(self.extra_sources())

        def redisplay():
            listbox.delete(0, tk.END)
            for item in extra_items:
                listbox.insert(tk.END, item)

        redisplay()

        def add_files():
            start_dir = base_dir if os.path.isdir(base_dir) else None
            paths = filedialog.askopenfilenames(
                parent=dlg, title="Add Source Files", initialdir=start_dir,
                filetypes=[
                    ("C/C++ Source Files", "*.c;*.cc;*.cpp;*.cxx;*.h;*.hpp"),
                    ("All Files", "*.*"),
                ],
            )
            if not paths:
                return
            existing = set()
            for item in extra_items:
                resolved = resolve_extra_source(item, base_dir)
                if resolved:
                    existing.add(normalize_path_key(resolved))
            for selected in paths:
                absolute = os.path.abspath(selected)
                key = normalize_path_key(absolute)
                if key in existing:
                    continue
                existing.add(key)
                extra_items.append(make_relative_item(absolute, base_dir))
            redisplay()

        def remove_selected():
            selection = listbox.curselection()
            if not selection or not extra_items:
                return
            for index in sorted(selection, reverse=True):
                if 0 <= index < len(extra_items):
                    del extra_items[index]
            redisplay()

        def clear_all():
            extra_items.clear()
            redisplay()

        tools_row = tk.Frame(body, bg=colors["bg"])
        tools_row.grid(row=11, column=0, sticky="ew", pady=(6, 4))
        for index, (label, command) in enumerate(
            (("Add Files...", add_files), ("Remove", remove_selected), ("Clear", clear_all))
        ):
            button, _ = create_flat_button(tools_row, label, command, get_colors)
            tools_row.columnconfigure(index, weight=1, uniform="build_tools")
            button.grid(row=0, column=index, sticky="ew", padx=3)

        def ok(event=None):
            value = coerce_timeout(timeout_var.get(), default=None)
            if value is None:
                self.api.show_message(
                    "Build Settings",
                    "Invalid timeout. Enter a number of seconds (0 = no timeout).",
                    parent=dlg,
                )
                return
            selected = "msvc" if comp_var.get().strip() == "MSVC" else "g++"
            if selected != current_comp[0]:
                args_cache[current_comp[0]] = args_var.get().strip()
                current_comp[0] = selected
            args_cache[selected] = args_var.get().strip()
            self.api.set_setting("compiler", selected)
            self.api.set_setting("gplusplus_path", gpp_var.get().strip() or DEFAULT_GPP)
            self.api.set_setting("compile_args", args_cache["g++"])
            self.api.set_setting("compile_args_msvc", args_cache["msvc"])
            self.api.set_setting("msvc_env_script", script_var.get().strip())
            self.api.set_setting("compile_extra_sources", list(extra_items))
            if not self.api.set_run_timeout(value):
                self.api.show_message(
                    "Build Settings",
                    "Invalid timeout. Enter a number of seconds (0 = no timeout).",
                    parent=dlg,
                )
                return
            dlg.destroy()

        dlg._build_button_bar([("OK", ok), ("Cancel", dlg.destroy)],
                              pady=(10, 14), padx=18)
        dlg.bind("<Escape>", lambda event: dlg.destroy())
        dlg.bind("<Return>", lambda event: ok())
        dlg._show(width=600, height="req", modal=True, grab=True,
                  focus_widget=args_entry, select_all=True)

def activate(api):
    global _plugin
    _plugin = CppBuildPlugin(api)
    api.register_command(
        "build_settings", "Build Settings...",
        lambda: _plugin.show_build_settings(), menu="Tools",
    )
    api.register_command(
        "compile_cpp_file", "Compile Current File", _plugin.compile_current_file,
        shortcut="Ctrl+B", menu="Tools", enabled=_plugin.can_build,
    )
    api.register_command(
        "build_and_run_cpp_file", "Build & Run", _plugin.build_and_run,
        shortcut="Ctrl+R", menu="Tools", enabled=_plugin.can_build,
    )
    api.register_command(
        "run_compiled_program", "Run Compiled Program (Console)", _plugin.run_compiled_console,
        menu="Tools", enabled=_plugin.can_build,
    )


def deactivate():
    global _plugin
    _plugin = None
