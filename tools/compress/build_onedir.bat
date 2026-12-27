@echo off
setlocal
set "ROOT=%~1"
set "BUILD=%~2"
set "PY=%~3"
set "TOOLS=%~dp0"
if "%TOOLS:~-1%"=="\" set "TOOLS=%TOOLS:~0,-1%"

if not exist "%ROOT%\Notepad.py" (
  echo [compress] Notepad.py was not found in "%ROOT%".
  exit /b 1
)

set "OVERLAY=%BUILD%\overlay"
mkdir "%OVERLAY%\webview" 2>nul

"%PY%" -B -c "import webview, os; print(os.path.dirname(webview.__file__))" > "%BUILD%\webview_dir.txt" 2>nul
if errorlevel 1 (
  echo [compress] pywebview is not installed for "%PY%".
  exit /b 1
)
set /p "WV_DIR=" < "%BUILD%\webview_dir.txt"
if not defined WV_DIR (
  echo [compress] Cannot locate the installed pywebview package.
  exit /b 1
)

xcopy "%WV_DIR%" "%OVERLAY%\webview\" /E /I /Q /Y >nul
if errorlevel 1 (
  echo [compress] Failed to prepare the webview overlay.
  exit /b 1
)
copy /Y "%TOOLS%\patches\webview_http.py" "%OVERLAY%\webview\http.py" >nul
if errorlevel 1 (
  echo [compress] Failed to copy the patched webview http.py.
  exit /b 1
)

mkdir "%BUILD%\pyi" 2>nul
cd /d "%ROOT%"
"%PY%" -B -m PyInstaller ^
--onedir ^
--windowed ^
--name="Notepad" ^
--paths "%OVERLAY%" ^
--hidden-import="webview" ^
--add-data "%ROOT%\Icon.ico;." ^
--add-binary "%ROOT%\notepad_core.dll;." ^
-i "%ROOT%\Icon.ico" ^
--optimize=2 ^
--exclude-module=setuptools ^
--exclude-module=packaging ^
--exclude-module=pydoc ^
--exclude-module=pydoc_data ^
--exclude-module=_pyrepl ^
--exclude-module=unittest ^
--exclude-module=xmlrpc ^
--exclude-module=asyncio ^
--exclude-module=statistics ^
--exclude-module=argparse ^
--exclude-module=doctest ^
--exclude-module=difflib ^
--exclude-module=tarfile ^
--exclude-module=concurrent ^
--exclude-module=xml ^
--exclude-module=ssl ^
--exclude-module=_ssl ^
--exclude-module=_hashlib ^
--exclude-module=urllib.request ^
--exclude-module=urllib.error ^
--exclude-module=urllib.response ^
--exclude-module=http.cookiejar ^
--exclude-module=webview.platforms.cocoa ^
--exclude-module=webview.platforms.qt ^
--exclude-module=webview.platforms.gtk ^
--exclude-module=webview.platforms.android ^
--workpath "%BUILD%\pyi" ^
--distpath "%BUILD%\dist" ^
--specpath "%BUILD%\pyi" ^
--noconfirm ^
--clean ^
Notepad.py
if errorlevel 1 exit /b 1
endlocal
exit /b 0