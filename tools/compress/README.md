# Compression build helpers

These files are used by `Compress.bat` at the project root to turn the trimmed
PyInstaller `--onedir` output into the single-file compressed `dist\Notepad.exe`.

## Layout

- `build_onedir.bat` - runs PyInstaller in trimmed `--onedir` mode, using the
  patched `pywebview` HTTP module so `ssl` can stay excluded.
- `build_sfx.bat` - compiles the C++ LZMA SFX launcher and attaches the packed
  payload as a Windows resource.
- `patches\webview_http.py` - `pywebview\http.py` with the `ssl` import moved
  into `SSLWSGIRefServer.run()` so the preview feature still works without
  bundling OpenSSL.
- `sfx\sfx_launcher.cpp` - self-extracting launcher; it unpacks the payload to a
  temporary folder, copies the outer `plugins\` folder next to the inner
  `Notepad.exe`, launches it, waits, and cleans up.
- `sfx\payload.rc` - resource script embedding `payload.7z` and `Icon.ico`.
- `sdk\` - selected public-domain LZMA SDK 25.01 decoder sources used by the
  SFX launcher (see `sdk\LZMA-SDK.txt`).

## Flow (driven by `Compress.bat`)

1. Build a trimmed PyInstaller onedir app into `%TEMP%\LiteNotepadCompress`.
2. Remove unused files (`ucrtbase.dll`, `Python.Runtime.xml`, Android jar,
   x86 WebView2 interop DLL) and bundled `__pycache__`.
   **Keep all three `_internal\webview\lib\runtimes\win-{arm64,x64,x86}`
   folders**: `pywebview` checks every platform folder at startup even on x64
   and raises `FileNotFoundError` if one is missing (which breaks Markdown
   preview).
3. Sync `plugins\` into `dist\plugins\`.
4. Pack `Notepad.exe` + `_internal` into `payload.7z` with 7-Zip
   (`LZMA2` + `BCJ2`).
5. Compile the SFX launcher with MSVC and write `dist\Notepad.exe`.

## Requirements

- Windows x64, Visual Studio 2026 C++ build tools and Windows SDK 10.0.26100.0
- Python 3.13 with PyInstaller, pywebview, pythonnet
- 7-Zip installed in `Program Files` / `Program Files (x86)`, or `7z.exe` on `PATH`

Run `Compress.bat` directly to repackage Python/plugin changes using the
existing `notepad_core.dll`; run `Compile.bat` to rebuild `notepad_core.dll`
first and then invoke the same compression flow.