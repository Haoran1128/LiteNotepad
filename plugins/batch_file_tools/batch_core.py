import fnmatch
import os
import re
import shutil
import tempfile


class BatchError(ValueError):
    pass


OPERATIONS = (
    ("replace", "Find and Replace"),
    ("eol", "Line Endings"),
    ("encoding", "Encoding Conversion"),
    ("trim", "Trim Trailing Whitespace"),
)

LINE_ENDINGS = (
    ("CRLF (Windows)", "crlf"),
    ("LF (Unix)", "lf"),
    ("CR (Classic Mac)", "cr"),
)

ENCODINGS = (
    ("UTF-8", "utf-8"),
    ("UTF-8 with BOM", "utf-8-bom"),
    ("UTF-16 LE", "utf-16-le"),
    ("UTF-16 BE", "utf-16-be"),
)


def decode_bytes(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8"), "utf-8-bom"
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le"), "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be"), "utf-16-be"
    if b"\x00" in raw[:8192]:
        raise BatchError("binary or unsupported encoding")
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return raw.decode("gb18030"), "gb18030"
        except UnicodeDecodeError:
            raise BatchError("unsupported encoding")


def encode_text(text, codec):
    if codec == "utf-8-bom":
        return b"\xef\xbb\xbf" + text.encode("utf-8")
    if codec == "utf-16-le":
        return b"\xff\xfe" + text.encode("utf-16-le")
    if codec == "utf-16-be":
        return b"\xfe\xff" + text.encode("utf-16-be")
    if codec in ("utf-8", "gb18030"):
        return text.encode(codec)
    raise BatchError(f"unsupported output encoding: {codec}")


def read_text_file(path):
    with open(path, "rb") as f:
        raw = f.read()
    return decode_bytes(raw)


def convert_line_endings(text, target):
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if target == "crlf":
        return normalized.replace("\n", "\r\n")
    if target == "cr":
        return normalized.replace("\n", "\r")
    if target == "lf":
        return normalized
    raise BatchError(f"unknown line ending: {target}")


def trim_trailing_whitespace(text):
    out = []
    for part in text.splitlines(keepends=True):
        if part.endswith("\r\n"):
            body, ending = part[:-2], "\r\n"
        elif part.endswith("\n") or part.endswith("\r"):
            body, ending = part[:-1], part[-1]
        else:
            body, ending = part, ""
        out.append(body.rstrip(" \t") + ending)
    return "".join(out)


def apply_replacement(text, find, replace, regex=False, case_sensitive=True):
    if not find:
        raise BatchError("Find text cannot be empty.")
    if regex:
        flags = 0 if case_sensitive else re.IGNORECASE
        try:
            pattern = re.compile(find, flags)
        except re.error as exc:
            raise BatchError(f"Invalid regular expression: {exc}")
        return pattern.subn(replace, text)
    if case_sensitive:
        count = text.count(find)
        return text.replace(find, replace), count
    pattern = re.compile(re.escape(find), re.IGNORECASE)
    return pattern.subn(lambda match: replace, text)


def validate_options(operation, options):
    options = options or {}
    if operation == "replace":
        find = str(options.get("find", ""))
        if not find:
            raise BatchError("Find text cannot be empty.")
        if options.get("regex"):
            flags = 0 if options.get("case_sensitive", True) else re.IGNORECASE
            try:
                re.compile(find, flags)
            except re.error as exc:
                raise BatchError(f"Invalid regular expression: {exc}")
    elif operation == "eol":
        if options.get("eol", "lf") not in ("crlf", "lf", "cr"):
            raise BatchError("Unknown line ending target.")
    elif operation == "encoding":
        if options.get("encoding", "utf-8") not in ("utf-8", "utf-8-bom", "utf-16-le", "utf-16-be"):
            raise BatchError("Unknown encoding target.")
    elif operation != "trim":
        raise BatchError(f"Unknown operation: {operation}")


def list_files(folder, patterns="*.*", recursive=True, skip_backups=False):
    root = os.path.abspath(folder)
    if not os.path.isdir(root):
        raise BatchError("Folder does not exist.")
    parts = [part.strip() for part in re.split(r"[;,]", str(patterns or "")) if part.strip()]
    if not parts:
        parts = ["*"]
    lowered = [part.lower() for part in parts]

    def matches(name):
        low = name.lower()
        if skip_backups and low.endswith(".bak"):
            return False
        for pattern in lowered:
            if pattern in ("*", "*.*"):
                return True
            if fnmatch.fnmatch(low, pattern):
                return True
        return False

    files = []
    if recursive:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames.sort()
            for filename in sorted(filenames):
                if not matches(filename):
                    continue
                full = os.path.join(dirpath, filename)
                if os.path.isfile(full):
                    files.append(full)
    else:
        for filename in sorted(os.listdir(root)):
            if not matches(filename):
                continue
            full = os.path.join(root, filename)
            if os.path.isfile(full):
                files.append(full)
    return files


def transform_text(text, codec, operation, options):
    options = options or {}
    if operation == "replace":
        new_text, matches = apply_replacement(
            text,
            str(options.get("find", "")),
            str(options.get("replace", "")),
            regex=bool(options.get("regex", False)),
            case_sensitive=bool(options.get("case_sensitive", True)),
        )
        return new_text, codec, matches
    if operation == "eol":
        new_text = convert_line_endings(text, options.get("eol", "lf"))
        return new_text, codec, 0
    if operation == "encoding":
        return text, options.get("encoding", "utf-8"), 0
    if operation == "trim":
        return trim_trailing_whitespace(text), codec, 0
    raise BatchError(f"Unknown operation: {operation}")


def compute_change(path, operation, options):
    text, codec = read_text_file(path)
    new_text, new_codec, matches = transform_text(text, codec, operation, options)
    new_bytes = encode_text(new_text, new_codec)
    old_bytes = encode_text(text, codec)
    changed = new_bytes != old_bytes
    return {
        "path": path,
        "old_codec": codec,
        "new_codec": new_codec,
        "matches": matches,
        "changed": changed,
        "new_bytes": new_bytes if changed else None,
    }


def plan_batch(folder, patterns, recursive, operation, options):
    validate_options(operation, options)
    backup = bool((options or {}).get("backup", False))
    files = list_files(folder, patterns, recursive, skip_backups=backup)
    changed = []
    errors = []
    total_matches = 0
    for path in files:
        try:
            entry = compute_change(path, operation, options)
        except Exception as exc:
            errors.append((path, str(exc)))
            continue
        if entry["changed"]:
            total_matches += entry["matches"]
            changed.append(entry)
    return {
        "folder": os.path.abspath(folder),
        "total_files": len(files),
        "changed": changed,
        "errors": errors,
        "total_matches": total_matches,
    }


def write_change(path, new_bytes, backup=False):
    if backup:
        try:
            shutil.copy2(path, path + ".bak")
        except Exception as exc:
            raise BatchError(f"Backup failed: {exc}")
    directory = os.path.dirname(path)
    fd = None
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".lnp_batch_", dir=directory)
        with os.fdopen(fd, "wb") as f:
            fd = None
            f.write(new_bytes)
        try:
            shutil.copystat(path, tmp_path)
        except Exception:
            pass
        os.replace(tmp_path, path)
        tmp_path = None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def apply_batch(folder, patterns, recursive, operation, options):
    plan = plan_batch(folder, patterns, recursive, operation, options)
    backup = bool((options or {}).get("backup", False))
    results = []
    for entry in plan["changed"]:
        try:
            write_change(entry["path"], entry["new_bytes"], backup=backup)
            results.append((entry["path"], True, ""))
        except Exception as exc:
            results.append((entry["path"], False, str(exc)))
    return plan, results
