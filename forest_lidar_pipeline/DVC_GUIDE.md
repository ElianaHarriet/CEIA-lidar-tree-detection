# Guía Rápida: Comandos DVC

## ¿Qué es DVC?

DVC (Data Version Control) gestiona el versionado de datos y la reproducibilidad del pipeline de ML. En este proyecto:
- Los **archivos grandes** (.las, .laz) NO van a Git → van a DVC remote storage (DagHub)
- Los **archivos .dvc** (metadatos) SÍ van a Git
- El pipeline se define en **dvc.yaml**
- El estado se guarda en **dvc.lock**

---

## Comandos Básicos

### Ver el DAG del Pipeline
```bash
make dag
# o directamente:
uv run python -m dvc dag
```

### Ver Estado del Pipeline
```bash
make status
# Muestra qué stages necesitan re-ejecutarse
```

### Ejecutar Stages Individuales

```bash
# Stage 1: Tiling (dividir LAZ en tiles)
make tiling

# Stage 2: EDA (analizar calidad de tiles)
make eda

# Stage 3: Denoise (limpiar tiles)
make denoise
```

### Ejecutar Pipeline Completo
```bash
make repro
# Re-ejecuta solo los stages que cambiaron
```

### Generar Visualizaciones
```bash
make visualize
# Crea gráficos del reporte EDA en outputs/figures/
```

---

## Gestión de Datos Remotos

### Push (subir datos)
```bash
make push
# 1. Sube archivos grandes a DagHub
# 2. Hace commit de .dvc files
# 3. Push a Git
```

### Pull (descargar datos)
```bash
make pull
# 1. Pull de Git (archivos .dvc)
# 2. Descarga archivos grandes de DagHub
```

---

## Comandos Directos de DVC

Si prefieres usar DVC directamente:

```bash
# Ver status
uv run python -m dvc status

# Reproducir pipeline
uv run python -m dvc repro

# Reproducir un stage específico
uv run python -m dvc repro eda

# Ver DAG
uv run python -m dvc dag

# Push datos
uv run python -m dvc push

# Pull datos
uv run python -m dvc pull
```

---

## Script Helper

También puedes usar el script `dvc.sh`:

```bash
./dvc.sh status
./dvc.sh repro eda
./dvc.sh dag
```

---

## Flujo de Trabajo Típico

### 1. Modificar Código
```bash
# Editar steps/01_ingestion/eda_spatial.py
```

### 2. Ejecutar Stage
```bash
make eda
# DVC detecta que el código cambió y re-ejecuta
```

### 3. Ver Resultados
```bash
make visualize
# Generar gráficos
```

### 4. Commit y Push
```bash
git add steps/01_ingestion/eda_spatial.py dvc.lock
git commit -m "Update EDA analysis"
git push
```

---

## Estructura del Pipeline

```
tiling (data/01_raw/ → data/01_raw_tiles/)
   ├── eda (→ data/06_reporting/eda_report.json)
   └── denoise (→ data/03_interim/cleaned_tiles/)
```

Cada stage:
- Lee de `deps` (dependencias)
- Escribe a `outs` (salidas)
- Se re-ejecuta solo si deps o código cambian

---

## Debugging

### Stage no se ejecuta?
```bash
# Forzar re-ejecución
uv run python -m dvc repro -f eda
```

### Ver qué cambió?
```bash
make status
```

### Ver archivos rastreados?
```bash
uv run python -m dvc list --dvc-only .
```

---

## Tips

1. **Siempre usar `make` o `uv run python -m dvc`** - No ejecutar `dvc` directamente
2. **No commitear archivos grandes** - Solo los .dvc
3. **Usar `make repro`** antes de commit - Asegurar que todo funcione
4. **Ver `dvc.lock`** para verificar hashes después de cambios

---

## Recursos

- [Documentación DVC](https://dvc.org/doc)
- [DagHub Docs](https://dagshub.com/docs/)
- Pipeline: `dvc.yaml`
- Estado: `dvc.lock`
