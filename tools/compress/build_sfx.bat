@echo off
setlocal
set "WORK=%~1"
set "OUTEXE=%~2"
set "TOOLS=%~dp0"
if "%TOOLS:~-1%"=="\" set "TOOLS=%TOOLS:~0,-1%"

if not exist "%WORK%\payload.7z" (
  echo [compress] payload.7z was not found in "%WORK%".
  exit /b 1
)

where cl.exe >nul 2>nul
if errorlevel 1 (
  call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvarsall.bat" x64
  if errorlevel 1 exit /b 1
)
set "SDKINC=C:\Program Files (x86)\Windows Kits\10\Include\10.0.26100.0"
set "SDKLIB=C:\Program Files (x86)\Windows Kits\10\Lib\10.0.26100.0"
if exist "%SDKINC%\ucrt" (
  set "INCLUDE=%INCLUDE%;%SDKINC%\ucrt;%SDKINC%\shared;%SDKINC%\um;%SDKINC%\winrt"
  set "LIB=%LIB%;%SDKLIB%\ucrt\x64;%SDKLIB%\um\x64"
)

set "SDK=%TOOLS%\sdk"
set "SRC=%TOOLS%\sfx"
cd /d "%WORK%"
if not exist "obj" mkdir "obj"
if exist "%OUTEXE%" del /q "%OUTEXE%"
if exist "payload.res" del /q "payload.res"

set "CSRC=7zDec.c 7zArcIn.c 7zAlloc.c 7zBuf.c 7zCrc.c 7zCrcOpt.c 7zStream.c Bcj2.c Bra.c Bra86.c BraIA64.c Delta.c LzmaDec.c Lzma2Dec.c CpuArch.c"
for %%F in (%CSRC%) do (
  cl.exe /nologo /O2 /TC /D_CRT_SECURE_NO_WARNINGS /I "%SDK%" /Fo"obj\%%~nF.obj" /c "%SDK%\%%F"
  if errorlevel 1 exit /b 1
)
cl.exe /nologo /O2 /EHsc /std:c++17 /utf-8 /MT /D_CRT_SECURE_NO_WARNINGS /I "%SDK%" /Fo"obj\sfx_launcher.obj" /c "%SRC%\sfx_launcher.cpp"
if errorlevel 1 exit /b 1
rc.exe /nologo /fo payload.res payload.rc
if errorlevel 1 exit /b 1
link.exe /nologo /SUBSYSTEM:WINDOWS /OUT:"%OUTEXE%" obj\*.obj payload.res kernel32.lib user32.lib shell32.lib
if errorlevel 1 exit /b 1
endlocal
exit /b 0