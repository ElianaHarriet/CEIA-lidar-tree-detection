@echo off
setlocal EnableExtensions
title Correr el pipeline LiDAR (Windows)

set "RAIZ=%~dp0"
set "MAMBA_ROOT=%USERPROFILE%\micromamba"
set "ENV_DIR=%MAMBA_ROOT%\envs\forest"

rem --- modo -----------------------------------------------------------
set "MODO=%~1"
if "%MODO%"=="" set "MODO=sin-entrenar"

rem --- entorno que usan todos los modos -------------------------------
rem PATH: Library\bin para pdal.exe, .local\bin para uv.
rem UV_PROJECT_ENVIRONMENT: que uv use el entorno conda, no un .venv propio.
rem UV_NO_SYNC: que uv NO re-sincronice librerias en cada invocacion (si lo
rem hace intenta instalar pdal desde PyPI y la corrida muere).
set "PATH=%ENV_DIR%\Library\bin;%USERPROFILE%\.local\bin;%PATH%"
set "UV_PROJECT_ENVIRONMENT=%ENV_DIR%"
set "UV_NO_SYNC=1"

pushd "%RAIZ%forest_lidar_pipeline"

if /i "%MODO%"=="setup" goto setup
if /i "%MODO%"=="estado" goto estado
if /i "%MODO%"=="verificar" goto verificar
if /i "%MODO%"=="dvc" goto dvc
if /i "%MODO%"=="completo" goto completo
if /i "%MODO%"=="sin-entrenar" goto sinentrenar
if /i "%MODO%"=="ayuda" goto ayuda
if /i "%MODO%"=="-h" goto ayuda
if /i "%MODO%"=="--help" goto ayuda

echo Modo desconocido: %MODO%
echo.
set "RC=1"
goto ayuda_rc

rem ============================================================
rem  correr.cmd   /   correr.cmd sin-entrenar
rem ============================================================
:sinentrenar
call :chequear_entorno
if errorlevel 1 goto pausa_error

echo.
echo Recalculando el pipeline SIN re-entrenar los modelos.
echo Usa los modelos que ya estan en el repositorio.
echo Tarda entre 30 y 90 minutos. Si se corta, corre el mismo comando otra vez.
echo.

rem La lista de etapas se arma desde dvc.yaml: se saltean las que entrenan
rem (train_*, param_sweep, evaluate_train_all_*, evaluate_holdout_* — estas
rem ultimas re-entrenan modelos tabulares y PointNet para evaluar el holdout)
rem y las congeladas de GPU.
rem Se escribe en una sola linea porque "set /p" solo lee la primera.
"%ENV_DIR%\python.exe" -c "import os,yaml;ex={'train_model','train_baselines','train_baselines_especie','param_sweep','train_pointnet','train_pointnet_especie'};st=yaml.safe_load(open('dvc.yaml',encoding='utf-8'))['stages'];n=[k for k in st if k not in ex and not k.startswith(('evaluate_train_all','evaluate_holdout'))];open(os.path.join(os.environ['TEMP'],'etapas_sin_entrenar.txt'),'w',encoding='utf-8').write(' '.join(n));print(str(len(n))+' etapas sin entrenar')"
if errorlevel 1 (
  echo No pude leer dvc.yaml. Mira el error de arriba.
  set "RC=1"
  goto pausa_error
)
set "ETAPAS="
set /p ETAPAS=<"%TEMP%\etapas_sin_entrenar.txt"
del "%TEMP%\etapas_sin_entrenar.txt" >nul 2>nul
if "%ETAPAS%"=="" (
  echo No pude armar la lista de etapas. Revisa el mensaje de arriba.
  set "RC=1"
  goto pausa_error
)

uv run --no-sync dvc repro --single-item %ETAPAS%
set "RC=%errorlevel%"
goto fin

rem ============================================================
rem  correr.cmd completo
rem ============================================================
:completo
call :chequear_entorno
if errorlevel 1 goto pausa_error

echo.
echo Corriendo el pipeline COMPLETO: ademas del calculo, re-entrena los
echo modelos tabulares con tus datos. Es la corrida que reproduce los
echo resultados originales, y tarda mas que la normal.
echo.
uv run --no-sync dvc repro
set "RC=%errorlevel%"
goto fin

rem ============================================================
rem  correr.cmd estado
rem ============================================================
:estado
echo.
echo ============ ESTADO DE LA MAQUINA ============
echo.
echo Entorno
if exist "%ENV_DIR%\python.exe" (echo   [OK]     entorno forest) else (echo   [FALTA]  entorno forest - corre setup.cmd)
where uv >nul 2>nul
if errorlevel 1 (echo   [FALTA]  uv - corre setup.cmd) else (echo   [OK]     uv)
if exist "%ENV_DIR%\Library\bin\pdal.exe" (echo   [OK]     pdal) else (echo   [FALTA]  pdal - corre setup.cmd)

echo.
echo Datos
set "FOUND="
for /f "delims=" %%f in ('dir /b "data\01_raw\*.las" 2^>nul') do if not defined FOUND set "FOUND=%%f"
if not defined FOUND for /f "delims=" %%f in ('dir /b "data\01_raw\*.laz" 2^>nul') do if not defined FOUND set "FOUND=%%f"
if defined FOUND (
  for %%f in ("data\01_raw\%FOUND%") do echo   [OK]     vuelo LiDAR  %%~nxf  %%~zf bytes
) else (
  echo   [FALTA]  vuelo LiDAR - pedilo a la institucion
)
if exist "data\06_reporting\pointnet_results\metrics.json" (echo   [OK]     modelos PointNet++) else (echo   [FALTA]  modelos PointNet++ - corre git pull)
if exist "data\06_reporting\baseline_results_grupo\summary.json" (echo   [OK]     modelos baselines) else (echo   [FALTA]  modelos baselines - corre git pull)

echo.
echo Pipeline
if exist "%ENV_DIR%\python.exe" (
  uv run --no-sync dvc status 2>nul
) else (
  echo   -- falta el entorno para preguntarle a DVC
)

echo.
echo Salidas  (en forest_lidar_pipeline\data\06_reporting)
if exist "data\06_reporting\trees.gpkg" (for %%f in ("data\06_reporting\trees.gpkg") do echo   [OK]     trees.gpkg  %%~tf) else (echo   [ --]     trees.gpkg - falta: corre correr.cmd)
if exist "data\06_reporting\species_predictions\predictions.csv" (echo   [OK]     species_predictions\predictions.csv) else (echo   [ --]     species_predictions - falta: corre correr.cmd)
if exist "data\06_reporting\pointnet_predictions" (echo   [OK]     pointnet_predictions) else (echo   [ --]     pointnet_predictions - falta: corre correr.cmd)
if exist "data\06_reporting\consolidated_report" (echo   [OK]     consolidated_report) else (echo   [ --]     consolidated_report - falta: corre correr.cmd)
echo.
set "RC=0"
goto fin

rem ============================================================
rem  correr.cmd verificar
rem ============================================================
:verificar
call :chequear_entorno
if errorlevel 1 goto pausa_error
uv run --no-sync python "%RAIZ%herramientas\scripts\verificar_reproducibilidad.py"
set "RC=%errorlevel%"
goto fin

rem ============================================================
rem  correr.cmd dvc <comando>     (p. ej. correr.cmd dvc status)
rem ============================================================
:dvc
call :chequear_entorno
if errorlevel 1 goto pausa_error
shift
uv run --no-sync dvc %1 %2 %3 %4 %5 %6 %7 %8
set "RC=%errorlevel%"
goto fin

rem ============================================================
rem  correr.cmd setup   (para correr despues de un git pull)
rem ============================================================
:setup
popd
call "%RAIZ%setup.cmd" nopause
exit /b %errorlevel%

rem ============================================================
rem  ayuda
rem ============================================================
:ayuda_rc
:ayuda
echo.
echo Uso:  correr.cmd  [modo]
echo.
echo   correr.cmd               Recalcula el pipeline usando los modelos ya
echo                             entrenados. Es la corrida normal.
echo   correr.cmd sin-entrenar  Igual que el anterior, dicho explicitamente.
echo   correr.cmd completo      Ademas re-entrena los modelos. Tarda mas.
echo   correr.cmd estado        Que hay: entorno, datos, pipeline y salidas.
echo   correr.cmd verificar     Compara tus resultados con la referencia.
echo   correr.cmd setup         Re-sincroniza el entorno (despues de git pull).
echo   correr.cmd dvc COMANDO   Pasa un comando a DVC. Ej: correr.cmd dvc status
echo.
if "%RC%"=="" set "RC=0"
goto fin

rem ============================================================
rem  subrutinas
rem ============================================================
:chequear_entorno
if exist "%ENV_DIR%\python.exe" exit /b 0
echo.
echo Falta el entorno "forest". Corre setup.cmd una vez primero.
echo.
exit /b 1

:fin
popd
if not "%RC%"=="0" (
  echo.
  echo El proceso termino con errores. Codigo de salida: %RC%
  echo Presiona una tecla para cerrar...
  pause >nul
)
exit /b %RC%

:pausa_error
if "%RC%"=="" set "RC=1"
popd
echo Presiona una tecla para cerrar...
pause >nul
exit /b %RC%
