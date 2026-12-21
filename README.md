# LiteNotepad
> A lightweight modern text & C/C++ editor powered by Python‑Tkinter and native C++ acceleration
## Overview
LiteNotepad is a fast and feature‑rich replacement for Windows Notepad. The graphical user interface is implemented in Python with Tkinter. CPU‑intensive tasks such as syntax highlighting, regex search‑and‑replace, text transformation, file encoding detection, Markdown‑to‑HTML rendering, diff view construction and editing commands are offloaded to a compiled C++ shared library.
The native C++ core library (`notepad_core.dll` on Windows / `libnotepad_core.so` on Linux) is **required**. If it is missing or fails to load, LiteNotepad shows an error at startup and exits; there are no pure‑Python fallback implementations of core features.
Typical use‑cases include general plain‑text editing, quick C/C++ source code development, in‑editor compile‑and‑run workflow, Markdown document writing and preview, batch text processing, macro automation for repeated editing work.
User settings are persisted in `%APPDATA%\Notepad\notepad_config.json`.

**Target Platform**: Windows (primary target). Partial cross‑platform code exists but has not been fully tested.
## Tech Stack
- **GUI**: Python 3 + Tkinter, custom flat‑style widgets, high‑DPI aware rendering
- **Native Backend**: C++17, compiled from `notepad_core.cpp` into `notepad_core.dll` (Windows) / `libnotepad_core.so` (Linux); the compiled library is required at runtime
- **Optional Dependencies**:
  - `pywebview`: Standalone window renderer for Markdown preview
  - `g++`: Required only for compiling user‑written C/C++ code

Project file list:
- `Notepad.py`: Main application entry point and full GUI implementation
- `notepad_core.cpp`: Source code of high‑performance C++ backend (lexer, file io, diff + diff view model, Markdown renderer, macro engine, multi‑cursor editing engine, text utilities)
- `notepad_core.py`: Python ctypes wrapper for the C++ shared library
- `Icon.ico`: Application icon resource

## Key Features
### General Editor
- Automatic dark / light theme following Windows system settings; manual theme toggle available
- High‑DPI scaling support with modern flat UI components
- Multi‑window editing (`Ctrl+Shift+N` to spawn a new editor instance)
- Detach tab to a new window: double‑click a tab (or use `File → Open Tab in New Window`) to move that document (text, cursor, scroll position, modified state, encoding and forced language) into a fresh editor window; the new window opens with only that tab
- Tab bar plus button: a `+` control is drawn immediately after the last tab in each editor pane (left and right split panes); clicking it creates and selects a new tab in that pane, and it follows tab additions/removals, renames, theme changes and window resizes
- Synchronized scrolling (`View → Synchronized Scrolling`, enabled by default): split editors stay aligned by top visible line while scrolling either pane; horizontal position is synchronized when word wrap is off, and the setting is saved to the configuration file. The menu option is greyed out while the window is not in split‑editor mode
- Function List (`View → Function List` or `Ctrl+Shift+L`): a side panel on the right lists every class / struct / enum / interface / function / method in the current file as an indented outline. Symbols are scanned by the native C++ core (`np_scan_symbols`) across C/C++, Python, JavaScript/TypeScript, Java, C#, Kotlin, Swift, Rust, PHP, Go, Ruby, Lua and Shell; clicking an entry (or pressing Enter) jumps to its definition line and expands enclosing folds when needed. The outline refreshes automatically after edits, has a close button, and its visibility and draggable width are saved to the configuration file. While dragging the panel divider the editor panes and Function List are covered with blank overlays (the same anti‑flicker placeholders used by the compile output and diff splitters). Switching to a language without Function List support automatically closes the panel and switching back to a supported language restores it unless it was closed manually. The menu option is greyed out for languages that have no Function List support (such as plain text, JSON, Markdown, CSS, SQL, HTML and configuration files)
- Scroll past end of file (VS Code style): the last display line gets virtual bottom spacing with a spacing‑only tag, so the document can keep scrolling until the last line reaches the vertical middle of the editor. No real blank lines are inserted into the buffer (the file content, line count, searches, syntax analysis and saves are unchanged), the blank area never shows line numbers, and the spacing recalculates on window resize, zoom/font change, wrap toggle and edits while keeping full lines aligned at the bottom scroll limit
- Split editor (`View → Split Editor` or `Ctrl+Alt+S`): splits the editor area left/right into two independent tab panes; the current tab is cloned into the right pane so the same file (or different tabs) can be viewed side by side. Both panes have their own tab strip, active‑pane highlighting and independent scroll/cursor state; clicking or focusing a pane makes it active. The vertical divider uses the same splitter style as the Output panel and diff window and paints both panes blank while dragging to avoid repaint artifacts; double‑click the divider to reset the 50/50 split. Disabling split mode closes the right pane and merges its tabs back into the left pane, and closing the last tab of the right pane collapses the split automatically
- Word‑wrap toggle, font zoom‑in / zoom‑out / reset zoom (10 % steps, from 10 % up to 1000 %, with no hidden 50 % / 130 % cap); zoom computes font sizes independently of the old 6–72 pt clamp so zooming out below 50 % and zooming in past 130 % both keep changing the editor font; current zoom percentage is shown in the View menu, the status bar (`Zoom: 100%` / `Zoom: 120%`) and can be reset with `Ctrl+0`
- Font settings dialog (`View → Font...`): lists all installed system fonts with live search and preview, lets you pick the font family and size, and saves `font_family` / `font_size` to the configuration file
- Multi‑cursor editing: add extra cursors with `Ctrl+Alt+Up` / `Ctrl+Alt+Down` (or `Ctrl+Click` / `Alt+Click` in the editor), select the next occurrence with `Ctrl+D`, and clear extra cursors with `Esc` or a normal click. All multi‑cursor logic — cursor normalization/deduplication, UTF‑8 offset and line/column conversion, movement (arrows, `Home`/`End`, `Page Up`/`Page Down`, `Shift` selection, `Ctrl` word navigation), typing, auto‑pairing, `Backspace` / `Delete`, `Enter` auto‑indent, `Tab` / `Shift+Tab`, paste, copy, cut, next-occurrence search and the final cursor positions — runs in the native C++ core (`np_mc_exec`); Python only handles Tk events, marks/tags, overlay drawing and undo grouping. Single‑cursor auto‑pair, paired `Backspace`, `Tab`, `Shift+Tab`, `Indent` / `Outdent`, and C++ auto‑indent `Enter` also go through the same native engine. Extra selections are highlighted and extra carets are drawn as themed overlays that align exactly with Tk's caret `bbox` (padding/border ignored, so scrolling, zoom, theme changes and word wrap never shift them). The status bar shows `Cursors: N` while extra cursors are active, and the same actions are available from the Edit menu and the right‑click menu
- Line bookmarks: right‑click the line‑number gutter to add or remove a bookmark on that line. Bookmarked lines are highlighted across the full editor width with a theme‑aware background and a matching gutter marker, follow the line through edits, and stay highlighted when the cursor moves elsewhere. The `Ctrl+G` Go dialog has both a `Line number` field and a `Bookmark highlight # (1 - N)` field to jump directly to the Nth bookmarked highlight (numbered from top to bottom), and `F2` / `Shift+F2` jump to the next / previous bookmark
- Line‑number gutter, modified‑line markers, current‑line highlighting (`View → Highlight Current Line`): the current line is shaded across the full editor width as a single row (including empty lines and the last line of a file without a trailing newline), not just behind the text on that line
- Matching bracket highlight: the native C++ core scans the document for the `() [] {}` pair matching the cursor, and Tkinter highlights both brackets with a theme‑aware tag
- Input suggestions (autocomplete): powered by the native C++ core (per‑language keywords/builtins plus identifiers collected from the current document). A larger suggestion popup appears at the caret; `Tab` or `Enter` accepts, `↑`/`↓` selects, `Esc` closes, mouse click accepts. The popup uses a fixed 12pt font size and does not resize when the editor font size, Font dialog or zoom level changes (it still follows theme changes and the chosen font family). `View → Autocomplete` toggles the feature on/off (saved to the configuration file)
- Language‑aware menu states: `View → Syntax Highlighting`, `Function List` and `Autocomplete` (as well as `Auto Indent`) are greyed out for files whose language does not support that feature (for example plain‑text or unknown extensions); selecting a forced language from `Change Language...` updates these states according to the chosen language
- Visualize whitespace characters (spaces, tabs, newlines)
- Highlight all occurrences of the currently selected token: supports identifiers, tokens containing symbols (`#include`, `foo.bar`, `>=`) and Unicode/CJK text; quoted word boundaries are applied only at ASCII/word edges so CJK substrings match directly, while the selected occurrence keeps the normal selection colour and other matches use the theme highlight colour (files over 200 k characters skip this highlight for performance)
- Status bar displays: line & column position, total character count, selection length, file encoding, current zoom percentage, line‑ending format and current syntax language
- Large‑file protection: files larger than 2 MB open in read‑only mode to avoid excessive memory usage; unlock‑editing option is provided. Large files are loaded in chunks; the chunk timer is cancelled and insertion is skipped safely if the tab or window is closed while loading is still in progress. Unlocking editing updates the tab’s read‑only flag (and syncs other tabs/split clones showing the same file), so the view stays editable after theme checks, tab changes or pane switches
- Encoding support: UTF‑8 / UTF‑8‑BOM, System ANSI, UTF‑16; automatic encoding detection when opening files
- Convert line endings between CRLF (Windows) and LF (Unix)
- Find‑and‑replace dialog supporting regular expressions and case‑sensitive matching; searching, single replace and replace‑all all run in the native C++ engine (literal search uses a fast case‑insensitive scan, regex uses an optimized compiled pattern, debounced live match list). Regex replacements support capture references (`$1`, `\1`, `$&`) and case‑conversion escapes (`\U` upper‑case until `\E`, `\L` lower‑case until `\E`, `\u` upper‑case next character, `\l` lower‑case next character, `\E` ends the current case region), for example `\U$1` or `prefix \u$2`. Live match computation runs on a background thread with a generation counter (stale results are discarded; Enter/Find Next flushes pending work synchronously), has no 8 MB text size cap, and uses the native C++ search engine exclusively (no Python `re` fallback for matching), while trimming live highlight tags on very large documents but keeping all matches navigable; the match counter also shows the current position (for example `2 of 10 matches`) after Find Next / Find Previous, and the `Go to #` input box below Replace lets you jump directly to a specific match number (press Enter or use the `Go to #` button; out-of-range input is validated)
- Find in Files (`Ctrl+Shift+F`, `Edit → Find in Files...`): native C++ directory walker with optional subfolders and file‑type filter (`*.cpp;*.h;*.py`, `*.*` for all text files), Match case / Regex options, background thread with match/file/scan counts and timing, double‑click or Enter opens the file in a tab and jumps to the exact line/column with the match selected; individual files up to 64 MB are scanned (files above that limit are skipped)
- Go‑to‑line (`Ctrl+G`)
- Full undo / redo history, auto bracket pairing, auto‑indent and line operations (move line up/down, duplicate line, delete line, indent/outdent) run in the native C++ core
- Feature‑rich right‑click context menu for line‑wise operations
- File diff compare tool (`Tools → Compare Two Files...`): shows original file line numbers in a gutter on both sides (blank for lines that exist only in the other file), uses a dark‑theme‑matching custom vertical splitter, and supports ghost‑free dragging (panes are painted blank while dragging and restored on release). No 20‑million‑cell product limit: the native diff trims common prefix/suffix, anchors on unique lines (patience diff), uses Hirschberg LCS for small gaps, bounded Myers for medium gaps, and a coarse block replacement as a last resort so every comparison returns a valid result; files are read through the core’s encoding detection (UTF‑8/ANSI/UTF‑16), and the side‑by‑side layout, line maps, changed‑line highlight ranges and diff statistics are produced by the native `np_diff_view` function; Python only inserts the prepared text and applies the returned tags. The toolbar displays live statistics after every comparison: added lines, deleted lines, modified lines, number of changed regions (changes), line counts of both files, and a similarity percentage (unchanged lines weighted over both files' total lines). There is no Python `difflib` fallback; if the native comparison fails, the dialog reports an error and leaves the result panes empty
- Code folding: fold/unfold code blocks from gutter; supports brace‑based folding for C/C++, Python indent‑based folding; can be switched on/off from `View → Code Folding` (turning it off expands all folds, removes the fold marks and folds away the fold column so only line numbers remain with no divider line)
- Folding edit safety: typing, pasting, cutting, undo/redo, selection deletion, line moves, bulk replacements (comment, sort, line numbers, replace‑all, find‑in‑files jump) all reveal or clear affected folds before changing text, so hidden lines can never be silently modified, deleted or left elided by accident
- HTML export (`Ctrl+Shift+E`): styled HTML body is generated by the native C++ highlighter/exporter
- Session restore: on exit LiteNotepad serializes every open tab (file path, cursor position, scroll position, modified flag, forced language, encoding / line ending; unsaved or untitled buffers also keep their text) as JSON in the configuration file, and restores all tabs automatically on the next launch, including the split‑pane layout, the active pane and the divider position
- External file change detection: LiteNotepad periodically checks the timestamp, size and file identity of every saved file open in any tab or split pane. If another program modifies a file on disk, a `File Changed` dialog asks whether to reload it (`Yes` / `No`); reloading refreshes all open views of that file, clears modified markers, preserves a valid cursor/scroll position and warns first if the tab has unsaved local edits. Choosing `No` keeps the current editor contents without prompting again until the next external change; files deleted and recreated externally are detected when they reappear. Checks are deferred while the main window is minimized or hidden, and the dialog is sized from its content so the message and buttons always render after the window is restored
- Save All (`File → Save All` or `Ctrl+Alt+Shift+S`): saves every modified named tab across all panes without switching the active tab; untitled modified tabs open the normal Save As flow (canceling stops the remaining saves and restores the previous active tab), and saving updates the external‑change baseline so the editor's own writes never trigger a reload prompt
- Macro recording & playback: record keyboard editing operations, save/load macro JSON files, repeat macro execution N‑times, macro operation compression
- Custom JSON theme import, customize syntax colors, UI background and foreground colors
- 40 ready‑to‑import theme files in the `Themes` folder, covering dark and light palettes (Catppuccin variants, VS Code Dark+/Light+, Monokai, Material, Ayu, Everforest, Kanagawa, Rose Pine, Night Owl/Light Owl, Cobalt2, SynthWave 84, Shades of Purple, Zenburn, Tomorrow, Iceberg, Horizon, Nord, Dracula, Gruvbox, Solarized, Tokyo Night, GitHub Light)

### C / C++ Programming Support
- C++ syntax highlighting (powered by native C++ core, falls back to pure‑Python regex logic)
- One‑click compile (`Ctrl+B`); path to `g++` executable is configurable
- Compile output panel is resizable: drag the slim divider above the Output panel (same splitter style as the diff window); while dragging, the editor and panel are covered with a blank placeholder to avoid repaint artifacts, and content is restored on release. The chosen panel height is saved to the config file. Switching to a file that does not support C/C++ compilation (or an untitled tab) automatically closes the Output panel, and switching back to a C/C++ tab restores it unless it was closed manually; the Compile/Run menu options stay greyed out for unsupported files
- One‑click run compiled binary (`Ctrl+R`), launches an independent console window
- Toggle C‑style line comments (`Ctrl+/`)
- Toggle C‑style block comments (`Ctrl+Shift+/`, `Edit → Comment/Uncomment Block`, also in the context menu): wraps the selected block (or current line when nothing is selected) in `/* … */` via the native `np_toggle_block_comment` core function; if the selection is already wrapped, the delimiters are removed. Indentation/outer whitespace is preserved and the selection stays on the toggled block so the shortcut can be pressed again to undo; the syntax highlighter is refreshed for the whole edited block immediately after toggling (same for line comments) so highlighting never goes blank or stale
- Text utilities: sort selected lines ascending / descending (case‑sensitive or case‑insensitive), remove duplicate lines
- Smart auto‑indent for C‑style curly braces `{ }`
- Preprocessor conditional fold & highlight for `#if / #ifdef / #else / #endif`

### Multi‑Language Syntax Highlighting
- Powered by the built‑in native C++ lexer (no external Python highlighting library required)
- Supports C/C++, Python, Java/C#/Kotlin/Scala/Groovy, JavaScript/TypeScript, Go (full keyword, built‑in type/function sets and multi‑line raw strings), Rust, Swift, PHP, Ruby, Perl, Lua, R, SQL, Shell, Batch/PowerShell, HTML/XML, CSS, JSON, YAML, TOML, INI/Config (`.ini`, `.cfg`, `.conf`, `.properties`, `.editorconfig`…), Markdown, Diff, Dockerfile, Makefile, CMake, Terraform/HCL (including heredoc strings), Verilog/SystemVerilog (based literals, `` `directives ``, `$system` tasks) and VHDL
- Dedicated TOML / INI highlighters plus type/section tags (`lang_type`, `lang_section`) for richer coloring across all themes
- Incremental line‑based syntax parsing: `np_syntax_highlight_partial` can cap how many line boundaries it scans, and editing re‑lexes only a small adaptive window around the changed line (16 lines initially, growing only when needed). The new end‑of‑line lexer state is compared with the cached state; once it converges, the remaining file keeps its existing syntax tags, line states and fold map, and only the affected window is cleared and re‑tagged. This makes typing in large files fast while still propagating multi‑line constructs such as block comments, raw/multi‑line strings and Python indentation folds correctly
- Fold calculation (`np_compute_folds`), whitespace scanning (`np_scan_whitespace`) and same‑word highlight validation/matching (`np_word_highlight`, sharing the boundary logic with `np_find_word`) run in the native C++ core, so the Python UI only applies the returned ranges
- Split editor view settings stay in sync across both panes in real time: whitespace, current‑line highlight, same‑word highlight, line numbers, modified markers, syntax highlighting, code folding, wrap, theme and font changes refresh every visible pane immediately, and newly created split panes inherit the current settings
- Allow manually override syntax language; configurable max file‑size threshold for syntax highlighting
- Global toggle switch for syntax highlighting feature

### Markdown
- Markdown preview (`Ctrl+Shift+P`) rendered in a separate pywebview window
- Markdown‑to‑HTML conversion is implemented natively in the C++ core (`np_markdown_to_html`), covering ATX/setext headings, paragraphs, emphasis/strong/strikethrough, inline and fenced/indented code, blockquotes, nested ordered/unordered lists, task lists, tables with column alignment, links/images and reference links, autolinks, horizontal rules, raw HTML pass‑through and HTML escaping — no third‑party Markdown parser is required
- Preview CSS adapts to light / dark mode; supports tables, task lists and strikethrough syntax
- The preview window’s native title bar follows LiteNotepad’s current theme instead of the Windows system theme: the worker process receives the editor theme payload, applies dark/light caption attributes through `DwmSetWindowAttribute` before the form is shown and again once it is visible (with a solid Win11 caption colour and matching caption text, plus fallback window lookup by PID/title), and forces an immediate non-client repaint with `WM_NCACTIVATE` so Windows 10 updates the caption without waiting for a resize
- External links always open in the system default external browser (`http`, `https`, `mailto`; every anchor click, middle click and `window.open` is intercepted and forwarded, and pywebview's `OPEN_EXTERNAL_LINKS_IN_BROWSER` is enabled)

### Menu & Keyboard Shortcuts
> All shortcuts are bound on the editor widget itself (ahead of Tk's default `Text` class bindings) and always consume the key event. Tk's legacy Emacs class bindings that collided with Windows shortcuts (`Ctrl+O` inserts a newline, `Ctrl+H` deletes a character, `Ctrl+T` transposes characters, `Ctrl+K` kills to end of line, `Ctrl+D` deletes forward, `Ctrl+I` inserts a tab) are disabled, so pressing a shortcut never modifies the document.

| Shortcut | Action |
|---|---|
| `Ctrl+N` | New file |
| `Ctrl+Shift+N` | New editor window |
| `Ctrl+Alt+S` | Toggle split editor |
| `Ctrl+Shift+L` | Toggle Function List panel |
| Double‑click tab | Open that tab in a new window |
| `Ctrl+O` | Open file |
| `Ctrl+S` | Save |
| `Ctrl+Alt+Shift+S` | Save All modified tabs |
| `Ctrl+Shift+S` | Save As |
| `Ctrl+F` / `Ctrl+H` | Find / Replace |
| `Ctrl+Shift+F` | Find in Files (folder search) |
| `Ctrl+G` | Go to line |
| `F2` / `Shift+F2` | Go to next / previous bookmark |
| `Ctrl+B` | Compile C/C++ source |
| `Ctrl+R` | Run compiled program |
| `Ctrl+/` | Toggle C++ line comment |
| `Ctrl+Shift+/` | Toggle C/C++ block comment (`/* */`) |
| `Ctrl+Alt+Up` / `Ctrl+Alt+Down` | Add cursor above / below |
| `Ctrl+D` | Select word / add next occurrence |
| `Ctrl+Click` / `Alt+Click` | Add a cursor at the clicked position |
| `Esc` | Clear extra cursors (when no suggestion popup is open) |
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
- Native core library: `notepad_core.dll` / `libnotepad_core.so` must exist next to the app (prebuilt copy or built from `notepad_core.cpp`)
- C++ compiler (`g++`): required only for compiling user C/C++ source files
- Optional Python packages:
```bash
pip install pywebview
```
> `pywebview` provides the Markdown preview window. Markdown parsing and HTML rendering are built into the native C++ core, and syntax highlighting uses the native C++ lexer, so `mistune` and `pygments` are not required.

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
> The native core library is mandatory. Build it from `notepad_core.cpp` and keep `notepad_core.dll` (or `libnotepad_core.so`) next to `Notepad.py`; the application exits with an error if the library cannot be loaded.

## Build standalone exe (Windows)
Run `Compile.bat` under Windows with MSVC build environment loaded. It compiles the notepad_core DLL then packages everything into a single executable via PyInstaller.

## Configuration
User preferences are stored at:
`%APPDATA%\Notepad\notepad_config.json`
Saved settings include theme mode, window geometry, font parameters, tab width, g++ executable path, syntax‑highlight toggles, max highlight file size, synchronized scrolling, Function List visibility and width, autocomplete toggle, recent‑files list, custom theme path and the saved editing session (open tabs, cursor / scroll positions, modified flags, unsaved buffer contents).
> **Note**: Do not manually edit this JSON file while the application is running.

## Known Limitations & Notes
- This is a personal learning‑oriented project and **not production‑grade software**. Bugs may exist.
- Initial full syntax highlighting (or very large edits that change lexer state through the end of the file) can still be slow for extremely large source files (>200 KB); normal edits are handled incrementally.
- Syntax highlighting is handled by the native C++ lexer; no external Python highlighting library is required.
- Markdown HTML rendering is handled by the native C++ core (no third‑party Python Markdown parser); only the preview window shell uses `pywebview`.
- Read‑only mode for large files acts as a memory‑safety protection and disables editing.
- The native C++ core is mandatory. If the core library is missing or fails to load, LiteNotepad shows an error and exits; no pure‑Python fallback implementations are provided (including the removed `difflib` diff fallback and Python regex search fallback).
- Very large diff hunks with more than ~2,000 edits and no unique anchor lines fall back to a coarse whole‑block replacement (still a valid diff, just less granular in that hunk).
- Code folding only supports brace‑style and Python indent‑based folding. Complex nested mixed‑language fold scenarios may have minor defects.

## License
