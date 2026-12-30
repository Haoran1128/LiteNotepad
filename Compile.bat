@echo off
setlocal
cd /d "%~dp0"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvarsall.bat" x64
if errorlevel 1 exit /b 1
set "SDKINC=C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0"
set "SDKLIB=C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0"
if exist "%SDKINC%\ucrt" (
  set "INCLUDE=%INCLUDE%;%SDKINC%\ucrt;%SDKINC%\shared;%SDKINC%\um;%SDKINC%\winrt"
  set "LIB=%LIB%;%SDKLIB%\ucrt\x64;%SDKLIB%\um\x64"
)
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo notepad_core.cpp /link ole32.lib oleaut32.lib shell32.lib /OUT:notepad_core.dll
if errorlevel 1 exit /b 1
del /q notepad_core.obj notepad_core.exp notepad_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo "plugins\binary_editor\binary_core.cpp" /link /OUT:"plugins\binary_editor\binary_core.dll"
if errorlevel 1 exit /b 1
del /q binary_core.obj binary_core.exp binary_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo "plugins\markdown_preview\markdown_core.cpp" /link /OUT:"plugins\markdown_preview\markdown_core.dll"
if errorlevel 1 exit /b 1
del /q markdown_core.obj markdown_core.exp markdown_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo "plugins\diff_tools\diff_core.cpp" /link /OUT:"plugins\diff_tools\diff_core.dll"
if errorlevel 1 exit /b 1
del /q diff_core.obj diff_core.exp diff_core.lib 2>nul
call "%~dp0Compress.bat"
if errorlevel 1 exit /b 1
endlocal
exit /b 0