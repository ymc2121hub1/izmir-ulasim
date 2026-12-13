@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo Izmir Ulasim - veri guncelleme basliyor (10 dakika kadar surebilir)...
echo.
where py >nul 2>nul
if %errorlevel%==0 (py -3 guncelle.py %*) else (python guncelle.py %*)
echo.
pause
