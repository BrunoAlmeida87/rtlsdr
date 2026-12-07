#!/usr/bin/env bash
# Prepara e roda o SDR Studio a partir do código-fonte (Linux/macOS).
#
#   tools/dev.sh             # instala o que faltar, gera a interface e abre com o simulador
#   tools/dev.sh --dongle    # usa o dongle de verdade (precisa da librtlsdr do rtl-sdr-blog)
#   tools/dev.sh --vite      # modo desenvolvimento da interface (recarrega ao salvar)
#   tools/dev.sh --testes    # roda todos os testes (backend, interface e ponta a ponta)
set -euo pipefail

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$RAIZ/backend"
FRONTEND="$RAIZ/frontend"
PY="$BACKEND/.venv/bin/python"
PORTA="${SDRSTUDIO_PORTA:-8740}"
MODO="${1:-}"

preparar_backend() {
  if [ ! -x "$PY" ]; then
    echo ">> Criando ambiente Python em backend/.venv"
    if command -v uv >/dev/null 2>&1; then
      uv venv --python 3.12 "$BACKEND/.venv"
    else
      python3.12 -m venv "$BACKEND/.venv" 2>/dev/null || python3 -m venv "$BACKEND/.venv"
    fi
  fi
  echo ">> Instalando dependências do backend"
  if command -v uv >/dev/null 2>&1; then
    (cd "$BACKEND" && uv pip install --python "$PY" -q -e ".[dev]")
  else
    "$PY" -m pip install -q -e "$BACKEND[dev]"
  fi
}

preparar_frontend() {
  if [ ! -d "$FRONTEND/node_modules" ]; then
    echo ">> Instalando dependências da interface (npm ci)"
    (cd "$FRONTEND" && npm ci)
  fi
}

preparar_backend
preparar_frontend

case "$MODO" in
  --testes)
    echo ">> Backend: pytest, ruff, mypy"
    (cd "$BACKEND" && "$PY" -m pytest -q && "$PY" -m ruff check . ../tools && "$PY" -m mypy sdrstudio)
    echo ">> Interface: svelte-check e vitest"
    (cd "$FRONTEND" && npm run check && npm test)
    echo ">> Ponta a ponta (Playwright + simulador)"
    (cd "$FRONTEND" && SDRSTUDIO_PYTHON="$PY" npm run e2e)
    ;;
  --vite)
    echo ">> Backend com simulador em http://localhost:$PORTA e interface em http://localhost:5173"
    (cd "$BACKEND" && "$PY" -m sdrstudio --simulador --sem-navegador --porta "$PORTA") &
    PID_BACKEND=$!
    trap 'kill $PID_BACKEND 2>/dev/null || true' EXIT
    (cd "$FRONTEND" && SDRSTUDIO_BACKEND="http://127.0.0.1:$PORTA" npx vite --open)
    ;;
  --dongle)
    (cd "$FRONTEND" && npm run build)
    (cd "$BACKEND" && exec "$PY" -m sdrstudio --porta "$PORTA")
    ;;
  ""|--simulador)
    (cd "$FRONTEND" && npm run build)
    (cd "$BACKEND" && exec "$PY" -m sdrstudio --simulador --porta "$PORTA")
    ;;
  *)
    echo "Opção desconhecida: $MODO (use --simulador, --dongle, --vite ou --testes)" >&2
    exit 2
    ;;
esac
