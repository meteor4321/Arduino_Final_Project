@echo off
setlocal
set "scrcpy_exe=%~dp0scrcpy.exe"

if not exist "%scrcpy_exe%" (
    set "scrcpy_exe="
    for /f "delims=" %%I in ('where.exe $PATH:scrcpy.exe 2^>nul') do if not defined scrcpy_exe set "scrcpy_exe=%%I"
)

if not defined scrcpy_exe if exist "C:\scrcpy-win64-v4.1\scrcpy.exe" set "scrcpy_exe=C:\scrcpy-win64-v4.1\scrcpy.exe"

if not defined scrcpy_exe (
    echo scrcpy.exe was not found. Put this script in the scrcpy folder or add that folder to PATH.
    pause
    exit /b 1
)

"%scrcpy_exe%" --no-video --no-control --audio-dup --audio-codec=raw --audio-buffer=20
set "scrcpy_exit=%errorlevel%"
if not "%scrcpy_exit%"=="0" pause
exit /b %scrcpy_exit%
