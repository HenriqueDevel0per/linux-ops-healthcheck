# linux-ops-healthcheck

Ferramenta de automação operacional em Bash e Python para triagem inicial de servidores Linux. Coleta métricas de sistema, analisa logs de aplicação contra limiares configuráveis, gera relatório estruturado em JSON e retorna códigos de saída padronizados para integração com pipelines CI/CD e sistemas de monitoramento.

## Problema resolvido

Na sustentação de ambientes Linux, a verificação manual de CPU, memória, disco, processos e erros em logs aumenta o tempo de detecção de incidentes (MTTD) e gera diagnósticos inconsistentes entre analistas. Este projeto padroniza a coleta e a classificação de severidade em um único comando reproduzível.

## Arquitetura

```mermaid
flowchart LR
    A[config/thresholds.json] --> C[src/analyzer.py]
    B[logs/app_sample.log] --> C
    D[scripts/run_healthcheck.sh] --> E[scripts/collect_metrics.sh]
    E -->|system_metrics.env / top_processes.txt| C
    C --> F[Resumo no Terminal]
    C --> G[output/health_report.json]
    C --> H[Exit Code: 0 / 1 / 2]
```
