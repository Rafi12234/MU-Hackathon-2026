"""Live TraceQL TraceQuery adapter with orphan CLIENT span detection and circuit breaker."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.adapters.telemetry import (
    CircuitBreaker,
    EvidenceBatch,
    EvidenceGap,
    IncidentQueryBudget,
    QueryRecord,
    TraceSpan,
)
from app.adapters.telemetry.otel_replayer import normalize_attributes


class TempoTraceAdapter:
    """Live TraceQL adapter implementing the TraceQuery port (R9)."""

    def __init__(
        self,
        base_url: str = "http://localhost:3200",
        *,
        budget: IncidentQueryBudget | None = None,
        breaker: CircuitBreaker | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._budget = budget or IncidentQueryBudget()
        self._breaker = breaker or CircuitBreaker()
        self._external_client = client

    def _build_url(self, traceql: str, trace_id: str | None) -> str:
        if trace_id:
            return f"{self._base_url}/api/traces/{trace_id}"
        return f"{self._base_url}/api/search?{urlencode({'q': traceql})}"

    async def _fetch_traces(
        self, traceql: str, start: datetime, end: datetime, trace_id: str | None, limit: int
    ) -> dict[str, Any]:
        timeout = self._budget.bounds.timeout_seconds
        if trace_id:
            url = f"{self._base_url}/api/traces/{trace_id}"
            params: dict[str, str] = {}
        else:
            url = f"{self._base_url}/api/search"
            params = {
                "q": traceql,
                "start": str(int(start.timestamp())),
                "end": str(int(end.timestamp())),
                "limit": str(limit),
            }
        if self._external_client is not None:
            resp = await self._external_client.get(url, params=params, timeout=timeout)
            resp.raise_for_status()
            return dict(resp.json())
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return dict(resp.json())

    @staticmethod
    def _parse_spans(payload: dict[str, Any], default_service: str) -> list[TraceSpan]:
        spans: list[TraceSpan] = []
        raw_spans = payload.get("spans", [])
        for item in raw_spans:
            raw_attrs = {str(k): str(v) for k, v in item.get("attributes", {}).items()}
            norm_attrs = normalize_attributes(raw_attrs)
            status_str = norm_attrs.get("http.response.status_code")
            http_status = int(status_str) if status_str and status_str.isdigit() else None
            start_ns = int(item.get("startTimeUnixNano", 0))
            end_ns = int(item.get("endTimeUnixNano", start_ns))
            spans.append(
                TraceSpan(
                    trace_id=str(item.get("traceId", "")),
                    span_id=str(item.get("spanId", "")),
                    parent_span_id=item.get("parentSpanId"),
                    service=str(item.get("serviceName", default_service)),
                    operation=str(item.get("name", "unknown")),
                    kind=str(item.get("kind", "SERVER")),
                    status_code=str(item.get("status", "UNSET")),
                    http_status=http_status,
                    start_time=datetime.fromtimestamp(start_ns / 1_000_000_000, tz=UTC),
                    duration_ms=max(0.0, (end_ns - start_ns) / 1_000_000.0),
                    request_id=norm_attrs.get("x-request-id") or norm_attrs.get("request_id"),
                    attributes=norm_attrs,
                    raw_attributes=raw_attrs,
                )
            )
        return spans

    @staticmethod
    def detect_orphan_client_spans(spans: list[TraceSpan]) -> list[TraceSpan]:
        """Return CLIENT spans whose span_id has no child span in the same trace."""
        parent_ids_by_trace: dict[str, set[str]] = {}
        for span in spans:
            if span.parent_span_id is not None:
                parent_ids_by_trace.setdefault(span.trace_id, set()).add(span.parent_span_id)
        return [
            span
            for span in spans
            if span.kind.upper() == "CLIENT"
            and span.span_id not in parent_ids_by_trace.get(span.trace_id, set())
        ]

    async def query(
        self,
        service: str,
        start: datetime,
        end: datetime,
        *,
        incident_id: str = "default",
        trace_id: str | None = None,
        traceql_override: str | None = None,
        limit: int = 200,
    ) -> EvidenceBatch:
        """Execute a bounded TraceQL query and return an EvidenceBatch."""
        traceql = traceql_override or (
            f'{{trace:id="{trace_id}"}}'
            if trace_id
            else f'{{resource.service.name="{service}"}}'
        )
        clickable_url = self._build_url(traceql, trace_id)

        window_err = self._budget.validate_window(start, end)
        if window_err is not None:
            qr = QueryRecord(
                backend="tempo",
                query_text=traceql,
                interval_start=start,
                interval_end=end,
                clickable_url=clickable_url,
                error=window_err,
            )
            return EvidenceBatch(
                queries=(qr,),
                gaps=(
                    EvidenceGap(
                        gap_type="QUERY_BUDGET_EXCEEDED",
                        backend="tempo",
                        description=window_err,
                        degraded=True,
                    ),
                ),
                degraded=True,
            )

        if not self._budget.try_consume(incident_id):
            msg = f"Per-incident query budget exhausted for incident={incident_id}"
            qr = QueryRecord(
                backend="tempo",
                query_text=traceql,
                interval_start=start,
                interval_end=end,
                clickable_url=clickable_url,
                error=msg,
            )
            return EvidenceBatch(
                queries=(qr,),
                gaps=(
                    EvidenceGap(
                        gap_type="QUERY_BUDGET_EXCEEDED",
                        backend="tempo",
                        description=msg,
                        degraded=True,
                    ),
                ),
                degraded=True,
            )

        if not self._breaker.allow_request():
            msg = "Tempo circuit breaker is OPEN"
            qr = QueryRecord(
                backend="tempo",
                query_text=traceql,
                interval_start=start,
                interval_end=end,
                clickable_url=clickable_url,
                error=msg,
            )
            return EvidenceBatch(
                queries=(qr,),
                gaps=(
                    EvidenceGap(
                        gap_type="BACKEND_UNAVAILABLE",
                        backend="tempo",
                        description=msg,
                        degraded=True,
                    ),
                ),
                degraded=True,
            )

        capped_limit = min(limit, self._budget.bounds.max_limit)
        t0 = time.monotonic()
        try:
            async with self._budget.semaphore:
                payload = await self._fetch_traces(traceql, start, end, trace_id, capped_limit)
            self._breaker.record_success()
        except (httpx.HTTPError, ValueError) as exc:
            self._breaker.record_failure()
            elapsed = (time.monotonic() - t0) * 1000.0
            qr = QueryRecord(
                backend="tempo",
                query_text=traceql,
                interval_start=start,
                interval_end=end,
                clickable_url=clickable_url,
                error=str(exc),
                duration_ms=elapsed,
            )
            return EvidenceBatch(
                queries=(qr,),
                gaps=(
                    EvidenceGap(
                        gap_type="BACKEND_UNAVAILABLE",
                        backend="tempo",
                        description=f"Tempo query failed: {exc}",
                        degraded=True,
                    ),
                ),
                degraded=True,
            )

        elapsed = (time.monotonic() - t0) * 1000.0
        spans = self._parse_spans(payload, service)[:capped_limit]
        orphan_clients = self.detect_orphan_client_spans(spans)
        gaps: list[EvidenceGap] = []
        for orphan in orphan_clients:
            gaps.append(
                EvidenceGap(
                    gap_type="ORPHAN_CLIENT_SPAN",
                    backend="tempo",
                    description=(
                        f"Orphan CLIENT span {orphan.span_id} in trace {orphan.trace_id} "
                        f"(service={orphan.service}, status={orphan.http_status}) "
                        "has no downstream SERVER span"
                    ),
                    degraded=False,
                    recoverable=False,
                )
            )
        if not spans:
            gaps.append(
                EvidenceGap(
                    gap_type="EMPTY_RESULT",
                    backend="tempo",
                    description=f"TraceQL returned 0 spans for service={service}",
                    degraded=False,
                    recoverable=True,
                )
            )

        qr = QueryRecord(
            backend="tempo",
            query_text=traceql,
            interval_start=start,
            interval_end=end,
            clickable_url=clickable_url,
            result_ids=tuple(f"{s.trace_id}:{s.span_id}" for s in spans),
            duration_ms=elapsed,
        )
        return EvidenceBatch(
            traces=tuple(spans),
            queries=(qr,),
            gaps=tuple(gaps),
            degraded=False,
        )
