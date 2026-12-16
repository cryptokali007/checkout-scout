@echo off
setlocal
if "%~1"=="" goto usage
set "mode=--repo"
if /I "%~x1"==".zip" if not exist "%~1\." set "mode=--zip"
where py.exe >nul 2>&1
if errorlevel 1 goto python
py -3 -I "%~dp0checkout_scout.py" %mode% "%~f1"
goto finish
:python
python -I "%~dp0checkout_scout.py" %mode% "%~f1"
:finish
set "result=%errorlevel%"
if not defined CI pause
exit /b %result%
:usage
echo Drop a Git repository folder or a release ZIP onto Check.cmd.
echo Requires Python 3.10 or later. Repository checks also require Git.
if not defined CI pause
exit /b 2
