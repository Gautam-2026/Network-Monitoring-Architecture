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

Uvicorn is the ASGI server and FastAPI is the ASGI application. ASGI supports
async endpoints such as the simulated probe, unlike the older synchronous WSGI
interface. The probe currently performs its synchronous SQLAlchemy lookup in
the async route, which can briefly block the event loop; this is a small-lab
trade-off. For production, move that lookup off the event loop or use an
async database driver.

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
temporary database files, not the application's `netpulse.db`.
