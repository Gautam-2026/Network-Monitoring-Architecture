# NetPulse frontend

From the project root, start the FastAPI application on `127.0.0.1:8000`
using the instructions in the root README. From this directory, run:

```powershell
npm install
npm run dev
```

The Vite development server proxies `/api/devices` to the backend's
`/devices` endpoint on port 8000 by default. To use a different backend
port, set `NETPULSE_API_URL` before starting Vite, for example:

```powershell
$env:NETPULSE_API_URL = "http://127.0.0.1:18080"
npm run dev -- --port 5180
```

Run `npm run build` to type-check and create the production build. The Vite
proxy is development-only; a production server must also proxy `/api` to
FastAPI, stripping the `/api` prefix.
