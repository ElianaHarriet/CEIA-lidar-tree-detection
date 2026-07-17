# Infraestructura UNC Supercómputo (CCAD)

## Especificaciones del cluster Mendieta

Mendieta Fase 2 es el cluster GPU utilizado para entrenar PointNet++ en este proyecto.

### Hardware

| Componente | Especificación |
|---|---|
| **Chasis** | Supermicro 1027GR-TSF (18 unidades) |
| **Motherboard** | X9DRG-HF |
| **CPU** | 2× Intel Xeon E5-2680v2 (10 cores Ivy Bridge EP, AVX256) |
| **RAM** | 64 GiB DDR3 @ 1600 MT/s |
| **GPU** | 2× NVIDIA A30 (GA100GL, 28 SM Ampere, 24 GiB HBM2) |
| **Red** | Infiniband QDR 40 Gbps (MT25408A0-FCC-QI) |
| **Almacenamiento local** | 400 GB SSD SATA |
| **Total GPUs** | 44 placas A30 |
| **Potencia pico FP32** | 453.2 TFLOPS |
| **Potencia pico FP64** | 228.8 TFLOPS |

### Software

- **SO**: Rocky Linux 8.8 (Green Obsidian)
- **NVIDIA Driver**: 535.54.03
- **CUDA**: 11.6.2 (NVCC 11.6.112)
- **NVHPC**: 22.3
- **GCC**: 11.2.0
- **SLURM**: 20.11.9
- **Singularity**: 1.2.2
- **Open MPI**: 4.1.3
- **Spack**: 0.20

### Particiones SLURM

| Partición | Tiempo máximo | Prioridad | Descripción |
|---|---|---|---|
| `short` | 1 hora | 20000 | Pruebas rápidas, alta prioridad |
| `multi` | 2 días | normal | Entrenamiento de verdad |

### Solicitar recursos GPU en SLURM

```bash
#SBATCH --partition=multi
#SBATCH --gres=gpu:1    # 1 GPU
#SBATCH --cpus-per-task=10  # 10 cores para data loading
```

---

## Almacenamiento compartido

El cluster cuenta con un NAS compartido (BeeGFS) accesible desde todos los nodos.
Los datos del proyecto se almacenan en `~/ceia-proyecto/`.

Estructura:

```
~/ceia-proyecto/
├── forest_lidar_pipeline/
│   ├── steps/09_pointnet/       # Código PointNet++
│   ├── data/04_features/
│   │   └── tree_clouds_labeled/ # Nubes de puntos etiquetadas (~63MB)
│   └── data/06_reporting/
│       ├── fold_assignments.csv
│       └── labeled_features.parquet
```

---

## Estrategia de uso para HU7

| Etapa | ¿Dónde corre? | Por qué |
|---|---|---|
| Baselines RF/XGBoost/LightGBM | **Local** (CPU) | 36 muestras × 117 features — entrena en segundos |
| PointNet++ training | **Mendieta** (GPU A30) | Necesita GPU para procesar nubes de 3D |
| Evaluación y exportación | **Local** (CPU) | Post-procesamiento ligero |

### Flujo de trabajo

```
Local (desarrollo)              Mendieta (cómputo)
─────────────────               ──────────────────
1. Escribir código            
2. Testear (CPU)               
3. commit + push               
4.                             ── rsync →  Recibe código + datos
5.                                        sbatch train_pointnet.slurm
6.                                        Entrena PointNet++ (GPU)
7.                             ←─ rsync ── Baja resultados
8. Evaluar, exportar           
```

---

## Citación obligatoria

Todo trabajo publicado que use estos recursos debe incluir:

**Español:**
> Este trabajo utilizó recursos computacionales de UNC Supercómputo (CCAD) de la Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), que forman parte del Sistema Nacional de Computación de Alto Desempeño (SNCAD) de la República Argentina.

**English:**
> This work used computational resources from UNC Supercómputo (CCAD) - Universidad Nacional de Córdoba (https://supercomputo.unc.edu.ar), which are part of SNCAD, República Argentina.

---

## Links de referencia

- [Wiki CCAD](https://wiki.ccad.unc.edu.ar/)
- [Clusters disponibles](https://wiki.ccad.unc.edu.ar/infra/clusters.html)
- [Particiones SLURM](https://wiki.ccad.unc.edu.ar/infra/slurm-particiones.html)
- [Script de lanzamiento SLURM](https://wiki.ccad.unc.edu.ar/tutoriales/slurm-script.html)
- [Software preinstalado (modules)](https://wiki.ccad.unc.edu.ar/tutoriales/modules.html)
- [Dashboard de monitoreo](https://stats.ccad.unc.edu.ar/)
- [Zulip (chat)](https://ccadunc.zulipchat.com/)
- [Estado del servicio](https://stats.uptimerobot.com/eLhTV5CMni)
- [Página principal UNC Supercómputo](https://supercomputo.unc.edu.ar/)
- [Equipamiento completo](https://supercomputo.unc.edu.ar/equipamiento/)
- [Mendieta Fase 2 detalle](https://supercomputo.unc.edu.ar/equipamiento/cluster-mendieta-fase-2/)
