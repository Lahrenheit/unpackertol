@echo off
rem ============================================================
rem  Crea el .exe de VPK Unpacker Tool con PyInstaller (un solo archivo, sin consola).
rem  Resultado: dist\VPK_Unpacker_Tool_<version>.exe
rem   - La version sale de APP_VERSION en vpk_tool.py (ej. v1.11).
rem   - El icono es el primer .ico de la carpeta icon\ (se usa para el .exe y para la ventana).
rem  Hace falta Python 3.10 a 3.13 con tkinter. PyInstaller se instala solo.
rem ============================================================
setlocal EnableExtensions
cd /d "%~dp0"
title Build - VPK Unpacker Tool

rem --- version: se lee la linea APP_VERSION = "v1.11" de vpk_tool.py
set APPVER=
for /f "tokens=2 delims==" %%v in ('findstr /b /c:"APP_VERSION" vpk_tool.py') do set "APPVER=%%v"
set "APPVER=%APPVER: =%"
set APPVER=%APPVER:"=%
if not defined APPVER (
  echo No pude leer APP_VERSION en vpk_tool.py
  pause
  exit /b 1
)
set "EXENAME=VPK_Unpacker_Tool_%APPVER%"

rem --- icono: el primer .ico de la carpeta icon\
set ICONARG=
set DATAARG=
if exist "icon\*.ico" (
  for %%f in (icon\*.ico) do if not defined ICONARG set ICONARG=--icon "%%f"
  set DATAARG=--add-data "icon;icon"
)
if defined ICONARG (echo Icono: %ICONARG%) else (echo No hay ningun .ico en icon\ - se usa el icono por defecto)

rem --- Python: py -3.13 / 3.12 / 3.11 / 3.10, luego python3 y python (el primero que sea 3.10-3.13 y tenga tkinter)
set PY=
for %%c in ("py -3.13" "py -3.12" "py -3.11" "py -3.10" "python3" "python") do if not defined PY (
  %%~c -c "import sys, tkinter; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul && set PY=%%~c
)
if not defined PY (
  echo No encontre Python 3.10 a 3.13 con tkinter.
  echo Instala Python 3.13 desde python.org ^(marca "Add python.exe to PATH" y deja tcl/tk activado^) y vuelve a ejecutar.
  pause
  exit /b 1
)
echo Usando Python: %PY%
%PY% --version

%PY% -m pip install --upgrade pyinstaller
if errorlevel 1 (
  echo.
  echo Fallo pip: mira el mensaje de arriba.
  pause
  exit /b 1
)

echo.
echo Creando %EXENAME%.exe ...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name "%EXENAME%" %ICONARG% %DATAARG% --hidden-import webbrowser vpk_tool.py
if errorlevel 1 (
  echo.
  echo Fallo PyInstaller: mira el mensaje de arriba.
  pause
  exit /b 1
)

rem --- limpieza de lo temporal
if exist build rmdir /s /q build
if exist "%EXENAME%.spec" del /q "%EXENAME%.spec"

echo.
echo Listo: dist\%EXENAME%.exe
pause
