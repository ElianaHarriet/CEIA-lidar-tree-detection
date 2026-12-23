# Operación

> Esta página describe cómo operar el pipeline en el día a día. Cubre la ejecución con DVC, el uso de cómputo con placa gráfica en Mendieta y la resolución de incidencias frecuentes. La carpeta de trabajo es `forest_lidar_pipeline/`.

## Objetivo y alcance

El objetivo de esta guía es permitir que cualquier integrante del equipo ejecute, verifique y mantenga el flujo completo sin depender del equipo original. Presenta los comandos habituales, los requisitos de configuración y los procedimientos de recuperación ante incidencias.

El alcance comprende el pipeline definido en `dvc.yaml` con 57 etapas, desde la ingestión hasta la exportación de predicciones, junto con los scripts de despliegue en el clúster Mendieta y las pruebas automatizadas. Quedan fuera del alcance la adquisición de nuevos vuelos y la recolección de etiquetas en campo, que se gestionan según la planificación en `gestion_de_proyectos/`.

El comando `uv run dvc repro` es idempotente y responde con el mensaje `Everything up to date` cuando no hay cambios pendientes.

Después de una corrida, el comando de verificación compara los resultados contra los valores de referencia del proyecto y avisa si alguna métrica se sale de la tolerancia:

```bash
uv run python herramientas/scripts/verificar_reproducibilidad.py
```

Las referencias y sus tolerancias viven en `herramientas/referencia_metricas.json`, versionado en el repositorio. El comando sale con código 1 si hay diferencias, para que pueda usarse como control. Las diferencias esperables y qué revisar cuando aparecen están en la propia salida.

### Etapas congeladas

Tres etapas están `frozen: true`, y por qué:

| Etapa | Por qué |
|---|---|
| `train_pointnet` y `train_pointnet_especie` | El modelo 3D se entrena con placa gráfica en el clúster Mendieta. Una corrida local sin GPU no puede reproducirlo, y si se re-ejecutara el resultado real se perdería y quedaría un marcador de posición. Los resultados vigentes son los de la corrida con GPU, integrados con `unc/integrate_pointnet.sh`, y ya vienen en el repositorio al clonar: no hace falta traerlos con `dvc pull` |
| `param_sweep` | Etapa manual, para recalibrar umbrales de HU5. Sus salidas no se versionan |

Las etapas de ajuste de hiperparámetros (`tune_baselines`) **ya no son etapas del pipeline**: son la herramienta `make tune`, que propone valores para la tabla `train.baselines` de `params.yaml` y se copian a mano.

## Uso diario con DVC

```bash
cd forest_lidar_pipeline
uv run dvc status          # verifica que falta por ejecutar
uv run dvc dag --dot | dot -Tpng > dag.png  # visualiza el grafo de dependencias (requiere Graphviz: dot)
uv run dvc repro           # ejecuta el flujo completo con 57 etapas
uv run dvc repro -f generate_consolidated_report  # fuerza la ejecución de una etapa
uv run dvc repro train_baselines predict_species organize_results export_predictions  # subconjunto habitual
```

La configuración en `params.yaml` se propaga de forma automática al ejecutar `dvc repro`. Los parámetros relevantes son `train.spatial_join.max_distance_m` con valor 7,0 y `train.taxonomy.level` con valores grupo o especie.

## Cómputo con placa gráfica en Mendieta

El entrenamiento de PointNet++ requiere placa gráfica. Los resultados vigentes en `pointnet_results/` son reales: provienen de la corrida GPU en Mendieta e integrados con `unc/integrate_pointnet.sh`. Con `train.gpu_available` en falso, `dvc repro` corre completo en CPU local y la etapa `train_pointnet` **conserva los resultados reales existentes**: el script detecta el `metrics.json` vigente y lo devuelve sin tocarlo. Solo si no hay ningún resultado previo escribe un marcador de posición (`macro_f1: 0.0`, sin checkpoint).

```bash
# CPU local con train.gpu_available en falso: respeta los resultados reales ya presentes en pointnet_results
uv run dvc repro train_baselines predict_species

# GPU en Mendieta
cd unc
./deploy_pointnet.sh --watch          # sincroniza código y datos, envía el trabajo SLURM train_pointnet.slurm, espera y descarga en results_*/
./integrate_pointnet.sh results_20260728_120000/  # copia a pointnet_results, ejecuta dvc commit y repro de etapas posteriores
./retry_fetch_and_integrate.sh        # reintento resiliente si Mendieta no responde
```

Los archivos asociados son `unc/train_pointnet.slurm` para ejecución corta de menos de una hora, `tune_pointnet.slurm` para 50 ensayos con Optuna, `setup_env.sh` y `requirements-mendieta.txt`.

Artefacto canónico: `data/06_reporting/pointnet_results/` (métricas 0,567, con candado DVC vigente y `dvc status` limpio). `results_from_mendieta/` es archivo crudo de GPU, no canónico. Re-ejecutar `train_pointnet` en CPU es inocuo con `train.gpu_available: false` (las métricas reales se conservan), pero no aporta nada: para re-entrenar hay que ir a Mendieta con `unc/deploy_pointnet.sh`.

Directorios de archivo (experimentos no cableados a DVC, citados solo como referencia): `*_finetuned*`, `*_tuned_grupo`, `pointnet_tuning_*`, `feature_selection*`, `tuning_results_grupo`. Los canónicos son `baseline_results_grupo/`, `baseline_results_especie/`, `tuning_results/`, `tuning_results_especie/`, `pointnet_results/` y `pointnet_results_especie/`.

## Pruebas

```bash
uv run pytest -m "not slow"           # ejecución rápida
uv run pytest tests/08_model/test_train_model.py -q  # 43 pruebas superadas
uv run pytest --cov=steps --cov-report=html  # cobertura
```

## Resolución de incidencias

La siguiente tabla resume incidencias frecuentes y su tratamiento. La columna de causa explica el origen y la columna de solución indica la acción recomendada.

| Síntoma | Causa | Solución |
|---|---|---|
| `dvc status` muestra etapas modificadas después de una corrida | Alguna salida lleva datos que cambian entre corridas (tiempos, fechas) o el código cambió | `uv run dvc status` muestra cuál. Si el cambio es de código, la etapa se re-ejecuta y se estabiliza. Si es de datos, el artefacto tiene que ser una función pura de sus entradas |
| `dvc repro` se frena con `missing data 'source'` | Una etapa congelada tiene salidas que no están en el clon | Ya no debería pasar: las etapas de ajuste salieron del pipeline y su configuración vive en `params.yaml`. Si aparece, es una etapa nueva mal declarada |
| `tiling_report.json` aparece como eliminado | Archivo de bloqueo `dvc.lock` desactualizado tras una interrupción | Ejecutar `uv run dvc checkout tiling` para restaurar el archivo |
| `comparison.json` con valor desactualizado distinto de 0,705 | El archivo de comparación no se regeneró tras `organize_results`, el valor vigente en `consolidated_report` es 0,705 | Ejecutar `uv run python steps/08_model/compare_models.py` o `uv run dvc repro organize_results` |
| `CUDA requested but not available; falling back to CPU` | No hay GPU en la máquina; `train.device` apunta a `cuda` pero no hay hardware disponible | Dejar `train.gpu_available: false` en `params.yaml` y no entrenar PointNet++ en local. Para entrenar, desplegar en Mendieta con `unc/deploy_pointnet.sh` |
| `ImportError: dlopen(...libpdalpython...): Library not loaded: .../libx265...dylib` | La cadena de librerías nativas de PDAL se rompió al actualizar Homebrew. El wheel de `pdal` enlaza contra el PDAL del sistema, y `libheif` quedó apuntando a una versión de `libx265` que ya no existe | `brew reinstall libheif` (reinstala PDAL y GDAL también). Después `uv run dvc repro` sigue donde se cortó |
| `FileNotFoundError: fold_*_best.pt` en `predict_pointnet*` o `evaluate_*_pointnet_*` en CPU | Con `train.gpu_available: false` y sin resultado previo, `train_pointnet` deja un marcador de posición (`metrics.json` con `mean_macro_f1: 0.0`, sin checkpoint); las etapas PointNet posteriores exigen el `.pt` real | Limitación por diseño: entrenar en GPU (Mendieta, `unc/deploy_pointnet.sh`) o reutilizar los artefactos existentes sin re-ejecutar esas etapas |
| Cobertura neta por tesela superior a 100 % en `site_summary` | `generate_site_summary` lee `segmented_tiles/` previo a deduplicación, de modo que copas de borde cuentan doble; no afecta la clasificación (features usan `segmented_tiles_dedup/`) | Limitación conocida documentada; no requiere acción salvo revalidación de HU4 si se unifica la fuente |
| Archivos `.DS_Store` o `__pycache__` | Archivos generados por macOS o Python | Eliminar con `find . -name .DS_Store -delete`, ya ignorados por `.gitignore` |
| `non-fast-forward` al publicar | Rama desactualizada respecto del remoto tras un rebase en `feat/shap-grupo-reportes` | Ejecutar `git pull --rebase` o `git push --force-with-lease` |

## Mantenimiento del repositorio

* Para modificar `config/taxonomy.yaml` en el nivel grupo y regenerar resultados, ejecutar `uv run dvc repro train_baselines`.
* Para cambiar `max_distance_m` de 7,0 a 10,0 y regenerar el vínculo espacial, ejecutar `uv run dvc repro spatial_join spatial_split train_baselines`.

## Nuevos datos con el mismo pipeline

La identidad del sitio la dan los datos; el pipeline se reusa por configuración, sin código nuevo:

* **Nuevas etiquetas** (ej. 20 árboles más): actualizar `data/02_external/Arboles/` y `Copa/`, luego `uv run dvc repro spatial_join spatial_split train_baselines train_baselines_especie predict_species` para re-vincular, re-partir y reentrenar.
* **Sitio nuevo** (ej. otro INTA): reemplazar el LAS en `data/01_raw/` y las etiquetas en `data/02_external/`, ajustar `ingest.crs_target` si la faja POSGAR difiere, reescribir `config/taxonomy.yaml` con las especies locales, recalibrar `train.spatial_join.max_distance_m` con barrido 5–15 m y correr `uv run dvc repro` completo con nueva spatial cross-validation.
* Para previsualizar la wiki en local, ejecutar `./serve_docs.sh` o consultar la guía en GitHub Pages.
* Utilizar ramas por historia de usuario con prefijos `feat/`, `fix/`, `docs/` y `chore/` y mensajes con el formato Conventional Commits.
* Las carpetas `data/` y `lab/` en la raíz se conservan por historial y no se modifican. La ruta canónica de datos es `forest_lidar_pipeline/data/`.
