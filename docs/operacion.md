
# Operación

> La carpeta de trabajo es `forest_lidar_pipeline/`. El comando `uv run dvc repro` es idempotente y muestra `Everything up to date` cuando no hay cambios.

## Uso diario con DVC

```bash
cd forest_lidar_pipeline
uv run dvc status          # qué falta (tune siempre always_changed)
uv run dvc dag --dot | dot -Tpng > dag.png
uv run dvc repro           # todo 43 stages
uv run dvc repro -f generate_consolidated_report  # fuerza 1 stage
uv run dvc repro train_baselines predict_species organize_results export_predictions
```

**`params.yaml` → `dvc repro` auto** `train.spatial_join.max_distance_m 7.0` `train.taxonomy.level grupo|especie`.

## Cómputo con placa gráfica en Mendieta

```bash
# local CPU (train.gpu_available: false → placeholder pointnet_results)
uv run dvc repro train_baselines predict_species

# GPU Mendieta
cd unc
./deploy_pointnet.sh --watch          # sync code+data → SLURM train_pointnet.slurm → wait → download results_*/
./integrate_pointnet.sh results_20260728_120000/  # cp pointnet_results/ + dvc commit + dvc repro downstream
./retry_fetch_and_integrate.sh        # resilient si Mendieta cae
```

`unc/train_pointnet.slurm` `short <1h` `tune_pointnet.slurm 50 trials` `setup_env.sh` `requirements-mendieta.txt`.

## Tests

```bash
uv run pytest -m "not slow"           # rápido
uv run pytest tests/08_model/test_train_model.py -q  # 43 passed
uv run pytest --cov=steps --cov-report=html
```

## Troubleshooting

| Síntoma | Causa | Fix |
|---|---|---|
| `always_changed tune` | `dvc.yaml tune: always_changed true` feature | normal, no bug |
| `tiling_report.json deleted` | `dvc.lock` roto | `uv run dvc checkout tiling` |
| `comparison.json best 0.723 stale` | `organize_results` vs `consolidated_report 0.705` | `uv run python steps/08_model/compare_models.py` |
| `CUDA not found` | `train.gpu_available false` | `params.yaml true` + `unc/deploy_pointnet.sh` |
| `.DS_Store` `__pycache__` | macOS | `find . -name .DS_Store -delete` `gitignored` |
| `non-fast-forward push` | `rebase` `feat/shap-grupo-reportes 9916a77` | `git pull --rebase` o `push --force-with-lease` |

## Mantenimiento del repositorio

* Cambiar `config/taxonomy.yaml` en `grupo` y ejecutar `uv run dvc repro train_baselines`.
* Cambiar `max_distance_m` de 7 a 10 y ejecutar `uv run dvc repro spatial_join spatial_split train_baselines`.
* Para la wiki, ver la guía rápida con `./serve_docs.sh` o GitHub Pages.
* Usar ramas por historia de usuario con prefijos `feat/`, `fix/`, `docs/` y `chore/` y mensajes con *Conventional Commits*.
* Las carpetas `data/` y `lab/` no se tocan; se conservan por historial. La ruta canónica es `forest_lidar_pipeline/data/`.
