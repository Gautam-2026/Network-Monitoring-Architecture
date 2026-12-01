# How to See Terminal Logs in Swagger

## The Issue You Had
You were making API requests in Swagger but **not seeing any terminal messages** in your running Uvicorn server console.

## Why This Happened
Uvicorn's HTTP access logging is **disabled by default**. You needed to start it with a special flag.

---

## ✅ The Solution (3 Simple Steps)

### Step 1: Open Terminal/PowerShell

Navigate to your NetPulse project folder:

```powershell
cd "C:\Users\gautmish\OneDrive - Cisco\Desktop\Training Project\Phase_4_project\NetPulse - Network Monitoring Architecture"
```

### Step 2: Start Uvicorn WITH the --access-log flag

```bash
python -m uvicorn app.main:app --reload --access-log
```

**Key point:** The `--access-log` flag is what enables terminal messages!

You should see:
```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

### Step 3: Make Requests in Swagger

1. Open browser: `http://127.0.0.1:8000/docs`
2. Click on any endpoint (e.g., GET /health)
3. Click "Try it out"
4. Click "Execute"

### Step 4: Watch Your Terminal!

You'll see messages like:

```
INFO:     127.0.0.1:12345 - "GET /health HTTP/1.1" 200 OK
INFO:     127.0.0.1:12345 - "POST /devices HTTP/1.1" 201 Created
INFO:     127.0.0.1:12345 - "PATCH /devices/RTR-101/status HTTP/1.1" 200 OK
```

---

## 📊 Understanding Terminal Output

Each line shows:

| Part | Meaning |
|------|---------|
| `INFO` | Log level (informational) |
| `127.0.0.1:12345` | Your client IP and port |
| `GET` | HTTP method |
| `/health` | Endpoint path |
| `HTTP/1.1` | Protocol version |
| `200` | Status code |
| `OK` | Status message |

---

## 🔍 Common Status Codes

| Code | Meaning | Example |
|------|---------|---------|
| **200** | Success ✅ | `GET /devices` works |
| **201** | Created ✅ | Device successfully added |
| **404** | Not Found ❌ | Device doesn't exist |
| **409** | Conflict ❌ | Device already exists |
| **422** | Validation Error ❌ | Bad request data |

---

## ⚠️ What Changed?

✅ **NO code changes** - Your application stays the same  
✅ **NO log files created** - Messages appear only in terminal  
✅ **NO custom logging** - Just Uvicorn's built-in feature  
✅ **Real-time output** - Messages appear instantly  

---

## 🎯 Complete Example Workflow

### Terminal 1 (Start Server):
```bash
$ python -m uvicorn app.main:app --reload --access-log
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete.
```

### Browser (Make Requests):
1. Go to: `http://127.0.0.1:8000/docs`
2. Click GET `/health` → "Try it out" → "Execute"

### Terminal 1 (Sees Request):
```
INFO:     127.0.0.1:54321 - "GET /health HTTP/1.1" 200 OK
```

### Browser (Shows Response):
```json
{
  "status": "healthy"
}
```

---

## 🚨 If You Don't See Messages

**Check your terminal command:**
- ❌ Wrong: `python -m uvicorn app.main:app --reload`
- ✅ Correct: `python -m uvicorn app.main:app --reload --access-log`

The `--access-log` flag is **essential**!

---

## 📝 All Available Flags

```bash
# Full command with all options
python -m uvicorn app.main:app \
  --reload \                    # Auto-reload on code changes
  --host 127.0.0.1 \           # Bind to localhost
  --port 8000 \                # Use port 8000
  --access-log                 # Show HTTP access logs ← IMPORTANT!
```

---

## 🧪 Test It Now

### Quick Test:
1. Terminal: `python -m uvicorn app.main:app --reload --access-log`
2. Browser: `http://127.0.0.1:8000/docs`
3. Click "GET /health" → "Execute"
4. Check terminal for `INFO: 127.0.0.1:xxxxx - "GET /health HTTP/1.1" 200 OK`

### More Complex Test:
```
1. POST /devices (Create device)        → 201 Created
2. GET /devices (List all)              → 200 OK
3. GET /devices/{id} (Get one)          → 200 OK
4. PATCH /devices/{id}/status (Update)  → 200 OK
5. GET /devices/summary (Count)         → 200 OK
```

Each request will show in your terminal!

---

## ✨ Why This Is Better

| Feature | Log Files | Terminal |
|---------|-----------|----------|
| **Real-time** | ❌ Delayed | ✅ Instant |
| **Always visible** | ❌ Hidden in files | ✅ Right there |
| **Easy to read** | ❌ Cluttered | ✅ Clean format |
| **No cleanup** | ❌ Files accumulate | ✅ Disappears on restart |
| **Perfect for dev** | ❌ No | ✅ Yes! |

---

## 📌 Remember

- **Command:** `python -m uvicorn app.main:app --reload --access-log`
- **Flag:** `--access-log` ← Don't forget this!
- **Result:** See every request in your terminal
- **Benefit:** Understand what's happening in real-time

---

**Start your server now and watch the terminal magic! 🚀**
