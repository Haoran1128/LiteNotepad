@echo off
setlocal
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "TOOLS=%ROOT%\tools\compress"
set "PY="
if defined LITENOTEPAD_PYTHON if exist "%LITENOTEPAD_PYTHON%" set "PY=%LITENOTEPAD_PYTHON%"
if not defined PY if exist "%ROOT%\.venv\Scripts\python.exe" set "PY=%ROOT%\.venv\Scripts\python.exe"
if not defined PY if exist "%ROOT%\venv\Scripts\python.exe" set "PY=%ROOT%\venv\Scripts\python.exe"
if not defined PY if exist "%ROOT%\env\Scripts\python.exe" set "PY=%ROOT%\env\Scripts\python.exe"
if not defined PY set "PY=C:\Users\%USERNAME%\AppData\Local\Programs\Python\Python313\python.exe"
if not exist "%PY%" set "PY=python"
echo [compress] Python: %PY%
"%PY%" -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
  echo [compress] PyInstaller was not found for "%PY%".
  echo [compress] Install it with: "%PY%" -m pip install pyinstaller
  exit /b 1
)

set "SEVENZ="
if exist "%ProgramFiles%\7-Zip\7z.exe" set "SEVENZ=%ProgramFiles%\7-Zip\7z.exe"
if not defined SEVENZ if exist "%ProgramFiles(x86)%\7-Zip\7z.exe" set "SEVENZ=%ProgramFiles(x86)%\7-Zip\7z.exe"
if not defined SEVENZ (
  for /f "delims=" %%I in ('where 7z.exe 2^>nul') do if not defined SEVENZ set "SEVENZ=%%I"
)
if not defined SEVENZ (
  echo [compress] 7-Zip was not found. Install 7-Zip or add 7z.exe to PATH.
  exit /b 1
)
if not exist "%ROOT%\notepad_core.dll" (
  echo [compress] notepad_core.dll	 was not found. Run Compile.bat first.
  exit /b 1
)
if not exist "%ROOT%\Notepad.py" (
  echo [compress] Notepad.py was not found.
  exit /b 1
)

set "BUILD=%TEMP%\LiteNotepadCompress"
if exist "%BUILD%" rmdir /s /q "%BUILD%"
if exist "%BUILD%" (
  echo [compress] Cannot remove temporary build directory: "%BUILD%"
  exit /b 1
)
mkdir "%BUILD%"
if errorlevel 1 exit /b 1

echo [compress] Building trimmed PyInstaller onedir...
call "%TOOLS%\build_onedir.bat" "%ROOT%" "%BUILD%" "%PY%"
if errorlevel 1 goto :fail

set "APP=%BUILD%\dist\Notepad"
if not exist "%APP%\Notepad.exe" (
  echo [compress] PyInstaller output was not found.
  goto :fail
)
del /q "%APP%\_internal\ucrtbase.dll" 2>nul
if exist "%APP%\plugins" rmdir /s /q "%APP%\plugins"
for /d /r "%APP%" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D"

if exist "%ROOT%\plugins" (
  if exist "%ROOT%\dist\plugins" rmdir /s /q "%ROOT%\dist\plugins"
  if not exist "%ROOT%\dist\plugins" mkdir "%ROOT%\dist\plugins"
  xcopy "%ROOT%\plugins" "%ROOT%\dist\plugins" /E /I /Y >nul
  if errorlevel 1 (
    echo [compress] Failed to copy plugins to dist.
    goto :fail
  )
  for /d /r "%ROOT%\dist\plugins" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D"
  del /s /q "%ROOT%\dist\plugins\*.cpp" >nul 2>nul
)

echo [compress] Packing payload...
set "PAYLOAD=%BUILD%\payload.7z"
pushd "%APP%"
"%SEVENZ%" a -t7z -mx=9 -m0=lzma2 -md=128m -mfb=64 -ms=on -xr!__pycache__ -xr!*.pyc "%PAYLOAD%" Notepad.exe _internal >nul
if errorlevel 1 (
  popd
  echo [compress] 7-Zip failed to create payload.
  goto :fail
)
popd
if not exist "%PAYLOAD%" (
  echo [compress] payload.7z was not created.
  goto :fail
)

echo [compress] Compiling SFX launcher...
set "SFXWORK=%BUILD%\sfx"
mkdir "%SFXWORK%" 2>nul
copy /Y "%PAYLOAD%" "%SFXWORK%\payload.7z" >nul
copy /Y "%TOOLS%\sfx\payload.rc" "%SFXWORK%\payload.rc" >nul
copy /Y "%ROOT%\Icon.ico" "%SFXWORK%\Icon.ico" >nul
set "OUTEXE=%BUILD%\Notepad_new.exe"
call "%TOOLS%\build_sfx.bat" "%SFXWORK%" "%OUTEXE%"
if errorlevel 1 (
  echo [compress] Failed to compile the SFX launcher.
  goto :fail
)
if not exist "%OUTEXE%" (
  echo [compress] SFX executable was not created.
  goto :fail
)

if not exist "%ROOT%\dist" mkdir "%ROOT%\dist"
copy /Y "%OUTEXE%" "%ROOT%\dist\Notepad.exe" >nul
if errorlevel 1 (
  echo [compress] Failed to copy the final executable to dist.
  goto :fail
)
set "FINAL_SIZE=0"
for %%F in ("%ROOT%\dist\Notepad.exe") do set "FINAL_SIZE=%%~zF"
echo [compress] Done: "%ROOT%\dist\Notepad.exe" (%FINAL_SIZE% bytes)
rmdir /s /q "%BUILD%" 2>nul
endlocal
exit /b 0

:fail
echo [compress] Build failed. Temporary files kept in "%BUILD%".
endlocal
exit /b 1