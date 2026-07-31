# UNC Supercómputo — Conexión y uso

Guía para usar el cluster **Mendieta** (GPU NVIDIA A30) de UNC Supercómputo (CCAD)
para entrenar PointNet++ en el proyecto de clasificación de especies LiDAR.

---

## Índice

- [Clusters disponibles](#clusters-disponibles)
- [Conexión SSH](#conexión-ssh)
- [Entorno Python](#entorno-python)
- [SLURM 101](#slurm-101)
- [Transferencia de datos](#transferencia-de-datos)
- [Cómo entrenar PointNet++](#cómo-entrenar-pointnet)
- [Monitoreo](#monitoreo)
- [Cómo citar](#cómo-citar)
- [Links útiles](#links-útiles)

---

## Clusters disponibles

| Cluster | Uso recomendado | GPUs | CPU | RAM | Almacenamiento |
|---|---|---|---|---|---|
| **Mendieta** | GPU / ML | 2× NVIDIA A30 (24GB) por nodo | 2× Xeon E5-2680v2 (10C) | 64GB | 400GB SSD |
| Serafín | Propósito general | — | 64C EPYC 7532 | 256GB | 1TB NVMe |
| Eulogia | Solo soft preinstalado | — | Xeon Phi 7210 (64C/256T) | 96GB | 200GB SSD |
| Mulatona | Trabajos chicos | — | 32C Xeon E5-2683 v4 | 128GB | 95GB SSD |
| Boogie | JupyterHub | — | 128C EPYC 7B12 | 512GB | — |

**Para PointNet++**: usar **Mendieta** (único cluster con GPU).

---

## Conexión SSH

```bash
ssh -i ~/.ssh/id_ed25519_ceia eharriet@mendieta.ccad.unc.edu.ar
```

No requiere contraseña — la clave `id_ed25519_ceia` ya está registrada en UNC.

Si querés evitar escribir `-i` cada vez, agregá esto a `~/.ssh/config`:
```
Host mendieta.ccad.unc.edu.ar
    IdentityFile ~/.ssh/id_ed25519_ceia
```

También hay un helper que ya usa la clave correcta:
```bash
./unc/connect.sh              # mendieta (default)
./unc/connect.sh serafin      # otro cluster
./unc/connect.sh mendieta     # explícito
```

---

## Entorno Python

En Mendieta **no** hay un Python con las librerías que necesitamos.
Usamos **Miniconda** para manejar el entorno.

### Setup automático

```bash
# Subí el script a Mendieta y ejecutalo allí
scp unc/setup_env.sh eharriet@mendieta.ccad.unc.edu.ar:~
ssh eharriet@mendieta.ccad.unc.edu.ar
bash setup_env.sh
```

Esto crea el entorno `pointnet` con PyTorch (CUDA 11.8), torch-geometric, laspy, etc.

### Setup manual

```bash
# Instalar Miniconda (si no está)
wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
bash Miniconda3-latest-Linux-x86_64.sh -b -p ~/miniconda3

# Crear entorno
~/miniconda3/bin/conda create -y -n pointnet python=3.11
~/miniconda3/bin/conda activate pointnet

# Dependencias del proyecto (ver unc/requirements-mendieta.txt)
pip install -r ~/ceia-proyecto/unc/requirements-mendieta.txt --extra-index-url https://download.pytorch.org/whl/cu118
```

`requirements-mendieta.txt` incluye PyTorch con CUDA 11.8 (torch cu118 desde el extra index), laspy, numpy, pandas, pyarrow, scikit-learn, xgboost, lightgbm. El PointNet++ de este proyecto usa PyTorch plano — **no** requiere torch-geometric ni torch-cluster.

### Verificar entorno

```bash
bash test_env.sh
```

Debe mostrar:
- GPU detectada (nvidia-smi)
- PyTorch con CUDA disponible
- laspy, numpy, pandas importables

---

## SLURM 101

SLURM es el scheduler del cluster. Comandos básicos:

| Comando | Qué hace |
|---|---|
| `sbatch script.slurm` | Encola un trabajo |
| `squeue --me` | Muestra tus trabajos |
| `scancel JOBID` | Cancela un trabajo |
| `sinfo` | Estado de los nodos |
| `sacct -X -S now-4weeks` | Historial del último mes |

### Particiones (colas)

| Partición | Tiempo máx | Prioridad | Uso |
|---|---|---|---|
| `short` | 1 hora | 20000 (alta) | Pruebas rápidas |
| `multi` | 2 días | normal | Entrenamiento de verdad |

### Template SLURM para Mendieta (GPU)

```bash
#!/bin/bash
#SBATCH --job-name=pointnet_h7
#SBATCH --partition=multi
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=1-00:00:00
#SBATCH --mail-type=ALL
#SBATCH --mail-user=eharriet@fi.uba.ar

. /etc/profile
eval "$(~/miniconda3/bin/conda shell.bash hook)"
conda activate pointnet

cd ~/ceia-proyecto/forest_lidar_pipeline

python steps/09_pointnet/train.py ...
```

---

## Transferencia de datos

Los datos necesarios en Mendieta (~63MB):

- `data/04_features/tree_clouds_labeled/` — nubes de puntos por árbol
- `data/06_reporting/fold_assignments.csv` — asignación de folds
- `data/06_reporting/labeled_features.parquet` — features + fold_id
- `steps/09_pointnet/` — código PointNet++

### Usando el script

```bash
# Vista previa (no transfiere)
./unc/transfer_data.sh dry-run

# Transferencia real
./unc/transfer_data.sh
```

### Manualmente

```bash
# Datos
rsync -avz --progress forest_lidar_pipeline/data/04_features/tree_clouds_labeled/ \
    eharriet@mendieta.ccad.unc.edu.ar:~/ceia-proyecto/forest_lidar_pipeline/data/04_features/tree_clouds_labeled/

rsync -avz forest_lidar_pipeline/data/06_reporting/fold_assignments.csv \
    forest_lidar_pipeline/data/06_reporting/labeled_features.parquet \
    eharriet@mendieta.ccad.unc.edu.ar:~/ceia-proyecto/forest_lidar_pipeline/data/06_reporting/

# Código
rsync -avz forest_lidar_pipeline/steps/09_pointnet/ \
    eharriet@mendieta.ccad.unc.edu.ar:~/ceia-proyecto/forest_lidar_pipeline/steps/09_pointnet/
```

---

## Cómo entrenar PointNet++

El flujo recomendado usa los scripts de deploy automatizados:

```bash
# 1. Entrenar baselines y correr stages con placeholder en local (CPU)
cd forest_lidar_pipeline
uv run dvc repro train_baselines predict_species organize_results

# 2. Deploy a Mendieta: sincroniza código+datos, envía el job, espera y baja resultados
cd unc
./deploy_pointnet.sh --watch

# 3. Integrar resultados reales y completar el pipeline (organize_results, export_predictions)
./integrate_pointnet.sh results_YYYYMMDD_HHMMSS/
```

Si Mendieta está caída o el job se interrumpe, reintentar con:

```bash
./retry_fetch_and_integrate.sh
```

### Manual

1. **Conectarse** a Mendieta: `ssh eharriet@mendieta.ccad.unc.edu.ar`
2. **Setup entorno** (una sola vez): `bash setup_env.sh` o `pip install -r ~/ceia-proyecto/unc/requirements-mendieta.txt`
3. **Transferir datos** (cada vez que cambien): desde local `./unc/transfer_data.sh`
4. **Encolar trabajo**: `sbatch unc/train_pointnet.slurm`
5. **Monitorear**: `squeue --me`, revisar `slurm-JOBID.out`
6. **Bajar resultados**: `scp -r eharriet@mendieta.ccad.unc.edu.ar:~/ceia-proyecto/forest_lidar_pipeline/data/06_reporting/pointnet_results/ data/06_reporting/`

### Placeholder local (CPU)

El pipeline corre completo en CPU: con `train.gpu_available: false` en `params.yaml`, el stage `train_pointnet` genera un `metrics.json` placeholder (`mean_macro_f1=0.0`) y `dvc repro` continúa. El flag se pasa como `--gpu-available false` al `train.py`.

---

## Monitoreo

```bash
# Trabajos activos
squeue --me

# Consumo de recursos del mes
sreport cluster AccountUtilizationByUser -t hours users=$USER start=2026-01-01

# Info detallada de un job
scontrol show job JOBID

# Dashboard web
https://stats.ccad.unc.edu.ar/
```

---

## Cómo citar

Obligatorio para publicaciones. Incluir en toda comunicación:

**Español:**
> Este trabajo utilizó recursos computacionales de UNC Supercómputo (CCAD) de la Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), que forman parte del Sistema Nacional de Computación de Alto Desempeño (SNCAD) de la República Argentina.

**English:**
> This work used computational resources from UNC Supercómputo (CCAD) - Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), which are part of SNCAD, República Argentina.

---

## Links útiles

- Wiki: https://wiki.ccad.unc.edu.ar/
- Dashboard: https://stats.ccad.unc.edu.ar/
- Zulip (chat): https://ccadunc.zulipchat.com/ (solicitar invitación a soporte@ccad.unc.edu.ar)
- Estado del servicio: https://stats.uptimerobot.com/eLhTV5CMni
- Soporte: soporte@ccad.unc.edu.ar
- Coordinación académica IA FIUBA: coordinacion.academica.ia.lse@fi.uba.ar (Federico G. Zacchigna)
- Consultas técnicas CCAD: nwolovick@unc.edu.ar (Nicolás Wolovick)
