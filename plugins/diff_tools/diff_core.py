import ctypes
import json
import os


class DiffCore:
    def __init__(self, dll_path):
        self.lib = ctypes.CDLL(dll_path)
        self.lib.np_diff_text.restype = ctypes.POINTER(ctypes.c_char)
        self.lib.np_diff_text.argtypes = [
            ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)
        ]
        self.lib.np_diff_view.restype = ctypes.POINTER(ctypes.c_char)
        self.lib.np_diff_view.argtypes = [
            ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)
        ]
        self.lib.np_free.restype = None
        self.lib.np_free.argtypes = [ctypes.c_void_p]

    def diff_view(self, text1, text2):
        n = ctypes.c_int(0)
        ptr = self.lib.np_diff_view(
            (text1 or "").encode("utf-8"), (text2 or "").encode("utf-8"),
            ctypes.byref(n)
        )
        if not ptr:
            return None
        raw = ctypes.string_at(ptr, n.value).decode("utf-8", errors="replace")
        self.lib.np_free(ptr)
        return json.loads(raw)


_core = None


def get_diff_core():
    global _core
    if _core is None:
        dll = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diff_core.dll")
        _core = DiffCore(dll)
    return _core