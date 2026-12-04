# NetPulse

NetPulse is a small FastAPI modular-monolith scaffold for network-device monitoring.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

The API documentation is available at http://127.0.0.1:8000/docs.
Devices and alerts are stored in the local `netpulse.db` SQLite database and
remain available after a restart. Startup creates the tables if needed. Data
from the earlier in-memory version is not automatically migrated.

`GET /devices` returns all matching devices by default. It accepts optional
`status`, `device_type`, and case-insensitive `search` filters, plus `limit`
(1-100) and `offset` (0 or greater). Results are sorted by device ID before
pagination. Supplying an offset without a limit uses the default page size of
20; omitting both returns all matches.

`POST /devices` requires `device_id`, a nonblank `name`, a `device_type`
(`router`, `switch`, or `server`), and a valid IPv4 `ip_address`. `status` is
optional and defaults to `online`. A duplicate `device_id` returns HTTP 409;
successful registrations return HTTP 201 and are committed to SQLite.

`GET /analytics/devices` is read-only and returns device totals and grouped
counts, alert totals and counts per device, devices with repeated alerts, and
the latest alert for each device. Devices without alerts are included with a
zero alert count.

Run `python -m scripts.seed_demo_alerts` to insert three clearly marked
analytics demonstration alerts for the existing `RTR-101` and `SVR-102`
devices. The command is idempotent. Run `python -m scripts.seed_demo_alerts
--cleanup` to remove only those exact demo alert records; it does not modify
devices or other alerts.

Run `python -m scripts.seed_devices` from the project root to add the 15 demo
devices to the local database. Because the dataset has no device ID column, the
script uses each device name as its ID. Existing records matching a demo name
or IP address are skipped and never overwritten.

Uvicorn is the ASGI server and FastAPI is the ASGI application. ASGI supports
async endpoints such as the simulated probe, unlike the older synchronous WSGI
interface. The probe currently performs its synchronous SQLAlchemy lookup in
the async route, which can briefly block the event loop; this is a small-lab
trade-off. For production, move that lookup off the event loop or use an
async database driver.

## Structured logging

At startup NetPulse configures its named application loggers at INFO level
without changing Uvicorn's handlers. Each application event is a JSON line
with `event`, `level` and `timestamp` (UTC ISO 8601). For example:

```json
{"event":"request_completed","level":"info","timestamp":"2026-12-01T08:46:02.260069Z","request_id":"lab-trace-401","method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":14.65}
{"event":"device_status_changed","level":"info","timestamp":"2026-12-01T08:46:02.261119Z","request_id":"lab-trace-401","device_id":"d2ee14973d937d839d1da5afe8d166d6bccedc19f091df5402e58ea7145c67ea"}
{"event":"offline_alert_created","level":"info","timestamp":"2026-12-01T08:46:02.261644Z","request_id":"lab-trace-401","device_id":"d2ee14973d937d839d1da5afe8d166d6bccedc19f091df5402e58ea7145c67ea"}
```

`request_id` correlates events from one HTTP request; `device_id` identifies
the device involved across requests. Application logs contain the SHA-256
digest of a device ID, not the ID used in API requests. Digests permit
correlation but are not secret: predictable IDs can be guessed. Each response
includes `X-Request-ID`: a supplied ID is accepted only if it is 1-64 ASCII
letters, digits, underscores, or hyphens; otherwise a new ID is generated.
Request IDs are logged and should not contain secrets.

* **INFO** records registration and status events and one `request_completed`
  event per request, including method, route template (or unmatched path),
  status and middleware duration. The duration ends when the response is
  prepared, not after background tasks finish; their events can appear later.
* **WARNING** records handled device-not-found and duplicate-device errors.
* **ERROR** records unexpected exceptions with their type and stack-frame
  locations, without exception messages or local variables.

Application events exclude query strings and request bodies. Do not put
credentials in URL paths or log whole bodies, credentials, tokens, or personal
data. Exceptions are re-raised, so server-level logs may separately include
their messages; Uvicorn access logs can also contain raw paths and query
strings and should be configured appropriately.

Other context fields are excluded to avoid accidentally logging sensitive
data. Top-level fields named `password`, `token`, `api_key`, `authorization`,
or `secret` (case-insensitive) are retained only as `"***"`.

Redaction is a last-resort safety net, not permission to log whole request
bodies, personal data, or nested sensitive structures. It does not inspect
nested values, free-form messages, or fields with other names.

Registration requests, completed registrations, status changes, and
online-to-offline alert creation produce distinct events. For HTTP requests,
completed registration, status-change and alert events are logged only after
the request transaction commits. The existing alert behavior creates an alert
for either direction of a status transition.

## SQLite CRUD example

Run `python -m examples.sqlite_crud_demo` from the project root to demonstrate
create, read, update, and delete in a temporary database. It does not modify
`netpulse.db` or add a delete endpoint.

## Simulated probe example

From the project root, run `python -m examples.async_probe_demo` to compare
sequential and concurrent simulated probes. It does not contact real devices or
require a database.

## Tests

Run `python -m pytest -q` from the project root. SQLite tests use isolated
temporary database files, not the application's `netpulse.db`. The FastAPI
TestClient tests override the request-scoped database session and use the same
temporary database for application startup and requests.
