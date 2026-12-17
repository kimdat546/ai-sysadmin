# ADR-0002 — CPU-first modular SysAdmin
Date 2026-12-18. Status: proposed technical implementation; owner confirmed CPU-only context and SysAdmin direction.
Prefer read-only offline registry, deterministic policy/cost, small local model on demand, RAG, typed tools. Avoid GPU purchase and complex infrastructure until benchmarks justify. Proposed Python/FastAPI/SQLite stack; not irrevocable. Cloud fallback only with permission, budget and privacy gates. Reuse infrastructure MCP rather than duplicate; validate actual contract.
Alternatives: train LLM from scratch (high compute); cloud-only (dependency/cost); multi-service cluster (overhead). Review after SYS-001/002 and benchmark. Record new ADR for changes.
