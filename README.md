# CareRelay AI

CareRelay AI is a human-approved hospital transfer coordination simulator using synthetic data. It helps a transfer coordinator review operational receiving-hospital options when a synthetic sending hospital cannot provide a clinician-confirmed specialty, procedure, bed type, and urgency.

This is not an autonomous medical diagnosis, treatment, emergency-dispatch, reservation, or real hospital integration system.

## Architecture Overview

- Backend: Python, FastAPI, Pydantic, JSON seed data
- Frontend: React, Vite, TypeScript, native `fetch`
- Explanation: OpenAI Responses API with structured Pydantic output
- Hospital intelligence boundary: official Python MCP SDK with FastMCP tools
- Tests: Pytest and Playwright

The main user workflow remains `POST /api/transfers/recommend`. The backend first runs deterministic eligibility and ranking. It then attaches an operational explanation from GPT-5.6 when configured, or a deterministic fallback when unavailable.

## Deterministic Versus AI Responsibilities

Deterministic code is solely responsible for:

- Hospital eligibility
- Rejection decisions
- Scoring
- Ranking
- Selecting the recommended hospital
- Requiring human approval

GPT-5.6 is allowed only to:

- Explain the evidence-backed deterministic recommendation
- Summarize deterministic rejection reasons
- Describe operational trade-offs
- Generate a concise coordinator briefing

GPT-5.6 must not diagnose, provide treatment instructions, change requirements, recommend an ineligible hospital, approve a transfer, reserve a bed, or claim access to real patient or hospital data.

## MCP Tools

The MCP server exposes synthetic evidence only:

- `search_hospitals`
- `get_hospital_capabilities`
- `check_hospital_capacity`
- `get_transfer_eta`
- `get_transfer_protocol`

The tools use the existing hospital service and JSON dataset. Ranking remains in `backend/app/services/ranking_service.py`.

Run the MCP server over stdio:

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.mcp.server
```

Inspect with the MCP Inspector:

```powershell
cd backend
npx.cmd -y @modelcontextprotocol/inspector ..\.venv\Scripts\python.exe -m app.mcp.server
```

## Environment

Create a local `.env` from [.env.example](.env.example) if needed. Do not commit `.env`.

```powershell
OPENAI_API_KEY=
OPENAI_MODEL=
VITE_API_BASE_URL=http://localhost:8000
```

Default OpenAI model identifier in code: `gpt-5.6`.

If `OPENAI_MODEL` is set, it overrides the default. Valid GPT-5.6 family choices for this project are `gpt-5.6`, `gpt-5.6-sol`, `gpt-5.6-terra`, and `gpt-5.6-luna`. The app does not cycle through models automatically. If `OPENAI_API_KEY` is missing or the OpenAI request fails, the app returns a deterministic fallback explanation and preserves the hospital recommendation.

## Local Backend Setup on Windows

Validated local platform:

- Windows PowerShell
- Python 3.14.2 through the Windows `py` launcher
- Node v24.14.1
- npm via `npm.cmd` because PowerShell may block `npm.ps1`

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
py -m pip install -r backend\requirements.txt
py -m pytest backend\tests
py -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Run without an API key:

```powershell
Remove-Item Env:\OPENAI_API_KEY -ErrorAction SilentlyContinue
py -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

Run with GPT-5.6 explanation:

```powershell
$env:OPENAI_API_KEY="your_api_key_here"
$env:OPENAI_MODEL="gpt-5.6"
py -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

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

## Validation

Backend:

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests
.\.venv\Scripts\python.exe backend\scripts\verify_openai.py
```

Frontend:

```powershell
cd frontend
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run test:e2e
```

## API

- `GET /health`
- `POST /api/transfers/recommend`

The recommendation response includes deterministic ranking fields plus:

- `explanation`
- `explanationSource`
- `generatedByAI`
- `explanationModel`
- `evidence`

No raw prompts, API keys, stack traces, or chain-of-thought are returned.

## Troubleshooting

- If the frontend shows `Backend: Unavailable`, start FastAPI on `127.0.0.1:8000`.
- If PowerShell blocks `npm`, use `npm.cmd`.
- If Playwright cannot launch Chromium, run `npx.cmd playwright install chromium`.
- If GPT explanation fails, check `OPENAI_API_KEY` and `OPENAI_MODEL`; the API will still return deterministic fallback content.
- If MCP dependency resolution fails on Python 3.14, ensure `fastapi==0.139.2` and `mcp==1.28.1` are installed from `backend/requirements.txt`.

## Safety Notes

All patient, hospital, capability, capacity, ETA, transfer protocol, and recommendation data is synthetic. Human approval is always required, and the approval button remains disabled in this milestone.
# CareRelay AI

CareRelay AI is a synthetic, human-approved transfer-coordination simulation. It does not diagnose, recommend treatment, reserve real beds, contact hospitals, or use real patient or hospital data.

## Complete workflow

1. Submit the clinician-confirmed synthetic capability request.
2. CareRelay deterministically validates eligibility and ranking, while collecting hospital evidence through the MCP stdio protocol.
3. A qualified synthetic role (transfer-coordinator, clinician, or supervisor) explicitly acknowledges and approves one eligible hospital. Selecting rank 2 requires an operational reason.
4. The app rechecks capacity through MCP, then performs an idempotent simulated reservation.
5. It produces a deterministic operational SBAR-style handoff and can send an idempotent simulated-delivered notification. No external service is contacted.

## Local SQLite state and safeguards

`carerelay.db` is created automatically at the repository root and is ignored by Git. It stores synthetic transfer sessions, immutable recommendation snapshots, synthetic capacity, reservation sequencing, and ordered timeline events. SQLite atomically decrements capacity only once; repeated reservation or notification calls return the existing result. A rejected or otherwise ineligible hospital cannot be approved.

Capacity is rechecked through the real MCP client/server stdio boundary before each first reservation; the API never imports MCP tool implementations directly.

## Reset demo

In `development` or `test` mode only, `POST /api/demo/reset` removes synthetic sessions, restores capacities from `backend/app/data/hospitals.json`, and resets reservation references. The UI provides a confirmation-based **Reset Demo** action. Set `CARE_RELAY_ENV=production` to disable the endpoint.

## Run locally

```powershell
# backend (from C:\CareRelay-AI\backend)
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# frontend (from C:\CareRelay-AI\frontend)
npm.cmd run dev

# inspect MCP tools (from C:\CareRelay-AI\backend)
..\.venv\Scripts\python.exe -m pytest tests\test_mcp_protocol.py -q

# backend tests
$env:PYTHONDONTWRITEBYTECODE='1'; ..\.venv\Scripts\python.exe -B -m pytest -q

# frontend build and browser tests (from frontend)
npm.cmd run build
npm.cmd run test:e2e
```

## Optional GPT-5.6 API explanation

When configured and available, the optional GPT-5.6 explanation layer can present a generated operational explanation. It never controls eligibility, ranking, capacity, approval, or reservation. If unavailable, the UI presents a polished **Deterministic Evidence Summary**; technical status is confined to an expandable diagnostics area.

## How GPT-5.6 Terra and Codex Were Used

GPT-5.6 Terra in Codex was used to design and implement the human-approval workflow, build the SQLite transfer-state model, implement reservation idempotency and capacity safeguards, build the structured handoff, create automated backend and browser tests, and review the separation between deterministic decisions, MCP evidence, human approval, and the optional AI explanation. No successful GPT-5.6 API explanation is claimed when API quota is unavailable.
