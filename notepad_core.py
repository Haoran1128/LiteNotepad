import ctypes, os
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
_ANSI_ENC = "mbcs"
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
        lib.np_find_session_create.restype = ctypes.c_void_p
        lib.np_find_session_create.argtypes = [C, C, I, I]
        lib.np_find_session_ranges.restype = P(I)
        lib.np_find_session_ranges.argtypes = [ctypes.c_void_p, P(I)]
        lib.np_find_session_visible.restype = P(I)
        lib.np_find_session_visible.argtypes = [ctypes.c_void_p, I, I, I, I, I, P(I)]
        lib.np_find_session_visible_cells.restype = P(I)
        lib.np_find_session_visible_cells.argtypes = [ctypes.c_void_p, I, I, I, I, I, P(I)]
        lib.np_find_session_destroy.restype = None
        lib.np_find_session_destroy.argtypes = [ctypes.c_void_p]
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
        lib.np_comment_markers.restype = P(ctypes.c_char)
        lib.np_comment_markers.argtypes = [C, P(I)]
        lib.np_word_highlight.restype = P(I)
        lib.np_word_highlight.argtypes = [C, C, I, I, P(I)]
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
        lib.np_convert_case.restype = P(ctypes.c_char)
        lib.np_convert_case.argtypes = [C, I, P(I)]
        lib.np_add_line_numbers.restype = P(ctypes.c_char)
        lib.np_add_line_numbers.argtypes = [C, I, P(I)]
        lib.np_remove_line_numbers.restype = P(ctypes.c_char)
        lib.np_remove_line_numbers.argtypes = [C, P(I)]
        lib.np_filter_commands.restype = P(I)
        lib.np_filter_commands.argtypes = [P(C), P(C), P(C), I, C, P(I)]
        lib.np_scan_symbols.restype = P(ctypes.c_char)
        lib.np_scan_symbols.argtypes = [C, C, C, P(I)]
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
        lib.np_mc_exec.restype = P(ctypes.c_char)
        lib.np_mc_exec.argtypes = [C, P(I), I, C, C, I, I, I, I, P(I)]
        lib.np_macro_play.restype = ctypes.POINTER(ctypes.c_char)
        lib.np_macro_play.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int)
        ]
        lib.np_strip_ansi.restype = P(ctypes.c_char)
        lib.np_strip_ansi.argtypes = [C, P(I)]
        lib.np_parse_diagnostics.restype = P(ctypes.c_char)
        lib.np_parse_diagnostics.argtypes = [C, C, P(I)]
        lib.np_call_context.restype = P(ctypes.c_char)
        lib.np_call_context.argtypes = [C, P(I)]
        lib.np_word_path_before.restype = P(ctypes.c_char)
        lib.np_word_path_before.argtypes = [C]
        lib.np_identifier_prefix_before.restype = P(ctypes.c_char)
        lib.np_identifier_prefix_before.argtypes = [C]
        lib.np_path_token_before.restype = P(ctypes.c_char)
        lib.np_path_token_before.argtypes = [C]
        lib.np_is_path_token.restype = ctypes.c_int
        lib.np_is_path_token.argtypes = [C]
        lib.np_path_complete.restype = P(ctypes.c_char)
        lib.np_path_complete.argtypes = [C, C, I, P(I)]
        lib.np_split_args.restype = P(ctypes.c_char)
        lib.np_split_args.argtypes = [C, P(I)]
        lib.np_toggle_comment_prefix.restype = P(ctypes.c_char)
        lib.np_toggle_comment_prefix.argtypes = [C, C, P(I)]
        lib.np_toggle_block_markers.restype = P(ctypes.c_char)
        lib.np_toggle_block_markers.argtypes = [C, C, C, P(I)]
        V, I64, D = ctypes.c_void_p, ctypes.c_longlong, ctypes.c_double
        lib.np_json_parse.restype = V
        lib.np_json_parse.argtypes = [C, I, P(I)]
        lib.np_json_destroy.restype = None
        lib.np_json_destroy.argtypes = [V]
        lib.np_json_clone.restype = V
        lib.np_json_clone.argtypes = [V]
        lib.np_json_dump.restype = P(ctypes.c_char)
        lib.np_json_dump.argtypes = [V, I, P(I)]
        lib.np_json_type.restype = I
        lib.np_json_type.argtypes = [V]
        lib.np_json_bool.restype = I
        lib.np_json_bool.argtypes = [V]
        lib.np_json_int.restype = I64
        lib.np_json_int.argtypes = [V]
        lib.np_json_number.restype = D
        lib.np_json_number.argtypes = [V]
        lib.np_json_is_int.restype = I
        lib.np_json_is_int.argtypes = [V]
        lib.np_json_get_string.restype = P(ctypes.c_char)
        lib.np_json_get_string.argtypes = [V, P(I)]
        lib.np_json_len.restype = I
        lib.np_json_len.argtypes = [V]
        lib.np_json_key_at.restype = C
        lib.np_json_key_at.argtypes = [V, I]
        lib.np_json_child_at.restype = V
        lib.np_json_child_at.argtypes = [V, I]
        lib.np_json_get.restype = V
        lib.np_json_get.argtypes = [V, C]
        lib.np_json_set.restype = I
        lib.np_json_set.argtypes = [V, C, V]
        lib.np_json_push.restype = I
        lib.np_json_push.argtypes = [V, V]
        lib.np_json_new_null.restype = V
        lib.np_json_new_null.argtypes = []
        lib.np_json_new_bool.restype = V
        lib.np_json_new_bool.argtypes = [I]
        lib.np_json_new_int.restype = V
        lib.np_json_new_int.argtypes = [I64]
        lib.np_json_new_double.restype = V
        lib.np_json_new_double.argtypes = [D]
        lib.np_json_new_string.restype = V
        lib.np_json_new_string.argtypes = [C, I]
        lib.np_json_new_array.restype = V
        lib.np_json_new_array.argtypes = []
        lib.np_json_new_object.restype = V
        lib.np_json_new_object.argtypes = []
        lib.np_json_load_file.restype = V
        lib.np_json_load_file.argtypes = [C, P(I)]
        lib.np_fs_read_all.restype = P(ctypes.c_char)
        lib.np_fs_read_all.argtypes = [C, P(I)]
        lib.np_fs_write_atomic.restype = I
        lib.np_fs_write_atomic.argtypes = [C, C, I]
        lib.np_fs_write_json_atomic.restype = I
        lib.np_fs_write_json_atomic.argtypes = [C, V, I]
        lib.np_fs_mkdirs.restype = I
        lib.np_fs_mkdirs.argtypes = [C]
        lib.np_config_load.restype = V
        lib.np_config_load.argtypes = [C, V, P(I)]
        lib.np_config_save.restype = I
        lib.np_config_save.argtypes = [C, V]
        lib.np_color_valid.restype = I
        lib.np_color_valid.argtypes = [C]
        lib.np_theme_parse.restype = V
        lib.np_theme_parse.argtypes = [V, C, V]
        lib.np_theme_load_file.restype = V
        lib.np_theme_load_file.argtypes = [C, V]
        lib.np_theme_save_file.restype = I
        lib.np_theme_save_file.argtypes = [C, V]
        lib.np_theme_list_dir.restype = V
        lib.np_theme_list_dir.argtypes = [C, V]
        lib.np_udl_name_reserved.restype = I
        lib.np_udl_name_reserved.argtypes = [C]
        lib.np_udl_normalize.restype = V
        lib.np_udl_normalize.argtypes = [V]
        lib.np_udl_parse_file.restype = V
        lib.np_udl_parse_file.argtypes = [C]
        lib.np_udl_merge.restype = V
        lib.np_udl_merge.argtypes = [V, V]
        lib.np_autocomplete_ensure_defaults.restype = I
        lib.np_autocomplete_ensure_defaults.argtypes = [C, V]
        lib.np_autocomplete_load_dir.restype = V
        lib.np_autocomplete_load_dir.argtypes = [C, V]
        lib.np_doc_key_for_path.restype = P(ctypes.c_char)
        lib.np_doc_key_for_path.argtypes = [C, P(I)]
        lib.np_autosave_put.restype = I
        lib.np_autosave_put.argtypes = [C, C, C, I]
        lib.np_autosave_clear.restype = I
        lib.np_autosave_clear.argtypes = [C]
        lib.np_autosave_commit.restype = I
        lib.np_autosave_commit.argtypes = [C, V]
        lib.np_autosave_read_manifest.restype = V
        lib.np_autosave_read_manifest.argtypes = [C]
        lib.np_autosave_read_content.restype = P(ctypes.c_char)
        lib.np_autosave_read_content.argtypes = [C, C, P(I)]
        lib.np_autosave_remove_entry.restype = I
        lib.np_autosave_remove_entry.argtypes = [C, C]
        lib.np_history_load_index.restype = V
        lib.np_history_load_index.argtypes = [C]
        lib.np_history_save_index.restype = I
        lib.np_history_save_index.argtypes = [C, V]
        lib.np_history_snapshot.restype = V
        lib.np_history_snapshot.argtypes = [C, C, I, C, I]
        lib.np_history_read_snapshot.restype = P(ctypes.c_char)
        lib.np_history_read_snapshot.argtypes = [C, C, P(I)]
        lib.np_history_migrate.restype = I
        lib.np_history_migrate.argtypes = [C, C, I]
        lib.np_cli_parse_spec.restype = V
        lib.np_cli_parse_spec.argtypes = [V, V, V]
        lib.np_cli_parse_gui_args.restype = V
        lib.np_cli_parse_gui_args.argtypes = [V]
        lib.np_cli_normalize_lang.restype = P(ctypes.c_char)
        lib.np_cli_normalize_lang.argtypes = [C, P(I)]
        lib.np_fs_write_text.restype = I
        lib.np_fs_write_text.argtypes = [C, C, I, C]
        lib.np_fs_save_editor_text.restype = I
        lib.np_fs_save_editor_text.argtypes = [C, C, I, C, C]
        lib.np_fs_append_text.restype = I
        lib.np_fs_append_text.argtypes = [C, C, I]
        lib.np_fs_read_text_utf8.restype = P(ctypes.c_char)
        lib.np_fs_read_text_utf8.argtypes = [C, P(I)]
        lib.np_macro_save_file.restype = I
        lib.np_macro_save_file.argtypes = [ctypes.c_void_p, C]
        lib.np_macro_load_file.restype = I
        lib.np_macro_load_file.argtypes = [ctypes.c_void_p, C]
        lib.np_plugin_scan.restype = P(ctypes.c_char)
        lib.np_plugin_scan.argtypes = [C]
        lib.np_plugin_manifest_load.restype = P(ctypes.c_char)
        lib.np_plugin_manifest_load.argtypes = [C, I]
        lib.np_plugin_module_name.restype = P(ctypes.c_char)
        lib.np_plugin_module_name.argtypes = [C, P(I)]
        lib.np_style_overrides_normalize.restype = P(ctypes.c_char)
        lib.np_style_overrides_normalize.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.np_shortcut_split.restype = P(ctypes.c_char)
        lib.np_shortcut_split.argtypes = [C]
        lib.np_shortcut_canonical.restype = P(ctypes.c_char)
        lib.np_shortcut_canonical.argtypes = [C, P(I)]
        lib.np_shortcut_valid.restype = I
        lib.np_shortcut_valid.argtypes = [C]
        lib.np_shortcuts_normalize.restype = P(ctypes.c_char)
        lib.np_shortcuts_normalize.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.np_external_tools_normalize.restype = P(ctypes.c_char)
        lib.np_external_tools_normalize.argtypes = [ctypes.c_void_p]
        lib.np_recent_files_add.restype = P(ctypes.c_char)
        lib.np_recent_files_add.argtypes = [ctypes.c_void_p, C, I]
        lib.np_theme_filename.restype = P(ctypes.c_char)
        lib.np_theme_filename.argtypes = [C, P(I)]
        lib.np_theme_has_content.restype = I
        lib.np_theme_has_content.argtypes = [ctypes.c_void_p]
        lib.np_normalize_forced_lexer.restype = P(ctypes.c_char)
        lib.np_normalize_forced_lexer.argtypes = [C, P(I)]
        lib.np_text_detect_eol.restype = P(ctypes.c_char)
        lib.np_text_detect_eol.argtypes = [C, C, P(I)]
        lib.np_text_normalize_newlines.restype = P(ctypes.c_char)
        lib.np_text_normalize_newlines.argtypes = [C, P(I)]
        lib.np_text_apply_eol.restype = P(ctypes.c_char)
        lib.np_text_apply_eol.argtypes = [C, C, P(I)]
        lib.np_decode_process_output.restype = P(ctypes.c_char)
        lib.np_decode_process_output.argtypes = [C, I, P(I)]
        lib.np_symbol_groups_build.restype = P(ctypes.c_char)
        lib.np_symbol_groups_build.argtypes = [ctypes.c_void_p]
        self.lib = lib
    def _take_str(self, ptr, n=None, default=""):
        if not ptr:
            return default
        try:
            if n is None:
                return ctypes.string_at(ptr).decode("utf-8", errors="replace")
            return ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        finally:
            self.lib.np_free(ptr)
    def _take_ints(self, ptr, n, width):
        if not ptr:
            return []
        try:
            if width == 1:
                return [int(ptr[i]) for i in range(n)]
            return [tuple(int(ptr[i + j]) for j in range(width)) for i in range(0, n, width)]
        finally:
            self.lib.np_free(ptr)
    def _take_json_str(self, ptr, n):
        if not ptr:
            return ""
        try:
            return ctypes.string_at(ptr, n.value).decode("utf-8", errors="surrogatepass")
        finally:
            self.lib.np_free(ptr)
    def _py_to_json_handle(self, obj):
        lib = self.lib
        if obj is None:
            return lib.np_json_new_null()
        if isinstance(obj, bool):
            return lib.np_json_new_bool(1 if obj else 0)
        if isinstance(obj, int):
            return lib.np_json_new_int(ctypes.c_longlong(obj))
        if isinstance(obj, float):
            return lib.np_json_new_double(ctypes.c_double(obj))
        if isinstance(obj, str):
            data = obj.encode("utf-8", "surrogatepass")
            return lib.np_json_new_string(data, len(data))
        if isinstance(obj, (list, tuple)):
            arr = lib.np_json_new_array()
            for item in obj:
                child = self._py_to_json_handle(item)
                if not child:
                    continue
                if not lib.np_json_push(arr, child):
                    lib.np_json_destroy(child)
            return arr
        if isinstance(obj, dict):
            h = lib.np_json_new_object()
            for key, value in obj.items():
                key_bytes = str(key).encode("utf-8", "surrogatepass")
                child = self._py_to_json_handle(value)
                if not child:
                    continue
                if not lib.np_json_set(h, key_bytes, child):
                    lib.np_json_destroy(child)
            return h
        raise TypeError(f"object of type {type(obj).__name__} is not JSON serializable")
    def _py_from_json_handle(self, handle):
        lib = self.lib
        if not handle:
            return None
        t = int(lib.np_json_type(handle))
        if t == 0 or t < 0:
            return None
        if t == 1:
            return bool(lib.np_json_bool(handle))
        if t == 2:
            if lib.np_json_is_int(handle):
                return int(lib.np_json_int(handle))
            return float(lib.np_json_number(handle))
        if t == 3:
            n = ctypes.c_int(0)
            ptr = lib.np_json_get_string(handle, ctypes.byref(n))
            return self._take_json_str(ptr, n)
        if t == 4:
            count = int(lib.np_json_len(handle))
            out = []
            for i in range(count):
                child = lib.np_json_child_at(handle, i)
                out.append(self._py_from_json_handle(child))
            return out
        if t == 5:
            count = int(lib.np_json_len(handle))
            out = {}
            for i in range(count):
                key_ptr = lib.np_json_key_at(handle, i)
                key = key_ptr.decode("utf-8", errors="replace") if key_ptr else ""
                child = lib.np_json_child_at(handle, i)
                out[key] = self._py_from_json_handle(child)
            return out
        return None
    def json_loads(self, text):
        if isinstance(text, bytes):
            data = text
        else:
            data = str(text).encode("utf-8", "surrogatepass")
        ok = ctypes.c_int(0)
        handle = self.lib.np_json_parse(data, len(data), ctypes.byref(ok))
        if not handle or not ok.value:
            if handle:
                self.lib.np_json_destroy(handle)
            raise ValueError("Invalid JSON")
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def json_dumps(self, obj, indent=2):
        handle = self._py_to_json_handle(obj)
        try:
            n = ctypes.c_int(0)
            ptr = self.lib.np_json_dump(handle, int(indent), ctypes.byref(n))
            return self._take_json_str(ptr, n)
        finally:
            self.lib.np_json_destroy(handle)
    def json_clone(self, obj):
        handle = self._py_to_json_handle(obj)
        try:
            copy_handle = self.lib.np_json_clone(handle)
            if not copy_handle:
                return None
            try:
                return self._py_from_json_handle(copy_handle)
            finally:
                self.lib.np_json_destroy(copy_handle)
        finally:
            self.lib.np_json_destroy(handle)
    def json_load_file(self, path):
        ok = ctypes.c_int(0)
        handle = self.lib.np_json_load_file(str(path).encode("utf-8"), ctypes.byref(ok))
        if not handle or not ok.value:
            if handle:
                self.lib.np_json_destroy(handle)
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def fs_read_bytes(self, path):
        n = ctypes.c_int(0)
        ptr = self.lib.np_fs_read_all(str(path).encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr, n.value)
        finally:
            self.lib.np_free(ptr)
    def fs_write_atomic_bytes(self, path, data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        if data is None:
            data = b""
        return bool(self.lib.np_fs_write_atomic(str(path).encode("utf-8"), data, len(data)))
    def fs_write_atomic_text(self, path, text):
        data = str(text).encode("utf-8")
        return self.fs_write_atomic_bytes(path, data)
    def fs_write_json_atomic(self, path, obj, indent=2):
        handle = self._py_to_json_handle(obj)
        try:
            return bool(self.lib.np_fs_write_json_atomic(str(path).encode("utf-8"), handle, int(indent)))
        finally:
            self.lib.np_json_destroy(handle)
    def doc_key_for_path(self, path):
        try:
            return self._call_str_out(self.lib.np_doc_key_for_path, str(path).encode("utf-8"))
        except Exception:
            return "file_"
    def config_load(self, path, defaults):
        def_handle = self._py_to_json_handle(defaults)
        loaded = ctypes.c_int(0)
        handle = self.lib.np_config_load(str(path).encode("utf-8"), def_handle, ctypes.byref(loaded))
        self.lib.np_json_destroy(def_handle)
        if not handle:
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def config_save(self, path, cfg):
        handle = self._py_to_json_handle(cfg)
        try:
            return bool(self.lib.np_config_save(str(path).encode("utf-8"), handle))
        finally:
            self.lib.np_json_destroy(handle)
    def color_valid(self, value):
        if not isinstance(value, str):
            return False
        return bool(self.lib.np_color_valid(value.encode("utf-8", "surrogatepass")))
    def theme_parse(self, data, base_dir, allowed_keys):
        data_handle = self._py_to_json_handle(data)
        allowed_handle = self._py_to_json_handle(list(allowed_keys))
        handle = self.lib.np_theme_parse(data_handle, str(base_dir or "").encode("utf-8"), allowed_handle)
        self.lib.np_json_destroy(data_handle)
        self.lib.np_json_destroy(allowed_handle)
        if not handle:
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def theme_load_file(self, path, allowed_keys):
        allowed_handle = self._py_to_json_handle(list(allowed_keys))
        handle = self.lib.np_theme_load_file(str(path).encode("utf-8"), allowed_handle)
        self.lib.np_json_destroy(allowed_handle)
        if not handle:
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def theme_save_file(self, path, theme):
        handle = self._py_to_json_handle(theme)
        try:
            return bool(self.lib.np_theme_save_file(str(path).encode("utf-8"), handle))
        finally:
            self.lib.np_json_destroy(handle)
    def theme_list_dir(self, dir_path, allowed_keys):
        allowed_handle = self._py_to_json_handle(list(allowed_keys))
        handle = self.lib.np_theme_list_dir(str(dir_path).encode("utf-8"), allowed_handle)
        self.lib.np_json_destroy(allowed_handle)
        if not handle:
            return []
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, list) else []
        finally:
            self.lib.np_json_destroy(handle)
    def udl_name_reserved(self, name):
        return bool(self.lib.np_udl_name_reserved(str(name or "").encode("utf-8", "surrogatepass")))
    def udl_normalize(self, raw):
        raw_handle = self._py_to_json_handle(raw)
        handle = self.lib.np_udl_normalize(raw_handle)
        self.lib.np_json_destroy(raw_handle)
        if not handle:
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def udl_parse_file(self, path):
        handle = self.lib.np_udl_parse_file(str(path).encode("utf-8"))
        if not handle:
            return {"ok": False, "error": "Invalid UDL file"}
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, dict) else {"ok": False, "error": "Invalid UDL file"}
        finally:
            self.lib.np_json_destroy(handle)
    def udl_merge(self, existing, incoming):
        existing_handle = self._py_to_json_handle(list(existing or []))
        incoming_handle = self._py_to_json_handle(list(incoming or []))
        handle = self.lib.np_udl_merge(existing_handle, incoming_handle)
        self.lib.np_json_destroy(existing_handle)
        self.lib.np_json_destroy(incoming_handle)
        if not handle:
            return {"languages": [], "added": 0, "replaced": 0}
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, dict) else {"languages": [], "added": 0, "replaced": 0}
        finally:
            self.lib.np_json_destroy(handle)
    def autocomplete_ensure_defaults(self, api_dir, specs):
        specs_handle = self._py_to_json_handle(specs)
        try:
            return int(self.lib.np_autocomplete_ensure_defaults(str(api_dir).encode("utf-8"), specs_handle))
        finally:
            self.lib.np_json_destroy(specs_handle)
    def autocomplete_load_dir(self, api_dir, specs):
        specs_handle = self._py_to_json_handle(specs)
        handle = self.lib.np_autocomplete_load_dir(str(api_dir).encode("utf-8"), specs_handle)
        self.lib.np_json_destroy(specs_handle)
        if not handle:
            return None
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, dict) else None
        finally:
            self.lib.np_json_destroy(handle)
    def autosave_put(self, dir_path, doc_id, content):
        data = str(content).encode("utf-8")
        return int(self.lib.np_autosave_put(str(dir_path).encode("utf-8"), str(doc_id).encode("utf-8"), data, len(data)))
    def autosave_clear(self, dir_path):
        return bool(self.lib.np_autosave_clear(str(dir_path).encode("utf-8")))
    def autosave_commit(self, dir_path, entries):
        handle = self._py_to_json_handle(entries)
        try:
            return int(self.lib.np_autosave_commit(str(dir_path).encode("utf-8"), handle))
        finally:
            self.lib.np_json_destroy(handle)
    def autosave_read_manifest(self, dir_path):
        handle = self.lib.np_autosave_read_manifest(str(dir_path).encode("utf-8"))
        if not handle:
            return None
        try:
            return self._py_from_json_handle(handle)
        finally:
            self.lib.np_json_destroy(handle)
    def autosave_read_content(self, dir_path, filename):
        n = ctypes.c_int(0)
        ptr = self.lib.np_autosave_read_content(str(dir_path).encode("utf-8"), str(filename).encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        try:
            raw = ctypes.string_at(ptr, n.value)
        finally:
            self.lib.np_free(ptr)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    def autosave_remove_entry(self, dir_path, doc_id):
        return bool(self.lib.np_autosave_remove_entry(str(dir_path).encode("utf-8"), str(doc_id).encode("utf-8")))
    def history_load_index(self, doc_dir):
        handle = self.lib.np_history_load_index(str(doc_dir).encode("utf-8"))
        if not handle:
            return []
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, list) else []
        finally:
            self.lib.np_json_destroy(handle)
    def history_save_index(self, doc_dir, entries):
        handle = self._py_to_json_handle(list(entries or []))
        try:
            return bool(self.lib.np_history_save_index(str(doc_dir).encode("utf-8"), handle))
        finally:
            self.lib.np_json_destroy(handle)
    def history_snapshot(self, doc_dir, content, label, limit):
        data = str(content).encode("utf-8", "surrogatepass")
        handle = self.lib.np_history_snapshot(str(doc_dir).encode("utf-8"), data, len(data),
                                              str(label or "").encode("utf-8"), int(limit))
        if not handle:
            return None
        try:
            data_obj = self._py_from_json_handle(handle)
            return data_obj if isinstance(data_obj, dict) else None
        finally:
            self.lib.np_json_destroy(handle)
    def history_read_snapshot(self, doc_dir, filename):
        n = ctypes.c_int(0)
        ptr = self.lib.np_history_read_snapshot(str(doc_dir).encode("utf-8"), str(filename).encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        try:
            raw = ctypes.string_at(ptr, n.value)
        finally:
            self.lib.np_free(ptr)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    def history_migrate(self, old_dir, new_dir, limit):
        return int(self.lib.np_history_migrate(str(old_dir).encode("utf-8"), str(new_dir).encode("utf-8"), int(limit)))
    def cli_parse_spec(self, args, value_opts, flag_opts):
        args_h = self._py_to_json_handle(list(args or []))
        val_h = self._py_to_json_handle(list(value_opts or []))
        flag_h = self._py_to_json_handle(list(flag_opts or []))
        handle = self.lib.np_cli_parse_spec(args_h, val_h, flag_h)
        self.lib.np_json_destroy(args_h)
        self.lib.np_json_destroy(val_h)
        self.lib.np_json_destroy(flag_h)
        if not handle:
            return {"ok": False, "error": "invalid arguments"}
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, dict) else {"ok": False, "error": "invalid arguments"}
        finally:
            self.lib.np_json_destroy(handle)
    def cli_parse_gui_args(self, args):
        args_h = self._py_to_json_handle(list(args or []))
        handle = self.lib.np_cli_parse_gui_args(args_h)
        self.lib.np_json_destroy(args_h)
        if not handle:
            return {"ok": False, "error": "invalid arguments"}
        try:
            data = self._py_from_json_handle(handle)
            return data if isinstance(data, dict) else {"ok": False, "error": "invalid arguments"}
        finally:
            self.lib.np_json_destroy(handle)
    def cli_normalize_lang(self, value):
        try:
            return self._call_str_out(self.lib.np_cli_normalize_lang, str(value or "").encode("utf-8"))
        except Exception:
            return str(value or "")
    def read_file(self, path):
        enc_id = ctypes.c_int(0)
        line_ending = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_read_file(path.encode("utf-8"), ctypes.byref(enc_id), ctypes.byref(line_ending), ctypes.byref(n))
        if not ptr:
            return None, "utf-8", "UTF-8", "LF"
        content = self._take_str(ptr, n)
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
            return self._take_ints(arr, cnt.value, 3)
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
            ranges = self._take_ints(arr, cnt.value, 4) if arr else []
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
            return self._take_ints(arr, cnt.value, 5)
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
            return self._take_ints(ptr, cnt.value, 5)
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
            raw = self.json_dumps(definition or {}, indent=-1)
            return int(self.lib.np_udl_register(raw.encode("utf-8")))
        except Exception:
            return 0
    def find_all(self, text, pattern, use_regex=False, match_case=False):
        if not text or not pattern: return None
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_all(text.encode("utf-8"), pattern.encode("utf-8"),
                                   1 if use_regex else 0, 1 if match_case else 0, ctypes.byref(cnt))
        if not arr: return None
        return self._take_ints(arr, cnt.value, 2)
    def find_session_create(self, text, pattern, use_regex=False, match_case=False):
        if not text or not pattern:
            return None
        return self.lib.np_find_session_create(
            text.encode("utf-8"), pattern.encode("utf-8"),
            1 if use_regex else 0, 1 if match_case else 0
        )
    def find_session_ranges(self, handle):
        if not handle:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_session_ranges(handle, ctypes.byref(cnt))
        if not arr:
            return []
        return self._take_ints(arr, cnt.value, 2)
    def find_session_visible(self, handle, start_line, start_col, end_line, end_col, max_results=5000):
        if not handle:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_session_visible(
            handle, int(start_line), int(start_col), int(end_line), int(end_col),
            int(max_results), ctypes.byref(cnt)
        )
        if not arr:
            return []
        return self._take_ints(arr, cnt.value, 2)
    def find_session_visible_cells(self, handle, start_line, start_col, end_line, end_col, max_results=5000):
        if not handle:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_session_visible_cells(
            handle, int(start_line), int(start_col), int(end_line), int(end_col),
            int(max_results), ctypes.byref(cnt)
        )
        if not arr:
            return []
        return self._take_ints(arr, cnt.value, 4)
    def find_session_destroy(self, handle):
        if not handle:
            return
        try:
            self.lib.np_find_session_destroy(handle)
        except Exception:
            pass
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
        out = self._take_str(ptr, n)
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
        raw = self._take_str(ptr, n, None)
        if raw is None:
            return None, scanned.value, matched.value, bool(truncated.value)
        try:
            data = self.json_loads(raw)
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
        raw = self._take_str(ptr, n, None)
        if raw is None:
            return {"ok": False, "entries": []}
        try:
            data = self.json_loads(raw)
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
        raw = self._take_str(ptr, n, None)
        if raw is None:
            return {"ok": False, "matches": [], "truncated": False}
        try:
            data = self.json_loads(raw)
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
        out = self._take_str(ptr, n, None)
        return out, nl.value
    def count_stats(self, text):
        c = ctypes.c_int64(); l = ctypes.c_int64(); w = ctypes.c_int64()
        self.lib.np_count_stats(text.encode("utf-8"), ctypes.byref(c), ctypes.byref(l), ctypes.byref(w))
        return c.value, l.value, w.value
    def sort_lines(self, text, ascending=True, ignore_case=False):
        n = ctypes.c_int(0)
        ptr = self.lib.np_sort_lines(text.encode("utf-8"), 1 if ascending else 0, 1 if ignore_case else 0, ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def remove_duplicate_lines(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_duplicate_lines(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def toggle_comment(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_toggle_comment(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def toggle_block_comment(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_toggle_block_comment(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def comment_markers(self, lang):
        try:
            raw = self._call_str_out(self.lib.np_comment_markers, str(lang or "").encode("utf-8"))
            return self.json_loads(raw) if raw else None
        except Exception:
            return None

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
        raw = self._take_str(ptr, None, None)
        if raw is None:
            return []
        data = self.json_loads(raw)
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
        return self._take_ints(arr, cnt.value, 2)
    def scan_whitespace_mapped(self, text, start_line=1, start_col=0):
        if not text:
            return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_scan_whitespace_mapped(
            text.encode("utf-8"), int(start_line), int(start_col), ctypes.byref(cnt)
        )
        if not arr:
            return []
        return self._take_ints(arr, cnt.value, 5)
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
        text = self._take_str(ptr)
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
        return self._take_ints(arr, cnt.value, 4)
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
        vals = self._take_ints(arr, cnt.value, 1)
        return (vals[0], vals[1]) if len(vals) >= 2 else None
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
            vals = self._take_ints(arr, cnt.value, 1)
            folds = {vals[i]: vals[i + 1] for i in range(0, len(vals), 2)}
        return folds, bool(unres.value)
    def convert_case(self, text, mode):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_convert_case(text.encode("utf-8"), mode, ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def add_line_numbers(self, text, start_num=1):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_add_line_numbers(text.encode("utf-8"), start_num, ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
    def remove_line_numbers(self, text):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_line_numbers(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        return self._take_str(ptr, n, text)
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
            s = self._take_str(ptr)
            return [w for w in s.split("\n") if w]
        except Exception:
            return []

    def filter_commands(self, items, query=""):
        items = list(items or [])
        n = len(items)
        if n == 0:
            return []
        labels_in = []
        menus_in = []
        accels_in = []
        for item in items:
            label, menu, accel = (item + ("", "", ""))[:3] if len(item) < 3 else item[:3]
            labels_in.append(str(label or "").encode("utf-8"))
            menus_in.append(str(menu or "").encode("utf-8"))
            accels_in.append(str(accel or "").encode("utf-8"))
        arr_type = ctypes.c_char_p * n
        labels = arr_type(*labels_in)
        menus = arr_type(*menus_in)
        accels = arr_type(*accels_in)
        cnt = ctypes.c_int(0)
        try:
            ptr = self.lib.np_filter_commands(
                labels, menus, accels, n, str(query or "").encode("utf-8"), ctypes.byref(cnt)
            )
        except Exception:
            return list(range(n))
        if not ptr:
            return []
        return self._take_ints(ptr, cnt.value, 1)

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
        return self._take_str(ptr, n)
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
        s = self._take_str(ptr, n)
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
            raw = self._take_str(ptr, out_len)
            return self.json_loads(raw)
        except Exception:
            return {"ok": 0, "handled": 0, "ops": [], "cursors": []}
    def _call_str_out(self, fn, *args, out_len=True):
        n = ctypes.c_int(0)
        ptr = fn(*args, ctypes.byref(n)) if out_len else fn(*args)
        return self._take_str(ptr, n if out_len else None)
    def strip_ansi(self, text):
        try:
            return self._call_str_out(self.lib.np_strip_ansi, str(text or "").encode("utf-8"))
        except Exception:
            return str(text or "")
    def parse_diagnostics(self, text, base_dir=""):
        try:
            raw = self._call_str_out(
                self.lib.np_parse_diagnostics,
                str(text or "").encode("utf-8"),
                str(base_dir or "").encode("utf-8"),
            )
            data = self.json_loads(raw) if raw else []
            return data if isinstance(data, list) else []
        except Exception:
            return []
    def call_context(self, before):
        try:
            arg_idx = ctypes.c_int(0)
            ptr = self.lib.np_call_context(
                str(before or "").encode("utf-8"), ctypes.byref(arg_idx))
            if not ptr:
                return None
            callee = self._take_str(ptr)
            if not callee:
                return None
            return callee, int(arg_idx.value)
        except Exception:
            return None
    def word_path_before(self, before):
        try:
            return self._call_str_out(
                self.lib.np_word_path_before, str(before or "").encode("utf-8"), out_len=False)
        except Exception:
            return ""
    def identifier_prefix_before(self, before):
        try:
            return self._call_str_out(
                self.lib.np_identifier_prefix_before, str(before or "").encode("utf-8"), out_len=False)
        except Exception:
            return ""
    def path_token_before(self, before):
        try:
            return self._call_str_out(
                self.lib.np_path_token_before, str(before or "").encode("utf-8"), out_len=False)
        except Exception:
            return ""
    def is_path_token(self, token):
        try:
            return bool(self.lib.np_is_path_token(str(token or "").encode("utf-8")))
        except Exception:
            return False
    def path_complete(self, token, base_dir="", max_results=80):
        try:
            raw = self._call_str_out(
                self.lib.np_path_complete,
                str(token or "").encode("utf-8"),
                str(base_dir or "").encode("utf-8"),
                int(max_results),
            )
            data = self.json_loads(raw) if raw else []
            return data if isinstance(data, list) else []
        except Exception:
            return []
    def split_args(self, text):
        try:
            raw = self._call_str_out(self.lib.np_split_args, str(text or "").encode("utf-8"))
            data = self.json_loads(raw) if raw else []
            return data if isinstance(data, list) else []
        except Exception:
            return []
    def toggle_comment_prefix(self, text, prefix):
        try:
            return self._call_str_out(
                self.lib.np_toggle_comment_prefix,
                str(text or "").encode("utf-8"),
                str(prefix or "").encode("utf-8"),
            )
        except Exception:
            return str(text or "")
    def toggle_block_markers(self, text, start_marker, end_marker):
        try:
            return self._call_str_out(
                self.lib.np_toggle_block_markers,
                str(text or "").encode("utf-8"),
                str(start_marker or "").encode("utf-8"),
                str(end_marker or "").encode("utf-8"),
            )
        except Exception:
            return str(text or "")
    def fs_write_text(self, path, text, encoding="utf-8"):
        data = str(text).encode("utf-8", "surrogatepass")
        return bool(self.lib.np_fs_write_text(
            str(path).encode("utf-8"), data, len(data), str(encoding or "utf-8").encode("utf-8")))
    def fs_save_editor_text(self, path, text, encoding="utf-8", eol="LF"):
        data = str(text).encode("utf-8", "surrogatepass")
        return bool(self.lib.np_fs_save_editor_text(
            str(path).encode("utf-8"), data, len(data),
            str(encoding or "utf-8").encode("utf-8"), str(eol or "LF").encode("utf-8")))
    def fs_append_text(self, path, text):
        data = str(text).encode("utf-8", "surrogatepass")
        return bool(self.lib.np_fs_append_text(str(path).encode("utf-8"), data, len(data)))
    def fs_read_text_utf8(self, path):
        n = ctypes.c_int(0)
        ptr = self.lib.np_fs_read_text_utf8(str(path).encode("utf-8"), ctypes.byref(n))
        if not ptr:
            return None
        return self._take_str(ptr, n)
    def macro_save_file(self, handle, path):
        if not handle:
            return False
        return bool(self.lib.np_macro_save_file(handle, str(path).encode("utf-8")))
    def macro_load_file(self, handle, path):
        if not handle:
            return 0
        return int(self.lib.np_macro_load_file(handle, str(path).encode("utf-8")))
    def plugin_scan(self, base_dir):
        ptr = self.lib.np_plugin_scan(str(base_dir).encode("utf-8"))
        raw = self._take_str(ptr)
        if not raw:
            return []
        try:
            data = self.json_loads(raw)
            return [x for x in data if isinstance(x, str)] if isinstance(data, list) else []
        except Exception:
            return []
    def plugin_manifest_load(self, folder, host_api_version=1):
        ptr = self.lib.np_plugin_manifest_load(str(folder).encode("utf-8"), int(host_api_version))
        raw = self._take_str(ptr)
        if not raw:
            return None
        try:
            return self.json_loads(raw)
        except Exception:
            return None
    def plugin_module_name(self, pid):
        return self._call_str_out(self.lib.np_plugin_module_name, str(pid or "").encode("utf-8"))
    def style_overrides_normalize(self, raw, allowed_keys):
        rh = self._py_to_json_handle(raw)
        ah = self._py_to_json_handle(list(allowed_keys or []))
        try:
            ptr = self.lib.np_style_overrides_normalize(rh, ah)
            if not ptr:
                return {}
            try:
                data = self.json_loads(self._take_str(ptr))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        finally:
            self.lib.np_json_destroy(rh)
            self.lib.np_json_destroy(ah)
    def shortcut_split(self, raw):
        ptr = self.lib.np_shortcut_split(str(raw or "").encode("utf-8"))
        text = self._take_str(ptr)
        if not text:
            return [], ""
        try:
            data = self.json_loads(text)
            mods = data.get("mods") if isinstance(data, dict) else []
            key = data.get("key") if isinstance(data, dict) else ""
            return [str(m) for m in mods] if isinstance(mods, list) else [], str(key or "")
        except Exception:
            return [], ""
    def shortcut_canonical(self, raw):
        return self._call_str_out(self.lib.np_shortcut_canonical, str(raw or "").encode("utf-8"))
    def shortcut_valid(self, raw):
        return bool(self.lib.np_shortcut_valid(str(raw or "").encode("utf-8")))
    def shortcuts_normalize(self, raw, valid_ids):
        rh = self._py_to_json_handle(raw)
        vh = self._py_to_json_handle(list(valid_ids or []))
        try:
            ptr = self.lib.np_shortcuts_normalize(rh, vh)
            if not ptr:
                return {}
            try:
                data = self.json_loads(self._take_str(ptr))
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
        finally:
            self.lib.np_json_destroy(rh)
            self.lib.np_json_destroy(vh)
    def external_tools_normalize(self, raw):
        h = self._py_to_json_handle(raw)
        try:
            ptr = self.lib.np_external_tools_normalize(h)
            if not ptr:
                return []
            try:
                data = self.json_loads(self._take_str(ptr))
                return data if isinstance(data, list) else []
            except Exception:
                return []
        finally:
            self.lib.np_json_destroy(h)
    def recent_files_add(self, existing, path, limit=20):
        h = self._py_to_json_handle(existing if isinstance(existing, list) else [])
        try:
            data = str(path or "").encode("utf-8")
            ptr = self.lib.np_recent_files_add(h, data, int(limit))
            if not ptr:
                return []
            try:
                parsed = self.json_loads(self._take_str(ptr))
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        finally:
            self.lib.np_json_destroy(h)
    def theme_filename(self, name):
        raw = str(name or "Theme").encode("utf-8")
        return self._call_str_out(self.lib.np_theme_filename, raw)
    def theme_has_content(self, theme):
        if not isinstance(theme, dict):
            return False
        h = self._py_to_json_handle(theme)
        try:
            return bool(self.lib.np_theme_has_content(h))
        finally:
            self.lib.np_json_destroy(h)
    def normalize_forced_lexer(self, forced):
        return self._call_str_out(
            self.lib.np_normalize_forced_lexer, str(forced or "").encode("utf-8"))
    def text_detect_eol(self, text, fallback="LF"):
        return self._call_str_out(
            self.lib.np_text_detect_eol,
            str(text or "").encode("utf-8"),
            str(fallback or "LF").encode("utf-8"),
        )
    def text_normalize_newlines(self, text):
        return self._call_str_out(
            self.lib.np_text_normalize_newlines, str(text or "").encode("utf-8"))
    def text_apply_eol(self, text, eol):
        return self._call_str_out(
            self.lib.np_text_apply_eol,
            str(text or "").encode("utf-8"),
            str(eol or "LF").encode("utf-8"),
        )
    def decode_process_output(self, data):
        if isinstance(data, str):
            return data
        if not data:
            return ""
        raw = bytes(data)
        n = ctypes.c_int(0)
        ptr = self.lib.np_decode_process_output(raw, len(raw), ctypes.byref(n))
        if not ptr:
            return ""
        return self._take_str(ptr, n)
    def symbol_groups_build(self, source):
        h = self._py_to_json_handle(source if isinstance(source, list) else [])
        try:
            ptr = self.lib.np_symbol_groups_build(h)
            if not ptr:
                return []
            try:
                data = self.json_loads(self._take_str(ptr))
            except Exception:
                return []
            out = []
            if isinstance(data, list):
                for group in data:
                    if not isinstance(group, list) or len(group) < 2:
                        continue
                    items = []
                    if isinstance(group[1], list):
                        for pair in group[1]:
                            if isinstance(pair, list) and len(pair) >= 2:
                                items.append((str(pair[0]), str(pair[1])))
                    out.append((str(group[0]), items))
            return out
        finally:
            self.lib.np_json_destroy(h)
_core_instance = None
_core_error = None
def _find_dll_path():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notepad_core.dll")
    return p if os.path.exists(p) else None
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