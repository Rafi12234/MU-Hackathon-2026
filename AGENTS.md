# AGENTS.md — CHA-BAGAN OPS AI

> **Purpose:** Single entry point and non-negotiable rules for AI coding agents and humans working in this repo.
> **Who may edit:** Lead planner (or approved via PR to `dev` with human sign-off).
> **When to read:** First, before claiming any chunk or writing any code.

**Deadline:** `2026-12-05 10:30 UTC+06:00` (Bangladesh Standard Time, UTC+6).

## 1. Mandatory Read Order

1. `AGENTS.md` (this file)
2. [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) — frozen contract & traceability (`REQ-*`, `EXT-*`)
3. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — stack, hexagonal boundaries, RBAC, ports, coding rules
4. [docs/API_REFERENCE.md](docs/API_REFERENCE.md) — mandated (§11–§12) and added HTTP contracts
5. [docs/DB_SCHEMA.md](docs/DB_SCHEMA.md) — authoritative PostgreSQL schema (must be `Status: APPROVED` before persistence work)
6. [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) — live board, lanes, dependencies, Deviation Log
7. Your assigned chunk file in `docs/plan/<area>/<ID>-<slug>.md` and its `## Read first` sections in [docs/inputs/problem-statement.pdf](docs/inputs/problem-statement.pdf) and [docs/inputs/master-plan.md](docs/inputs/master-plan.md)

## 2. Non-Negotiable Rules

1. **The Problem Statement is the contract.** Reproduce paths, methods, field names, casing, types, status codes, error shapes, auth, required architecture (§19), and deliverables (§15) exactly. Precedence: `problem-statement.pdf` (Part II §§17–21 overrides Part I §§1–16 where they conflict) → `master-plan.md` → `docs/OPEN_QUESTIONS.md` answers.
2. **No scope reduction.** Build all mandatory `R1–R17`, scenarios `A–R`, §19 patterns/tests/ADRs/C4, and P1/P2 scope unless a human explicitly cuts a P1/P2 item. Never fake features, stub mandatory behavior, or skip tests.
3. **Ask when unsure** — especially before any DB schema change, ambiguous API behavior, or auth/role change. Log questions and answers in [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md).
4. **Never block the pipeline.** Use `Contract` mocks (`VITE_USE_MOCKS=true` or port fakes) when an upstream interface is frozen; remove mocks in the designated integration chunk.
5. **`dev` is integration; `main` is production.** NEVER commit, push, merge, or open a PR to `main`. Only a human merges `dev` into `main`.
6. **No invented claims.** Every endpoint, metric, test result, and capability must trace to an input, an answered question, or a command you actually ran. Label demo data as synthetic. Never touch `docs/inputs/` or commit `docs/reference/`.

## 3. Repository Map

```text
app/
  core/          Pure domain logic, ports, policies, 8 stages, events (NO framework/DB/HTTP/LLM/Git imports)
  adapters/      Fixtures, OTel/Prom/Loki/Tempo, LLM/rules/fault, Git/simulated cluster, Postgres, notifications
  api/           FastAPI routes, RBAC, validation, error handler (2 instances behind HAProxy)
  worker/        Separate process: durable Postgres job/outbox lease loop, Saga, collector replay
  bootstrap/     Composition root (wires ports to adapters by config only)
web/             React + TypeScript + Vite + Tailwind CSS + shadcn/ui operator UI
infra/           Docker Compose, OTel Collector contrib, Prometheus, Loki, Tempo, HAProxy, Git sandbox, Besu QBFT
config/          SLO, policies, roles, adapter selection, extension feature flags
fixtures/        Official competition fixtures (A-H, corrected/, advanced/, agentic/)
extensions/      P1 modules: twin (E01), checkpoints (E02), learning/RL (E03), federation (E04), ledger/privacy (E05)
tests/           unit/, contract/, architecture/, replay/, chaos/, scenarios/, integration/
docs/            Planning, specs, ADRs (docs/adr/), C4 diagrams (docs/c4/), evidence (docs/evidence/)
```

## 4. Standard Commands (confirm exact targets in `Makefile` after `S00`)

- **Install:** `uv sync --all-extras` (or `pip install -e ".[dev]"`) and `pnpm --dir web install`
- **Infra up:** `docker compose up -d db collector metrics logs traces git lb`
- **Dev run:** `uvicorn app.api.main:app --reload` / `python -m app.worker` / `pnpm --dir web dev`
- **Typecheck:** `mypy app extensions` and `pnpm --dir web exec tsc --noEmit`
- **Lint:** `ruff check app extensions tests` and `pnpm --dir web lint`
- **Tests:** `pytest tests/architecture tests/unit tests/contract` and `pnpm --dir web test`
- **Build:** `pnpm --dir web build`

## 5. Git Workflow & Asking Protocol

- Work in your own separate clone; never share a working directory with another agent.
- Claim a chunk on `dev` by setting its row in [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) to `[~]` with your `@handle`, committing `chore(plan): claim <ID>`, and pushing to `dev`.
- Branch `feat/<ID>-<slug>` (or `fix/<BUG-ID>-<slug>`) from `dev`. One Conventional Commit per task box, tick the box, push branch.
- Rebase on `dev`, run chunk checks + typecheck + lint + tests, open PR to `dev` and squash-merge when green, then set board row to `[x]`.
- Direct commits to `dev` are ONLY allowed for your board row, Deviation Log, [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md), and [docs/BUGS.md](docs/BUGS.md).
- Blocked >10 min: log question in [docs/OPEN_QUESTIONS.md](docs/OPEN_QUESTIONS.md), mark `[!]` citing `Q-###`, push WIP branch, take another claimable chunk.

## 6. Definition of Done

A chunk is `[x]` ONLY when: all tasks in its chunk file are ticked, all `## Done when` commands pass on rebased `dev`, `mypy` + `ruff` + `tests/architecture` pass, affected docs (`API_REFERENCE.md` / `DB_SCHEMA.md` if applicable) are updated in the same commit, and code is squash-merged into `dev`.
