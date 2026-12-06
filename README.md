# LiteNotepad
> A lightweight modern text & C/C++ editor built with Python‑Tkinter and native C++ acceleration.

## Overview
LiteNotepad is a fast, feature‑rich replacement for Windows Notepad.
The GUI layer is implemented in Python using Tkinter, while compute‑heavy work (syntax highlighting, regex search, text transformation, file encoding detection) is offloaded to a compiled C++ shared library. If the compiled DLL/SO is missing, the program will attempt to auto‑build it from `notepad_core.cpp`. Pure‑Python fallback logic exists for most features when the native core is unavailable.

Primary use‑cases: general plain‑text editing, quick C/C++ source code editing, compile‑and‑run workflow inside editor, Markdown preview. Persistent configuration is stored under `%APPDATA%\Notepad\notepad_config.json`.

**Target Platform**: Windows (primary). Partial cross‑platform code exists but not fully validated.

## Tech Stack
- **GUI**: Python 3 + Tkinter, custom flat‑style widgets, DPI‑aware rendering
- **Native Core**: C++17 (auto‑compiles to `notepad_core.dll` / `libnotepad_core.so` at runtime)
- **Extra Dependencies**:
  - `mistune`: Markdown parsing for preview feature
  - `pywebview`: Render Markdown preview in standalone window
  - `g++`: Required for compiling user C/C++ code and building the native core library

Project file list:
- `Notepad.py`: Main application entry & GUI implementation
- `notepad_core.cpp`: C++ high‑performance backend source
- `notepad_core.py`: Python ctypes wrapper for the C++ shared library
- `Icon.ico`: Application icon resource

## Key Features

### General Editor
- Auto dark/light theme following Windows system settings; manual theme toggle
- High‑DPI scaling support, modern flat UI components
- Multi‑window editing (`Ctrl+Shift+N` for new window instance)
- Word wrap toggle, font zoom‑in / zoom‑out / reset zoom
- Line numbers gutter, modified‑line markers, current‑line highlight
- Show whitespace characters (spaces / tabs / newlines)
- Highlight all occurrences of selected word
- Status bar: line/column, character count, selection length, file encoding, line‑ending type
- Large‑file protection: files >2 MB open in read‑only mode to prevent high memory consumption; unlock‑edit option available
- Encoding support: UTF‑8 / UTF‑8‑BOM, System ANSI, UTF‑16; auto‑encoding detection on file open
- Line‑ending conversion between CRLF (Windows) and LF (Unix)
- Find & Replace dialog with regex support, match‑case toggle
- Go‑to‑line (`Ctrl+G`)
- Full undo / redo, bracket auto‑pair, auto‑indent
- Rich right‑click context menu for line‑level operations

### C / C++ Programming Support
- C++ syntax highlighting (powered by native C++ core, fallback regex in pure Python)
- One‑click compile (`Ctrl+B`) using external `g++` executable, configurable g++ path
- One‑click run compiled executable (`Ctrl+R`); spawns separate console window
- Toggle line comment (`Ctrl+/`) for C‑style `//` comments
- Text utilities: sort selected lines ascending / descending (case‑sensitive / case‑insensitive), remove duplicate lines
- Auto‑indent for C‑style braces `{ }`

### Markdown
- Markdown preview (`Ctrl+Shift+P`), renders inside a `pywebview` window
- Dark‑mode aware preview CSS; supports tables, task lists, strikethrough

### Menu & Keyboard Shortcuts
| Shortcut | Action |
|---|---|
| `Ctrl+N` | New file |
| `Ctrl+Shift+N` | New editor window |
| `Ctrl+O` | Open file |
| `Ctrl+S` | Save |
| `Ctrl+Shift+S` | Save As |
| `Ctrl+F` / `Ctrl+H` | Find / Replace |
| `Ctrl+G` | Go to line |
| `Ctrl+B` | Compile C/C++ source |
| `Ctrl+R` | Run compiled program |
| `Ctrl+/` | Toggle C++ line comment |
| `Ctrl+Shift+P` | Markdown preview |
| `Ctrl++` / `Ctrl+-` / `Ctrl+0` | Zoom in / out / reset font size |
| `F5` | Insert current date‑time |

## Requirements
- Python 3.x
- Windows OS (main target)
- C++ compiler (`g++`): for building native core and compiling user C/C++ code
- Optional python packages:
```bash
pip install mistune pywebview
```

> `mistune` is mandatory for Markdown preview; `pywebview` renders preview window. If missing, preview function will be disabled and prompt user to install.

## Run Application
1. Clone or download source files into one folder
2. Launch main script:
```bash
python Notepad.py
```
You can also pass file path as command‑line argument to open file directly:
```bash
python Notepad.py example.cpp
```

> The program will automatically attempt to build the native C++ core library on startup if the compiled binary does not exist.

## Configuration
Settings are persisted at:
`%APPDATA%\Notepad\notepad_config.json`

Stores theme state, window geometry, font settings, tab width, g++ path, syntax‑highlight toggle flags and other user preferences. Do not edit manually while application is running.

## Known Limitations & Notes
- This is a personal learning‑oriented project, not production‑grade software. Bugs may exist.
- C++ syntax highlighting performance degrades for extremely large source files (>200 KB).
- Markdown preview depends on third‑party Python packages.
- Read‑only mode for large files disables editing as memory‑safety measure.
- Most features degrade gracefully if the native C++ core cannot be loaded (pure‑Python fallback).

## License

