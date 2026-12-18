# V0.1 offline prototype — 0.1.0.dev0
Scope: development sandbox or explicitly approved local workstation only. Do not run on existing production hosts or start a network listener. Use synthetic fixture; no private inventory in Git.
 
Python >=3.11. In an isolated environment with dependencies available:
 
    python -m pip install -e ".[test]"
    python -m pytest -q
    python -m app.registry --db ./demo.sqlite import fixtures/resources.json
    python -m app.registry --db ./demo.sqlite import fixtures/resources.json
    python -m app.registry --db ./demo.sqlite health
    python -m app.registry --db ./demo.sqlite list
    python -m app.registry --db ./demo.sqlite get demo-host
    python -m app.registry --db ./demo.sqlite report
 
Import writes only to the explicitly chosen local DB. Do not use an existing application database. Read operations never initialize a DB; HTTP factory is tested using TestClient in process, not exposed. First import inserts 2, second unchanged 2. Fixture is deliberately historical; status becomes stale/unknown at current time. Billing null, execution false. Exit codes: 0 success, 1 not found, 2 invalid snapshot/database.
 
Pinned dependencies were not added; see exact tested versions in evidence. Real sanitized import requires owner-reviewed export; the schema is not a redaction tool. Remaining contract and security work in BACKLOG.

## Additional queries (slice 2)
    python -m app.registry --db ./demo.sqlite capabilities
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json costs
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json policies
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json report

Context is optional; without it observations are empty, not zero. Synthetic context is historical. Financial figures are integer microunits of their declared currency (1,000,000 = 1 currency unit). Quota units are separate. The policy output is an offline guard, not live permission or billing evidence. No automatic aggregate or credit computation.
API factory now requires explicit read_token argument; test-only example uses secrets.token_urlsafe(32), not a committed token. All seven GET routes require Authorization: Bearer with that token. Do not start a listener; production authentication is not implemented. CLI access is trusted local operator only. The context is loaded at API creation and on CLI invocation, not automatically refreshed. Existing SQLite v1 requires no migration.
