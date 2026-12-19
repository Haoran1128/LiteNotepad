# LiteNotepad
> A lightweight modern text & C/C++ editor powered by Python‑Tkinter and native C++ acceleration
## Overview
LiteNotepad is a fast and feature‑rich replacement for Windows Notepad. The graphical user interface is implemented in Python with Tkinter. CPU‑intensive tasks such as syntax highlighting, regex search‑and‑replace, text transformation and file encoding detection are offloaded to a compiled C++ shared library.
If the pre‑compiled DLL / SO binary is missing, the program will attempt to build it automatically from `notepad_core.cpp` on startup. Most editor features have pure‑Python fallback implementations so the application remains usable even when the native core fails to load.
Typical use‑cases include general plain‑text editing, quick C/C++ source code development, in‑editor compile‑and‑run workflow, Markdown document writing and preview, batch text processing, macro automation for repeated editing work.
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
- `notepad_core.cpp`: Source code of high‑performance C++ backend (lexer, file io, diff, macro engine, text utilities)
- `notepad_core.py`: Python ctypes wrapper for the C++ shared library
- `Icon.ico`: Application icon resource

## Key Features
### General Editor
- Automatic dark / light theme following Windows system settings; manual theme toggle available
- High‑DPI scaling support with modern flat UI components
- Multi‑window editing (`Ctrl+Shift+N` to spawn a new editor instance)
- Word‑wrap toggle, font zoom‑in / zoom‑out / reset zoom (10 % steps); current zoom percentage is shown in the View menu, the status bar (`Zoom: 100%` / `Zoom: 120%`) and can be reset with `Ctrl+0`
- Font settings dialog (`View → Font...`): lists all installed system fonts with live search and preview, lets you pick the font family and size, and saves `font_family` / `font_size` to the configuration file
- Line‑number gutter, modified‑line markers, current‑line highlighting
- Matching bracket highlight: the native C++ core scans the document for the `() [] {}` pair matching the cursor, and Tkinter highlights both brackets with a theme‑aware tag
- Input suggestions (autocomplete): powered by the native C++ core for **all languages** (per‑language keywords/builtins plus identifiers collected from the current document). A larger suggestion popup appears at the caret; `Tab` or `Enter` accepts, `↑`/`↓` selects, `Esc` closes, mouse click accepts
- Visualize whitespace characters (spaces, tabs, newlines)
- Highlight all occurrences of the currently selected word
- Status bar displays: line & column position, total character count, selection length, file encoding, current zoom percentage, line‑ending format and current syntax language
- Large‑file protection: files larger than 2 MB open in read‑only mode to avoid excessive memory usage; unlock‑editing option is provided
- Encoding support: UTF‑8 / UTF‑8‑BOM, System ANSI, UTF‑16; automatic encoding detection when opening files
- Convert line endings between CRLF (Windows) and LF (Unix)
- Find‑and‑replace dialog supporting regular expressions and case‑sensitive matching; searching, single replace and replace‑all all run in the native C++ engine (literal search uses a fast case‑insensitive scan, regex uses an optimized compiled pattern, debounced live match list)
- Find in Files (`Ctrl+Shift+F`, `Edit → Find in Files...`): native C++ directory walker with optional subfolders and file‑type filter (`*.cpp;*.h;*.py`, `*.*` for all text files), Match case / Regex options, background thread with match/file/scan counts and timing, double‑click or Enter opens the file in a tab and jumps to the exact line/column with the match selected
- Go‑to‑line (`Ctrl+G`)
- Full undo / redo history, auto bracket pairing, auto‑indent (indent calculation and line operations — move line up/down, duplicate line, delete line — run in the native C++ core)
- Feature‑rich right‑click context menu for line‑wise operations
- File diff compare tool (`Tools → Compare Two Files...`): shows original file line numbers in a gutter on both sides (blank for lines that exist only in the other file), uses a dark‑theme‑matching custom vertical splitter, and supports ghost‑free dragging (panes are painted blank while dragging and restored on release)
- Code folding: fold/unfold code blocks from gutter; supports brace‑based folding for C/C++, Python indent‑based folding; can be switched on/off from `View → Code Folding` (turning it off expands all folds, removes the fold marks and folds away the fold column so only line numbers remain with no divider line)
- Folding edit safety: typing, pasting, cutting, undo/redo, selection deletion, line moves, bulk replacements (comment, sort, line numbers, replace‑all, find‑in‑files jump) all reveal or clear affected folds before changing text, so hidden lines can never be silently modified, deleted or left elided by accident
- HTML export (`Ctrl+Shift+E`): styled HTML body is generated by the native C++ highlighter/exporter
- Session restore: on exit LiteNotepad serializes every open tab (file path, cursor position, scroll position, modified flag, forced language, encoding / line ending; unsaved or untitled buffers also keep their text) as JSON in the configuration file, and restores all tabs automatically on the next launch
- Macro recording & playback: record keyboard editing operations, save/load macro JSON files, repeat macro execution N‑times, macro operation compression
- Custom JSON theme import, customize syntax colors, UI background and foreground colors

### C / C++ Programming Support
- C++ syntax highlighting (powered by native C++ core, falls back to pure‑Python regex logic)
- One‑click compile (`Ctrl+B`); path to `g++` executable is configurable
- Compile output panel is resizable: drag the slim divider above the Output panel (same splitter style as the diff window); while dragging, the editor and panel are covered with a blank placeholder to avoid repaint artifacts, and content is restored on release. The chosen panel height is saved to the config file
- One‑click run compiled binary (`Ctrl+R`), launches an independent console window
- Toggle C‑style line comments (`Ctrl+/`)
- Text utilities: sort selected lines ascending / descending (case‑sensitive or case‑insensitive), remove duplicate lines
- Smart auto‑indent for C‑style curly braces `{ }`
- Preprocessor conditional fold & highlight for `#if / #ifdef / #else / #endif`

### Multi‑Language Syntax Highlighting
- Powered by built‑in C++ lexer (primary), fallback pygments for extended languages
- Supports C/C++, Python, Java/C#/Kotlin/Scala/Groovy, JavaScript/TypeScript, Go (full keyword, built‑in type/function sets and multi‑line raw strings), Rust, Swift, PHP, Ruby, Perl, Lua, R, SQL, Shell, Batch/PowerShell, HTML/XML, CSS, JSON, YAML, TOML, INI/Config (`.ini`, `.cfg`, `.conf`, `.properties`, `.editorconfig`…), Markdown, Diff, Dockerfile, Makefile, CMake, Terraform/HCL (including heredoc strings), Verilog/SystemVerilog (based literals, `` `directives ``, `$system` tasks) and VHDL
- Dedicated TOML / INI highlighters plus type/section tags (`lang_type`, `lang_section`) for richer coloring across all themes
- Partial incremental syntax parsing: only re‑highlight changed part of document after editing for better performance
- Allow manually override syntax language; configurable max file‑size threshold for syntax highlighting
- Global toggle switch for syntax highlighting feature

### Markdown
- Markdown preview (`Ctrl+Shift+P`) rendered in a separate pywebview window
- Preview CSS adapts to light / dark mode; supports tables, task lists and strikethrough syntax
- External links always open in the system default external browser (`http`, `https`, `mailto`; every anchor click, middle click and `window.open` is intercepted and forwarded, and pywebview's `OPEN_EXTERNAL_LINKS_IN_BROWSER` is enabled)

### Menu & Keyboard Shortcuts
> All shortcuts are bound on the editor widget itself (ahead of Tk's default `Text` class bindings) and always consume the key event. Tk's legacy Emacs class bindings that collided with Windows shortcuts (`Ctrl+O` inserts a newline, `Ctrl+H` deletes a character, `Ctrl+T` transposes characters, `Ctrl+K` kills to end of line, `Ctrl+D` deletes forward, `Ctrl+I` inserts a tab) are disabled, so pressing a shortcut never modifies the document.

| Shortcut | Action |
|---|---|
| `Ctrl+N` | New file |
| `Ctrl+Shift+N` | New editor window |
| `Ctrl+O` | Open file |
| `Ctrl+S` | Save |
| `Ctrl+Shift+S` | Save As |
| `Ctrl+F` / `Ctrl+H` | Find / Replace |
| `Ctrl+Shift+F` | Find in Files (folder search) |
| `Ctrl+G` | Go to line |
| `Ctrl+B` | Compile C/C++ source |
| `Ctrl+R` | Run compiled program |
| `Ctrl+/` | Toggle C++ line comment |
| `Ctrl+Shift+P` | Markdown preview |
| `Ctrl++` / `Ctrl+-` / `Ctrl+0` | Zoom in / Zoom out (10 % steps) / Reset zoom to 100 % |
| `Tab` / `Enter` / `↑` `↓` / `Esc` | Accept / accept / select / close the input suggestion popup |
| `Ctrl+W` | Close current tab |
| `Ctrl+Q` | Exit application |
| `F5` | Insert current date‑time stamp |
| `Ctrl+Shift+R` | Start / Stop macro recording |
| `Ctrl+Shift+M` | Play recorded macro |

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
Saved settings include theme mode, window geometry, font parameters, tab width, g++ executable path, syntax‑highlight toggles, max highlight file size, recent‑files list, custom theme path and the saved editing session (open tabs, cursor / scroll positions, modified flags, unsaved buffer contents).
> **Note**: Do not manually edit this JSON file while the application is running.

## Known Limitations & Notes
- This is a personal learning‑oriented project and **not production‑grade software**. Bugs may exist.
- C++ syntax‑highlight performance may degrade for extremely large source files (>200 KB).
- Extended multi‑language syntax highlighting depends entirely on pygments library.
- Markdown preview relies entirely on third‑party Python libraries.
- Read‑only mode for large files acts as a memory‑safety protection and disables editing.
- Most features degrade gracefully with pure‑Python fallback when the native C++ core cannot be loaded.
- Code folding only supports brace‑style and Python indent‑based folding. Complex nested mixed‑language fold scenarios may have minor defects.

## License
