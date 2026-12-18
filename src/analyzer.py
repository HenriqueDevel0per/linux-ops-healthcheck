#!/usr/bin/env python3
"""Analisador operacional de metricas Linux e logs de aplicacao."""

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
THRESHOLDS_FILE = PROJECT_ROOT / "config" / "thresholds.json"
METRICS_FILE = PROJECT_ROOT / "output" / "system_metrics.env"
PROCESSES_FILE = PROJECT_ROOT / "output" / "top_processes.txt"
LOG_FILE = PROJECT_ROOT / "logs" / "app_sample.log"
REPORT_FILE = PROJECT_ROOT / "output" / "health_report.json"

LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>INFO|WARNING|ERROR|CRITICAL)\s+"
    r"(?P<service>\S+)\s+"
    r"(?P<message>.+)$"
)


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo obrigatorio nao encontrado: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_metrics_env(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"Metricas nao encontradas em {path}. Execute ./scripts/collect_metrics.sh primeiro."
        )

    raw = {}
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or "=" not in line:
                continue
            key, value = line.split("=", 1)
            raw[key.strip()] = value.strip()

    return {
        "timestamp": raw.get("TIMESTAMP", ""),
        "hostname": raw.get("HOSTNAME", "unknown"),
        "cpu_load_1m": float(raw["CPU_LOAD_1M"]),
        "cpu_cores": int(raw["CPU_CORES"]),
        "mem_total_mb": int(raw["MEM_TOTAL_MB"]),
        "mem_used_mb": int(raw["MEM_USED_MB"]),
        "mem_used_percent": float(raw["MEM_USED_PERCENT"]),
        "disk_used_percent": float(raw["DISK_USED_PERCENT"]),
    }


def parse_top_processes(path: Path) -> list[dict]:
    if not path.exists():
        return []

    processes = []
    with path.open("r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    for line in lines[1:]:
        parts = line.split()
        if len(parts) < 4:
            continue
        processes.append(
            {
                "pid": int(parts[0]),
                "command": parts[1],
                "cpu_percent": float(parts[2]),
                "mem_percent": float(parts[3]),
            }
        )
    return processes


def analyze_logs(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de log nao encontrado: {path}")

    level_counts: Counter = Counter()
    service_errors: Counter = Counter()
    incidents = []
    unparsed_lines = 0

    with path.open("r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            text = line.strip()
            if not text:
                continue
            match = LOG_PATTERN.match(text)
            if not match:
                unparsed_lines += 1
                continue

            data = match.groupdict()
            level = data["level"]
            service = data["service"]
            level_counts[level] += 1

            if level in ("ERROR", "CRITICAL"):
                service_errors[service] += 1
                incidents.append(
                    {
                        "line": line_number,
                        "timestamp": data["timestamp"],
                        "level": level,
                        "service": service,
                        "message": data["message"],
                    }
                )

    return {
        "counts_by_level": dict(level_counts),
        "errors_by_service": dict(service_errors),
        "unparsed_lines": unparsed_lines,
        "incidents": incidents,
    }


def evaluate_alerts(metrics: dict, log_summary: dict, thresholds: dict) -> list[dict]:
    alerts = []

    if metrics["cpu_load_1m"] > thresholds["cpu_load_1m_max"]:
        alerts.append(
            {
                "severity": "WARNING",
                "metric": "cpu_load_1m",
                "current": metrics["cpu_load_1m"],
                "threshold": thresholds["cpu_load_1m_max"],
                "message": "Load average de 1 minuto acima do limite configurado.",
            }
        )

    if metrics["mem_used_percent"] > thresholds["memory_used_percent_max"]:
        alerts.append(
            {
                "severity": "WARNING",
                "metric": "mem_used_percent",
                "current": metrics["mem_used_percent"],
                "threshold": thresholds["memory_used_percent_max"],
                "message": "Uso de memoria RAM acima do limite configurado.",
            }
        )

    if metrics["disk_used_percent"] > thresholds["disk_used_percent_max"]:
        alerts.append(
            {
                "severity": "CRITICAL",
                "metric": "disk_used_percent",
                "current": metrics["disk_used_percent"],
                "threshold": thresholds["disk_used_percent_max"],
                "message": "Uso de disco na particao raiz acima do limite configurado.",
            }
        )

    error_count = log_summary["counts_by_level"].get("ERROR", 0)
    if error_count > thresholds["max_error_logs"]:
        alerts.append(
            {
                "severity": "WARNING",
                "metric": "error_logs",
                "current": error_count,
                "threshold": thresholds["max_error_logs"],
                "message": "Quantidade de logs ERROR acima do limite configurado.",
            }
        )

    critical_count = log_summary["counts_by_level"].get("CRITICAL", 0)
    if critical_count >= thresholds["max_critical_logs"]:
        alerts.append(
            {
                "severity": "CRITICAL",
                "metric": "critical_logs",
                "current": critical_count,
                "threshold": thresholds["max_critical_logs"],
                "message": "Ocorrencia de log CRITICAL detectada.",
            }
        )

    return alerts


def determine_status(alerts: list[dict]) -> str:
    severities = {alert["severity"] for alert in alerts}
    if "CRITICAL" in severities:
        return "CRITICAL"
    if "WARNING" in severities:
        return "WARNING"
    return "OK"


def main() -> int:
    try:
        thresholds = load_json(THRESHOLDS_FILE)
        metrics = parse_metrics_env(METRICS_FILE)
        top_processes = parse_top_processes(PROCESSES_FILE)
        log_summary = analyze_logs(LOG_FILE)
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"[ERRO] Falha na execucao do analyzer: {exc}", file=sys.stderr)
        return 2

    alerts = evaluate_alerts(metrics, log_summary, thresholds)
    status = determine_status(alerts)

    report = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": status,
        "host": metrics["hostname"],
        "metrics": metrics,
        "top_processes": top_processes,
        "logs": log_summary,
        "alerts": alerts,
    }

    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_FILE.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"=== Healthcheck Report [{status}] ===")
    print(f"Host: {metrics['hostname']} | CPU Load 1m: {metrics['cpu_load_1m']} ({metrics['cpu_cores']} cores)")
    print(f"RAM: {metrics['mem_used_mb']}/{metrics['mem_total_mb']} MB ({metrics['mem_used_percent']}%) | Disco /: {metrics['disk_used_percent']}%")
    print(f"Logs: {log_summary['counts_by_level']} | Alertas ativos: {len(alerts)}")
    for alert in alerts:
        print(f"  - [{alert['severity']}] {alert['metric']}: {alert['current']} (limite: {alert['threshold']}) - {alert['message']}")
    print(f"Relatorio salvo em: {REPORT_FILE}")

    return 0 if status == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())
