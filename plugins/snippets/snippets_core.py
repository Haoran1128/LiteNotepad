import os
import re
import uuid

PLACEHOLDER_RE = re.compile(r"\$\{(\d+)(?::([^}]*))?\}")

LANGUAGES = (
    "General",
    "C/C++",
    "Python",
    "JavaScript/TypeScript",
    "Java",
    "C#",
    "Go",
    "Rust",
    "HTML",
    "CSS",
    "SQL",
    "Shell",
    "Batch/PowerShell",
    "Markdown",
    "JSON",
    "YAML",
    "Plain Text",
)

_EXT_LANGUAGE = {
    ".c": "C/C++", ".cc": "C/C++", ".cpp": "C/C++", ".cxx": "C/C++",
    ".h": "C/C++", ".hh": "C/C++", ".hpp": "C/C++", ".hxx": "C/C++",
    ".py": "Python", ".pyw": "Python",
    ".js": "JavaScript/TypeScript", ".jsx": "JavaScript/TypeScript",
    ".ts": "JavaScript/TypeScript", ".tsx": "JavaScript/TypeScript",
    ".java": "Java", ".cs": "C#", ".go": "Go", ".rs": "Rust",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".sql": "SQL",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell",
    ".bat": "Batch/PowerShell", ".cmd": "Batch/PowerShell", ".ps1": "Batch/PowerShell",
    ".md": "Markdown", ".markdown": "Markdown",
    ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".txt": "Plain Text",
}


def new_snippet_id():
    return uuid.uuid4().hex[:12]


def guess_language(path):
    if not path:
        return "General"
    ext = os.path.splitext(str(path))[1].lower()
    return _EXT_LANGUAGE.get(ext, "General")


def default_snippets():
    return [
        {
            "id": "builtin_cpp_main",
            "name": "C++ main",
            "language": "C/C++",
            "content": "#include <iostream>\n\nint main() {\n    ${1}\n    return 0;\n}",
        },
        {
            "id": "builtin_python_main",
            "name": "Python main",
            "language": "Python",
            "content": "def main():\n    ${1:pass}\n\n\nif __name__ == \"__main__\":\n    main()",
        },
        {
            "id": "builtin_cpp_if",
            "name": "If block",
            "language": "C/C++",
            "content": "if (${1:condition}) {\n    ${2}\n}",
        },
        {
            "id": "builtin_python_try",
            "name": "Try / except",
            "language": "Python",
            "content": "try:\n    ${1:pass}\nexcept ${2:Exception} as exc:\n    ${3:raise}",
        },
    ]


def normalize_snippets(raw):
    result = []
    if not isinstance(raw, list):
        return result
    used_ids = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        content = str(item.get("content", ""))
        if not name or not content:
            continue
        lang = str(item.get("language", "General")).strip() or "General"
        sid = str(item.get("id") or "").strip()
        if not sid or sid in used_ids:
            sid = new_snippet_id()
        while sid in used_ids:
            sid = new_snippet_id()
        used_ids.add(sid)
        result.append({"id": sid, "name": name, "language": lang, "content": content})
    return result


def placeholder_fields(content):
    seen = {}
    order = []
    for match in PLACEHOLDER_RE.finditer(str(content or "")):
        idx = int(match.group(1))
        if idx == 0:
            continue
        key = str(idx)
        if key not in seen:
            seen[key] = match.group(2) if match.group(2) is not None else key
            order.append(key)
    order.sort(key=int)
    return [{"key": key, "default": seen[key]} for key in order]


def render_snippet(content, values=None):
    values = values or {}

    def repl(match):
        key = match.group(1)
        if key == "0":
            return ""
        if key in values:
            return str(values[key])
        return match.group(2) or ""

    return PLACEHOLDER_RE.sub(repl, str(content or ""))
