#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

"${SCRIPT_DIR}/collect_metrics.sh"

set +e
python3 "${PROJECT_ROOT}/src/analyzer.py"
ANALYZER_EXIT_CODE=$?
set -e

exit "${ANALYZER_EXIT_CODE}"
