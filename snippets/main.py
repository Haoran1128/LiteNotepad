import tkinter as tk
from .snippets_core import (
    LANGUAGES,
    default_snippets,
    guess_language,
    new_snippet_id,
    normalize_snippets,
    placeholder_fields,
    render_snippet,
)
from .ui import (
    BaseDialog,
    ModernScrollbar,
    create_dropdown,
    create_entry,
)

_api = None
ALL_LANGUAGES = "All languages"


class SnippetStore:
    def __init__(self, api):
        self.api = api
        raw = api.get_setting("snippets")
        if raw is None:
            self.items = default_snippets()
        else:
            self.items = normalize_snippets(raw)

    def save(self):
        self.api.set_setting("snippets", self.items)


class SnippetEditorDialog(BaseDialog):
    def __init__(self, parent, api, snippet=None, existing_names=None, default_language="General"):
        super().__init__(parent, "Edit Snippet" if snippet else "New Snippet", api,
                         dark=bool(api.app.dark_on), modal=True, resizable=True, grab=True)
        self._snippet = snippet
        self._existing_names = {str(n).casefold() for n in (existing_names or [])}
        self._own_name = snippet["name"].casefold() if snippet else ""
        extra_langs = [snippet["language"]] if snippet and snippet.get("language") not in LANGUAGES else []
        self._languages = list(LANGUAGES) + [x for x in extra_langs if x not in LANGUAGES]
        initial_lang = snippet["language"] if snippet else default_language
        if initial_lang not in self._languages:
            initial_lang = "General"
        self.lang_var = tk.StringVar(value=initial_lang)
        self.name_var = tk.StringVar(value=snippet["name"] if snippet else "")
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda e: self._cancel())
        self._show(width=640, height=520, min_width=500, min_height=380,
                   focus_widget=self.name_entry, modal=True, grab=True)

    def _get_color(self):
        return self.c

    def _build(self):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(
            header, text="Edit Snippet" if self._snippet else "New Snippet",
            bg=c["bg"], fg=c["fg"], font=("Segoe UI", 12, "bold"),
        ).pack(side="left")

        form = tk.Frame(self, bg=c["bg"])
        form.pack(fill="x", padx=12, pady=(0, 6))
        row_name = tk.Frame(form, bg=c["bg"])
        row_name.pack(fill="x", pady=3)
        tk.Label(
            row_name, text="Name:", width=10, anchor="w", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9),
        ).pack(side="left")
        self.name_entry = create_entry(row_name, textvariable=self.name_var, c=c, width=40)
        self.name_entry.pack(side="left", fill="x", expand=True, ipady=2)
        row_lang = tk.Frame(form, bg=c["bg"])
        row_lang.pack(fill="x", pady=3)
        tk.Label(
            row_lang, text="Language:", width=10, anchor="w", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9),
        ).pack(side="left")
        menu = create_dropdown(row_lang, self.lang_var, self._languages, self._get_color, width=28)
        menu.pack(side="left")

        content_header = tk.Frame(self, bg=c["bg"])
        content_header.pack(fill="x", padx=12, pady=(4, 2))
        tk.Label(
            content_header, text="Content", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        tk.Label(
            content_header, text="Placeholders: ${1:default}, ${2}",
            bg=c["bg"], fg=c["sub_fg"] if "sub_fg" in c else c.get("status_fg", c["fg"]),
            font=("Segoe UI", 9),
        ).pack(side="right")

        text_frame = tk.Frame(self, bg=c["entry_border"])
        text_frame.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.content_text = tk.Text(
            text_frame, wrap="none", bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], selectbackground=c["select_bg"],
            selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
            bd=0, padx=6, pady=5, font=("Consolas", 10), undo=True,
        )
        self.content_sb = ModernScrollbar(text_frame, orient=tk.VERTICAL, command=self.content_text.yview)
        self.content_sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.content_sb.pack(side="right", fill="y")
        self.content_text.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.content_text.configure(yscrollcommand=self.content_sb.set)
        if self._snippet:
            self.content_text.insert("1.0", self._snippet.get("content", ""))

        self.error_var = tk.StringVar(value="")
        tk.Label(
            self, textvariable=self.error_var, bg=c["bg"], fg=c["error"],
            font=("Segoe UI", 9), anchor="w",
        ).pack(fill="x", padx=12)

        self._build_button_bar(
            [("Save", self._save), ("Cancel", self._cancel)],
            pady=(6, 10), padx=12,
        )

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            self.error_var.set("Name is required.")
            self.name_entry.focus_set()
            return
        folded = name.casefold()
        if folded in self._existing_names and folded != self._own_name:
            self.error_var.set("A snippet with this name already exists.")
            self.name_entry.focus_set()
            return
        content = self.content_text.get("1.0", "end-1c")
        if not content.strip():
            self.error_var.set("Content is required.")
            self.content_text.focus_set()
            return
        self.result = {
            "id": self._snippet["id"] if self._snippet else new_snippet_id(),
            "name": name,
            "language": self.lang_var.get() or "General",
            "content": content,
        }
        self._close()

    def _cancel(self):
        self.result = None
        self._close()


class InsertValuesDialog(BaseDialog):
    def __init__(self, parent, api, snippet, fields):
        super().__init__(parent, "Insert Snippet", api, dark=bool(api.app.dark_on),
                         modal=True, resizable=False, grab=True)
        self._fields = fields
        self._vars = {}
        self._build(snippet)
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda e: self._cancel())
        first = fields[0]["key"] if fields else None
        focus = self._entries.get(first) if first is not None else None
        self._show(width=500, height="req", min_width=420, modal=True, grab=True,
                   focus_widget=focus, select_all=focus is not None)

    def _get_color(self):
        return self.c

    def _build(self, snippet):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(
            header, text=snippet["name"], bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")
        self._entries = {}
        form = tk.Frame(self, bg=c["bg"])
        form.pack(fill="x", padx=12, pady=(2, 8))
        for field in self._fields:
            key = field["key"]
            row = tk.Frame(form, bg=c["bg"])
            row.pack(fill="x", pady=3)
            tk.Label(
                row, text=f"${{{key}}}", width=7, anchor="w", bg=c["bg"],
                fg=c["fg"], font=("Consolas", 10),
            ).pack(side="left")
            var = tk.StringVar(value=str(field.get("default", "")))
            entry = create_entry(row, textvariable=var, c=c, width=36)
            entry.pack(side="left", fill="x", expand=True, ipady=2)
            entry.bind("<Return>", lambda e: self._accept())
            self._vars[key] = var
            self._entries[key] = entry
        self._build_button_bar(
            [("Insert", self._accept), ("Cancel", self._cancel)],
            pady=(0, 10), padx=12,
        )

    def _accept(self):
        self.result = {key: var.get() for key, var in self._vars.items()}
        self._close()

    def _cancel(self):
        self.result = None
        self._close()


class SnippetsDialog(BaseDialog):
    def __init__(self, parent, api, store):
        super().__init__(parent, "Code Snippets", api, dark=bool(api.app.dark_on),
                         modal=False, resizable=True, grab=True)
        self._store = store
        self._filtered = []
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda e: self._close())
        self._show(width=820, height=560, min_width=660, min_height=420,
                   modal=False, grab=True, focus_widget=self.listbox)
        self._refresh_list()

    def _get_color(self):
        return self.c

    def _sub_color(self):
        return self.c.get("status_fg") or self.c["fg"]

    def _build(self):
        c = self.c
        header = tk.Frame(self, bg=c["bg"])
        header.pack(fill="x", padx=12, pady=(10, 4))
        tk.Label(
            header, text="Code Snippets", bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")
        self.count_var = tk.StringVar(value="")
        tk.Label(
            header, textvariable=self.count_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="right")

        filters = tk.Frame(self, bg=c["bg"])
        filters.pack(fill="x", padx=12, pady=(0, 6))
        tk.Label(
            filters, text="Search:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        self.search_var = tk.StringVar(value="")
        self.search_entry = create_entry(filters, textvariable=self.search_var, c=c, width=26)
        self.search_entry.pack(side="left", padx=(6, 12), ipady=2)
        tk.Label(
            filters, text="Language:", bg=c["bg"], fg=c["fg"], font=("Segoe UI", 9),
        ).pack(side="left")
        langs = [ALL_LANGUAGES] + list(LANGUAGES)
        for item in self._store.items:
            lang = item.get("language") or "General"
            if lang not in langs:
                langs.append(lang)
        self.lang_filter_var = tk.StringVar(value=ALL_LANGUAGES)
        self.lang_menu = create_dropdown(filters, self.lang_filter_var, langs, self._get_color, width=20)
        self.lang_menu.pack(side="left", padx=(6, 0))

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        left = tk.Frame(body, bg=c["bg"])
        left.pack(side="left", fill="y")
        list_frame = tk.Frame(left, bg=c["entry_border"])
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(
            list_frame, width=34, height=16, activestyle="none",
            exportselection=False, bg=c["entry_bg"], fg=c["fg"],
            selectbackground=c["active_bg"], selectforeground=c["active_fg"],
            highlightthickness=0, bd=0, font=("Segoe UI", 9), relief="flat",
        )
        self.listbox.pack(fill="both", expand=True, padx=1, pady=1)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._on_select())
        self.listbox.bind("<Double-Button-1>", lambda e: self._insert_selected())
        self.listbox.bind("<Return>", lambda e: self._insert_selected())

        right = tk.Frame(body, bg=c["bg"])
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        preview_header = tk.Frame(right, bg=c["bg"])
        preview_header.pack(fill="x")
        self.preview_title_var = tk.StringVar(value="Preview")
        tk.Label(
            preview_header, textvariable=self.preview_title_var, bg=c["bg"], fg=c["fg"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")
        self.placeholder_var = tk.StringVar(value="")
        tk.Label(
            preview_header, textvariable=self.placeholder_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9),
        ).pack(side="right")
        preview_frame = tk.Frame(right, bg=c["entry_border"])
        preview_frame.pack(fill="both", expand=True, pady=(2, 0))
        self.preview = tk.Text(
            preview_frame, wrap="none", bg=c["entry_bg"], fg=c["fg"],
            insertbackground=c["fg"], selectbackground=c["select_bg"],
            selectforeground=c["select_fg"], relief="flat", highlightthickness=0,
            bd=0, padx=6, pady=5, font=("Consolas", 10), state="disabled", undo=False,
        )
        self.preview_sb = ModernScrollbar(preview_frame, orient=tk.VERTICAL, command=self.preview.yview)
        self.preview_sb.update_theme(c["entry_bg"], c["border"], c["active_bg"])
        self.preview_sb.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self.preview.configure(yscrollcommand=self.preview_sb.set)

        self.status_var = tk.StringVar(value="")
        tk.Label(
            self, textvariable=self.status_var, bg=c["bg"], fg=self._sub_color(),
            font=("Segoe UI", 9), anchor="w",
        ).pack(fill="x", padx=12)
        self._build_button_bar(
            [("New", self._new_snippet), ("Edit", self._edit_snippet),
             ("Delete", self._delete_snippet), ("Insert", self._insert_selected),
             ("Close", self._close)],
            pady=(0, 10), padx=12,
        )

        self.search_var.trace_add("write", lambda *a: self._refresh_list())
        self.lang_filter_var.trace_add("write", lambda *a: self._refresh_list())
        self.search_entry.bind("<Return>", lambda e: self._insert_selected())

    def _refresh_list(self, select_id=None):
        previous = self._selected_snippet()
        if select_id is None and previous is not None:
            select_id = previous.get("id")
        query = self.search_var.get().strip().casefold()
        lang = self.lang_filter_var.get()
        filtered = []
        for item in self._store.items:
            if lang != ALL_LANGUAGES and item.get("language", "General") != lang:
                continue
            if query:
                hay = (item.get("name", "") + "\n" + item.get("language", "") + "\n" + item.get("content", "")).casefold()
                if query not in hay:
                    continue
            filtered.append(item)
        self._filtered = filtered
        self.listbox.delete(0, "end")
        select_idx = 0
        for idx, item in enumerate(filtered):
            self.listbox.insert("end", f"{item['name']}  [{item.get('language', 'General')}]")
            if item.get("id") == select_id:
                select_idx = idx
        total = len(self._store.items)
        if query or lang != ALL_LANGUAGES:
            self.count_var.set(f"{len(filtered)} of {total} snippets")
        else:
            self.count_var.set(f"{total} snippet" + ("" if total == 1 else "s"))
        if filtered:
            select_idx = max(0, min(len(filtered) - 1, select_idx))
            self.listbox.selection_set(select_idx)
            self.listbox.activate(select_idx)
            self.listbox.see(select_idx)
        self._on_select()

    def _on_select(self):
        snippet = self._selected_snippet()
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        if snippet is None:
            self.preview_title_var.set("Preview")
            self.placeholder_var.set("")
            if not self._store.items:
                self.preview.insert("1.0", "No snippets yet. Click New to add one.")
            else:
                self.preview.insert("1.0", "No snippets match the current filter.")
            self.preview.configure(state="disabled")
            return
        self.preview_title_var.set(f"{snippet['name']}  [{snippet.get('language', 'General')}]")
        fields = placeholder_fields(snippet.get("content", ""))
        self.placeholder_var.set(f"{len(fields)} placeholder(s)" if fields else "No placeholders")
        self.preview.insert("1.0", snippet.get("content", ""))
        self.preview.configure(state="disabled")

    def _selected_snippet(self):
        try:
            sel = self.listbox.curselection()
        except tk.TclError:
            return None
        if not sel:
            return None
        idx = int(sel[0])
        if 0 <= idx < len(self._filtered):
            return self._filtered[idx]
        return None

    def _new_snippet(self):
        existing = {item["name"] for item in self._store.items}
        default_lang = guess_language(self._api.current_file() or "")
        dlg = SnippetEditorDialog(
            self, self._api, snippet=None, existing_names=existing,
            default_language=default_lang,
        )
        try:
            self.grab_set()
        except tk.TclError:
            pass
        if dlg.result:
            self._store.items.append(dlg.result)
            self._store.save()
            self.status_var.set(f"Added snippet '{dlg.result['name']}'.")
            self._refresh_list(select_id=dlg.result["id"])
        else:
            self._refresh_list()

    def _edit_snippet(self):
        snippet = self._selected_snippet()
        if snippet is None:
            self.status_var.set("Select a snippet first.")
            return
        existing = {item["name"] for item in self._store.items if item.get("id") != snippet.get("id")}
        dlg = SnippetEditorDialog(
            self, self._api, snippet=dict(snippet), existing_names=existing,
        )
        try:
            self.grab_set()
        except tk.TclError:
            pass
        if dlg.result:
            for idx, item in enumerate(self._store.items):
                if item.get("id") == dlg.result["id"]:
                    self._store.items[idx] = dlg.result
                    break
            self._store.save()
            self.status_var.set(f"Updated snippet '{dlg.result['name']}'.")
            self._refresh_list(select_id=dlg.result["id"])
        else:
            self._refresh_list()

    def _delete_snippet(self):
        snippet = self._selected_snippet()
        if snippet is None:
            self.status_var.set("Select a snippet first.")
            return
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            choice = self._api.show_message(
                "Delete Snippet", f"Delete snippet '{snippet['name']}'?",
                buttons=("Delete", "Cancel"), parent=self, dark=self.dark,
            )
        finally:
            try:
                self.grab_set()
            except tk.TclError:
                pass
        if choice != "Delete":
            return
        self._store.items = [item for item in self._store.items if item.get("id") != snippet.get("id")]
        self._store.save()
        self.status_var.set(f"Deleted snippet '{snippet['name']}'.")
        self._refresh_list()

    def _insert_selected(self):
        snippet = self._selected_snippet()
        if snippet is None:
            self.status_var.set("Select a snippet first.")
            return "break"
        if insert_snippet(self._api, self, snippet, self.dark):
            self._close()
        else:
            try:
                self.grab_set()
            except tk.TclError:
                pass
            self._refresh_list()
        return "break"

def insert_snippet(api, parent, snippet, dark):
    if api.current_text_widget() is None:
        api.show_message("Code Snippets", "Open a document first.", parent=parent, dark=dark)
        return False
    fields = placeholder_fields(snippet.get("content", ""))
    values = {}
    if fields:
        dlg = InsertValuesDialog(parent, api, snippet, fields)
        try:
            if isinstance(parent, tk.Toplevel):
                parent.grab_set()
        except tk.TclError:
            pass
        if dlg.result is None:
            return False
        values = dlg.result
    rendered = render_snippet(snippet.get("content", ""), values)
    if not api.replace_selection(rendered):
        api.show_message("Code Snippets", "Could not insert into the current document.", parent=parent, dark=dark)
        return False
    try:
        widget = api.current_text_widget()
        if widget is not None:
            widget.focus_set()
    except Exception:
        pass
    return True


def show_dialog(event=None):
    if _api is None:
        return "break"
    store = SnippetStore(_api)
    dlg = SnippetsDialog(_api.app.root, _api, store)
    _api.app.root.wait_window(dlg)
    return "break"


def activate(api):
    global _api
    _api = api
    api.register_menu_item(
        "snippets", "Code Snippets...", show_dialog,
        shortcut="Ctrl+Alt+J", menu="Plugins",
    )


def deactivate(api):
    global _api
    _api = None
