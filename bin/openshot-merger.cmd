@echo off
rem Add this folder to PATH, then run: openshot-merger ...
set "ROOT=%~dp0.."
where python >nul 2>nul
if %errorlevel%==0 (
  python "%ROOT%\merger.py" %*
  exit /b %errorlevel%
)
py -3 "%ROOT%\merger.py" %*
exit /b %errorlevel%
