# Persistent Project Context protocol
## Source of truth and layers
L1 current chat (ephemeral); L2 session handoff; L3 versioned Git docs/ADR; L4 future searchable knowledge/RAG; L5 versioned learned models. Start L2/L3. Store decisions and evidence, not entire chats. Keep MEMORY concise; archive historical details in dated files, use links and indexes.
## Commands (natural language conventions)
INIT: read README, AGENTS, PROJECT_STATE, MEMORY, ROADMAP, BACKLOG, linked ADR/handoff and relevant infrastructure policies; verify branch/commit; summarize status and next task. STATUS: progress/evidence/blockers. SAVE: write durable information. DECISION: record ADR approved/proposed. CHECKPOINT: state/backlog/changelog/handoff. HANDOFF: prepare independent next session. CONTINUE/NEXT: read latest and take next authorized task. AUDIT: compare docs/code/tests/reality.
## Write procedure
Read latest files; preserve concurrent edits; create branch/PR after bootstrap; record source, decision status, test results and next action. Verify remote commit, report link. If write denied, supply handoff patch and say not saved. Checkpoint after decisions and milestones, not only at end of chat. No background saving. No secrets/PII/raw logs in public repo.
## New-chat prompt
INIT — AI nhà trồng / AI SysAdmin AI-001. Read https://github.com/kimdat546/ai-sysadmin (AGENTS, PROJECT_STATE, MEMORY, ROADMAP, BACKLOG, ADR, latest handoff). Read relevant policies/state of https://github.com/kimdat546/infrastructure. Report current branch/commit, verified progress, unknown, next task; follow authorization boundaries and save checkpoint when appropriate. If connector unavailable, disclose and request only needed files. Do not invent status.
