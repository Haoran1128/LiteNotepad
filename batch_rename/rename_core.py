import fnmatch
import os
import re

INVALID_CHARS = set('<>:"/\\|?*')
RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}

CASE_MODES = (
    ("keep", "Keep"),
    ("lower", "lowercase"),
    ("upper", "UPPERCASE"),
    ("title", "Title Case"),
)

TARGET_MODES = (
    ("stem", "File name (without extension)"),
    ("full", "Full file name"),
)

SEQ_POSITIONS = (
    ("suffix", "Suffix"),
    ("prefix", "Prefix"),
)


class RenameError(ValueError):
    pass


def _key(name):
    return os.path.basename(str(name)).casefold()


def parse_glob_patterns(text):
    parts = [p.strip() for p in re.split(r"[;,]", str(text or "")) if p.strip()]
    if not parts:
        return ["*"]
    return parts


def validate_filename(name):
    if not name or name in (".", ".."):
        raise RenameError("file name is empty")
    if any(ch in INVALID_CHARS or ord(ch) < 32 for ch in name):
        raise RenameError("invalid character in file name")
    if name.endswith(" ") or name.endswith("."):
        raise RenameError("file name cannot end with a space or dot")
    base = name.split(".", 1)[0].upper()
    if base in RESERVED_NAMES:
        raise RenameError("reserved Windows device name")


def _parse_sequence(options):
    try:
        start = int(str(options.get("seq_start", 1)).strip() or "1")
        step = int(str(options.get("seq_step", 1)).strip() or "1")
        digits = int(str(options.get("seq_digits", 3)).strip() or "3")
    except (TypeError, ValueError):
        raise RenameError("Sequence start, step and digits must be integers.")
    if digits < 1 or digits > 12:
        raise RenameError("Sequence digits must be between 1 and 12.")
    if step == 0:
        raise RenameError("Sequence step cannot be 0.")
    return start, step, digits


def validate_options(options):
    find = str(options.get("find", ""))
    if find and options.get("regex"):
        flags = 0 if options.get("case_sensitive") else re.IGNORECASE
        try:
            re.compile(find, flags)
        except re.error as exc:
            raise RenameError(f"Invalid regular expression: {exc}")
    if options.get("seq_enabled"):
        _parse_sequence(options)


def _format_sequence_number(num, digits):
    if num < 0:
        return "-" + str(abs(num)).zfill(max(1, digits - 1))
    return str(num).zfill(digits)


def apply_rename_rule(name, options):
    stem, ext = os.path.splitext(name)
    target = name if options.get("target", "stem") == "full" else stem
    find = str(options.get("find", ""))
    if find:
        replace = str(options.get("replace", ""))
        if options.get("regex"):
            flags = 0 if options.get("case_sensitive") else re.IGNORECASE
            try:
                pattern = re.compile(find, flags)
            except re.error as exc:
                raise RenameError(f"Invalid regular expression: {exc}")
            target = pattern.sub(replace, target)
        elif options.get("case_sensitive"):
            target = target.replace(find, replace)
        else:
            pattern = re.compile(re.escape(find), re.IGNORECASE)
            target = pattern.sub(lambda m: replace, target)
    if options.get("target", "stem") == "full":
        new_stem, new_ext = os.path.splitext(target)
    else:
        new_stem, new_ext = target, ext
    mode = options.get("case", "keep")
    if mode == "lower":
        new_stem = new_stem.lower()
    elif mode == "upper":
        new_stem = new_stem.upper()
    elif mode == "title":
        new_stem = new_stem.title()
    new_stem = str(options.get("prefix", "")) + new_stem + str(options.get("suffix", ""))
    if options.get("seq_enabled"):
        start, step, digits = _parse_sequence(options)
        try:
            idx = int(options.get("seq_index", 0))
        except (TypeError, ValueError):
            idx = 0
        token = _format_sequence_number(start + idx * step, digits)
        sep = str(options.get("seq_sep", "_"))
        if options.get("seq_pos", "suffix") == "prefix":
            new_stem = token + (sep + new_stem if new_stem else "")
        else:
            new_stem = (new_stem + sep if new_stem else "") + token
    new_name = new_stem + new_ext
    validate_filename(new_name)
    return new_name


def collect_files(folder, patterns, recursive):
    folder = os.path.abspath(str(folder))
    if not os.path.isdir(folder):
        raise RenameError("Folder does not exist.")
    pats = [p.casefold() for p in parse_glob_patterns(patterns)]
    items = []
    if recursive:
        for root, dirs, names in os.walk(folder):
            dirs[:] = sorted(dirs, key=str.casefold)
            for name in sorted(names, key=str.casefold):
                if not any(fnmatch.fnmatch(name.casefold(), pat) for pat in pats):
                    continue
                full = os.path.join(root, name)
                if os.path.isfile(full):
                    items.append((os.path.relpath(full, folder), full))
    else:
        for name in sorted(os.listdir(folder), key=str.casefold):
            full = os.path.join(folder, name)
            if not os.path.isfile(full):
                continue
            if not any(fnmatch.fnmatch(name.casefold(), pat) for pat in pats):
                continue
            items.append((name, full))
    items.sort(key=lambda item: item[0].casefold())
    return folder, items


def build_plan(folder, patterns, recursive, options):
    validate_options(options)
    folder, items = collect_files(folder, patterns, recursive)
    entries = []
    for idx, (rel, path) in enumerate(items):
        name = os.path.basename(path)
        opts = dict(options)
        opts["seq_index"] = idx
        entry = {
            "rel": rel,
            "old_path": path,
            "old_name": name,
            "new_name": name,
            "new_path": path,
            "changed": False,
            "error": "",
        }
        try:
            new_name = apply_rename_rule(name, opts)
            entry["new_name"] = new_name
            entry["new_path"] = os.path.join(os.path.dirname(path), new_name)
            entry["changed"] = new_name != name
        except RenameError as exc:
            entry["error"] = str(exc)
        entries.append(entry)
    by_dir = {}
    for entry in entries:
        by_dir.setdefault(os.path.dirname(entry["old_path"]), []).append(entry)
    for dirpath, dir_entries in by_dir.items():
        changed = [e for e in dir_entries if e["changed"] and not e["error"]]
        if not changed:
            continue
        try:
            existing = {_key(name): name for name in os.listdir(dirpath)}
        except OSError:
            existing = {}
        moved_old = {_key(e["old_name"]): e for e in changed}
        targets = {}
        for entry in changed:
            tgt = _key(entry["new_name"])
            if tgt in targets:
                old_target = targets[tgt]
                old_target["error"] = f"duplicate target name: {old_target['new_name']}"
                entry["error"] = f"duplicate target name: {entry['new_name']}"
            else:
                targets[tgt] = entry
        for entry in changed:
            if entry["error"]:
                continue
            old_key = _key(entry["old_name"])
            tgt_key = _key(entry["new_name"])
            if tgt_key not in existing:
                continue
            if tgt_key == old_key:
                continue
            if tgt_key in moved_old:
                other = moved_old[tgt_key]
                if other["error"]:
                    entry["error"] = f"target already exists: {entry['new_name']}"
                continue
            entry["error"] = f"target already exists: {entry['new_name']}"
    changes = [e for e in entries if e["changed"] and not e["error"]]
    errors = [e for e in entries if e["error"]]
    return {
        "folder": folder,
        "entries": entries,
        "changes": changes,
        "errors": errors,
        "total": len(entries),
        "unchanged": sum(1 for e in entries if not e["changed"] and not e["error"]),
    }


def apply_plan(plan):
    entries = list(plan.get("changes") or [])
    if plan.get("errors"):
        raise RenameError("Resolve conflicts before renaming.")
    if not entries:
        return []
    for entry in entries:
        if not os.path.exists(entry["old_path"]):
            raise RenameError(f"File no longer exists: {entry['old_name']}")
    used = set()
    for idx, entry in enumerate(entries):
        dirpath = os.path.dirname(entry["old_path"])
        ext = os.path.splitext(entry["old_name"])[1]
        n = 0
        while True:
            temp = os.path.join(dirpath, f".litenotepad_rename_{os.getpid()}_{idx}_{n}{ext}")
            if not os.path.exists(temp) and _key(temp) not in used:
                break
            n += 1
        used.add(_key(temp))
        entry["_temp"] = temp
    states = ["old"] * len(entries)
    try:
        for idx, entry in enumerate(entries):
            os.rename(entry["old_path"], entry["_temp"])
            states[idx] = "temp"
        for idx, entry in enumerate(entries):
            os.rename(entry["_temp"], entry["new_path"])
            states[idx] = "final"
    except Exception as exc:
        for idx, entry in enumerate(entries):
            if states[idx] == "final":
                try:
                    os.rename(entry["new_path"], entry["_temp"])
                    states[idx] = "temp"
                except Exception:
                    pass
        for idx, entry in enumerate(entries):
            if states[idx] == "temp":
                try:
                    os.rename(entry["_temp"], entry["old_path"])
                    states[idx] = "old"
                except Exception:
                    pass
        for entry in entries:
            entry.pop("_temp", None)
        raise RenameError(f"Rename failed: {exc}")
    pairs = []
    for entry in entries:
        entry.pop("_temp", None)
        pairs.append((entry["old_path"], entry["new_path"]))
    return pairs
