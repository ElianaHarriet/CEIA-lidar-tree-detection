#!/usr/bin/env bash
set -e
# Serve wiki Sphinx con Python en puerto libre (8000-8010) y muestra URL
# Uso: ./serve_docs.sh  (no tecnico: doble click en terminal)
PORT=8000
while lsof -i :$PORT >/dev/null 2>&1; do
  PORT=$((PORT+1))
  if [ $PORT -gt 8010 ]; then
    echo "No hay puertos libres 8000-8010" >&2
    exit 1
  fi
done
echo "Wiki en http://localhost:$PORT  (puerto libre encontrado)"
echo "Para detener: Ctrl+C"
uv run --with sphinx --with myst-parser --with sphinx-design --with furo --with sphinxcontrib-mermaid sphinx-build -b html docs docs/_build/html
python3 -m http.server $PORT --directory docs/_build/html
