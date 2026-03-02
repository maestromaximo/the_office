# The Office

## Start

```bash
uvicorn app.main:app --reload
```

Open `http://localhost:8000/`.

## Codex OTEL Config

Add this to `C:\Users\aleja\.codex\config.toml`:

```toml
[otel]
environment = "the-office"
log_user_prompt = false

[otel.exporter."otlp-http"]
endpoint = "http://localhost:8000/api/otel/v1/logs"
protocol = "json"

[otel.trace_exporter."otlp-http"]
endpoint = "http://localhost:8000/api/otel/v1/traces"
protocol = "json"
```

## OTEL Debug Output

Incoming OTEL requests are printed to the server console and also saved to:

- `debug/otel/requests.jsonl`
- `debug/otel/unique_entries.json`
