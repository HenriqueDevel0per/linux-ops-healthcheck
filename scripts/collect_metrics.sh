#!/usr/bin/env bash
set -euo pipefail

export LC_ALL=C

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUTPUT_DIR="${PROJECT_ROOT}/output"
METRICS_FILE="${OUTPUT_DIR}/system_metrics.env"
PROCESSES_FILE="${OUTPUT_DIR}/top_processes.txt"

REQUIRED_CMDS=(df free ps awk nproc hostname date)

for cmd in "${REQUIRED_CMDS[@]}"; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "[ERRO] Comando obrigatorio nao encontrado: $cmd" >&2
    exit 2
  fi
done

mkdir -p "$OUTPUT_DIR"

TIMESTAMP="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
HOST="$(hostname)"
CPU_LOAD_1M="$(awk '{print $1}' /proc/loadavg)"
CPU_CORES="$(nproc)"

read -r MEM_TOTAL_MB MEM_USED_MB MEM_USED_PERCENT < <(
  free -m | awk '/^Mem:/ {
    if ($2 > 0) {
      printf "%d %d %.2f\n", $2, $3, ($3 / $2) * 100
    } else {
      printf "0 0 0.00\n"
    }
  }'
)

DISK_USED_PERCENT="$(df -P / | awk 'NR==2 {gsub(/%/, "", $5); print $5}')"

cat << METRICS > "$METRICS_FILE"
TIMESTAMP=${TIMESTAMP}
HOSTNAME=${HOST}
CPU_LOAD_1M=${CPU_LOAD_1M}
CPU_CORES=${CPU_CORES}
MEM_TOTAL_MB=${MEM_TOTAL_MB}
MEM_USED_MB=${MEM_USED_MB}
MEM_USED_PERCENT=${MEM_USED_PERCENT}
DISK_USED_PERCENT=${DISK_USED_PERCENT}
METRICS

ps -eo pid,comm,%cpu,%mem --sort=-%cpu | head -n 6 > "$PROCESSES_FILE"

echo "[OK] Metricas coletadas em: ${METRICS_FILE}"
echo "[OK] Top processos salvos em: ${PROCESSES_FILE}"
