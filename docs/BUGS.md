# Bug Tracker (`docs/BUGS.md`)

> **Purpose:** Central defect log maintained by the tester and fixed by owning lanes on `fix/<BUG-ID>-<slug>` branches.
> **Who may edit:** Tester agent (logs bugs, verifies fixes on `dev`), fixing agents (updates `Owner` and `Status`).
> **When to read:** Before claiming any new chunk (`auto` mode MUST claim open `Blocker` bugs before new chunks).

## Severity Definitions

- **Blocker:** Fails a mandated §11–§12 contract, breaks `dev` build/tests, violates hexagonal boundary (`tests/architecture`), causes data/state corruption or unsafe auto-execution, or fails a P0 scenario `A–R`. Must be fixed before new feature chunks.
- **High:** Fails a P0 acceptance criterion or edge case without breaking `dev` CI; must be fixed before `T02`/`T03` integration sign-off.
- **Medium:** P1/P2 defect, UI state gap (missing loading/empty/error state), or non-critical validation mismatch.
- **Low:** Minor UX polish, copy/label clarity, or doc typo.

## Claiming & Fixing Workflow

1. Set `Owner` to your `@handle` and `Status` to `IN_PROGRESS` directly on `dev` (`chore(bugs): claim BUG-###`).
2. Branch `fix/<BUG-ID>-<slug>` from `dev`.
3. Write a failing regression test proving the bug, fix the root cause, verify all tests + typecheck + lint pass, squash-merge into `dev`.
4. Set `Status` to `FIXED_PENDING_VERIFY`. Only the Tester marks `VERIFIED` after re-testing on `dev`.

## Bug Table

| ID | Severity | Chunk | REQ | Repro | Expected | Actual | Owner | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *(none yet)* | — | — | — | — | — | — | — | — |
