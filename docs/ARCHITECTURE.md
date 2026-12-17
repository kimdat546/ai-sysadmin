# Architecture — draft v0.1
## Boundary
infrastructure owns inventory/policy/connection/budget truth; ai-sysadmin owns advisor, registry projection, telemetry history, incident/scheduler/gateway, learning and evaluation. Avoid duplicating live inventory. Existing Infrastructure MCP is candidate adapter, not execution permission.
## Layers
Client (CLI/REST/MCP/Dify optional) -> auth + schema -> advisor/router -> read tools -> services (registry, monitoring, costs, knowledge) -> SQLite -> adapters (sanitized inventory, agents, provider APIs). Policy engine independently gates scheduler/executor; model never grants permission. Future AI gateway and model registry.
## Stack candidates
Python, FastAPI, Pydantic, SQLite migrations, psutil, pytest, FTS5, Ollama/llama.cpp, scikit-learn; Docker packaging only when needed. PostgreSQL/LiteLLM/vector search optional after evidence. No Kubernetes/Redis/Kafka initially. Reuse existing Dify only if safe and approved.
## Suggested layout
app/{api,core,registry,collectors,monitoring,costs,policies,scheduler,knowledge,inference,mcp}/ ; tests/ fixtures/ config/ docs/ evaluations/ training/. Single modular process first. Data and models outside Git; sanitized fixtures only.
## Contracts
Resource: id, type, capabilities, source, observed_at UTC, status (unknown/stale/online/offline), capacity, permission refs; nullable fields, units explicit. Cost: provider, project, currency, period, quota unit, used/included, billed/accrued/estimate/credit, provenance, freshness. Job: id/idempotency key, project, requirements, privacy, deadline, max_cost, approval ref. Result: decision/reason/evidence timestamps/estimated cost, never silently convert unknown to zero.
GET /resources, /resources/{id}, /capabilities, /costs, /policies, /health. Read-only tools list_resources, get_resource_status, get_available_capacity, get_service_health, get_cost_summary, get_quota_usage, search_runbooks, search_incidents, check_policy, recommend_resource. Validate output via schema and allowlist; cap tool calls, context and time; return unknown when evidence absent.
## Placement
Development offline on available workstation. Future VPS control plane only if resources measured/approved; inference home host on demand, do not disrupt existing services; no assumption Mac always online. Private network or authenticated outbound metrics, no public admin endpoints.
## Threats
Prompt injection in logs/docs, secret exfiltration, stale metrics, quota races, arbitrary execution, compromised agent, resource exhaustion. Mitigate redaction, identity/ACL, allowlist, deny by default, transactional budget reservation, TTL, concurrency limits, audit, isolation and approval. Read-only Docker requires scoped intermediary, not raw socket. See operations.
