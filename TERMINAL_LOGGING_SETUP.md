# Terminal Logging Setup - Uvicorn Console Output

## Issue
You want to see **console terminal messages** (like Uvicorn's standard output) when making API requests, NOT log files.

## Solution
To see **live terminal messages** when making requests from Swagger, start Uvicorn with the `--access-log` flag:

```bash
python -m uvicorn app.main:app --reload --access-log
```

This enables Uvicorn's HTTP access logging to the console/terminal.

## What You'll See in Terminal

When you make requests from Swagger, you'll see messages like:

```
INFO:     127.0.0.1:12345 - "GET /health HTTP/1.1" 200 OK
INFO:     127.0.0.1:12345 - "POST /devices HTTP/1.1" 201 Created
INFO:     127.0.0.1:12345 - "PATCH /devices/RTR-101/status HTTP/1.1" 200 OK
INFO:     127.0.0.1:12345 - "GET /devices HTTP/1.1" 200 OK
```

## Terminal Output Explained

Each line shows:
- **INFO**: Log level (Uvicorn's default informational message)
- **127.0.0.1:12345**: Client IP and port making the request
- **GET /health**: HTTP method and endpoint path
- **HTTP/1.1**: HTTP protocol version
- **200**: HTTP status code (OK)

## Status Codes You'll See

| Code | Meaning |
|------|---------|
| 200 | OK - Request succeeded |
| 201 | Created - Device successfully created |
| 404 | Not Found - Device doesn't exist |
| 409 | Conflict - Device already exists |
| 422 | Validation Error - Invalid request data |

## Full Command with All Options

```bash
# Terminal window - Run this to start the server with console logging
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --access-log

# This shows:
# - --reload: Auto-reload on code changes
# - --host 127.0.0.1: Bind to localhost
# - --port 8000: Use port 8000
# - --access-log: Show HTTP access logs in terminal
```

## Steps to Test

1. **Terminal 1 - Start Uvicorn with access logging:**
   ```bash
   python -m uvicorn app.main:app --reload --access-log
   ```

2. **Browser - Open Swagger:**
   ```
   http://127.0.0.1:8000/docs
   ```

3. **Make API Requests:**
   - Click "Try it out" on any endpoint
   - Execute a request (GET /health, POST /devices, etc.)

4. **Watch Terminal 1:**
   You'll see messages appear immediately:
   ```
   INFO:     127.0.0.1:xxxxx - "GET /health HTTP/1.1" 200 OK
   ```

## Example Workflow

### Terminal Output for POST /devices Request:

```
INFO:     127.0.0.1:54321 - "POST /devices HTTP/1.1" 201 Created
```

### Terminal Output for Error (Device Not Found):

```
INFO:     127.0.0.1:54321 - "GET /devices/INVALID HTTP/1.1" 404 Not Found
```

### Terminal Output for Error (Duplicate Device):

```
INFO:     127.0.0.1:54321 - "POST /devices HTTP/1.1" 409 Conflict
```

## Important Notes

- **No Log Files**: This setup shows console output ONLY, no log files are created
- **Real-Time**: Messages appear immediately in the terminal
- **Terminal Focus**: Keep terminal visible while using Swagger
- **Clean Code**: The application code has NO custom logging - just Uvicorn's default

## Code Status

✅ All custom logging removed
✅ Logs folder deleted
✅ Code reverted to original
✅ No log files will be created
✅ Only Uvicorn's terminal messages show

## Run It Now

```bash
cd "C:\Users\gautmish\OneDrive - Cisco\Desktop\Training Project\Phase_4_project\NetPulse - Network Monitoring Architecture"
python -m uvicorn app.main:app --reload --access-log
```

Then open http://127.0.0.1:8000/docs and make requests - watch the terminal!
