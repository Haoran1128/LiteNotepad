@echo off
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvarsall.bat" x64
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 notepad_core.cpp /link ole32.lib oleaut32.lib /OUT:notepad_core.dll
pyinstaller ^
--onefile ^
--windowed ^
--name="Notepad" ^
--hidden-import="webview" ^
--hidden-import="mistune" ^
--add-data "Icon.ico;." ^
--add-binary "notepad_core.dll;." ^
-i Icon.ico ^
Notepad.py
