@echo off
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 install.py %*
  goto done
)
where python >nul 2>&1
if not errorlevel 1 (
  python install.py %*
  goto done
)
echo Python 3 nao encontrado. Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
:done
pause
