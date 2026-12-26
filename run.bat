@echo off
cd /d "%~dp0"
if not exist src\companion\__main__.py (echo Project files are missing. Extract the whole zip first. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe py -m venv .venv || goto fail
.venv\Scripts\python -m pip install -e ".[dev]" || goto fail
.venv\Scripts\python -m pytest || goto fail
.venv\Scripts\python -m companion || goto fail
exit /b 0
:fail
echo Something failed. Copy the first error above.
pause
