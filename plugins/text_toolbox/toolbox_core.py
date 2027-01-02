import ctypes
import os


class ToolError(ValueError):
    pass


OPERATIONS = (
    ("json_format", "JSON Format"),
    ("xml_format", "XML Format"),
    ("sort_lines", "Sort Lines"),
    ("dedupe_lines", "Remove Duplicate Lines"),
    ("trim_trailing", "Trim Trailing Whitespace"),
    ("convert_case", "Convert Case"),
    ("base64_encode", "Base64 Encode"),
    ("base64_decode", "Base64 Decode"),
    ("url_encode", "URL Encode"),
    ("url_decode", "URL Decode"),
    ("hash", "Hash"),
    ("statistics", "Text Statistics"),
)

CASE_STYLES = (
    "UPPER CASE",
    "lower case",
    "Title Case",
    "Sentence case",
    "snake_case",
    "camelCase",
    "PascalCase",
    "kebab-case",
)

HASH_ALGORITHMS = (
    "SHA-256",
    "SHA-1",
    "MD5",
    "SHA-512",
)

_lib = None


def _get_lib():
    global _lib
    if _lib is not None:
        return _lib
    dll_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "text_toolbox_core.dll")
    lib = ctypes.CDLL(dll_path)
    lib.np_text_apply.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
    ]
    lib.np_text_apply.restype = ctypes.c_void_p
    lib.np_text_free.argtypes = [ctypes.c_void_p]
    lib.np_text_free.restype = None
    _lib = lib
    return lib


def _serialize_options(op_key, options):
    options = options or {}
    lines = []
    if "indent" in options:
        lines.append("indent=" + str(int(options.get("indent", 2))))
    if "descending" in options:
        lines.append("descending=" + ("1" if options.get("descending") else "0"))
    if "ignore_case" in options:
        lines.append("ignore_case=" + ("1" if options.get("ignore_case") else "0"))
    if "remove_duplicates" in options:
        lines.append("remove_duplicates=" + ("1" if options.get("remove_duplicates") else "0"))
    if "case_style" in options:
        lines.append("case_style=" + str(options.get("case_style")))
    if "algorithm" in options:
        lines.append("algorithm=" + str(options.get("algorithm")))
    return "\n".join(lines)


def apply_operation(op_key, text, options=None):
    lib = _get_lib()
    op_bytes = str(op_key).encode("utf-8", errors="replace")
    text_bytes = str(text).encode("utf-8")
    option_bytes = _serialize_options(op_key, options).encode("utf-8")
    out_len = ctypes.c_int(0)
    ok = ctypes.c_int(0)
    ptr = lib.np_text_apply(
        op_bytes,
        text_bytes,
        len(text_bytes),
        option_bytes,
        len(option_bytes),
        ctypes.byref(out_len),
        ctypes.byref(ok),
    )
    if not ptr:
        raise ToolError("Text core unavailable.")
    try:
        raw = ctypes.string_at(ptr, out_len.value)
    finally:
        lib.np_text_free(ptr)
    result = raw.decode("utf-8", errors="replace")
    if not ok.value:
        raise ToolError(result or "Operation failed.")
    return result


def format_json(text, indent=2):
    return apply_operation("json_format", text, {"indent": int(indent)})


def format_xml(text, indent=2):
    return apply_operation("xml_format", text, {"indent": int(indent)})


def sort_lines(text, descending=False, ignore_case=False, remove_duplicates=False):
    return apply_operation(
        "sort_lines",
        text,
        {
            "descending": bool(descending),
            "ignore_case": bool(ignore_case),
            "remove_duplicates": bool(remove_duplicates),
        },
    )


def dedupe_lines(text):
    return apply_operation("dedupe_lines", text)


def trim_trailing_whitespace(text):
    return apply_operation("trim_trailing", text)


def convert_case(text, style):
    return apply_operation("convert_case", text, {"case_style": style})


def base64_encode(text):
    return apply_operation("base64_encode", text)


def base64_decode(text):
    return apply_operation("base64_decode", text)


def url_encode(text):
    return apply_operation("url_encode", text)


def url_decode(text):
    return apply_operation("url_decode", text)


def hash_text(text, algorithm="SHA-256"):
    return apply_operation("hash", text, {"algorithm": algorithm})


def text_statistics(text):
    return apply_operation("statistics", text)
