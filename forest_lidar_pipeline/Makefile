.PHONY: push pull remote-size local-size setup ingest status test test-cov test-fast help
.PHONY: tiling eda denoise repro dag visualize spatial-join train-model
.PHONY: tune clean verify

help:
	@echo "Available commands for DVC data management:"
	@echo ""
	@echo "📦 Data Management:"
	@echo "  make push         - Push files to remote storage"
	@echo "  make pull         - Pull files from remote storage"
	@echo "  make remote-size  - Show total size of files in remote storage"
	@echo "  make local-size   - Show total size of local files (tracked by DVC)"
	@echo "  make clean        - Borra lo generado y deja el pipeline como nuevo"
	@echo ""
	@echo "🔧 Pipeline Stages:"
	@echo "  make tiling       - Run tiling stage (divide LAZ into tiles)"
	@echo "  make eda          - Run EDA stage (analyze tile quality)"
	@echo "  make denoise      - Run denoise stage (clean tiles)"
	@echo "  make repro        - Run entire pipeline (all stages)"
	@echo "  make spatial-join - Run spatial join stage (link field labels to treeIDs)"
	@echo "  make train-model  - Run ablation study stage (RF training + evaluation)"
	@echo "  make dag          - Show pipeline DAG"
	@echo "  make visualize    - Generate EDA visualizations"
	@echo ""
	@echo "💾 Disk Management:"
	@echo "  make local-size   - Show total size of local files (tracked by DVC)"
	@echo "  pipeline.cleanup_intermediate (params.yaml) - Auto-delete intermediate LAZ after each stage"
	@echo ""
	@echo "🔧 Development:"
	@echo "  make setup        - Sync project dependencies with uv"
	@echo "  make status       - Show DVC status and data log"
	@echo ""
	@echo "🧪 Testing:"
	@echo "  make test         - Run all tests"
	@echo "  make test-cov     - Run tests with coverage report"
	@echo "  make test-fast    - Run tests (skip slow tests)"
	@echo ""
	@echo "  make help         - Show this help message"

push:
	@echo "📤 Pushing files to remote storage..."
	uv run dvc push
	@echo "📝 Committing .dvc files to git..."
	git add data/**/*.dvc .dvc/config
	@if ! git diff --cached --quiet; then \
		git commit -m "Update DVC tracked files"; \
		echo "📤 Pushing to git repository..."; \
		git push; \
	else \
		echo "No changes to commit"; \
	fi

pull:
	@echo "📥 Pulling from git repository..."
	git pull
	@echo "📥 Pulling files from remote storage..."
	uv run dvc pull

remote-size:
	@echo "📊 Querying actual remote storage (this may take a moment)..."
	@echo ""
	@for dvcfile in $$(find . -name "*.dvc" -type f); do \
		filepath=$$(dirname $$dvcfile)/$$(basename $$dvcfile .dvc); \
		md5=$$(grep "md5:" $$dvcfile | head -1 | awk '{print $$2}'); \
		if [ -n "$$md5" ]; then \
			first_two=$${md5:0:2}; \
			rest=$${md5:2}; \
			url="https://dagshub.com/api/v1/repo-buckets/s3/ElianaHarriet/CEIA-lidar-tree-detection/files/md5/$$first_two/$$rest"; \
			size=$$(curl -sI "$$url" | grep -i "content-length" | awk '{print $$2}' | tr -d '\r'); \
			if [ -n "$$size" ]; then \
				echo "$$filepath: $$(numfmt --to=iec-i --suffix=B $$size 2>/dev/null || echo $$size bytes)"; \
			else \
				dvc_size=$$(grep "size:" $$dvcfile | head -1 | awk '{print $$2}'); \
				echo "$$filepath: $$(numfmt --to=iec-i --suffix=B $$dvc_size 2>/dev/null || echo $$dvc_size bytes) (from .dvc metadata)"; \
			fi; \
		fi; \
	done
	@echo ""
	@total=0; \
	for dvcfile in $$(find . -name "*.dvc" -type f); do \
		md5=$$(grep "md5:" $$dvcfile | head -1 | awk '{print $$2}'); \
		if [ -n "$$md5" ]; then \
			first_two=$${md5:0:2}; \
			rest=$${md5:2}; \
			url="https://dagshub.com/api/v1/repo-buckets/s3/ElianaHarriet/CEIA-lidar-tree-detection/files/md5/$$first_two/$$rest"; \
			size=$$(curl -sI "$$url" | grep -i "content-length" | awk '{print $$2}' | tr -d '\r'); \
			if [ -z "$$size" ]; then \
				size=$$(grep "size:" $$dvcfile | head -1 | awk '{print $$2}'); \
			fi; \
			total=$$((total + size)); \
		fi; \
	done; \
	if [ $$total -gt 0 ]; then \
		echo "Total: $$(numfmt --to=iec-i --suffix=B $$total 2>/dev/null || echo $$total bytes)"; \
	else \
		echo "No files found in remote storage"; \
	fi

local-size:
	@echo "📊 Calculating total size of local files tracked by DVC..."
	@echo ""
	@for dvcfile in $$(find . -name "*.dvc" -type f); do \
		filepath=$$(dirname $$dvcfile)/$$(basename $$dvcfile .dvc); \
		if [ -f "$$filepath" ]; then \
			size=$$(stat -f %z "$$filepath" 2>/dev/null || stat -c %s "$$filepath" 2>/dev/null); \
			echo "$$filepath: $$(numfmt --to=iec-i --suffix=B $$size 2>/dev/null || echo $$size bytes)"; \
		elif [ -d "$$filepath" ]; then \
			size=$$(find "$$filepath" -type f -exec stat -f %z {} \; 2>/dev/null | awk '{sum+=$$1} END {print sum}'); \
			echo "$$filepath: $$(numfmt --to=iec-i --suffix=B $$size 2>/dev/null || echo $$size bytes)"; \
		else \
			echo "$$filepath: N/A (not in working directory)"; \
		fi; \
	done
	@echo ""
	@total=$$(find . -name "*.dvc" -type f -exec sh -c 'f=$$(dirname {})/$$(basename {} .dvc); if [ -f "$$f" ]; then stat -f %z "$$f" 2>/dev/null || stat -c %s "$$f" 2>/dev/null; elif [ -d "$$f" ]; then find "$$f" -type f -exec stat -f %z {} \; 2>/dev/null | awk "{sum+=\$$1} END {print sum}"; fi' \; | awk '{sum+=$$1} END {print sum}'); \
	if [ -n "$$total" ] && [ $$total -gt 0 ]; then \
		echo "Total: $$(numfmt --to=iec-i --suffix=B $$total 2>/dev/null || echo $$total bytes)"; \
	else \
		echo "No files found"; \
	fi

setup:
	@echo "📦 Installing dependencies..."
	uv sync --dev

tiling:
	@echo "🔄 Running DVC tiling stage..."
	uv run python -m dvc repro tiling

eda:
	@echo "📊 Running DVC EDA stage..."
	uv run python -m dvc repro eda

denoise:
	@echo "🧹 Running DVC denoise stage..."
	uv run python -m dvc repro denoise

spatial-join:
	@echo "🔗 Running DVC spatial join stage..."
	uv run python -m dvc repro spatial_join

train-model:
	@echo "🤖 Running DVC train_model stage (ablation study)..."
	uv run python -m dvc repro train_model

repro:
	@echo "🔄 Running entire DVC pipeline..."
	uv run python -m dvc repro

tune:
	@echo "🔎 Buscando hiperparametros (herramienta, no etapa del pipeline)..."
	@echo "   Propone valores para la tabla train.baselines de params.yaml."
	@echo "   No deja artefactos que el pipeline consuma: el resultado se copia a mano."
	@echo ""
	uv run python steps/08_model/tune_baselines.py \
		--feature-path data/04_features/tree_features_with_rgb.parquet \
		--fold-path data/06_reporting/fold_assignments.csv \
		--output-dir data/06_reporting/tuning_results \
		--n-trials $(or $(TRIALS),50) --seed 42
	@echo ""
	@echo "   Para grupo y especie:"
	@echo "   uv run python steps/08_model/tune_baselines.py ... --taxonomy-level especie --output-dir data/06_reporting/tuning_results_especie"

clean:
	@echo "🧹 Borrando lo generado..."
	@echo "   Se conservan data/01_raw (el vuelo LiDAR) y data/02_external (las"
	@echo "   etiquetas de campo): son las entradas, no se tocan."
	rm -rf data/01_raw_tiles data/03_interim data/04_features data/05_models
	rm -rf data/06_reporting
	@mkdir -p data/06_reporting
	@printf '/eda_report.json\n/label_ingestion_report.json\n/consistency_report.json\n' > data/06_reporting/.gitignore
	@echo "✅ Listo. La próxima corrida reconstruye todo desde el vuelo crudo."

verify:
	@echo "🔎 Comparando los resultados contra los valores de referencia..."
	@cd .. && uv run python herramientas/scripts/verificar_reproducibilidad.py

dag:
	@echo "📊 Pipeline DAG:"
	uv run python -m dvc dag

visualize:
	@echo "📈 Generating EDA visualizations..."
	uv run python scripts/python/visualize_eda_report.py
	@echo "✅ Visualizations saved to outputs/figures/"

status:
	@echo "📊 DVC Status:"
	uv run python -m dvc status
	@echo ""
	@echo "📁 DVC Metrics:"
	uv run python -m dvc metrics show || true

test:
	@echo "🧪 Running all tests..."
	uv run pytest

test-cov:
	@echo "🧪 Running tests with coverage..."
	uv run pytest --cov=steps --cov-report=term --cov-report=html
	@echo ""
	@echo "📊 Coverage report generated at htmlcov/index.html"

test-fast:
	@echo "🧪 Running fast tests (skipping slow tests)..."
	uv run pytest -m "not slow"
