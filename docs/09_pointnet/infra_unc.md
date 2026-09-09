# Bloque 09: infraestructura UNC Supercómputo para entrenamiento en GPU

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la infraestructura de cómputo usada para entrenar *PointNet++* con GPU y su articulación con el flujo local en CPU. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. El pipeline se ejecuta de punta a punta en CPU, con excepción del entrenamiento de *PointNet++* que requiere GPU y que se delega al clúster Mendieta de UNC Supercómputo.

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para entrenamiento en GPU se usan `torch` en versión 2.9 o superior, `torchaudio` y `torchvision` para tensores y utilidades, `laspy` con `lazrs` para lectura de LAZ por árbol y `optuna` para ajuste. En el clúster el entorno se resuelve vía `uv sync --all-groups` o imagen con Singularity con los mismos requisitos.

## Especificaciones del clúster Mendieta

Mendieta fase dos es el clúster con GPU usado para entrenar *PointNet++* en este proyecto.

### Hardware

| Componente | Especificación |
|---|---|
| chasis | Supermicro 1027GR-TSF con 18 unidades |
| placa madre | X9DRG-HF |
| CPU | dos Intel Xeon E5-2680v2 con diez núcleos Ivy Bridge EP y AVX256 |
| memoria | 64 GiB DDR3 a 1600 MT por segundo |
| GPU | dos NVIDIA A30 con GA100GL, 28 SM Ampere y 24 GiB HBM2 |
| red | Infiniband QDR a 40 Gbps con MT25408A0-FCC-QI |
| almacenamiento local | 400 GB SSD SATA |
| total de GPU | 44 placas A30 |
| potencia pico FP32 | 453,2 TFLOPS |
| potencia pico FP64 | 228,8 TFLOPS |

### Software

* sistema operativo: Rocky Linux 8.8 con Green Obsidian;
* driver NVIDIA en 535.54.03;
* CUDA en 11.6.2 con NVCC 11.6.112;
* NVHPC en 22.3;
* GCC en 11.2.0;
* SLURM en 20.11.9;
* Singularity en 1.2.2;
* Open MPI en 4.1.3;
* Spack en 0.20.

### Particiones de SLURM

| Partición | Tiempo máximo | Prioridad | Descripción |
|---|---|---|---|
| `short` | una hora | 20000 | pruebas rápidas con alta prioridad |
| `multi` | dos días | normal | entrenamiento completo |

### Solicitud de recursos GPU en SLURM

```bash
#SBATCH --partition=multi
#SBATCH --gres=gpu:1    # una GPU
#SBATCH --cpus-per-task=10  # diez núcleos para carga de datos
```

## Almacenamiento compartido

El clúster cuenta con NAS compartido con BeeGFS accesible desde todos los nodos. Los datos del proyecto se almacenan en `~/ceia-proyecto/`.

Estructura de referencia:

```
~/ceia-proyecto/
├── forest_lidar_pipeline/
│   ├── steps/09_pointnet/       # código de PointNet++
│   ├── data/04_features/
│   │   └── tree_clouds_labeled/ # nubes por árbol con cerca de 63 MB
│   └── data/06_reporting/
│       ├── fold_assignments.csv
│       └── labeled_features.parquet
```

## Estrategia de uso para HU7

| Etapa | Dónde se ejecuta | Por qué |
|---|---|---|
| líneas de base con Random Forest, *XGBoost* y *LightGBM* | local en CPU | 38 muestras con 111 características entrenan en segundos |
| entrenamiento de *PointNet++* | Mendieta con GPU A30 | requiere GPU para procesar nubes tridimensionales |
| evaluación y exportación | local en CPU | postprocesamiento liviano |

### Flujo de trabajo entre local y Mendieta

```
Local con desarrollo              Mendieta con cómputo
─────────────────               ──────────────────
1. Escribir código
2. Probar en CPU
3. commit y push
4.                             → rsync → recibe código y datos
5.                             sbatch train_pointnet.slurm
6.                             entrena PointNet++ en GPU
7.                             ← rsync ← descarga resultados
8. Evaluar y exportar
```

### Scripts de despliegue

| Script | Qué hace |
|---|---|
| `unc/deploy_pointnet.sh` | sincroniza código y datos a Mendieta, envía `train_pointnet.slurm` y opcionalmente espera y descarga |
| `unc/integrate_pointnet.sh <dir>` | copia resultados descargados a `pointnet_results/`, ejecuta `dvc commit train_pointnet` y luego `dvc repro` en etapas que siguen |
| `unc/retry_fetch_and_integrate.sh` | reintento resiliente de descarga e integración ante cortes transitorios |

Flujo típico:

```bash
# 1. Ejecutar líneas de base en local con CPU
cd forest_lidar_pipeline
uv run dvc repro train_baselines predict_species

# 2. Configurar bandera local para omitir GPU
#    params.yaml con train.gpu_available en falso

# 3. Ejecutar etapas que admiten salida transitoria
uv run dvc repro organize_results  # usa salida transitoria de pointnet si no hay GPU

# 4. Desplegar PointNet++ en Mendieta
cd unc
./deploy_pointnet.sh --watch

# 5. Integrar resultados y completar el pipeline
./integrate_pointnet.sh results_20260728_120000/
```

Detalles de implementación y parámetros de `train_pointnet.slurm` como partición, memoria y tiempo se describen en [metodologia.md](metodologia.md) y en `unc/README.md`.

## Citación obligatoria

Todo trabajo publicado que use estos recursos debe incluir:

Español: Este trabajo utilizó recursos computacionales de UNC Supercómputo con CCAD de la Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), que forman parte del Sistema Nacional de Computación de Alto Desempeño con SNCAD de la República Argentina.

Inglés: This work used computational resources from UNC Supercómputo (CCAD) - Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), which are part of SNCAD, República Argentina.

## Enlaces de referencia

* [Wiki CCAD](https://wiki.ccad.unc.edu.ar/)
* [Clústeres disponibles](https://wiki.ccad.unc.edu.ar/infra/clusters.html)
* [Particiones SLURM](https://wiki.ccad.unc.edu.ar/infra/slurm-particiones.html)
* [Script de lanzamiento SLURM](https://wiki.ccad.unc.edu.ar/tutoriales/slurm-script.html)
* [Software preinstalado con modules](https://wiki.ccad.unc.edu.ar/tutoriales/modules.html)
* [Dashboard de monitoreo](https://stats.ccad.unc.edu.ar/)
* [Chat con Zulip](https://ccadunc.zulipchat.com/)
* [Estado del servicio](https://stats.uptimerobot.com/eLhTV5CMni)
* [Página principal UNC Supercómputo](https://supercomputo.unc.edu.ar/)
* [Equipamiento completo](https://supercomputo.unc.edu.ar/equipamiento/)
* [Mendieta fase dos en detalle](https://supercomputo.unc.edu.ar/equipamiento/cluster-mendieta-fase-2/)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
