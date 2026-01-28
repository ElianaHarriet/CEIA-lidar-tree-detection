#!/bin/bash
# Helper script para ejecutar DVC a través de uv
# Uso: ./dvc.sh <comando> [args...]
# Ejemplos:
#   ./dvc.sh status
#   ./dvc.sh repro eda
#   ./dvc.sh dag

uv run python -m dvc "$@"
