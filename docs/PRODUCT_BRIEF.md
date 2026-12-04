# Product Brief — CHA-BAGAN OPS AI

> **Purpose:** Concise product and architecture brief for Kolapata Pay's Autonomous Incident Attribution & Safe Recovery Platform.
> **Scope:** P0 (`R1–R17`, Scenarios `A–R`, §19 Patterns & Tests) + P1 (`E01–E05`) + P2 (optional notify-only Telegram).

## 1. Problem & Users

Kolapata Pay runs 8 core services (expanding to 22 in Scenario O) behind an Istio/Envoy service mesh (`gateway-edge -> payments-api -> {ledger-service, kyc-service, fx-rates-service}`) with GitOps-managed infrastructure. During incidents (bad `DestinationRule` pools, retry amplification storms, Canary regressions, Flux silent regressions, metastable retry loops, prompt-injected logs), on-call engineers face noisy alerts, misleading edge error rates, and unsafe auto-remediation risks.

**6 Seeded Operator Roles (`Q-007`):**
- `viewer`: Read-only access to SLOs, incidents, telemetry, and history.
- `service_owner`: Service-scoped attribution, review, and approval/rejection.
- `sre`: Triage, attribution, severity updates, L3 allowlisted actions, verification, closure, replay, and kill switch.
- `platform_engineer`: Full operational control including SLO configuration (`PUT /slo/{service}`), L2/L3 approvals, and notifications.
- `engineering_manager`: Escalation approvals and post-incident review generation.
- `security_reviewer`: Exclusive access to `GET /security/events` (DLP/encryption audit) and cryptographic anchor/receipt/model verification.

## 2. Core Capabilities (P0)

1. **Honest SLI/SLO & 4-Tier Burn-Rate Engine (`R1`, `R8`):** Computes edge SLI (`success / eligible`) from raw `request_observations` and `metric_series` with configurable exclusions (canary, rate-limit, retried attempts), per-rule overlaps, counterfactuals, and 4 paired burn tiers (`1h+5m @ 14.4x`, `6h+30m @ 6x`, `24h+2h @ 3x`, `72h+6h @ 1x`).
2. **Evidence-Backed Attribution (`R2`, `R10`):** Correlates Prometheus, Loki, Tempo, and 4 change sources (Git, GitOps sync, K8s audit, feature flags) to pinpoint exact `(object_kind, object_name, field, previous_value, current_value, change_event)` with `>=1` metric, log, trace, and ruled-out alternative, or abstains with `NEEDS_REVIEW`.
3. **Blast Radius & Severity (`R3`):** Directed dependency traversal, retry amplification (`attempts_per_failed_request` & `load_amplification`), and user-visible impact severity (`SEV-1`..`SEV-3`, `UNATTRIBUTED`).
4. **Safety Chain, Git-PR Saga & Verification Hold (`R4–R6`, `R11`, `R12`):** 8-link Chain of Responsibility safety gate (`human_recency -> emergency -> self_heal_ownership -> sync_window -> idempotency -> blast_radius -> autonomy_level -> approval`), Git PR/CI/sync Saga with reverse compensations, durable idempotent worker execution, and independent `cause_removed` vs `symptom_resolved` verification (detecting Case M metastable storms).
5. **Bounded Agent & 5 External Guardrails (`R15`, `R16`):** `Observe -> Plan -> Act -> Reflect` loop with `L0–L3` autonomy, full trajectory replay, kill switch (drops all incidents to `L0` in 1 step), and code-enforced Input/Tool/Output/Policy/Budget guardrails (blocking Case Q prompt injection & Case R loops).
6. **Self-Observability & HA (`R13`, `R14`, `R17`):** OTel-instrumented platform, 3 firing/clearing alerts, calibration & correction reuse, 2+ FastAPI replicas behind HAProxy + standalone durable worker on PostgreSQL.

## 3. Time & Data Conventions

- Storage: UTC `TIMESTAMPTZ` everywhere in PostgreSQL (`docs/DB_SCHEMA.md`).
- Display: Bangladesh Standard Time (`UTC+06:00`, `BST (+06:00)`).
- Synthetic/fixture data is always explicitly labeled; never invented.
