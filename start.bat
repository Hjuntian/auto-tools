@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    py -3.12 -m venv .venv
    if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -c "import PySide6, boto3, openpyxl, pydantic, httpx, PIL" >nul 2>&1
if errorlevel 1 (
    .venv\Scripts\python.exe -m pip install -e ".[dev]"
    if errorlevel 1 goto fail
)
.venv\Scripts\python.exe -m app.main
if errorlevel 1 goto fail
exit /b 0
:fail
echo 启动失败，请检查 Python 3.12、网络连接与依赖安装信息。
pause
exit /b 1
