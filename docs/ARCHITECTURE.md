# Architecture and Engineering Standards (`docs/ARCHITECTURE.md`)

> **Purpose:** Single authoritative specification for stack, hexagonal boundaries, ports, design patterns, RBAC, API/data conventions, coding standards, parallel agent isolation, and theme.
> **Who may edit:** Lead planner (or via PR to `dev` approved by human).
> **When to read:** Before writing any code, creating any module, or reviewing any PR.

## 1. Approved Stack and Pinned Runtime Targets

| Layer | Approved Choice | Version / Notes |
| --- | --- | --- |
| Language & Backend | Python `3.12`, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2 (`psycopg3`), Alembic | Pin exact versions in `pyproject.toml` + `uv.lock` in `S00`. Note: container/CI targets Python `3.12` (`Q-003`). |
| Domain Core | Pure Python (`dataclasses`, `enum`, `typing.Protocol`, `decimal.Decimal`, `datetime`) | Zero third-party framework, DB, HTTP, LLM, telemetry, Git, or K8s imports. |
| Worker | Python `3.12` standalone process (`python -m app.worker`) | Durable Postgres lease/outbox polling, OTel replay, Saga execution. |
| Database | PostgreSQL `16` | Single shared schema per environment; per-agent DB isolation locally. |
| Load Balancer | HAProxy `2.9+` (or `3.0`) | Active HTTP `/health/ready` checks across `api-1` and `api-2`. |
| Telemetry Stack | OpenTelemetry Collector `contrib`, Prometheus, Loki, Tempo | Real 3-signal ingestion + PromQL/LogQL/TraceQL live adapters (`R7`, `R9`, `R13`). |
| AI / Reasoning | Google Gemini API (`google-genai` via `Reasoning` port) + deterministic rules + fault adapter | `GEMINI_API_KEY` in `.env` only (`Q-005`). |
| Git & Sandbox | Local bare Git repo + Python PR/CI/sync-controller sandbox service (`infra/git-sandbox`) | Supports real branches, PRs, field-level diffs, CI checks, Argo/Flux sync windows (`R11`). |
| Frontend | Node `24 LTS`, `pnpm`, Vite, React `19`, TypeScript (`strict: true`), Tailwind CSS, shadcn/ui, TanStack Query, React Flow, Recharts, Lucide icons | Theme link (`Q-002`): `https://shadcnthemes.com/themes/github` |
| P1 Extensions | SimPy (`E01`), NumPy (`E03`/`E04`), Flower + scikit-learn `SGDClassifier` (`E04`), Hyperledger Besu QBFT 4-validator + Solidity `solc` pinned + `Web3.py` + `cryptography` AES-256-GCM (`E05`) | Disabled by default via `config/extensions.yaml` until tested (`X01–X07`). |
| P2 Notifications | `httpx` Telegram Bot API adapter (`notifications.telegram: false` by default) + fake local Bot API | Built last after `G5` and `E01–E05` (`Q-007`). |
| QA & Tooling | `pytest`, `pytest-asyncio`, `httpx` (TestClient), `ruff`, `mypy --strict`, `vitest`, `@testing-library/react`, `playwright`, GitHub Actions | CI runs on PRs to `dev` and pushes to `dev` / `main` (read-only check on `main`). |

## 2. Repository Layout

```text
app/
  core/                    # PURE HEXAGONAL DOMAIN CORE (NO external imports)
    domain/                # Entities, value objects, enums, state machine transitions
    ports/                 # Driven & driving Protocol interfaces (10 mandatory ports)
    policies/              # Strategy + Specification (exclusions, burn ladder, safety chain, guardrails)
    stages/                # Pipes & Filters 8 stages (collect..learn)
    events/                # Immutable domain events & CQRS event-sourcing projectors
  adapters/                # Driven & driving adapter implementations
    fixtures/              # Appendix A / §17 / §21 compact+corrected fixture reader & normalizer
    telemetry/             # OTel Collector emitter, PromQL/LogQL/TraceQL live query adapters
    changes/               # 4 change-source adapters (Git, GitOps sync, K8s audit, feature flags)
    reasoning/             # Gemini LLM adapter, deterministic rules adapter, llm-faults.json adapter
    git_remediation/       # Simulated-cluster adapter + Git PR/CI/sync Saga adapter
    storage/               # Postgres AuditStore, repositories, outbox, AES-256-GCM crypto helper
    notifications/         # In-app outbox notifier (P0) + optional Telegram notifier (P2)
  api/                     # FastAPI driving HTTP adapter (thin routes, RBAC, validation, error handler)
  worker/                  # Separate process: job leases, outbox dispatcher, self-heartbeat, Saga runner
  bootstrap/               # Composition root: reads config YAML + env, wires ports -> adapters
web/
  src/
    app/                   # Router, query/auth/theme providers, app shell
    components/            # Shared shadcn/ui primitives & cross-feature widgets
    features/              # overview/, topology/, incidents/, plans/, agent/, verification/, scenario-lab/, health/, learning-audit/, extensions/
    lib/                   # Typed API client, mock switch (VITE_USE_MOCKS), BST date formatter, tokens
infra/
  compose/                 # docker-compose.yml + profiles (core, blockchain)
  collector/               # otel-collector-config.yaml
  prometheus/              # prometheus.yml
  loki/                    # loki-config.yaml
  tempo/                   # tempo-config.yaml
  haproxy/                 # haproxy.cfg (health checks across api-1, api-2)
  git-sandbox/             # Local bare repo + simulated Argo/Flux sync controller + CI runner
  besu/                    # P1: 4-validator QBFT genesis & node configs
config/                    # slo.yaml, policies.yaml, roles.yaml, adapters.yaml, extensions.yaml
fixtures/                  # Official competition fixtures (S02)
extensions/                # P1 isolated modules: twin/, checkpoints/, learning/, federation/, ledger/
tests/                     # unit/, contract/, architecture/, replay/, chaos/, scenarios/, integration/
docs/                      # Specs, plans, adr/, c4/, evidence/
```

## 3. Hexagonal Architecture, Layer Rules & 10 Mandatory Patterns (§19)

1. **Strict Dependency Rule (build-failing test in `tests/architecture/test_hexagonal_boundaries.py`):**
   - `app/core/` MUST ONLY import Python standard library modules (`dataclasses`, `enum`, `typing`, `datetime`, `decimal`, `hashlib`, `json`, `re`, `uuid`, `math`) and other `app.core.*` modules.
   - `app/core/` MUST NEVER import `fastapi`, `starlette`, `pydantic`, `sqlalchemy`, `psycopg`, `httpx`, `requests`, `google`, `openai`, `anthropic`, `opentelemetry`, `git`, `kubernetes`, `simpy`, `numpy`, `sklearn`, `flwr`, `web3`, `cryptography`, `app.adapters`, `app.api`, `app.worker`, or `extensions`.
   - Adapters implement `app.core.ports` Protocols and translate vendor formats in an Anti-Corruption Layer at the boundary.
   - `app/bootstrap/` is the ONLY place that instantiates concrete adapters from `config/adapters.yaml` (enabling live config-only adapter swapping during judging).
2. **Backend API Flow:** `routes -> FastAPI dependency (auth/RBAC + validation) -> IncidentCommand port / service -> domain/stages -> driven ports -> repositories/adapters`. Controllers contain zero business logic and zero SQL.
3. **Ten Mandatory Design Patterns (§19):**
   - **Pipes and Filters:** 8 typed stage functions (`collect -> observe -> correlate -> attribute -> decide -> remediate -> verify -> learn`), any stage can terminate early with a recorded reason.
   - **Strategy + Specification:** Configurable SLI exclusion rules, `Occurrences` vs `Timeslices` budgeting, ladder policy, and autonomy level; each rule explains itself (`"removed 4,242 requests: rollout = canary"`).
   - **Chain of Responsibility:** Ordered safety gate (`human_recency -> emergency -> self_heal_ownership -> sync_window -> idempotency -> blast_radius -> autonomy_level -> approval`). Adding a guard requires zero edits to existing guards.
   - **State:** `IncidentStateMachine` in `app/core/domain/state_machine.py` enforces §9 transitions; illegal transitions raise domain errors by construction.
   - **Command + Saga:** Every remediation action has an `idempotency_key`, precondition, `execute`, and `undo`; Git-native Saga runs compensations in reverse order on failure.
   - **Transactional Outbox:** Domain events, action dispatches, and notifications are inserted in the same PostgreSQL transaction as state mutations.
   - **Event Sourcing + CQRS:** Append-only `domain_events` stream is authoritative; incident read views and agent trajectories are rebuilt via deterministic replay projectors.
   - **Anti-Corruption Layer:** External OTel/Prom/Loki/Tempo schemas, legacy/new Istio labels, and raw LLM JSON are normalized and validated at adapter boundaries only.
   - **Circuit Breaker, Bulkhead, Retry Budget:** Every outbound adapter wraps calls in bounded timeouts, retry budgets, concurrency bulkheads, and a circuit breaker (LLM outage opens breaker and falls back to deterministic rules + manual review without blocking telemetry/UI).
   - **Observer / Domain Events:** UI projections, audit store, and notifiers subscribe to emitted domain events; no stage calls UI or notification HTTP code directly.

## 4. Frontend Architecture & Theme Rules

- **Composition & Feature Ownership:** Route files in `web/src/app/` compose feature views only. Each feature folder owns its components, Zod types, and TanStack Query hooks. Shared primitives live in `web/src/components/`.
- **Required Screen States:** Every panel MUST render explicit **loading**, **empty**, **error**, **degraded** (when backend/LLM/Collector is down), and **data** states.
- **Theme & Styling (`Q-002`):** Official theme is `https://shadcnthemes.com/themes/github`, applied in `F01b`. Use shadcn semantic tokens (`bg-background`, `text-foreground`, `bg-card`, `text-destructive`, `border`, etc.) ONLY. Hard-coded hex/RGB colors are forbidden outside the theme CSS token definition file.
- **Contract-First Development:** All frontend hooks consume a typed client switched by `VITE_USE_MOCKS=true|false`. During Wave 1–2, frontend builds against contract-exact mocks matching `docs/API_REFERENCE.md`; `F06` removes mock mode by default and verifies live integration against HAProxy.

## 5. Authentication & 6-Role Server-Side RBAC (`Q-007`)

Seeded demo actors (no production PII; selectable via `POST /auth/switch-role` returning a signed HMAC/JWT token sent as `Authorization: Bearer <token>`, plus `X-Demo-Role` fallback only when `AUTH_DEV_HEADER=true` in local dev):

| Role | Seeded Actor ID | Allowed Mutating Actions |
| --- | --- | --- |
| `sre` | `sre-demo` | Replay scenarios (`POST /replay`), confirm/decline attribution, change severity (with reason), propose plans, trigger `retry_with_backoff` / `refresh` / `circuit_break` at L3, lower autonomy, press kill switch, take over agent, close verified incident (`RESOLVED`), record verification. |
| `platform_engineer` | `platform-demo` | All `sre` read actions + edit SLO config (`PUT /slo/{service}`), approve/edit/reject L2 & Git PR rollback plans (`POST /incidents/{id}/approvals`), execute approved mesh/Git actions, raise/lower autonomy `L0–L3`, press kill switch, close verified incident. |
| `service_owner` | `service-owner-demo` | Confirm/correct/decline attribution for owned services, supply `NEEDS_REVIEW` answers, edit/reject plans affecting owned service (cannot bypass `platform_engineer` approval on shared mesh objects). |
| `engineering_manager` | `manager-demo` | Read all budgets/incidents/calibration/reviews; generate post-incident review; approve `L2` budget-override escalation; cannot mutate mesh configs directly. |
| `viewer` | `viewer-demo` | Read-only access to non-restricted operational views (`/services`, `/slo`, `/observations`, `/incidents`, `/revisions`, `/history/*`, `/health/*`, `/alerts`). All mutating endpoints return `403`. |
| `security_reviewer` | `security-demo` | Read restricted `/security/events`, verify blockchain anchors/receipts/models (`E05`), inspect redacted audit exports, trigger `POST /notifications/test` (`P2`). Cannot approve mesh rollbacks or close incidents. |

Every protected endpoint declares its required permission in FastAPI dependencies and rejects unauthorized callers with HTTP `403` and the standard §12 error body naming the required permission and holding roles.

## 6. API & Data Conventions (§10–§12)

- **Paths:** Mandated §11 endpoints live verbatim at `/` (`GET /services`, `POST /incidents/{id}/actions`, etc.) with NO `/api/v1` prefix (`Q-007`).
- **Error JSON Shape (§12):**
  ```json
  {
    "error": "<UPPER_SNAKE_CODE>",
    "message": "<human readable>",
    "detail": "<what the caller can act on>"
  }
  ```
- **Exact Validation Order (§12):** `1. field presence & type (400/422)` → `2. identifier resolution (404)` → `3. idempotency check (200 replay)` → `4. authorisation & approval (403 / 409 APPROVAL_REQUIRED)` → `5. state & guard preconditions (409 INVALID_STATE_TRANSITION / RECENT_HUMAN_CHANGE / SELF_HEAL_CONFLICT / VERIFICATION_REQUIRED)`.
- **Timestamps:** Accept ISO 8601 with explicit offset (e.g. `2026-12-03T02:01:00+06:00`); normalize & store in UTC (`TIMESTAMPTZ`); serialize API responses in UTC ISO 8601 AND render UI timestamps in Bangladesh Standard Time (`UTC+06:00`, labeled `BST (UTC+6)`).
- **Precision & Arithmetic:** Use `int` counters and `decimal.Decimal` (or exact rational arithmetic) for SLI, error budget, and burn-rate calculations; forbid `NaN`/`Infinity` (`math.isfinite` check) everywhere.
- **AI & Guardrail Rule:** Code computes all numbers and enforces all 5 R16 guardrails (`Input`, `Tool`, `Output`, `Policy`, `Budget`) outside the LLM. Prompts are never security boundaries. Untrusted log/commit/PR/span strings are wrapped as inert data and scanned for injection.

## 7. Code & Testing Standards

- Python: `mypy --strict`, `ruff check` + `ruff format`, named exports in `__init__.py` / `index`, no `print()` (use `structlog` / JSON logger), no magic numbers (load limits from `config/`), target `<200` lines and hard limit `300` lines per file.
- TypeScript: `tsc --noEmit` (`strict: true`, `noImplicitAny: true`), ESLint, no `any`, no `console.log`, named exports, target `<200` lines / hard limit `300` lines per file.
- Tests: Every chunk includes unit tests (success, failure, auth, edge cases) and never skips or weakens assertions.

## 8. Environment Variables (`.env.example` keys only — never commit values)

`POSTGRES_URL`, `POSTGRES_TEST_URL`, `API_PORT`, `API_INSTANCE_ID`, `AUTH_SIGNING_SECRET`, `GEMINI_API_KEY`, `REASONING_ADAPTER` (`gemini|rules|fault`), `TELEMETRY_ADAPTER` (`fixture|live`), `REMEDIATION_ADAPTER` (`sim|git`), `OTEL_EXPORTER_OTLP_ENDPOINT`, `PROMETHEUS_URL`, `LOKI_URL`, `TEMPO_URL`, `GIT_SANDBOX_URL`, `FIELD_ENCRYPTION_KEY_B64`, `BESU_RPC_URL`, `BESU_SIGNER_KEY_FILE`, `TELEGRAM_BOT_TOKEN_FILE`, `VITE_API_BASE_URL`, `VITE_USE_MOCKS`.

## 9. Parallel Agent Port & Test Database Isolation

Each lane runs in its own git clone with isolated ports and database names so agents never collide:

| Lane | Local Postgres DB | Test DB | API-1 / API-2 Ports | HAProxy Port | Web Dev Port |
| --- | --- | --- | --- | --- | --- |
| Lane A | `cha_bagan_lane_a` | `cha_bagan_test_a` | `8101` / `8102` | `8100` | `5171` |
| Lane B | `cha_bagan_lane_b` | `cha_bagan_test_b` | `8201` / `8202` | `8200` | `5172` |
| Lane C | `cha_bagan_lane_c` | `cha_bagan_test_c` | `8301` / `8302` | `8300` | `5173` |
| Lane D | `cha_bagan_lane_d` | `cha_bagan_test_d` | `8401` / `8402` | `8400` | `5174` |
| Integration / Demo | `cha_bagan_dev` | `cha_bagan_test` | `8001` / `8002` | `8000` | `5170` |

## 10. Git Workflow

- Integration branch: `dev`. Production branch: `main` (human-only; agents NEVER commit, push, merge, or PR to `main`).
- Feature branches: `feat/<ID>-<slug>` (or `fix/<BUG-ID>-<slug>`) created from `dev`, squash-merged back into `dev` when green.
- Direct commits to `dev` allowed ONLY for claiming/completing rows in `docs/IMPLEMENTATION_PLAN.md`, appending to the Deviation Log, updating `docs/OPEN_QUESTIONS.md`, or updating `docs/BUGS.md`.
