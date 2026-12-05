@echo off
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 install.py --uninstall
  goto done
)
python install.py --uninstall
:done
pause
