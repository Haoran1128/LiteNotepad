# LiteNotepad
> A lightweight modern text & C/C++ editor powered by Python‑Tkinter and native C++ acceleration
## Overview
LiteNotepad is a fast and feature‑rich replacement for Windows Notepad. The graphical user interface is implemented in Python with Tkinter. CPU‑intensive tasks such as syntax highlighting, regex search‑and‑replace, text transformation and file encoding detection are offloaded to a compiled C++ shared library.
If the pre‑compiled DLL / SO binary is missing, the program will attempt to build it automatically from `notepad_core.cpp` on startup. Most editor features have pure‑Python fallback implementations so the application remains usable even when the native core fails to load.
Typical use‑cases include general plain‑text editing, quick C/C++ source code development, in‑editor compile‑and‑run workflow, Markdown document writing and preview, batch text processing.
User settings are persisted in `%APPDATA%\Notepad\notepad_config.json`.

**Target Platform**: Windows (primary target). Partial cross‑platform code exists but has not been fully tested.
## Tech Stack
- **GUI**: Python 3 + Tkinter, custom flat‑style widgets, high‑DPI aware rendering
- **Native Backend**: C++17, auto‑compiled into `notepad_core.dll` (Windows) / `libnotepad_core.so` (Linux) at runtime
- **Optional Dependencies**:
  - `pygments`: Multi‑language syntax highlighting support for many programming languages
  - `mistune`: Markdown parser for preview feature
  - `pywebview`: Standalone window renderer for Markdown preview
  - `g++`: Required for building the native core library and compiling user‑written C/C++ code

Project file list:
- `Notepad.py`: Main application entry point and full GUI implementation
- `notepad_core.cpp`: Source code of high‑performance C++ backend
- `notepad_core.py`: Python ctypes wrapper for the C++ shared library
- `Icon.ico`: Application icon resource

## Key Features
### General Editor
- Automatic dark / light theme following Windows system settings; manual theme toggle available
- High‑DPI scaling support with modern flat UI components
- Multi‑window editing (`Ctrl+Shift+N` to spawn a new editor instance)
- Word‑wrap toggle, font zoom‑in / zoom‑out / reset zoom
- Line‑number gutter, modified‑line markers, current‑line highlighting
- Visualize whitespace characters (spaces, tabs, newlines)
- Highlight all occurrences of the currently selected word
- Status bar displays: line & column position, total character count, selection length, file encoding, line‑ending format and current syntax language
- Large‑file protection: files larger than 2 MB open in read‑only mode to avoid excessive memory usage; unlock‑editing option is provided
- Encoding support: UTF‑8 / UTF‑8‑BOM, System ANSI, UTF‑16; automatic encoding detection when opening files
- Convert line endings between CRLF (Windows) and LF (Unix)
- Find‑and‑replace dialog supporting regular expressions and case‑sensitive matching
- Go‑to‑line (`Ctrl+G`)
- Full undo / redo history, auto bracket pairing, auto‑indent
- Feature‑rich right‑click context menu for line‑wise operations
- File diff compare tool for comparing two text files
- Text case conversion, add / remove line‑numbers utilities

### C / C++ Programming Support
- C++ syntax highlighting (powered by native C++ core, falls back to pure‑Python regex logic)
- One‑click compile (`Ctrl+B`); path to `g++` executable is configurable
- One‑click run compiled binary (`Ctrl+R`), launches an independent console window
- Toggle C‑style line comments (`Ctrl+/`)
- Text utilities: sort selected lines ascending / descending (case‑sensitive or case‑insensitive), remove duplicate lines
- Smart auto‑indent for C‑style curly braces `{ }`

### Multi‑Language Syntax Highlighting
- Powered by pygments, supports Python, Java, JavaScript, Go, Rust, SQL, HTML, CSS, JSON, YAML and many other languages
- Allow manually override syntax language; configurable max file‑size threshold for syntax highlighting
- Global toggle switch for syntax highlighting feature

### Markdown
- Markdown preview (`Ctrl+Shift+P`) rendered in a separate pywebview window
- Preview CSS adapts to light / dark mode; supports tables, task lists and strikethrough syntax
- External links open in system default browser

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
| `Ctrl++` / `Ctrl+-` / `Ctrl+0` | Zoom in / Zoom out / Reset font zoom |
| `Ctrl+W` | Close current tab |
| `Ctrl+Q` | Exit application |
| `F5` | Insert current date‑time stamp |

## Requirements
- Python 3.x
- Windows OS (primary supported platform)
- C++ compiler (`g++`): required to build native core and compile user C/C++ source files
- Optional Python packages:
```bash
pip install mistune pywebview pygments
```
> `pygments` for extended multi‑language syntax highlighting; `mistune` and `pywebview` are required for Markdown preview. Related functions will show prompt if these packages are missing.

## How to Run
1. Clone or download all source files into one single folder
2. Launch the main script:
```bash
python Notepad.py
```
You may pass a file path as command‑line argument to open the target file on startup:
```bash
python Notepad.py example.cpp
```
> The program will automatically attempt to compile the native C++ core library if no pre‑built binary is found.

## Build standalone exe (Windows)
Run `Compile.bat` under Windows with MSVC build environment loaded. It compiles the notepad_core DLL then packages everything into a single executable via PyInstaller.

## Configuration
User preferences are stored at:
`%APPDATA%\Notepad\notepad_config.json`
Saved settings include theme mode, window geometry, font parameters, tab width, g++ executable path, syntax‑highlight toggles, max highlight file size, recent‑files list and other user options.
> **Note**: Do not manually edit this JSON file while the application is running.

## Known Limitations & Notes
- This is a personal learning‑oriented project and **not production‑grade software**. Bugs may exist.
- C++ syntax‑highlight performance may degrade for extremely large source files (>200 KB).
- Extended multi‑language syntax highlighting depends entirely on pygments library.
- Markdown preview relies entirely on third‑party Python libraries.
- Read‑only mode for large files acts as a memory‑safety protection and disables editing.
- Most features degrade gracefully with pure‑Python fallback when the native C++ core cannot be loaded.

## License
