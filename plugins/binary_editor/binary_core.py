import ctypes
import json
import os


class BinaryCore:
    def __init__(self, dll_path):
        lib = ctypes.CDLL(dll_path)
        I, P, C = ctypes.c_int, ctypes.POINTER, ctypes.c_char_p
        I64 = ctypes.c_int64
        lib.np_free.restype = None
        lib.np_free.argtypes = [ctypes.c_void_p]
        lib.np_detect_binary_format.restype = C
        lib.np_detect_binary_format.argtypes = [C, I]
        lib.np_binary_entropy.restype = ctypes.c_double
        lib.np_binary_entropy.argtypes = [C, I]
        lib.np_format_byte_size.restype = P(ctypes.c_char)
        lib.np_format_byte_size.argtypes = [ctypes.c_longlong]
        lib.np_format_binary_guid.restype = P(ctypes.c_char)
        lib.np_format_binary_guid.argtypes = [C, I]
        lib.np_binary_decode_ascii.restype = P(ctypes.c_char)
        lib.np_binary_decode_ascii.argtypes = [C, I, I]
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

    def detect_binary_format(self, data):
        raw = bytes(data or b"")
        ptr = self.lib.np_detect_binary_format(raw, len(raw))
        if not ptr:
            return "Binary data"
        return ptr.decode("utf-8", errors="replace")

    def binary_entropy(self, data):
        raw = bytes(data or b"")
        if not raw:
            return 0.0
        return float(self.lib.np_binary_entropy(raw, len(raw)))

    def format_byte_size(self, size):
        size = max(0, int(size))
        size = min(size, 9223372036854775807)
        ptr = self.lib.np_format_byte_size(size)
        if not ptr:
            return f"{size:,} bytes"
        try:
            return ctypes.string_at(ptr).decode("utf-8", errors="replace")
        finally:
            self.lib.np_free(ptr)

    def format_binary_guid(self, data):
        raw = bytes(data or b"")
        ptr = self.lib.np_format_binary_guid(raw, len(raw))
        if not ptr:
            return "--"
        try:
            return ctypes.string_at(ptr).decode("utf-8", errors="replace")
        finally:
            self.lib.np_free(ptr)

    def binary_decode_ascii(self, data, limit=32):
        raw = bytes(data or b"")
        ptr = self.lib.np_binary_decode_ascii(raw, len(raw), int(limit))
        if not ptr:
            return "--"
        try:
            return ctypes.string_at(ptr).decode("utf-8", errors="replace")
        finally:
            self.lib.np_free(ptr)

    def binary_create(self):
        try:
            handle = self.lib.np_bin_create()
            return handle or None
        except Exception:
            return None

    def binary_destroy(self, handle):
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


_core = None


def get_binary_core():
    global _core
    if _core is None:
        dll_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "binary_core.dll")
        _core = BinaryCore(dll_path)
    return _core