@echo off
cd /d %~dp0
echo 生産計画負荷可視化アプリを起動しています...

REM 仮想環境がある場合は有効化
if exist .venv\Scripts\activate (
    call .venv\Scripts\activate
)

REM アプリを起動
python -m streamlit run app.py

if %errorlevel% neq 0 (
    echo.
    echo アプリの起動に失敗しました。
    echo Pythonや必要なパッケージ（streamlit, pandas等）がインストールされているか確認してください。
    pause
)
