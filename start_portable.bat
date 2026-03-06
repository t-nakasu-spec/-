@echo off
cd /d %~dp0
echo 【ポータブル版】生産計画負荷可視化アプリを起動しています...

REM 同梱のポータブルPythonを使用して起動
set PYTHON_EXE=%~dp0python_env\python.exe

if not exist "%PYTHON_EXE%" (
    echo.
    echo [ERROR] python_env フォルダが見つかりません。
    echo readme_portable.md の手順に従って Python を配置してください。
    pause
    exit /b
)

"%PYTHON_EXE%" -m streamlit run app.py

if %errorlevel% neq 0 (
    echo.
    echo アプリの起動に失敗しました。
    pause
)
