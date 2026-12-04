# API Reference (`docs/API_REFERENCE.md`)

> **Purpose:** Authoritative contract for all HTTP endpoints. Part 1 reproduces the mandated Problem Statement (§11–§12) endpoints and error shapes verbatim; Part 2 specifies added operational, P1 extension, and P2 notification endpoints.
> **Who may edit:** Lead planner (Part 1 frozen; Part 2 updated in the same commit as endpoint changes).
> **When to read:** Before implementing any API route, Pydantic schema, contract test, or frontend API hook.

**Base URL:** Mounted at `/` behind HAProxy (`http://localhost:8000` in integration, or lane port per `docs/ARCHITECTURE.md` §9). No `/api/v1` prefix (`Q-007`).

---

## Global Conventions (§12)

### Error Body Shape (Mandatory, Verbatim)
```json
{
  "error": "<CODE>",
  "message": "<human readable>",
  "detail": "<what the caller can act on>"
}
```

### Mandatory 5-Step Validation Order (§12)
1. **Field presence and type** (`400` / `422` `INVALID_INPUT`)
2. **Identifier resolution** (`404` `NOT_FOUND` — never substitute a valid identifier for an unknown service, mesh object, revision, or incident)
3. **Idempotency** (`200` replay with original outcome even if incident moved to `VERIFYING` or `RESOLVED`; records `action_replayed` without re-applying side effect)
4. **Authorisation and approval** (`403` `FORBIDDEN` naming required permission & holder role; `409` `APPROVAL_REQUIRED` naming approver role)
5. **State preconditions** (`409` `INVALID_STATE_TRANSITION`, `RECENT_HUMAN_CHANGE`, `SELF_HEAL_CONFLICT`, or `VERIFICATION_REQUIRED`)

### Mandatory Error & Replay Matrix (§12)

| Situation | HTTP Status | `error` Code | Required `detail` Content |
| --- | --- | --- | --- |
| Empty or invalid input | `400` or `422` | `INVALID_INPUT` | Explain which field needs correction |
| Unknown service, mesh object, revision or incident | `404` | `NOT_FOUND` | State referenced record not found; never coerce |
| Caller not permitted to perform action | `403` | `FORBIDDEN` | State required permission and which role holds it |
| Action requires approval not yet granted | `409` | `APPROVAL_REQUIRED` | Explain approval missing, name approver role, retain prior state |
| Transition invalid from current incident status | `409` | `INVALID_STATE_TRANSITION` | Explain conflict, name current status, retain prior state |
| Target changed by human too recently (<=30 min) or declared emergency | `409` | `RECENT_HUMAN_CHANGE` | Name human, time/age of change, and state left in; offer review |
| Self-healing GitOps controller owns target object | `409` | `SELF_HEAL_CONFLICT` | Name controller and conflict; route to Git PR Saga instead of direct write |
| Closure attempted with no recorded verification | `409` | `VERIFICATION_REQUIRED` | State verification must be recorded first (refusal recorded in audit) |
| Replay of already-applied idempotent action | `200` | *(original response)* | Return original outcome, record `action_replayed`, zero duplicate side effects |
| AI or telemetry source unavailable | `503` | `DEPENDENCY_UNAVAILABLE` | Preserve input, label degraded mode, show manual-review options |

---

## Part 1 — Mandated Endpoints (Frozen from Problem Statement §§11–12)

### 1. `GET /services`
- **Auth:** Any authenticated role (`viewer`+). **REQ:** `REQ-001`, `REQ-013`. **Owner:** `B06`.
- **Response (`200`):** Array of `{ id, name, owning_team, on_edge_path, dependencies, control_plane_objects }`.
- **Example Response:**
```json
[
  {
    "id": "payments-api",
    "name": "Payments API",
    "owning_team": "TEAM-PAYMENTS",
    "on_edge_path": true,
    "dependencies": ["ledger-service", "kyc-service", "fx-rates-service"],
    "control_plane_objects": ["Deployment/payments-api", "Rollout/payments-api"]
  }
]
```

### 2. `GET /slo`
- **Auth:** `viewer`+. **REQ:** `REQ-003`, `REQ-004`, `REQ-013`, `REQ-016`. **Owner:** `B06`.
- **Response (`200`):** Per-service `{ id, service, objective, window_days, exclusions, page_burn_rate, page_windows, latency_target_ms, low_traffic_min_requests, strategy, current_evaluation }` including numerator, denominator, exclusion counts/overlaps/counterfactuals, 4 paired tiers, and remaining budget.

### 3. `GET /observations`
- **Auth:** `viewer`+. **Query params:** `service?`, `run_id?`, `window_start?`, `window_end?`, `kind?` (`request|metric|log|span`), `limit?` (bounded). **REQ:** `REQ-002`, `REQ-013`, `REQ-017`. **Owner:** `B06`.
- **Response (`200`):** `{ requests, metrics, logs, spans, query_records, gaps }`.

### 4. `GET /incidents`
- **Auth:** `viewer`+. **Query params:** `severity?`, `status?`, `service?`. **REQ:** `REQ-012`, `REQ-013`. **Owner:** `B06`.
- **Response (`200`):** List of `{ id, summary, severity, severity_reason, status, decision_state, attributed_cause, blast_radius, error_budget_consumed, error_budget_remaining, created_at, updated_at }`.

### 5. `GET /incidents/{id}`
- **Auth:** `viewer`+. **REQ:** `REQ-005`, `REQ-012`, `REQ-013`. **Owner:** `B06`.
- **Response (`200`):** Full detail `{ incident, indicator, attribution, evidence_links, query_records, blast_radius, plans, approvals, verifications, trajectory, history }`. `404 NOT_FOUND` if unknown ID.

### 6. `POST /incidents/{id}/attribution`
- **Auth:** `sre`, `platform_engineer`, `service_owner`. **REQ:** `REQ-005`, `REQ-013`. **Owner:** `B09`.
- **Worked Request Body (PS §12 verbatim):**
```json
{
  "object_kind": "DestinationRule",
  "object_name": "ledger-service",
  "field": "trafficPolicy.connectionPool.tcp.maxConnections",
  "previous_value": "200",
  "current_value": "20",
  "change_event": "a41f9c2",
  "actor": "sre-demo",
  "ruled_out": [
    "ledger-service pod failure: all 8 replicas Ready, no restarts in window",
    "client-side timeout: p99 latency 380ms, no deadline breach in traces"
  ]
}
```
- Also accepts `{ "action": "decline", "actor": "...", "missing_evidence": [...], "question": "..." }` to move to `NEEDS_REVIEW` and record `cause_declined`.
- **Response (`200`):** `{ incident_id, status: "ATTRIBUTED" | "NEEDS_REVIEW", decision_state, attribution, event_id }`.
- **Errors:** `400/422 INVALID_INPUT`, `404 NOT_FOUND`, `403 FORBIDDEN`, `409 INVALID_STATE_TRANSITION`.

### 7. `PATCH /incidents/{id}`
- **Auth:** `sre`, `platform_engineer`. **REQ:** `REQ-006`, `REQ-012`, `REQ-013`. **Owner:** `B06`.
- **Request:** `{ severity?, severity_reason?, status?: "NEEDS_REVIEW" | "ATTRIBUTING" | "PLANNING", reason, actor }`. (Supports authorized severity update, reopening `RESOLVED -> ATTRIBUTING` with reason, or resuming `ESCALATED -> PLANNING`).
- **Response (`200`):** Updated incident summary + recorded `severity_changed` / `incident_reopened` event.

### 8. `POST /incidents/{id}/plans`
- **Auth:** `sre`, `platform_engineer`. **REQ:** `REQ-007`, `REQ-013`. **Owner:** `B10`.
- **Request:** `{ actions: [{ ladder_level, action, target, args, idempotency_class, reversibility, blast_radius, precondition_version? }], actor }`.
- **Response (`201`):** `{ plan_id, incident_id, status, actions, safety_gate_results, requires_approval }`.

### 9. `POST /incidents/{id}/approvals`
- **Auth:** `platform_engineer` (or `service_owner` for service-scoped review/rejection; `engineering_manager` for escalation). **REQ:** `REQ-007`, `REQ-013`, `REQ-023`. **Owner:** `B10`.
- **Request:** `{ plan_id, action_id?, decision: "approved" | "edited" | "rejected" | "escalated", args_digest, edited_actions?, rationale, actor }`.
- **Response (`200`):** `{ plan_id, approval_state, incident_status, event_id }`.

### 10. `POST /incidents/{id}/actions`
- **Auth:** `sre` (L3 allowlisted only), `platform_engineer` (approved L2/L3). **REQ:** `REQ-008`, `REQ-013`. **Owner:** `B10`.
- **Worked Failing Request Body (PS §12 verbatim — must return `409` & record `action_refused`):**
```json
{
  "plan_id": "PLAN-009",
  "action_id": "ACT-003",
  "action": "roll_back",
  "target": "DestinationRule/ledger-service",
  "actor": "auto-agent",
  "idempotency_key": "revert-ledger-maxconn"
}
```
- **Response (`202` queued / `200` replay):** `{ action_id, idempotency_key, status, replayed: bool, outbox_job_id, original_outcome? }`.
- **Errors:** `400/422`, `404`, `403`, `409 APPROVAL_REQUIRED`, `409 RECENT_HUMAN_CHANGE`, `409 SELF_HEAL_CONFLICT`, `409 INVALID_STATE_TRANSITION`.

### 11. `POST /incidents/{id}/verification`
- **Auth:** `sre`, `platform_engineer`. **REQ:** `REQ-009`, `REQ-020`, `REQ-013`. **Owner:** `B10`.
- **Request:** `{ cause_removed: bool, symptom_resolved: bool, hold_seconds, coverage_pct, before_sli, after_sli, actor, note? }`.
- **Response (`200`):** `{ incident_id, status: "VERIFYING" | "PLANNING" | "ESCALATED", cause_removed, symptom_resolved, metastable_storm_detected, event_id }`.

### 12. `POST /incidents/{id}/closure`
- **Auth:** `sre`, `platform_engineer`. **REQ:** `REQ-009`, `REQ-012`, `REQ-013`. **Owner:** `B10`.
- **Request:** `{ recovery_summary, error_budget_consumed, actor, note }`.
- **Response (`200`):** `{ incident_id, status: "RESOLVED", error_budget_consumed, closure_event_id }`.
- **Errors:** `409 VERIFICATION_REQUIRED` if no verified recovery (`cause_removed && symptom_resolved`) exists (and records refusal event).

### 13. `GET /revisions`
- **Auth:** `viewer`+. **Query params:** `repository?`, `path?`, `source?` (`git|gitops|k8s_audit|feature_flag`), `window_start?`, `window_end?`. **REQ:** `REQ-005`, `REQ-013`, `REQ-018`. **Owner:** `B09`.
- **Response (`200`):** `{ revisions: [...], sources_searched: ["git","gitops","k8s_audit","feature_flag"] }`.

### 14. `GET /history/{entity_id}`
- **Auth:** `viewer`+. **REQ:** `REQ-012`, `REQ-013`. **Owner:** `B06`.
- **Response (`200`):** Ordered append-only `HistoryEvent[]` (`id, entity_id, event_type, stage, actor, role, timestamp, note, before_value, after_value, evidence_ids`).

---

## Part 2 — Added Operational, P1 Extension & P2 Endpoints

| Method & Path | Auth | Purpose & Reason | REQ / EXT | Owner |
| --- | --- | --- | --- | --- |
| `POST /auth/switch-role` | Public demo endpoint | Switches active seeded role (`sre`, `platform_engineer`, `service_owner`, `engineering_manager`, `viewer`, `security_reviewer`) and issues signed token. | REQ-014 | B06 |
| `GET /auth/me` | Authenticated | Returns current actor ID, role, and permission list. | REQ-014 | B06 |
| `PUT /slo/{service}` | `platform_engineer` | Updates SLO objective, window, exclusions, latency target, or strategy in DB without re-ingesting telemetry and triggers immediate recomputation. | REQ-004, REQ-016 | B06 |
| `POST /replay` | `sre`, `platform_engineer` | Replays a scenario (`A–R` or custom run) through fixture or live OTel Collector pipeline without overwriting prior incident history. | REQ-015, REQ-026 | B14 |
| `POST /agent/control` | `sre`, `platform_engineer` | Controls bounded agent: `{ incident_id?, command: "set_autonomy" \| "kill_switch" \| "take_over" \| "resume", autonomy_level?: "L0".."L3", actor, rationale }`. Kill switch drops all incidents to `L0` within 1 step. | REQ-023 | B14 |
| `GET /events?after={seq}` | `viewer`+ | Incremental event stream polling for UI CQRS projections. | REQ-012, REQ-026 | B06 |
| `GET /health/live` | Public | Process liveness probe (`200` while FastAPI process is responsive). | REQ-025 | B06 |
| `GET /health/ready` | Public | Dependency-aware readiness probe checking PostgreSQL, worker heartbeat, and adapter health (`503` if DB unreachable so HAProxy stops routing). | REQ-025 | B06 |
| `GET /metrics` | Public / Prometheus | Exposes platform self-observability Prometheus metrics (`R13`). | REQ-021 | B12 |
| `GET /alerts` | `viewer`+ | Returns firing/cleared state and history for the 3 mandatory R13 alerts + dead-man's switch + degraded flags. | REQ-021 | B12 |
| `GET /learning/calibration` | `viewer`+ | Returns R14 precision, correct-abstention rate, evidence-path validity with denominators, and stored operator corrections. | REQ-022 | B11 |
| `POST /incidents/{id}/post-incident-review` | `sre`, `engineering_manager`, `platform_engineer` | Generates & persists R14 post-incident review from real event history. | REQ-022 | B11 |
| `GET /incidents/{id}/twin-runs` | `viewer`+ | Lists P1 `E01` Digital Twin baseline vs candidate simulations (read-only). | EXT-001 | B15 |
| `GET /actions/{id}/checkpoints` | `viewer`+ | Lists P1 `E02` checkpoints and progressive expansion steps. | EXT-002 | B15 |
| `GET /learning/rl` | `viewer`+ | Returns P1 `E03` Q-learning transitions, held-out comparison, and frozen policy version. | EXT-003 | B16 |
| `GET /learning/federation` | `viewer`+ | Returns P1 `E04` FL rounds, client/global holdout metrics, and frozen classifier hash. | EXT-004 | B16 |
| `GET /audit/anchors/{id}`, `POST /audit/anchors/{id}/verify` | `viewer`+ / `security_reviewer` | P1 `E05-C` `AuditAnchor` status and read-only cryptographic verification. | EXT-006 | B17 |
| `GET /audit/receipts/{id}`, `POST /audit/receipts/{id}/verify` | `viewer`+ / `security_reviewer` | P1 `E05-D` `ApprovalReceipt` status and read-only verification. | EXT-007 | B17 |
| `GET /learning/models/{id}/registry`, `POST /learning/models/{id}/verify` | `viewer`+ / `security_reviewer` | P1 `E05-D` `ModelRegistry` status and read-only verification. | EXT-007 | B17 |
| `GET /security/events` | `security_reviewer` | RBAC-restricted P1 `E05-A/B` DLP allow/deny & encryption audit events (`403` for other roles). | EXT-005 | B17 |
| `GET /notifications`, `POST /notifications/test` | `viewer`+ / `security_reviewer`, `platform_engineer` | P0 in-app outbox view + P2 `TEST` notification trigger through `Notification` port. | EXT-009 | B18 |
