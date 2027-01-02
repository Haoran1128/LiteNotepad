import ctypes
import os


class MarkdownCore:
    def __init__(self, dll_path):
        self.lib = ctypes.CDLL(dll_path)
        self.lib.np_markdown_to_html.restype = ctypes.POINTER(ctypes.c_char)
        self.lib.np_markdown_to_html.argtypes = [
            ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)
        ]
        self.lib.np_free.restype = None
        self.lib.np_free.argtypes = [ctypes.c_void_p]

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


_core = None


def get_markdown_core():
    global _core
    if _core is None:
        dll = os.path.join(os.path.dirname(os.path.abspath(__file__)), "markdown_core.dll")
        _core = MarkdownCore(dll)
    return _core