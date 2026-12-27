import ctypes, json, os, sys
TAG_BY_ID = {
    0: "cpp_keyword", 1: "cpp_type", 2: "cpp_number", 3: "cpp_preproc",
    4: "cpp_comment", 5: "cpp_string",
    6: "lang_keyword", 7: "lang_class", 8: "lang_func", 9: "lang_builtin",
    10: "lang_string", 11: "lang_comment", 12: "lang_number",
    13: "lang_op", 14: "lang_punc", 15: "lang_variable",
    16: "lang_tag", 17: "lang_attribute", 18: "lang_regex",
    19: "lang_escape", 20: "lang_decorator",
    21: "lang_heading", 22: "lang_bold", 23: "lang_italic",
    24: "cpp_disabled",
    25: "lang_section", 26: "lang_type",
}
_ANSI_ENC = "mbcs" if sys.platform == "win32" else "latin-1"
class NpLexerState(ctypes.Structure):
    _fields_ = [
        ("in_block_comment", ctypes.c_int),
        ("in_raw_string", ctypes.c_int),
        ("raw_delim", ctypes.c_char * 16),
        ("raw_delim_len", ctypes.c_int),
        ("string_quote", ctypes.c_int),
        ("in_multi_string", ctypes.c_int),
        ("preproc_depth", ctypes.c_int),
        ("preproc_disabled", ctypes.c_int),
        ("sub_lang", ctypes.c_int),
        ("at_line_start", ctypes.c_int),
        ("fold_depth", ctypes.c_int),
        ("lang_id", ctypes.c_int),
    ]
class NotepadCore:
    def __init__(self, dll_path):
        lib = ctypes.CDLL(dll_path)
        I, P, C = ctypes.c_int, ctypes.POINTER, ctypes.c_char_p
        lib.np_read_file.restype = P(ctypes.c_char)
        lib.np_read_file.argtypes = [C, P(I), P(I), P(I)]
        lib.np_cpp_highlight.restype = P(I)
        lib.np_cpp_highlight.argtypes = [C, P(I)]
        lib.np_syntax_highlight.restype = P(I)
        lib.np_syntax_highlight.argtypes = [C, C, C, P(I)]
        lib.np_syntax_highlight_partial.restype = P(I)
        lib.np_syntax_highlight_partial.argtypes = [
            C, P(NpLexerState), C, C,
            P(NpLexerState), I,
            P(NpLexerState), P(I), P(I)
        ]
        lib.np_highlight_session_create.restype = ctypes.c_void_p
        lib.np_highlight_session_create.argtypes = [C, C]
        lib.np_highlight_session_feed.restype = P(I)
        lib.np_highlight_session_feed.argtypes = [ctypes.c_void_p, C, I, P(I)]
        lib.np_highlight_session_states.restype = P(NpLexerState)
        lib.np_highlight_session_states.argtypes = [ctypes.c_void_p, P(I)]
        lib.np_highlight_session_folds.restype = P(I)
        lib.np_highlight_session_folds.argtypes = [ctypes.c_void_p, P(I)]
        lib.np_highlight_session_destroy.restype = None
        lib.np_highlight_session_destroy.argtypes = [ctypes.c_void_p]
        lib.np_map_syntax_ranges.restype = P(I)
        lib.np_map_syntax_ranges.argtypes = [C, P(I), I, I, P(I)]
        lib.np_get_language_name.restype = C
        lib.np_get_language_name.argtypes = [C, C]
        lib.np_language_capabilities.restype = ctypes.c_int
        lib.np_language_capabilities.argtypes = [C, C]
        lib.np_udl_clear.restype = None
        lib.np_udl_clear.argtypes = []
        lib.np_udl_register.restype = I
        lib.np_udl_register.argtypes = [C]
        lib.np_find_all.restype = P(I)
        lib.np_find_all.argtypes = [C, C, I, I, P(I)]
        lib.np_replace_all.restype = P(ctypes.c_char)
        lib.np_replace_all.argtypes = [C, C, C, I, I, P(I), P(I)]
        lib.np_find_in_files.restype = P(ctypes.c_char)
        lib.np_find_in_files.argtypes = [C, C, I, I, C, I, I, P(I), P(I), P(I), P(I)]
        lib.np_folder_list.restype = P(ctypes.c_char)
        lib.np_folder_list.argtypes = [C, C, P(I)]
        lib.np_folder_search.restype = P(ctypes.c_char)
        lib.np_folder_search.argtypes = [C, C, C, I, P(I), P(I)]
        lib.np_fs_create.restype = I
        lib.np_fs_create.argtypes = [C, I]
        lib.np_fs_rename.restype = I
        lib.np_fs_rename.argtypes = [C, C]
        lib.np_fs_delete_recycle.restype = I
        lib.np_fs_delete_recycle.argtypes = [C]
        lib.np_line_op.restype = P(ctypes.c_char)
        lib.np_line_op.argtypes = [C, I, I, P(I), P(I)]
        lib.np_export_html_body.restype = P(ctypes.c_char)
        lib.np_export_html_body.argtypes = [C, C, C, ctypes.POINTER(ctypes.c_char_p), I, P(I)]
        lib.np_count_stats.restype = None
        lib.np_count_stats.argtypes = [C, P(ctypes.c_int64), P(ctypes.c_int64), P(ctypes.c_int64)]
        lib.np_sort_lines.restype = P(ctypes.c_char)
        lib.np_sort_lines.argtypes = [C, I, I, P(I)]
        lib.np_remove_duplicate_lines.restype = P(ctypes.c_char)
        lib.np_remove_duplicate_lines.argtypes = [C, P(I)]
        lib.np_toggle_comment.restype = P(ctypes.c_char)
        lib.np_toggle_comment.argtypes = [C, P(I)]
        lib.np_toggle_block_comment.restype = P(ctypes.c_char)
        lib.np_toggle_block_comment.argtypes = [C, P(I)]
        lib.np_find_word.restype = P(I)
        lib.np_find_word.argtypes = [C, C, P(I)]
        lib.np_word_highlight.restype = P(I)
        lib.np_word_highlight.argtypes = [C, C, I, I, P(I)]
        lib.np_scan_whitespace.restype = P(I)
        lib.np_scan_whitespace.argtypes = [C, P(I)]
        lib.np_auto_session_create.restype = ctypes.c_void_p
        lib.np_auto_session_create.argtypes = [C, C, C]
        lib.np_auto_session_feed.restype = None
        lib.np_auto_session_feed.argtypes = [ctypes.c_void_p, C]
        lib.np_auto_session_finish.restype = ctypes.c_void_p
        lib.np_auto_session_finish.argtypes = [ctypes.c_void_p, I, P(I)]
        lib.np_auto_session_destroy.restype = None
        lib.np_auto_session_destroy.argtypes = [ctypes.c_void_p]
        lib.np_scan_whitespace_mapped.restype = P(I)
        lib.np_scan_whitespace_mapped.argtypes = [C, I, I, P(I)]
        lib.np_word_session_create.restype = ctypes.c_void_p
        lib.np_word_session_create.argtypes = [C]
        lib.np_word_session_feed.restype = P(I)
        lib.np_word_session_feed.argtypes = [ctypes.c_void_p, C, I, P(I)]
        lib.np_word_session_destroy.restype = None
        lib.np_word_session_destroy.argtypes = [ctypes.c_void_p]
        lib.np_bracket_session_create.restype = ctypes.c_void_p
        lib.np_bracket_session_create.argtypes = [C, C, I]
        lib.np_bracket_session_feed.restype = P(I)
        lib.np_bracket_session_feed.argtypes = [ctypes.c_void_p, C, I, I, P(I)]
        lib.np_bracket_session_destroy.restype = None
        lib.np_bracket_session_destroy.argtypes = [ctypes.c_void_p]
        lib.np_compute_folds.restype = P(I)
        lib.np_compute_folds.argtypes = [C, C, P(I), I, P(I), I, I, I, I, I, I, I, I, P(I), P(I)]
        lib.np_free.restype = None
        lib.np_free.argtypes = [ctypes.c_void_p]
        lib.np_diff_text.restype = P(ctypes.c_char)
        lib.np_diff_text.argtypes = [C, C, P(I)]
        lib.np_diff_view.restype = P(ctypes.c_char)
        lib.np_diff_view.argtypes = [C, C, P(I)]
        lib.np_markdown_to_html.restype = P(ctypes.c_char)
        lib.np_markdown_to_html.argtypes = [C, P(I)]
        lib.np_convert_case.restype = P(ctypes.c_char)
        lib.np_convert_case.argtypes = [C, I, P(I)]
        lib.np_add_line_numbers.restype = P(ctypes.c_char)
        lib.np_add_line_numbers.argtypes = [C, I, P(I)]
        lib.np_remove_line_numbers.restype = P(ctypes.c_char)
        lib.np_remove_line_numbers.argtypes = [C, P(I)]
        lib.np_get_indent.restype = P(C)
        lib.np_get_indent.argtypes = [C, I, P(I)]
        lib.np_scan_symbols.restype = P(ctypes.c_char)
        lib.np_scan_symbols.argtypes = [C, C, C, P(I)]
        I64 = ctypes.c_int64
        lib.np_bin_create.restype = ctypes.c_void_p
        lib.np_bin_create.argtypes = []
        lib.np_bin_destroy.restype = None
        lib.np_bin_destroy.argtypes = [ctypes.c_void_p]
        lib.np_bin_load.restype = I
        lib.np_bin_load.argtypes = [ctypes.c_void_p, C]
        lib.np_bin_save.restype = I
        lib.np_bin_save.argtypes = [ctypes.c_void_p, C]
        lib.np_bin_size.restype = I64
        lib.np_bin_size.argtypes = [ctypes.c_void_p]
        lib.np_bin_get_byte.restype = I
        lib.np_bin_get_byte.argtypes = [ctypes.c_void_p, I64]
        lib.np_bin_get_data.restype = P(ctypes.c_char)
        lib.np_bin_get_data.argtypes = [ctypes.c_void_p, P(I)]
        lib.np_bin_set_byte.restype = I
        lib.np_bin_set_byte.argtypes = [ctypes.c_void_p, I64, I]
        lib.np_bin_set_cursor.restype = None
        lib.np_bin_set_cursor.argtypes = [ctypes.c_void_p, I64, I, I]
        lib.np_bin_get_state.restype = None
        lib.np_bin_get_state.argtypes = [
            ctypes.c_void_p, P(I64), P(I64), P(I), P(I), P(I), P(I), P(I)
        ]
        lib.np_bin_input_hex.restype = I
        lib.np_bin_input_hex.argtypes = [ctypes.c_void_p, I]
        lib.np_bin_input_ascii.restype = I
        lib.np_bin_input_ascii.argtypes = [ctypes.c_void_p, I]
        lib.np_bin_insert_byte.restype = I
        lib.np_bin_insert_byte.argtypes = [ctypes.c_void_p]
        lib.np_bin_delete_byte.restype = I
        lib.np_bin_delete_byte.argtypes = [ctypes.c_void_p]
        lib.np_bin_undo.restype = I
        lib.np_bin_undo.argtypes = [ctypes.c_void_p]
        lib.np_bin_redo.restype = I
        lib.np_bin_redo.argtypes = [ctypes.c_void_p]
        lib.np_bin_render_rows.restype = P(ctypes.c_char)
        lib.np_bin_render_rows.argtypes = [ctypes.c_void_p, I, I, I, P(I)]
        lib.np_bin_find_all.restype = P(ctypes.c_char)
        lib.np_bin_find_all.argtypes = [ctypes.c_void_p, C, I, I, I, P(I)]
        lib.np_bin_replace_all.restype = I
        lib.np_bin_replace_all.argtypes = [ctypes.c_void_p, C, I, C, I, I, I, P(I)]
        lib.np_is_binary_file.restype = I
        lib.np_is_binary_file.argtypes = [C]
        self.lib = lib
        lib.np_macro_create.restype = ctypes.c_void_p
        lib.np_macro_create.argtypes = []
        lib.np_macro_destroy.restype = None
        lib.np_macro_destroy.argtypes = [ctypes.c_void_p]
        lib.np_macro_start.restype = None
        lib.np_macro_start.argtypes = [ctypes.c_void_p]
        lib.np_macro_stop.restype = None
        lib.np_macro_stop.argtypes = [ctypes.c_void_p]
        lib.np_macro_is_recording.restype = ctypes.c_int
        lib.np_macro_is_recording.argtypes = [ctypes.c_void_p]
        lib.np_macro_record_op.restype = None
        lib.np_macro_record_op.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p,
            ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p
        ]
        lib.np_macro_compress.restype = None
        lib.np_macro_compress.argtypes = [ctypes.c_void_p]
        lib.np_macro_op_count.restype = ctypes.c_int
        lib.np_macro_op_count.argtypes = [ctypes.c_void_p]
        lib.np_macro_to_json.restype = ctypes.POINTER(ctypes.c_char)
        lib.np_macro_to_json.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
        lib.np_macro_from_json.restype = None
        lib.np_macro_from_json.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.np_autocomplete.restype = P(ctypes.c_char)
        lib.np_autocomplete.argtypes = [C, C, C, I, I, P(I)]
        lib.np_find_matching_bracket.restype = P(I)
        lib.np_find_matching_bracket.argtypes = [C, I, P(I)]
        lib.np_mc_exec.restype = P(ctypes.c_char)
        lib.np_mc_exec.argtypes = [C, P(I), I, C, C, I, I, I, I, P(I)]
        lib.np_macro_play.restype = ctypes.POINTER(ctypes.c_char)
        lib.np_macro_play.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int)
        ]
    def read_file(self, path):
        enc_id = ctypes.c_int(0)
        line_ending = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_read_file(path.encode("utf-8"), ctypes.byref(enc_id), ctypes.byref(line_ending), ctypes.byref(n))
        if not ptr:
            return None, "utf-8", "UTF-8", "LF"
        content = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        enc_map = {0: ("utf-8", "UTF-8"), 1: (_ANSI_ENC, "System ANSI"), 2: ("utf-16", "UTF-16"), 3: ("utf-8-sig", "UTF-8")}
        enc, disp = enc_map.get(enc_id.value, ("utf-8", "UTF-8"))
        le = "CRLF" if line_ending.value == 1 else "LF"
        return content, enc, disp, le
    def syntax_highlight(self, text, filename="", forced_lang=""):
        if not text:
            return []
        try:
            cnt = ctypes.c_int(0)
            arr = self.lib.np_syntax_highlight(
                text.encode("utf-8"),
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8"),
                ctypes.byref(cnt)
            )
            if not arr:
                return []
            n = cnt.value
            out = [(arr[i], arr[i + 1], arr[i + 2]) for i in range(0, n, 3)]
            self.lib.np_free(arr)
            return out
        except Exception:
            return []
    def syntax_highlight_partial(self, text, start_state, filename="", forced_lang="", max_lines=10000):
        if not text:
            return [], start_state, []
        try:
            max_lines = max(2, int(max_lines))
            out_states = (NpLexerState * max_lines)()
            end_state = NpLexerState()
            line_count = ctypes.c_int(0)
            cnt = ctypes.c_int(0)
            arr = self.lib.np_syntax_highlight_partial(
                text.encode("utf-8"),
                ctypes.byref(start_state),
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8"),
                out_states, max_lines,
                ctypes.byref(end_state),
                ctypes.byref(line_count),
                ctypes.byref(cnt)
            )
            new_states = [out_states[i] for i in range(min(line_count.value, max_lines))]
            ranges = []
            if arr:
                n = cnt.value
                ranges = [(arr[i], arr[i + 1], arr[i + 2], arr[i + 3]) for i in range(0, n, 4)]
                self.lib.np_free(arr)
            return ranges, end_state, new_states
        except Exception:
            return [], start_state, []
    def highlight_session_create(self, filename="", forced_lang=""):
        try:
            handle = self.lib.np_highlight_session_create(
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8")
            )
            return handle or None
        except Exception:
            return None
    def highlight_session_feed(self, handle, text, chunk_lines):
        if not handle:
            return []
        try:
            cnt = ctypes.c_int(0)
            arr = self.lib.np_highlight_session_feed(
                handle, (text or "").encode("utf-8"),
                max(1, int(chunk_lines)), ctypes.byref(cnt)
            )
            if not arr:
                return []
            n = cnt.value
            out = [(arr[i], arr[i + 1], arr[i + 2], arr[i + 3], arr[i + 4])
                   for i in range(0, n, 5)]
            self.lib.np_free(arr)
            return out
        except Exception:
            return []
    def highlight_session_states(self, handle):
        if not handle:
            return []
        try:
            cnt = ctypes.c_int(0)
            ptr = self.lib.np_highlight_session_states(handle, ctypes.byref(cnt))
            if not ptr:
                return []
            n = cnt.value
            if n <= 0:
                return []
            raw = ctypes.string_at(ptr, n * ctypes.sizeof(NpLexerState))
            arr = (NpLexerState * n).from_buffer_copy(raw)
            return [arr[i] for i in range(n)]
        except Exception:
            return []
    def highlight_session_folds(self, handle):
        if not handle:
            return {}
        try:
            cnt = ctypes.c_int(0)
            ptr = self.lib.np_highlight_session_folds(handle, ctypes.byref(cnt))
            if not ptr:
                return {}
            n = cnt.value
            return {ptr[i]: ptr[i + 1] for i in range(0, n, 2)}
        except Exception:
            return {}
    def highlight_session_destroy(self, handle):
        if not handle:
            return
        try:
            self.lib.np_highlight_session_destroy(handle)
        except Exception:
            pass
    def map_syntax_ranges(self, text, ranges, start_line=1):
        rlist = list(ranges or [])
        if not text or not rlist:
            return []
        try:
            arr = (ctypes.c_int * (len(rlist) * 4))()
            for i, item in enumerate(rlist):
                cs, ce, tid = item[0], item[1], item[2]
                arr[i * 4] = int(cs)
                arr[i * 4 + 1] = int(ce)
                arr[i * 4 + 2] = int(tid)
                arr[i * 4 + 3] = int(item[3]) if len(item) > 3 else 0
            cnt = ctypes.c_int(0)
            ptr = self.lib.np_map_syntax_ranges(
                (text or "").encode("utf-8"), arr, len(rlist),
                int(start_line), ctypes.byref(cnt)
            )
            if not ptr:
                return []
            n = cnt.value
            out = [(ptr[i], ptr[i + 1], ptr[i + 2], ptr[i + 3], ptr[i + 4])
                   for i in range(0, n, 5)]
            self.lib.np_free(ptr)
            return out
        except Exception:
            return []
    def get_language_name(self, filename="", forced_lang=""):
        try:
            res = self.lib.np_get_language_name(
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8")
            )
            if res:
                return res.decode("utf-8", errors="replace")
        except Exception:
            pass
        return ""
    def language_capabilities(self, filename="", forced_lang=""):
        mask = int(self.lib.np_language_capabilities(
            (filename or "").encode("utf-8"),
            (forced_lang or "").encode("utf-8")
        ))
        return {
            "highlight": bool(mask & 1),
            "function_list": bool(mask & 2),
            "autocomplete": bool(mask & 4),
        }
    def udl_clear(self):
        try:
            self.lib.np_udl_clear()
        except Exception:
            pass
    def udl_register(self, definition):
        try:
            raw = json.dumps(definition or {}, ensure_ascii=False)
            return int(self.lib.np_udl_register(raw.encode("utf-8")))
        except Exception:
            return 0
    def udl_register_all(self, definitions):
        self.udl_clear()
        ids = []
        for definition in definitions or []:
            uid = self.udl_register(definition)
            if uid:
                ids.append(uid)
        return ids
    def cpp_highlight(self, text):
        return self.syntax_highlight(text, "file.cpp", "cpp")
    def find_all(self, text, pattern, use_regex=False, match_case=False):
        if not text or not pattern: return None
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_all(text.encode("utf-8"), pattern.encode("utf-8"),
                                   1 if use_regex else 0, 1 if match_case else 0, ctypes.byref(cnt))
        if not arr: return None
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1]) for i in range(0, n, 2)]
        self.lib.np_free(arr)
        return out
    def replace_all(self, text, pattern, replacement, use_regex=False, match_case=False):
        if not text or not pattern:
            return None, 0
        cnt = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_replace_all(
            text.encode("utf-8"), pattern.encode("utf-8"), (replacement or "").encode("utf-8"),
            1 if use_regex else 0, 1 if match_case else 0, ctypes.byref(cnt), ctypes.byref(n)
        )
        if not ptr:
            return None, 0
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out, cnt.value
    def find_in_files(self, root_dir, pattern, use_regex=False, match_case=False, include_exts="", recursive=True, max_results=10000):
        if not root_dir or not pattern:
            return None
        scanned = ctypes.c_int(0)
        matched = ctypes.c_int(0)
        truncated = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_find_in_files(
            root_dir.encode("utf-8"), pattern.encode("utf-8"),
            1 if use_regex else 0, 1 if match_case else 0,
            (include_exts or "").encode("utf-8"),
            1 if recursive else 0, int(max_results),
            ctypes.byref(scanned), ctypes.byref(matched), ctypes.byref(truncated), ctypes.byref(n)
        )
        if not ptr:
            return None, scanned.value, matched.value, bool(truncated.value)
        raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        try:
            data = json.loads(raw)
            matches = data.get("matches", [])
        except Exception:
            matches = []
        return matches, scanned.value, matched.value, bool(truncated.value)
    def folder_list(self, folder, hidden_dirs=""):
        n = ctypes.c_int(0)
        ptr = self.lib.np_folder_list(
            str(folder or "").encode("utf-8"),
            str(hidden_dirs or "").encode("utf-8"),
            ctypes.byref(n)
        )
        if not ptr:
            return {"ok": False, "entries": []}
        raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        try:
            data = json.loads(raw)
        except Exception:
            data = None
        if not isinstance(data, dict):
            return {"ok": False, "entries": []}
        if not isinstance(data.get("entries"), list):
            data["entries"] = []
        return data
    def folder_search(self, folder, query, hidden_dirs="", limit=500):
        truncated = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_folder_search(
            str(folder or "").encode("utf-8"),
            str(query or "").encode("utf-8"),
            str(hidden_dirs or "").encode("utf-8"),
            int(limit),
            ctypes.byref(truncated),
            ctypes.byref(n)
        )
        if not ptr:
            return {"ok": False, "matches": [], "truncated": False}
        raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        try:
            data = json.loads(raw)
        except Exception:
            data = None
        if not isinstance(data, dict):
            data = {"ok": False, "matches": [], "truncated": False}
        if not isinstance(data.get("matches"), list):
            data["matches"] = []
        data["truncated"] = bool(truncated.value) or bool(data.get("truncated"))
        return data
    def fs_create(self, path, is_dir=False):
        return int(self.lib.np_fs_create(
            str(path or "").encode("utf-8"),
            1 if is_dir else 0
        ))
    def fs_rename(self, old_path, new_path):
        return int(self.lib.np_fs_rename(
            str(old_path or "").encode("utf-8"),
            str(new_path or "").encode("utf-8")
        ))
    def fs_delete_recycle(self, path):
        return int(self.lib.np_fs_delete_recycle(str(path or "").encode("utf-8")))
    def line_op(self, text, line, op):
        if text is None:
            return None, line
        nl = ctypes.c_int(line)
        n = ctypes.c_int(0)
        ptr = self.lib.np_line_op(text.encode("utf-8"), int(line), int(op), ctypes.byref(nl), ctypes.byref(n))
        if not ptr:
            return None, line
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out, nl.value
    def export_html_body(self, text, filename="", forced_lang="", colors=None):
        if text is None:
            return ""
        if not colors:
            colors = [None] * 27
        arr = (ctypes.c_char_p * len(colors))()
        for i in range(len(colors)):
            v = colors[i] if i < len(colors) else None
            arr[i] = v.encode("utf-8") if v else None
        n = ctypes.c_int(0)
        ptr = self.lib.np_export_html_body(
            text.encode("utf-8"), (filename or "").encode("utf-8"), (forced_lang or "").encode("utf-8"),
            arr, len(colors), ctypes.byref(n)
        )
        if not ptr:
            return ""
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def count_stats(self, text):
        c = ctypes.c_int64(); l = ctypes.c_int64(); w = ctypes.c_int64()
        self.lib.np_count_stats(text.encode("utf-8"), ctypes.byref(c), ctypes.byref(l), ctypes.byref(w))
        return c.value, l.value, w.value
    def sort_lines(self, text, ascending=True, ignore_case=False):
        n = ctypes.c_int(0)
        ptr = self.lib.np_sort_lines(text.encode("utf-8"), 1 if ascending else 0, 1 if ignore_case else 0, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def remove_duplicate_lines(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_duplicate_lines(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def toggle_comment(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_toggle_comment(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def toggle_block_comment(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_toggle_block_comment(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def scan_symbols(self, text, filename="", forced_lang=""):
        if not text:
            return []
        cnt = ctypes.c_int(0)
        ptr = self.lib.np_scan_symbols(
            text.encode("utf-8"),
            (filename or "").encode("utf-8"),
            (forced_lang or "").encode("utf-8"),
            ctypes.byref(cnt)
        )
        if not ptr:
            return []
        raw = ctypes.string_at(ptr).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        data = json.loads(raw)
        if not isinstance(data, list):
            return []
        out = []
        for item in data:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not name:
                continue
            try:
                line = int(item.get("line", 1))
            except (TypeError, ValueError):
                line = 1
            try:
                depth = int(item.get("depth", 0))
            except (TypeError, ValueError):
                depth = 0
            out.append({
                "name": str(name),
                "kind": "class" if item.get("kind") == "class" else "function",
                "detail": str(item.get("detail", "") or ""),
                "line": max(1, line),
                "depth": max(0, depth),
            })
        return out
    def find_word(self, text, word):
        if not text or not word: return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_word(text.encode("utf-8"), word.encode("utf-8"), ctypes.byref(cnt))
        if not arr: return []
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1]) for i in range(0, n, 2)]
        self.lib.np_free(arr)
        return out
    def word_highlight(self, text, word, max_chars=200000, max_word_len=64):
        if not text or not word:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_word_highlight(
            text.encode("utf-8"), word.encode("utf-8"),
            int(max_chars), int(max_word_len), ctypes.byref(cnt)
        )
        if not arr:
            return []
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1]) for i in range(0, n, 2)]
        self.lib.np_free(arr)
        return out
    def scan_whitespace(self, text):
        if not text:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_scan_whitespace(text.encode("utf-8"), ctypes.byref(cnt))
        if not arr:
            return []
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1], arr[i + 2]) for i in range(0, n, 3)]
        self.lib.np_free(arr)
        return out
    def scan_whitespace_mapped(self, text, start_line=1, start_col=0):
        if not text:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_scan_whitespace_mapped(
            text.encode("utf-8"), int(start_line), int(start_col), ctypes.byref(cnt)
        )
        if not arr:
            return []
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1], arr[i + 2], arr[i + 3], arr[i + 4])
               for i in range(0, n, 5)]
        self.lib.np_free(arr)
        return out
    def auto_session_create(self, prefix, filename="", forced_lang=""):
        if not prefix:
            return None
        try:
            h = self.lib.np_auto_session_create(
                prefix.encode("utf-8"),
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8"),
            )
        except Exception:
            return None
        return h or None
    def auto_session_feed(self, handle, text):
        if not handle or not text:
            return
        try:
            self.lib.np_auto_session_feed(handle, text.encode("utf-8"))
        except Exception:
            pass
    def auto_session_finish(self, handle, max_results=80):
        if not handle:
            return []
        cnt = ctypes.c_int(0)
        ptr = self.lib.np_auto_session_finish(handle, int(max_results), ctypes.byref(cnt))
        if not ptr:
            return []
        try:
            raw = ctypes.string_at(ptr)
            text = raw.decode("utf-8", errors="replace") if raw else ""
        finally:
            self.lib.np_free(ptr)
        if not text:
            return []
        return [line for line in text.split("\n") if line]
    def auto_session_destroy(self, handle):
        if handle:
            try:
                self.lib.np_auto_session_destroy(handle)
            except Exception:
                pass
    def word_session_create(self, word):
        if not word:
            return None
        try:
            handle = self.lib.np_word_session_create(word.encode("utf-8"))
        except Exception:
            return None
        return handle or None
    def word_session_feed(self, handle, text, chunk_lines):
        if not handle or not text or int(chunk_lines) <= 0:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_word_session_feed(
            handle, text.encode("utf-8"), int(chunk_lines), ctypes.byref(cnt)
        )
        if not arr:
            return []
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1], arr[i + 2], arr[i + 3])
               for i in range(0, n, 4)]
        self.lib.np_free(arr)
        return out
    def word_session_destroy(self, handle):
        if handle:
            try:
                self.lib.np_word_session_destroy(handle)
            except Exception:
                pass
    def bracket_session_create(self, open_ch, close_ch, direction):
        if not open_ch or not close_ch:
            return None
        try:
            handle = self.lib.np_bracket_session_create(
                str(open_ch).encode("utf-8"), str(close_ch).encode("utf-8"), int(direction)
            )
        except Exception:
            return None
        return handle or None
    def bracket_session_feed(self, handle, text, start_line, start_col):
        if not handle or not text:
            return None
        cnt = ctypes.c_int(0)
        arr = self.lib.np_bracket_session_feed(
            handle, text.encode("utf-8"), int(start_line), int(start_col), ctypes.byref(cnt)
        )
        if not arr:
            return None
        try:
            if cnt.value < 2:
                return None
            return int(arr[0]), int(arr[1])
        finally:
            self.lib.np_free(arr)
    def bracket_session_destroy(self, handle):
        if handle:
            try:
                self.lib.np_bracket_session_destroy(handle)
            except Exception:
                pass
    def compute_folds(self, start_line, end_line, use_text, ranges_use, lang_name,
                      old_folds, delta, old_k, total_lines, full, reached_end):
        rlist = list(ranges_use or [])
        r_arr = (ctypes.c_int * (len(rlist) * 4))() if rlist else None
        for i, item in enumerate(rlist):
            cs, ce, tid, fold = item
            r_arr[i * 4] = int(cs)
            r_arr[i * 4 + 1] = int(ce)
            r_arr[i * 4 + 2] = int(tid)
            r_arr[i * 4 + 3] = int(fold)
        items = list((old_folds or {}).items())
        o_arr = (ctypes.c_int * (len(items) * 2))() if items else None
        for i, (os_line, oe_line) in enumerate(items):
            o_arr[i * 2] = int(os_line)
            o_arr[i * 2 + 1] = int(oe_line)
        cnt = ctypes.c_int(0)
        unres = ctypes.c_int(0)
        arr = self.lib.np_compute_folds(
            (use_text or "").encode("utf-8"), (lang_name or "").encode("utf-8"),
            r_arr, len(rlist), o_arr, len(items),
            int(delta), int(old_k), int(start_line), int(end_line), int(total_lines),
            1 if full else 0, 1 if reached_end else 0,
            ctypes.byref(cnt), ctypes.byref(unres)
        )
        folds = {}
        if arr:
            n = cnt.value
            for i in range(0, n, 2):
                folds[arr[i]] = arr[i + 1]
            self.lib.np_free(arr)
        return folds, bool(unres.value)
    def diff_text(self, text1, text2):
        if not text1 and not text2: return ""
        n = ctypes.c_int(0)
        ptr = self.lib.np_diff_text(text1.encode("utf-8"), text2.encode("utf-8"), ctypes.byref(n))
        if not ptr: return None
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def diff_view(self, text1, text2):
        n = ctypes.c_int(0)
        ptr = self.lib.np_diff_view((text1 or "").encode("utf-8"), (text2 or "").encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return json.loads(raw)
    def markdown_to_html(self, text):
        if not text:
            return ""
        n = ctypes.c_int(0)
        ptr = self.lib.np_markdown_to_html(text.encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def convert_case(self, text, mode):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_convert_case(text.encode("utf-8"), mode, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def add_line_numbers(self, text, start_num=1):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_add_line_numbers(text.encode("utf-8"), start_num, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def remove_line_numbers(self, text):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_line_numbers(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def get_indent(self, line_text, indent_size):
        if not line_text: return ""
        n = ctypes.c_int(0)
        ptr = self.lib.np_get_indent(line_text.encode("utf-8"), indent_size, ctypes.byref(n))
        if not ptr: return ""
        out = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return out
    def autocomplete(self, text, filename="", forced_lang="", cursor_pos=0, max_results=60):
        if not text:
            return []
        try:
            cnt = ctypes.c_int(0)
            ptr = self.lib.np_autocomplete(
                text.encode("utf-8"),
                (filename or "").encode("utf-8"),
                (forced_lang or "").encode("utf-8"),
                int(cursor_pos), int(max_results), ctypes.byref(cnt)
            )
            if not ptr:
                return []
            s = ctypes.string_at(ptr).decode("utf-8", errors="replace")
            self.lib.np_free(ptr)
            return [w for w in s.split("\n") if w]
        except Exception:
            return []

    def binary_create(self):
        try:
            handle = self.lib.np_bin_create()
            return handle or None
        except Exception:
            return None

    def binary_destroy(self, handle):
        # Handles have a single owner; the native destroy is idempotent, so a
        # repeated call with the same handle is a safe no-op.
        if handle:
            try:
                self.lib.np_bin_destroy(handle)
            except Exception:
                pass

    def binary_load(self, handle, path):
        if not handle:
            return False
        return bool(self.lib.np_bin_load(handle, str(path or "").encode("utf-8")))

    def binary_save(self, handle, path):
        if not handle:
            return False
        return bool(self.lib.np_bin_save(handle, str(path or "").encode("utf-8")))

    def binary_size(self, handle):
        if not handle:
            return 0
        return int(self.lib.np_bin_size(handle))

    def binary_get_byte(self, handle, offset):
        if not handle:
            return -1
        return int(self.lib.np_bin_get_byte(handle, int(offset)))

    def binary_get_data(self, handle):
        if not handle:
            return b""
        n = ctypes.c_int(0)
        ptr = self.lib.np_bin_get_data(handle, ctypes.byref(n))
        if not ptr:
            return b""
        try:
            return ctypes.string_at(ptr, n.value)
        finally:
            self.lib.np_free(ptr)

    def binary_set_byte(self, handle, offset, value):
        if not handle:
            return False
        return bool(self.lib.np_bin_set_byte(handle, int(offset), int(value)))

    def binary_set_cursor(self, handle, offset, nibble=0, col=0):
        if not handle:
            return
        self.lib.np_bin_set_cursor(handle, int(offset), int(nibble), int(col))

    def binary_get_state(self, handle):
        sz = ctypes.c_int64(0)
        off = ctypes.c_int64(0)
        nib = ctypes.c_int(0)
        col = ctypes.c_int(0)
        mod = ctypes.c_int(0)
        und = ctypes.c_int(0)
        red = ctypes.c_int(0)
        if handle:
            self.lib.np_bin_get_state(
                handle, ctypes.byref(sz), ctypes.byref(off),
                ctypes.byref(nib), ctypes.byref(col), ctypes.byref(mod),
                ctypes.byref(und), ctypes.byref(red)
            )
        return {
            "size": int(sz.value),
            "offset": int(off.value),
            "nibble": int(nib.value),
            "col": "ascii" if col.value else "hex",
            "modified": bool(mod.value),
            "undo": int(und.value),
            "redo": int(red.value),
        }

    def binary_input_hex(self, handle, digit):
        if not handle:
            return False
        return bool(self.lib.np_bin_input_hex(handle, int(digit)))

    def binary_input_ascii(self, handle, ch):
        if not handle:
            return False
        return bool(self.lib.np_bin_input_ascii(handle, int(ch)))

    def binary_insert_byte(self, handle):
        if not handle:
            return False
        return bool(self.lib.np_bin_insert_byte(handle))

    def binary_delete_byte(self, handle):
        if not handle:
            return False
        return bool(self.lib.np_bin_delete_byte(handle))

    def binary_undo(self, handle):
        if not handle:
            return False
        return bool(self.lib.np_bin_undo(handle))

    def binary_redo(self, handle):
        if not handle:
            return False
        return bool(self.lib.np_bin_redo(handle))

    def binary_render_rows(self, handle, start_row, row_count, bytes_per_row=16):
        # Rows at or beyond EOF are omitted; if every requested row is out of
        # range (or the buffer is empty), returns []. UI callers that want an
        # empty placeholder row synthesize it themselves.
        if not handle:
            return []
        n = ctypes.c_int(0)
        ptr = self.lib.np_bin_render_rows(
            handle, int(start_row), int(row_count), int(bytes_per_row), ctypes.byref(n)
        )
        if not ptr:
            return []
        try:
            raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
            data = json.loads(raw)
        except Exception:
            return []
        finally:
            self.lib.np_free(ptr)
        if not isinstance(data, list):
            return []
        out = []
        for row in data:
            if isinstance(row, list) and len(row) >= 3:
                out.append((int(row[0]), str(row[1]), str(row[2])))
        return out

    def binary_find_all(self, handle, query, mode=0, match_case=False):
        if not handle:
            return {"ok": False, "length": 0, "matches": []}
        q = query.encode("utf-8") if isinstance(query, str) else bytes(query or b"")
        n = ctypes.c_int(0)
        ptr = self.lib.np_bin_find_all(
            handle, q, len(q), int(mode), 1 if match_case else 0, ctypes.byref(n)
        )
        if not ptr:
            return {"ok": False, "length": 0, "matches": []}
        try:
            raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
            data = json.loads(raw)
        except Exception:
            data = {"ok": False, "length": 0, "matches": []}
        finally:
            self.lib.np_free(ptr)
        return data if isinstance(data, dict) else {"ok": False, "length": 0, "matches": []}

    def binary_replace_all(self, handle, query, replacement, mode=0, match_case=False):
        if not handle:
            return False, -1
        q = query.encode("utf-8") if isinstance(query, str) else bytes(query or b"")
        r = replacement.encode("utf-8") if isinstance(replacement, str) else bytes(replacement or b"")
        cnt = ctypes.c_int(-1)
        ok = self.lib.np_bin_replace_all(
            handle, q, len(q), r, len(r), int(mode), 1 if match_case else 0, ctypes.byref(cnt)
        )
        return bool(ok), int(cnt.value)

    def is_binary_file(self, path):
        if not path:
            return False
        try:
            return bool(self.lib.np_is_binary_file(str(path).encode("utf-8")))
        except Exception:
            return False

    def find_matching_bracket(self, text, cursor_pos):
        if not text:
            return None
        try:
            cnt = ctypes.c_int(0)
            arr = self.lib.np_find_matching_bracket(text.encode("utf-8"), int(cursor_pos), ctypes.byref(cnt))
            if not arr:
                return None
            res = (arr[0], arr[1]) if cnt.value >= 2 else None
            self.lib.np_free(arr)
            return res
        except Exception:
            return None

    def macro_create(self):
        return self.lib.np_macro_create()
    def macro_destroy(self, handle):
        if handle:
            self.lib.np_macro_destroy(handle)
    def macro_start(self, handle):
        self.lib.np_macro_start(handle)
    def macro_stop(self, handle):
        self.lib.np_macro_stop(handle)
    def macro_is_recording(self, handle):
        return bool(self.lib.np_macro_is_recording(handle))
    def macro_record_op(self, handle, op_type, index="", start="", end="", text=""):
        def b(s):
            return s.encode("utf-8") if s else b""
        self.lib.np_macro_record_op(
            handle,
            b(op_type), b(index), b(start), b(end), b(text)
        )
    def macro_compress(self, handle):
        self.lib.np_macro_compress(handle)
    def macro_op_count(self, handle):
        return self.lib.np_macro_op_count(handle)
    def macro_to_json(self, handle):
        n = ctypes.c_int(0)
        ptr = self.lib.np_macro_to_json(handle, ctypes.byref(n))
        if not ptr:
            return ""
        s = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return s
    def macro_from_json(self, handle, js):
        self.lib.np_macro_from_json.restype = ctypes.c_int
        return bool(self.lib.np_macro_from_json(handle, js.encode("utf-8")))
    def macro_play(self, handle, text, count=1):
        n = ctypes.c_int(0)
        cur = ctypes.c_int(0)
        ss = ctypes.c_int(0)
        se = ctypes.c_int(0)
        hs = ctypes.c_int(0)
        ptr = self.lib.np_macro_play(
            handle, text.encode("utf-8"), int(count),
            ctypes.byref(n), ctypes.byref(cur),
            ctypes.byref(ss), ctypes.byref(se), ctypes.byref(hs)
        )
        if not ptr:
            return None
        s = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return s, cur.value, ss.value, se.value, bool(hs.value)
    def mc_exec(self, text, cursors, cmd, arg="", indent_size=4, auto_cpp=False, page_lines=20, flags=0):
        try:
            cur_list = list(cursors or [])
            if not cur_list:
                cur_list = [(1, 0, 1, 0)]
            n = len(cur_list)
            arr = (ctypes.c_int * (n * 4))()
            for i, c in enumerate(cur_list):
                arr[i * 4] = int(c[0])
                arr[i * 4 + 1] = int(c[1])
                arr[i * 4 + 2] = int(c[2])
                arr[i * 4 + 3] = int(c[3])
            out_len = ctypes.c_int(0)
            ptr = self.lib.np_mc_exec(
                (text or "").encode("utf-8"),
                arr, n,
                (cmd or "").encode("utf-8"),
                (arg or "").encode("utf-8"),
                int(indent_size), 1 if auto_cpp else 0, int(page_lines), int(flags),
                ctypes.byref(out_len)
            )
            if not ptr:
                return {"ok": 0, "handled": 0, "ops": [], "cursors": []}
            raw = ctypes.string_at(ptr, out_len.value).decode("utf-8", errors="replace")
            self.lib.np_free(ptr)
            return json.loads(raw)
        except Exception:
            return {"ok": 0, "handled": 0, "ops": [], "cursors": []}
_core_instance = None
_core_error = None
def _find_dll_path():
    base = os.path.dirname(os.path.abspath(__file__))
    for name in ("notepad_core.dll", "libnotepad_core.so", "notepad_core.so", "notepad_core.dylib"):
        p = os.path.join(base, name)
        if os.path.exists(p):
            return p
    return None
def get_core():
    global _core_instance, _core_error
    if _core_instance is not None:
        return _core_instance
    if _core_error is not None:
        raise _core_error
    dll = _find_dll_path()
    if not dll:
        _core_error = RuntimeError(
            "Native core library not found.\n"
            "Please build notepad_core.dll and place it next to Notepad.py."
        )
        raise _core_error
    try:
        _core_instance = NotepadCore(dll)
    except Exception as e:
        _core_error = RuntimeError(f"Failed to load native core library:\n{dll}\n{e}")
        raise _core_error

    return _core_instance