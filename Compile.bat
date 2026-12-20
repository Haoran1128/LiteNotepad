@echo off
setlocal
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvarsall.bat" x64
if errorlevel 1 exit /b 1
set "SDKINC=C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0"
set "SDKLIB=C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0"
if exist "%SDKINC%\ucrt" (
  set "INCLUDE=%INCLUDE%;%SDKINC%\ucrt;%SDKINC%\shared;%SDKINC%\um;%SDKINC%\winrt"
  set "LIB=%LIB%;%SDKLIB%\ucrt\x64;%SDKLIB%\um\x64"
)
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo notepad_core.cpp /link ole32.lib oleaut32.lib /OUT:notepad_core.dll
if errorlevel 1 exit /b 1
del /q notepad_core.obj notepad_core.exp notepad_core.lib 2>nul
set "PY=C:\Users\Haoran\AppData\Local\Programs\Python\Python313\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m PyInstaller ^
--onefile ^
--windowed ^
--name="Notepad" ^
--hidden-import="webview" ^
--hidden-import="mistune" ^
--add-data "Icon.ico;." ^
--add-binary "notepad_core.dll;." ^
-i Icon.ico ^
--noconfirm ^
--clean ^
Notepad.py
endlocal