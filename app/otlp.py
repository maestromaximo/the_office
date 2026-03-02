from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
import os
from typing import Any

from fastapi import HTTPException


DEFAULT_THREAD_ID_KEYS = (
    "conversation.id",
    "conversation_id",
    "conversationId",
    "thread_id",
    "threadId",
    "session.id",
    "session_id",
    "sessionId",
    "codex.thread.id",
    "codex.thread_id",
    "codex.session.id",
    "codex.session_id",
    "codex.conversation.id",
    "codex.conversation_id",
    "gen_ai.thread.id",
    "gen_ai.session.id",
    "gen_ai.conversation.id",
)
DEFAULT_DISPLAY_NAME_KEYS = (
    "session.name",
    "session_name",
    "sessionName",
    "conversation.name",
    "conversation_name",
    "conversationName",
)
DONE_MARKERS = (
    "turn.completed",
    "turn_complete",
    "response.completed",
    "response_complete",
    "task.completed",
    "task_complete",
    "agent.completed",
    "agent_complete",
    "completed",
    "complete",
    "finished",
    "done",
)
STATUS_KEYS = (
    "event.name",
    "event.kind",
    "event_name",
    "status",
    "status.code",
    "status_code",
    "state",
    "phase",
    "lifecycle",
    "action",
)


@dataclass(frozen=True)
class ThreadEvent:
    thread_id: str
    status: str
    display_name: str | None = None


@dataclass(frozen=True)
class _SignalEnvelope:
    name: str | None
    body: str | None
    attributes: dict[str, Any]


def decode_otlp_json(body: bytes, content_encoding: str | None) -> dict[str, Any]:
    payload = body
    if content_encoding and "gzip" in content_encoding.lower():
        try:
            payload = gzip.decompress(body)
        except OSError as exc:
            raise HTTPException(status_code=400, detail="Invalid gzip OTLP payload.") from exc

    if not payload:
        return {}

    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid OTLP JSON payload.") from exc

    if not isinstance(decoded, dict):
        raise HTTPException(status_code=400, detail="OTLP JSON payload must be an object.")
    return decoded


def parse_thread_events(signal: str, payload: dict[str, Any]) -> list[ThreadEvent]:
    if signal == "logs":
        envelopes = _iter_log_envelopes(payload)
    elif signal == "traces":
        envelopes = _iter_span_envelopes(payload)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported OTLP signal '{signal}'.")

    last_event_by_thread: dict[str, ThreadEvent] = {}
    for envelope in envelopes:
        if not _is_codex_thread_event(envelope):
            continue
        thread_id = _extract_thread_id(envelope.attributes)
        if not thread_id:
            continue

        event = ThreadEvent(
            thread_id=thread_id,
            status=_classify_status(envelope),
            display_name=_extract_display_name(envelope.attributes),
        )
        last_event_by_thread[thread_id] = event

    return list(last_event_by_thread.values())


def describe_signal_entries(signal: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    if signal == "logs":
        envelopes = _iter_log_envelopes(payload)
    elif signal == "traces":
        envelopes = _iter_span_envelopes(payload)
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported OTLP signal '{signal}'.")

    return [
        {
            "name": envelope.name,
            "body": envelope.body,
            "attributes": envelope.attributes,
        }
        for envelope in envelopes
    ]


def _iter_log_envelopes(payload: dict[str, Any]) -> list[_SignalEnvelope]:
    envelopes: list[_SignalEnvelope] = []
    for resource_logs in payload.get("resourceLogs", []):
        resource_attrs = _decode_attributes(resource_logs.get("resource", {}).get("attributes"))
        for scope_logs in resource_logs.get("scopeLogs", []):
            scope_attrs = _decode_attributes(scope_logs.get("scope", {}).get("attributes"))
            for log_record in scope_logs.get("logRecords", []):
                record_attrs = _decode_attributes(log_record.get("attributes"))
                attrs = {**resource_attrs, **scope_attrs, **record_attrs}
                if log_record.get("traceId"):
                    attrs.setdefault("trace_id", log_record.get("traceId"))
                if log_record.get("spanId"):
                    attrs.setdefault("span_id", log_record.get("spanId"))
                body = _coerce_text(_decode_any_value(log_record.get("body")))
                name = _coerce_text(
                    record_attrs.get("event.name")
                    or record_attrs.get("name")
                    or record_attrs.get("message")
                    or body
                )
                envelopes.append(_SignalEnvelope(name=name, body=body, attributes=attrs))
    return envelopes


def _iter_span_envelopes(payload: dict[str, Any]) -> list[_SignalEnvelope]:
    envelopes: list[_SignalEnvelope] = []
    for resource_spans in payload.get("resourceSpans", []):
        resource_attrs = _decode_attributes(resource_spans.get("resource", {}).get("attributes"))
        for scope_spans in resource_spans.get("scopeSpans", []):
            scope_attrs = _decode_attributes(scope_spans.get("scope", {}).get("attributes"))
            for span in scope_spans.get("spans", []):
                span_attrs = _decode_attributes(span.get("attributes"))
                attrs = {**resource_attrs, **scope_attrs, **span_attrs}
                if span.get("traceId"):
                    attrs.setdefault("trace_id", span.get("traceId"))
                if span.get("spanId"):
                    attrs.setdefault("span_id", span.get("spanId"))
                status = span.get("status") or {}
                if isinstance(status, dict):
                    code = status.get("code")
                    message = status.get("message")
                    if code is not None:
                        attrs.setdefault("status.code", code)
                    if message:
                        attrs.setdefault("status.message", message)
                name = _coerce_text(span.get("name"))
                envelopes.append(_SignalEnvelope(name=name, body=name, attributes=attrs))
    return envelopes


def _decode_attributes(items: Any) -> dict[str, Any]:
    if not isinstance(items, list):
        return {}

    decoded: dict[str, Any] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        key = item.get("key")
        if not isinstance(key, str) or not key:
            continue
        decoded[key] = _decode_any_value(item.get("value"))
    return decoded


def _decode_any_value(value: Any) -> Any:
    if not isinstance(value, dict):
        return value

    scalar_keys = (
        "stringValue",
        "boolValue",
        "intValue",
        "doubleValue",
        "bytesValue",
    )
    for key in scalar_keys:
        if key in value:
            return value[key]

    if "arrayValue" in value:
        values = value.get("arrayValue", {}).get("values", [])
        return [_decode_any_value(item) for item in values]

    if "kvlistValue" in value:
        kv_pairs = value.get("kvlistValue", {}).get("values", [])
        return {
            item["key"]: _decode_any_value(item.get("value"))
            for item in kv_pairs
            if isinstance(item, dict) and isinstance(item.get("key"), str)
        }

    return value


def _extract_thread_id(attributes: dict[str, Any]) -> str | None:
    configured_keys = _configured_keys("OFFICE_OTEL_THREAD_ID_KEYS", DEFAULT_THREAD_ID_KEYS)
    for key in configured_keys:
        value = _coerce_text(attributes.get(key))
        if value:
            return value
    return None


def _extract_display_name(attributes: dict[str, Any]) -> str | None:
    for key in _configured_keys("OFFICE_OTEL_THREAD_NAME_KEYS", DEFAULT_DISPLAY_NAME_KEYS):
        value = _coerce_text(attributes.get(key))
        if value:
            return value
    return None


def _is_codex_thread_event(envelope: _SignalEnvelope) -> bool:
    event_name = _coerce_text(envelope.attributes.get("event.name") or envelope.name)
    if event_name and event_name.startswith("codex."):
        return True
    return any(
        _coerce_text(envelope.attributes.get(key))
        for key in ("conversation.id", "conversation_id", "thread_id", "turn_id")
    )


def _classify_status(envelope: _SignalEnvelope) -> str:
    event_name = _coerce_text(envelope.attributes.get("event.name") or envelope.name)
    event_kind = _coerce_text(envelope.attributes.get("event.kind"))
    lowered_name = event_name.lower() if event_name else ""
    lowered_kind = event_kind.lower() if event_kind else ""

    if lowered_name == "codex.conversation_starts":
        return "started"
    if lowered_name == "codex.user_prompt":
        return "working"
    if lowered_name == "codex.api_request":
        return "working"
    if lowered_name == "codex.sse_event":
        if lowered_kind == "response.completed":
            return "completed"
        return "working"

    done_markers = _configured_keys("OFFICE_OTEL_DONE_MARKERS", DONE_MARKERS)
    candidates: list[str] = []
    if envelope.name:
        candidates.append(envelope.name.lower())
    if envelope.body:
        candidates.append(envelope.body.lower())
    for key in STATUS_KEYS:
        value = _coerce_text(envelope.attributes.get(key))
        if value:
            candidates.append(value.lower())

    for candidate in candidates:
        if any(marker in candidate for marker in done_markers):
            return "completed"

    return "working"


def _configured_keys(env_var: str, fallback: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(env_var, "").strip()
    if not raw:
        return fallback
    return tuple(part.strip() for part in raw.split(",") if part.strip()) or fallback


def _coerce_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return None
