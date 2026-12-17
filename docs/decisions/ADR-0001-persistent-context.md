# ADR-0001 — Persistent project context
Date 2026-12-18. Status: accepted by owner request to create repo and INIT.
Decision: GitHub ai-sysadmin is versioned source for project memory, spec, decisions, roadmap, backlog, handoff and code. infrastructure owns resource truth. Save checkpoints regularly, restore by INIT across AI providers. No dependency on chat memory. No secrets or raw chats; public repo visibility is owner decision.
Alternatives: chat history only (limited, provider-specific), one giant file (poor maintainability), early vector database (unneeded).
Consequences: read/write access required, verify latest commit, disclose failed saves. No automatic background save.
