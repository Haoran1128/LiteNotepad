import ctypes, os, sys, subprocess, shutil
TAG_BY_ID = {0: "cpp_keyword", 1: "cpp_type", 2: "cpp_number", 3: "cpp_preproc", 4: "cpp_comment", 5: "cpp_string"}
_ANSI_ENC = "mbcs" if sys.platform == "win32" else "latin-1"
class NotepadCore:
    def __init__(self, dll_path):
        lib = ctypes.CDLL(dll_path)
        I, P, C = ctypes.c_int, ctypes.POINTER, ctypes.c_char_p
        lib.np_read_file.restype = P(ctypes.c_char)
        lib.np_read_file.argtypes = [C, P(I), P(I), P(I)]
        lib.np_cpp_highlight.restype = P(I)
        lib.np_cpp_highlight.argtypes = [C, P(I)]
        lib.np_find_all.restype = P(I)
        lib.np_find_all.argtypes = [C, C, I, I, P(I)]
        lib.np_count_stats.restype = None
        lib.np_count_stats.argtypes = [C, P(ctypes.c_int64), P(ctypes.c_int64), P(ctypes.c_int64)]
        lib.np_sort_lines.restype = P(ctypes.c_char)
        lib.np_sort_lines.argtypes = [C, I, I, P(I)]
        lib.np_remove_duplicate_lines.restype = P(ctypes.c_char)
        lib.np_remove_duplicate_lines.argtypes = [C, P(I)]
        lib.np_toggle_comment.restype = P(ctypes.c_char)
        lib.np_toggle_comment.argtypes = [C, P(I)]
        lib.np_find_word.restype = P(I)
        lib.np_find_word.argtypes = [C, C, P(I)]
        lib.np_free.restype = None
        lib.np_free.argtypes = [ctypes.c_void_p]
        self.lib = lib
        lib.np_diff_text.restype = P(ctypes.c_char)
        lib.np_diff_text.argtypes = [C, C, P(I)]
        lib.np_convert_case.restype = P(ctypes.c_char)
        lib.np_convert_case.argtypes = [C, I, P(I)]
        lib.np_add_line_numbers.restype = P(ctypes.c_char)
        lib.np_add_line_numbers.argtypes = [C, I, P(I)]
        lib.np_remove_line_numbers.restype = P(ctypes.c_char)
        lib.np_remove_line_numbers.argtypes = [C, P(I)]
        lib.np_get_indent.restype = P(ctypes.c_char)
        lib.np_get_indent.argtypes = [C, I, P(I)]
    def read_file(self, path):
        enc_id = ctypes.c_int(0)
        line_ending = ctypes.c_int(0)
        n = ctypes.c_int(0)
        ptr = self.lib.np_read_file(path.encode("utf-8"), ctypes.byref(enc_id), ctypes.byref(line_ending), ctypes.byref(n))
        if not ptr:
            return None, "utf-8", "UTF-8", "LF"
        content = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        enc_map = {0: ("utf-8", "UTF-8"), 1: (_ANSI_ENC, "System ANSI"), 2: ("utf-16", "UTF-16"), 3: ("utf-8-sig", "UTF-8")}
        enc, disp = enc_map.get(enc_id.value, ("utf-8", "UTF-8"))
        le = "CRLF" if line_ending.value == 1 else "LF"
        return content, enc, disp, le
    def cpp_highlight(self, text):
        if not text: return []
        cnt = ctypes.c_int(0)
        arr = self.lib.np_cpp_highlight(text.encode("utf-8"), ctypes.byref(cnt))
        if not arr: return []
        n = cnt.value
        out = [(arr[i], arr[i + 1], arr[i + 2]) for i in range(0, n, 3)]
        self.lib.np_free(arr)
        return out
    def find_all(self, text, pattern, use_regex=False, match_case=False):
        if not text or not pattern: return None
        cnt = ctypes.c_int(0)
        arr = self.lib.np_find_all(text.encode("utf-8"), pattern.encode("utf-8"), 1 if use_regex else 0, 1 if match_case else 0, ctypes.byref(cnt))
        if not arr:
            return None
        n = cnt.value
        if n == 0:
            self.lib.np_free(arr)
            return []
        out = [(arr[i], arr[i + 1]) for i in range(0, n, 2)]
        self.lib.np_free(arr)
        return out
    def count_stats(self, text):
        c = ctypes.c_int64(); l = ctypes.c_int64(); w = ctypes.c_int64()
        self.lib.np_count_stats(text.encode("utf-8"), ctypes.byref(c), ctypes.byref(l), ctypes.byref(w))
        return c.value, l.value, w.value
    def sort_lines(self, text, ascending=True, ignore_case=False):
        n = ctypes.c_int(0)
        ptr = self.lib.np_sort_lines(text.encode("utf-8"), 1 if ascending else 0, 1 if ignore_case else 0, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out
    def remove_duplicate_lines(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_duplicate_lines(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out
    def toggle_comment(self, text):
        n = ctypes.c_int(0)
        ptr = self.lib.np_toggle_comment(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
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
    def diff_text(self, text1, text2):
        if not text1 and not text2: return ""
        n = ctypes.c_int(0)
        ptr = self.lib.np_diff_text(text1.encode("utf-8"), text2.encode("utf-8"), ctypes.byref(n))
        if not ptr: 
            return None
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out
    def convert_case(self, text, mode):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_convert_case(text.encode("utf-8"), mode, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out

    def add_line_numbers(self, text, start_num=1):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_add_line_numbers(text.encode("utf-8"), start_num, ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out

    def remove_line_numbers(self, text):
        if not text: return text
        n = ctypes.c_int(0)
        ptr = self.lib.np_remove_line_numbers(text.encode("utf-8"), ctypes.byref(n))
        if not ptr: return text
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out

    def get_indent(self, line_text, indent_size):
        if not line_text: return ""
        n = ctypes.c_int(0)
        ptr = self.lib.np_get_indent(line_text.encode("utf-8"), indent_size, ctypes.byref(n))
        if not ptr: return ""
        out = ctypes.string_at(ptr, n.value).decode("utf-8")
        self.lib.np_free(ptr)
        return out
_core_instance = None
_core_tried = False
def _find_dll_path():
    base = os.path.dirname(os.path.abspath(__file__))
    for name in ("notepad_core.dll", "libnotepad_core.so"):
        p = os.path.join(base, name)
        if os.path.exists(p): return p
    return None
def _try_build(src_path, out_path):
    if not shutil.which("g++") and not shutil.which("clang++"): return False
    for compiler in ("g++", "clang++"):
        if not shutil.which(compiler): continue
        try:
            subprocess.run([compiler, "-std=c++17", "-O2", "-shared", "-static-libgcc", "-static-libstdc++", "-o", out_path, src_path], check=True, capture_output=True, timeout=120)
            return True
        except Exception:
            continue
    return False
def get_core():
    global _core_instance, _core_tried
    if _core_tried: return _core_instance
    _core_tried = True
    try:
        dll = _find_dll_path()
        if not dll:
            src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notepad_core.cpp")
            if os.path.exists(src):
                dll = os.path.join(os.path.dirname(src), "notepad_core.dll" if sys.platform == "win32" else "libnotepad_core.so")
                if _try_build(src, dll):
                    pass
                else:
                    return None
            else:
                return None
        _core_instance = NotepadCore(dll)
    except Exception:
        _core_instance = None
    return _core_instance