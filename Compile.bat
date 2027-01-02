@echo off
setlocal
cd /d "%~dp0"
call "%~dp0tools\compress\env_msvc.bat"
if errorlevel 1 exit /b 1
cl.exe /LD /EHsc /std:c++17 /utf-8 /O2 /nologo notepad_core.cpp /link ole32.lib oleaut32.lib shell32.lib /OUT:notepad_core.dll
if errorlevel 1 exit /b 1
del /q notepad_core.obj notepad_core.exp notepad_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O1 /Gy /Gw /nologo "plugins\binary_editor\binary_core.cpp" /link /OPT:REF /OPT:ICF /OUT:"plugins\binary_editor\binary_core.dll"
if errorlevel 1 exit /b 1
del /q binary_core.obj binary_core.exp binary_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O1 /Gy /Gw /nologo "plugins\markdown_preview\markdown_core.cpp" /link /OPT:REF /OPT:ICF /OUT:"plugins\markdown_preview\markdown_core.dll"
if errorlevel 1 exit /b 1
del /q markdown_core.obj markdown_core.exp markdown_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O1 /Gy /Gw /nologo "plugins\diff_tools\diff_core.cpp" /link /OPT:REF /OPT:ICF /OUT:"plugins\diff_tools\diff_core.dll"
if errorlevel 1 exit /b 1
del /q diff_core.obj diff_core.exp diff_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O1 /Gy /Gw /nologo "plugins\cpp_build\cpp_build_core.cpp" /link /OPT:REF /OPT:ICF /OUT:"plugins\cpp_build\cpp_build_core.dll"
if errorlevel 1 exit /b 1
del /q cpp_build_core.obj cpp_build_core.exp cpp_build_core.lib 2>nul
cl.exe /LD /EHsc /std:c++17 /utf-8 /O1 /Gy /Gw /nologo "plugins\text_toolbox\text_toolbox_core.cpp" /link /OPT:REF /OPT:ICF bcrypt.lib /OUT:"plugins\text_toolbox\text_toolbox_core.dll"
if errorlevel 1 exit /b 1
del /q text_toolbox_core.obj text_toolbox_core.exp text_toolbox_core.lib 2>nul
call "%~dp0Compress.bat"
if errorlevel 1 exit /b 1
endlocal
exit /b 0