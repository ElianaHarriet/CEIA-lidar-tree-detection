@echo off
setlocal EnableExtensions
title Setup - pipeline LiDAR (Windows)

echo.
echo ============================================================
echo   Setup del pipeline de deteccion de arboles con LiDAR
echo ============================================================
echo.
echo   Deja esta computadora lista para correr el pipeline.
echo   Se puede correr todas las veces que haga falta: no reinstala
echo   lo que ya esta instalado.
echo.

set "RAIZ=%~dp0"
set "MAMBA_ROOT=%USERPROFILE%\micromamba"
set "ENV_DIR=%MAMBA_ROOT%\envs\forest"
set "UV_BIN=%USERPROFILE%\.local\bin"

rem --- 1/6  git -------------------------------------------------------
where git >nul 2>nul
if errorlevel 1 (
  echo   [FALTA]  git no esta instalado.
  echo.
  echo           Bajalo desde https://git-scm.com/download/win
  echo           Instalalo con los valores por defecto, abri una ventana
  echo           nueva del Symbolo del sistema y corre setup.cmd otra vez.
  echo.
  set "RC=1"
  goto pausa_fallo
)
for /f "delims=" %%v in ('git --version') do echo   [OK]     %%v

rem --- 2/6  uv -------------------------------------------------------
where uv >nul 2>nul
if not errorlevel 1 goto uv_instalado
echo   [--]     uv no esta. Lo instalo...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
:uv_instalado
set "PATH=%UV_BIN%;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo   [FALTA]  no se pudo instalar uv. Bajalo a mano desde
  echo           https://docs.astral.sh/uv/getting-started/installation/
  echo           y corre setup.cmd otra vez.
  echo.
  set "RC=1"
  goto pausa_fallo
)
for /f "delims=" %%v in ('uv --version') do echo   [OK]     %%v

rem --- 3/6  micromamba + entorno forest ------------------------------
set "MAMBA_EXE=%MAMBA_ROOT%\micromamba.exe"
if not exist "%MAMBA_EXE%" (
  echo   [--]     micromamba no esta. Lo instalo en %MAMBA_ROOT% ...
  if not exist "%MAMBA_ROOT%" mkdir "%MAMBA_ROOT%"
  rem El .exe directo: el tar.bz2 de micro.mamba.pm necesita bzip2 y en
  rem Windows muchas veces no esta, y el setup fallaba aca.
  curl -L -o "%MAMBA_EXE%" https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-win-64.exe
)
if not exist "%MAMBA_EXE%" (
  echo   [FALTA]  no se pudo instalar micromamba. Corre setup.cmd otra vez.
  echo.
  set "RC=1"
  goto pausa_fallo
)
rem Verifica que no haya bajado una pagina de error en vez del exe.
"%MAMBA_EXE%" --version >nul 2>nul
if errorlevel 1 (
  del "%MAMBA_EXE%" >nul 2>nul
  echo   [FALTA]  micromamba no responde. Corre setup.cmd otra vez.
  echo.
  set "RC=1"
  goto pausa_fallo
)
echo   [OK]     micromamba

if not exist "%ENV_DIR%\python.exe" (
  echo   [--]     Creando el entorno "forest": Python 3.11 + PDAL (tarda unos minutos)
  "%MAMBA_EXE%" create -y -r "%MAMBA_ROOT%" -n forest -c conda-forge python=3.11 python-pdal
  if errorlevel 1 (
    echo   [FALTA]  fallo la creacion del entorno. Mira el error de arriba.
    echo.
    set "RC=1"
    goto pausa_fallo
  )
)
if exist "%ENV_DIR%\python.exe" echo   [OK]     entorno forest

rem --- 4/6  librerias del proyecto -----------------------------------
set "PATH=%ENV_DIR%\Library\bin;%UV_BIN%;%PATH%"
set "UV_PROJECT_ENVIRONMENT=%ENV_DIR%"
pushd "%RAIZ%forest_lidar_pipeline"
echo   [--]     Bajando las librerias del proyecto. Tarda unos minutos.
uv sync --inexact --all-groups --no-install-package pdal
set "SYNC_RC=%errorlevel%"
popd
if not "%SYNC_RC%"=="0" (
  echo   [FALTA]  uv sync fallo. Mira el error de arriba.
  echo.
  set "RC=1"
  goto pausa_fallo
)
echo   [OK]     librerias del proyecto

rem --- 5/6  verificar PDAL --------------------------------------------
pdal --version >nul 2>nul
if errorlevel 1 (
  echo   [FALTA]  pdal.exe no responde en %ENV_DIR%\Library\bin
  echo.
  set "RC=1"
  goto pausa_fallo
)
for /f "delims=" %%v in ('pdal --version') do echo   [OK]     %%v
"%ENV_DIR%\python.exe" -c "import pdal" >nul 2>nul
if errorlevel 1 (
  echo   [FALTA]  python no puede importar pdal. Mira el error de arriba.
  echo.
  set "RC=1"
  goto pausa_fallo
)
echo   [OK]     python importa pdal

rem --- 6/6  datos -----------------------------------------------------
set "RAW=%RAIZ%forest_lidar_pipeline\data\01_raw"
set "FOUND="
for /f "delims=" %%f in ('dir /b "%RAW%\*.las" 2^>nul') do if not defined FOUND set "FOUND=%%f"
if not defined FOUND for /f "delims=" %%f in ('dir /b "%RAW%\*.laz" 2^>nul') do if not defined FOUND set "FOUND=%%f"
if defined FOUND (
  for %%f in ("%RAW%\%FOUND%") do echo   [OK]     vuelo LiDAR  %%~nxf  %%~zf bytes
) else (
  echo   [FALTA]  el vuelo LiDAR no esta.
  echo.
  echo           Pedilo a la institucion. Tiene que quedar en:
  echo           %RAW%\
  echo.
)

set "REP=%RAIZ%forest_lidar_pipeline\data\06_reporting"
if exist "%REP%\pointnet_results\metrics.json" (
  echo   [OK]     modelos PointNet++ (estan en el repo)
) else (
  echo   [FALTA]  faltan los modelos PointNet++: corre "git pull" o volve a clonar.
)
if exist "%REP%\baseline_results_grupo\summary.json" (
  echo   [OK]     modelos baselines (estan en el repo)
) else (
  echo   [FALTA]  faltan los modelos baselines: corre "git pull" o volve a clonar.
)

echo.
echo ============================================================
echo   Listo. Siguiente paso:  correr.cmd estado
echo ============================================================
echo.
set "RC=0"
goto fin

:pausa_fallo
if "%RC%"=="" set "RC=1"
echo Presiona una tecla para cerrar...
pause >nul
exit /b %RC%

:fin
if /i "%~1"=="nopause" exit /b 0
echo Presiona una tecla para cerrar...
pause >nul
exit /b 0
