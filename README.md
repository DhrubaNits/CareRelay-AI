# CareRelay AI

Human-approved hospital transfer coordination simulator using synthetic data.

## Local Backend Setup on Windows

This machine was validated with Python 3.14.2 through the Windows `py` launcher.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
py -m pip install -r backend\requirements.txt
py -m pytest backend\tests
py -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

If PowerShell blocks npm scripts, use `npm.cmd` instead of `npm`.

## Local Frontend Setup on Windows

```powershell
cd frontend
npm.cmd install
npm.cmd run build
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Optional API override:

```powershell
$env:VITE_API_BASE_URL="http://localhost:8000"
```

## API

- `GET /health`
- `POST /api/transfers/recommend`

All patient, hospital, capability, capacity, ETA, and transfer data in this repository is synthetic.
