#!/usr/bin/env bash
# Serve the JobsRSS static app (docs/) for local or Cloud Agent preview.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-8080}"
exec python3 -m http.server "$PORT" --directory "$ROOT/docs" --bind 0.0.0.0
