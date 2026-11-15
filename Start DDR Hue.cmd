@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto venv
if exist ".python\python.exe" goto local
where py.exe >nul 2>nul
if errorlevel 1 goto path
py.exe -3 -m ddr_hue %*
goto done
:venv
".venv\Scripts\python.exe" -m ddr_hue %*
goto done
:local
".python\python.exe" -m ddr_hue %*
goto done
:path
python.exe -m ddr_hue %*
:done
set "DDR_EXIT=%errorlevel%"
if not "%DDR_EXIT%"=="0" if "%~1"=="" pause
exit /b %DDR_EXIT%
