import ctypes
import json
import os
import struct

CPP_EXTS = {".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".hxx"}
DEFAULT_GPP = "g++"
DEFAULT_COMPILE_ARGS = "-std=c++17 -O2 -Wall"
DEFAULT_COMPILE_ARGS_MSVC = "/std:c++17 /O2 /W3"

_lib = None


def _get_lib():
    global _lib
    if _lib is not None:
        return _lib
    dll_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cpp_build_core.dll")
    lib = ctypes.CDLL(dll_path)
    lib.np_cpp_free.argtypes = [ctypes.c_void_p]
    lib.np_cpp_free.restype = None
    lib.np_cpp_is_file.argtypes = [ctypes.c_char_p]
    lib.np_cpp_is_file.restype = ctypes.c_int
    lib.np_cpp_normalize_key.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_normalize_key.restype = ctypes.c_void_p
    lib.np_cpp_resolve_extra.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_resolve_extra.restype = ctypes.c_void_p
    lib.np_cpp_make_relative.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_make_relative.restype = ctypes.c_void_p
    lib.np_cpp_resolve_sources.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_resolve_sources.restype = ctypes.c_void_p
    lib.np_cpp_build_command.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
        ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_build_command.restype = ctypes.c_void_p
    lib.np_cpp_detect_msvc.argtypes = [ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_detect_msvc.restype = ctypes.c_void_p
    lib.np_cpp_build_msvc_command.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
        ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_build_msvc_command.restype = ctypes.c_void_p
    lib.np_cpp_build_msvc_check_command.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_build_msvc_check_command.restype = ctypes.c_void_p
    lib.np_cpp_parse_msvc_diagnostics.argtypes = [
        ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_parse_msvc_diagnostics.restype = ctypes.c_void_p
    lib.np_cpp_run_command.argtypes = [
        ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_cpp_run_command.restype = ctypes.c_void_p
    lib.np_cpp_coerce_timeout.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_coerce_timeout.restype = ctypes.c_double
    lib.np_cpp_format_timeout.argtypes = [ctypes.c_double, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_format_timeout.restype = ctypes.c_void_p
    lib.np_cpp_result_mode.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.np_cpp_result_mode.restype = ctypes.c_int
    lib.np_cpp_fallback_text.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.np_cpp_fallback_text.restype = ctypes.c_void_p
    _lib = lib
    return lib


def _read_string(lib, ptr, length):
    if not ptr:
        return ""
    try:
        return ctypes.string_at(ptr, length.value).decode("utf-8", errors="replace")
    finally:
        lib.np_cpp_free(ptr)


def _call_string(lib, func, *args):
    length = ctypes.c_int(0)
    ptr = func(*args, ctypes.byref(length))
    return _read_string(lib, ptr, length)


def _pack_items(items):
    blob = bytearray()
    for item in items:
        data = str(item).encode("utf-8")
        blob.extend(struct.pack("<I", len(data)))
        blob.extend(data)
    return bytes(blob)


def is_cpp_file(path):
    if not path:
        return False
    return bool(_get_lib().np_cpp_is_file(str(path).encode("utf-8", errors="replace")))


def normalize_path_key(path):
    if not path:
        return ""
    lib = _get_lib()
    try:
        return _call_string(lib, lib.np_cpp_normalize_key, str(path).encode("utf-8", errors="replace"))
    except Exception:
        return str(path)


def normalize_extra_sources(raw):
    items = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item.strip():
                items.append(item.strip())
    return items


def resolve_extra_source(item, base_dir):
    item = str(item or "").strip().strip('"')
    if not item:
        return ""
    lib = _get_lib()
    return _call_string(
        lib,
        lib.np_cpp_resolve_extra,
        item.encode("utf-8", errors="replace"),
        str(base_dir or "").encode("utf-8", errors="replace"),
    )


def make_relative_item(path, base_dir):
    lib = _get_lib()
    return _call_string(
        lib,
        lib.np_cpp_make_relative,
        str(path).encode("utf-8", errors="replace"),
        str(base_dir).encode("utf-8", errors="replace"),
    )


def resolve_build_sources(src, extra_items):
    lib = _get_lib()
    blob = _pack_items(normalize_extra_sources(extra_items))
    length = ctypes.c_int(0)
    ptr = lib.np_cpp_resolve_sources(
        str(src).encode("utf-8", errors="replace"),
        blob,
        len(blob),
        ctypes.byref(length),
    )
    raw = _read_string(lib, ptr, length)
    data = json.loads(raw)
    return data.get("sources", []), data.get("missing", [])


def build_compile_command(gpp, sources, out_exe, extra_args):
    lib = _get_lib()
    source_blob = _pack_items([str(item) for item in sources])
    arg_blob = _pack_items([str(arg) for arg in (extra_args or [])])
    raw = _call_string(
        lib,
        lib.np_cpp_build_command,
        str(gpp).encode("utf-8", errors="replace"),
        str(out_exe).encode("utf-8", errors="replace"),
        source_blob,
        len(source_blob),
        arg_blob,
        len(arg_blob),
    )
    return json.loads(raw)


def detect_msvc():
    lib = _get_lib()
    return _call_string(lib, lib.np_cpp_detect_msvc)


def build_msvc_command(vcvars, sources, out_exe, extra_args):
    lib = _get_lib()
    source_blob = _pack_items([str(item) for item in sources])
    arg_blob = _pack_items([str(arg) for arg in (extra_args or [])])
    raw = _call_string(
        lib,
        lib.np_cpp_build_msvc_command,
        str(vcvars).encode("utf-8", errors="replace"),
        str(out_exe).encode("utf-8", errors="replace"),
        source_blob,
        len(source_blob),
        arg_blob,
        len(arg_blob),
    )
    return json.loads(raw)


def build_msvc_check_command(vcvars, source, extra_args):
    lib = _get_lib()
    arg_blob = _pack_items([str(arg) for arg in (extra_args or [])])
    raw = _call_string(
        lib,
        lib.np_cpp_build_msvc_check_command,
        str(vcvars).encode("utf-8", errors="replace"),
        str(source).encode("utf-8", errors="replace"),
        arg_blob,
        len(arg_blob),
    )
    return json.loads(raw)


def parse_msvc_diagnostics(text, base_dir):
    lib = _get_lib()
    raw = _call_string(
        lib,
        lib.np_cpp_parse_msvc_diagnostics,
        str(text or "").encode("utf-8", errors="replace"),
        str(base_dir or "").encode("utf-8", errors="replace"),
    )
    rows = []
    for item in json.loads(raw or "[]"):
        abs_path = item.get("abs_path", "")
        jump = None
        if abs_path:
            jump = (abs_path, int(item.get("src_line", 1) or 1), int(item.get("src_col", 1) or 1))
        rows.append(output_row(
            item.get("message", ""), item.get("tag", "diag_context"),
            line=str(item.get("line", "")), col=str(item.get("col", "")),
            file=item.get("file", ""), jump=jump,
        ))
    return rows


def run_compile(command, cwd=None):
    lib = _get_lib()
    blob = _pack_items(list(command))
    raw = _call_string(
        lib,
        lib.np_cpp_run_command,
        blob,
        len(blob),
        str(cwd or "").encode("utf-8", errors="replace"),
    )
    data = json.loads(raw)
    if not data.get("ok"):
        error = data.get("error")
        if error == "not_found":
            raise FileNotFoundError("Executable not found")
        raise OSError(data.get("message") or "Failed to start process")
    return int(data.get("code", 0)), data.get("output", ""), ""


def output_row(message, tag="diag_context", line="", col="", file="", jump=None):
    return {"line": line, "col": col, "file": file, "message": message, "tag": tag, "jump": jump}


def format_build_result(rows, ret_code, full_output):
    lib = _get_lib()
    rows = list(rows or [])
    mode = lib.np_cpp_result_mode(int(ret_code), len(rows))
    if mode == 1:
        rows.insert(0, output_row("Compiled OK!", "diag_success"))
        return True, rows, None
    if mode == 0:
        return False, rows, None
    text = _call_string(
        lib,
        lib.np_cpp_fallback_text,
        int(ret_code),
        str(full_output or "").encode("utf-8", errors="replace"),
    )
    return False, [], text


def coerce_timeout(value, default=None):
    text = str(value).strip()
    lib = _get_lib()
    ok = ctypes.c_int(0)
    sec = lib.np_cpp_coerce_timeout(text.encode("utf-8", errors="replace"), ctypes.byref(ok))
    if not ok.value:
        return default
    return float(sec)


def format_timeout(value):
    lib = _get_lib()
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.0
    return _call_string(lib, lib.np_cpp_format_timeout, number)
