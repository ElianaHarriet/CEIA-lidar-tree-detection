# HU7 Block 2 Step 1 - Conexión e infraestructura UNC

> **Documento archivado - plan de trabajo de julio de 2026. Conservado por historial.**
>
> Plan histórico de infraestructura UNC/Mendieta para PointNet++. No forma parte de la entrega; se conserva por trazabilidad.

> **Goal:** Dejar operativa la conexión a Mendieta (UNC Supercómputo) con entorno Python, scripts de transferencia y plantilla SLURM listos para PointNet++.

> **Architecture:** UNC usa SLURM como programador, Mendieta tiene NVIDIA A30 (24 GB). El repositorio local es desarrollo primario; Mendieta recibe código y datos vía rsync.

> **Tech Stack:** SSH, SLURM, bash, rsync, Miniconda, PyTorch 2.x, CUDA 11.8

---

### Task 0.1: Convertir PDFs a .txt

**Files:**
- Create: `unc/creacion-cuenta-unc.txt` (from PDF)
- Create: `unc/difusion-unc.txt` (from PDF)

**Steps:**
1. `pdftotext "unc/...pdf" "unc/creacion-cuenta-unc.txt"`
2. `pdftotext "unc/...pdf" "unc/difusion-unc.txt"`
3. `git add unc/*.txt && git commit -m "docs(unc): add raw UNC info as plain text"`

---

### Task 0.2: Crear unc/README.md - guía completa de conexión

**Files:**
- Create: `unc/README.md`

**Content:** Resumen de clusters, SSH, entorno Python, SLURM 101, transferencia de datos, cómo entrenar, monitoreo, citación, links útiles.

**Commit:** `docs(unc): add comprehensive connection guide`

---

### Task 0.3: Crear unc/connect.sh - helper SSH

**Files:**
- Create: `unc/connect.sh`

**Content:** `ssh eharriet@${CLUSTER:-mendieta}.ccad.unc.edu.ar`

**Validación:** `chmod +x && bash -n`

**Commit:** `feat(unc): add SSH connection helper script`

---

### Task 0.4: Crear unc/setup_env.sh - entorno Python en Mendieta

**Files:**
- Create: `unc/setup_env.sh`

**Content:** Miniconda install → env `pointnet` + PyTorch CUDA 11.8 + torch-geometric + laspy + numpy + pandas

**Validación:** `chmod +x && bash -n`

**Commit:** `feat(unc): add Python environment setup script for Mendieta`

---

### Task 0.5: Crear unc/transfer_data.sh - rsync al cluster

**Files:**
- Create: `unc/transfer_data.sh`

**Content:** rsync de `tree_clouds_labeled/`, `fold_assignments.csv`, `labeled_features.parquet`, `steps/09_pointnet/`

**Validación:** `chmod +x && bash -n`

**Commit:** `feat(unc): add rsync data transfer script to Mendieta`

---

### Task 0.6: Crear unc/train_pointnet.slurm - template SLURM

**Files:**
- Create: `unc/train_pointnet.slurm`

**Content:** SLURM job: 1 GPU, partition multi, 10 CPUs, 1 día máx, conda activate, python train.py

**Commit:** `feat(unc): add SLURM job script for PointNet++ training`

---

### Task 0.7: Crear unc/test_env.sh - validación de entorno

**Files:**
- Create: `unc/test_env.sh`

**Content:** nvidia-smi, nvcc, torch.cuda.is_available(), import laspy/numpy/pandas

**Validación:** `chmod +x && bash -n`

**Commit:** `feat(unc): add GPU+env validation script`

---

### Task 0.8: Crear docs/09_pointnet/infra_unc.md - documentación técnica

**Files:**
- Create: `docs/09_pointnet/infra_unc.md`

**Content:** Especificaciones Mendieta (A30, CPU, RAM), SLURM particiones, estrategia de uso (GPU para PointNet++, CPU local para baselines), citación obligatoria

**Commit:** `docs(pointnet): add UNC infrastructure documentation`

---

### Task 0.9: ShellCheck en todos los .sh

**Files:**
- Validate: `unc/connect.sh`, `unc/setup_env.sh`, `unc/transfer_data.sh`, `unc/test_env.sh`

**Validación:** `bash -n` en cada script (shellcheck no disponible en el sistema)

---

## Archivos creados (9)

| Archivo | Propósito |
|---|---|
| `unc/creacion-cuenta-unc.txt` | Mail de activación de cuenta CCAD |
| `unc/difusion-unc.txt` | Folleto de difusión UNC |
| `unc/README.md` | Guía completa de conexión |
| `unc/connect.sh` | Helper SSH |
| `unc/setup_env.sh` | Instalar entorno Python en Mendieta |
| `unc/transfer_data.sh` | rsync datos + código al cluster |
| `unc/train_pointnet.slurm` | Template SLURM para entrenar |
| `unc/test_env.sh` | Validar GPU + entorno |
| `docs/09_pointnet/infra_unc.md` | Documentación técnica |

**Commits:** 8
