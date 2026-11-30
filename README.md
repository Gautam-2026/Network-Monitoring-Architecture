# NetPulse

NetPulse is a small FastAPI modular-monolith scaffold for network-device monitoring.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API documentation is available at http://127.0.0.1:8000/docs.
Devices and alerts are stored in memory and are cleared whenever the server
restarts, including reloads after code changes.

## Simulated probe example

From the project root, run `python -m examples.async_probe_demo` to compare
sequential and concurrent simulated probes. It does not contact real devices or
require a database.
