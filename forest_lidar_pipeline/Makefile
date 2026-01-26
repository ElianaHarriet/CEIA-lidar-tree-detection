.PHONY: push pull remote-size local-size setup ingest status test test-cov test-fast help

help:
	@echo "Available commands for DVC data management:"
	@echo ""
	@echo "📦 Data Management:"
	@echo "  make push         - Push files to remote storage"
	@echo "  make pull         - Pull files from remote storage"
	@echo "  make remote-size  - Show total size of files in remote storage"
	@echo "  make local-size   - Show total size of local files (tracked by DVC)"
	@echo ""
	@echo "🔧 Development:"
	@echo "  make setup        - Sync project dependencies with uv"
	@echo "  make ingest       - Run DVC ingest stage"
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

ingest:
	@echo "🔄 Running DVC tiling stage..."
	uv run dvc repro tiling

status:
	@echo "📊 DVC Status:"
	uv run dvc status
	@echo ""
	@echo "📁 Data Log:"
	uv run dvc data log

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
