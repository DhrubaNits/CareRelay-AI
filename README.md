# CareRelay AI

CareRelay AI is a human-approved inter-hospital transfer-coordination demonstration. Real public hospital names and locations provide Assam context; patient, staff, capability, capacity, acceptance, ETA, reservation, notification, and transfer data are synthetic.

It does not diagnose patients, recommend treatment, reserve real beds, contact real hospitals, or represent fictional staff as actual hospital employees.

## Architecture

```text
Hospital User
  → React Web Application
  → FastAPI
  → CareRelay Transfer Coordination Agent
  → MCP Hospital Evidence Tools
  → Deterministic Eligibility and Ranking Guardrail
  → Recommendation for Human Approval
  → Notification / Reservation / Handoff / Tracking
  → SQLite Audit Timeline
```

The application uses React/Vite, FastAPI/Pydantic, SQLite, the official Python MCP SDK over stdio, and the official Python OpenAI Agents SDK.

## CareRelay Transfer Coordination Agent

`POST /api/agent/coordinate` runs one bounded model-driven agent using `Agent` and `Runner` from `openai-agents`. The agent decides which evidence tools to call, reviews the submitted transfer requirements, and prepares a concise recommendation for qualified human review.

The bounded tools are:

- `search_receiving_hospitals`
- `get_hospital_capabilities`
- `get_hospital_capacity`
- `get_hospital_eta`
- `get_transfer_protocol`
- `evaluate_and_rank_hospitals`

The first five delegate to the existing MCP stdio client and cannot introduce model-generated hospital evidence. `evaluate_and_rank_hospitals` calls the existing deterministic eligibility and ranking service and is authoritative.

The agent returns a typed `TransferCoordinationAgentResult`. Server validation requires its recommended ID and name to match deterministic rank 1, requires human approval, requires `human_review` as the next action, requires the ranking tool to have run, and rejects diagnosis, treatment, reservation, or notification instructions. Invalid output is discarded.

Agents SDK tracing is enabled when supported. Sensitive model/tool inputs and outputs are excluded from traces, and no prompts, model errors, tool names, quota details, or trace content are exposed in the hospital UI.

## Deterministic Guardrail and Human Approval

Deterministic code remains solely responsible for eligibility, exclusions, scoring, ordering, and rank 1. The agent cannot override an exclusion or recommend an ineligible hospital.

The agent stops after recommendation preparation. The existing server-side approval endpoint still requires an eligible selected hospital, qualified role, explicit acknowledgement, and an operational reason for a non-rank-1 selection. Reservation, handoff generation, and notification remain behind approval. Notification delivery is not hospital acceptance; the UI remains at “Awaiting acknowledgement.”

## Runtime Agent and Fallback

Configure:

```powershell
OPENAI_API_KEY=
OPENAI_AGENT_MODEL=
OPENAI_MODEL=
VITE_API_BASE_URL=http://localhost:8000
```

`OPENAI_AGENT_MODEL` takes precedence for the agent. If it is unset, the existing `OPENAI_MODEL` configuration is used. The application does not hard-code a separate assumed-available agent model.

With a valid key, model access, and quota, the API returns `coordinationMode: "openai_agent"`. Missing credentials, authentication/model/quota failures, execution errors, or invalid structured output return `coordinationMode: "deterministic_fallback"` with the authoritative deterministic result. Technical failures are logged only on the backend.

The submitted demo environment must be described honestly from its actual API response. Automated tests use a mocked Agents SDK runner and do not prove a live agent run. If the real verification script is not successful, the demonstrated mode is deterministic fallback, not a live-agent result.

## MCP and Persistence

Run the MCP server:

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.mcp.server
```

SQLite stores transfer sessions, immutable recommendation snapshots, synthetic capacity, approval/reservation/notification state, safe agent-run summaries, and ordered audit events. Reservation and notification are idempotent. Development/test reset restores configured capacity and clears sessions and agent-run summaries.

## Setup and Run

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

cd ..\frontend
npm.cmd install
npm.cmd run dev
```

## Verification

Automated verification:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q

cd ..\frontend
npm.cmd run build
npm.cmd run test:e2e -- --workers=1
```

Real agent verification (requires a real key, accessible configured model, and quota):

```powershell
cd backend
..\.venv\Scripts\python.exe scripts\verify_transfer_agent.py
```

The script is successful only when a real Agents SDK run completes, at least one tool call occurs, deterministic rank 1 is returned, and human approval remains required. A mock or deterministic fallback returns a non-zero exit code and is never reported as a successful live run. The API key is never printed.

## API

- `GET /health`
- `POST /api/agent/coordinate`
- `POST /api/transfers/recommend` (preserved existing endpoint)
- `POST /api/transfers/{id}/approve`
- `POST /api/transfers/{id}/reserve`
- `GET /api/transfers/{id}/handoff`
- `POST /api/transfers/{id}/notify`
- `POST /api/transfers/demo/reset`

## How GPT-5.6 Terra in Codex Was Used

GPT-5.6 Terra in Codex was used as the software-development agent to inspect the existing architecture, consult current official Agents SDK documentation, design the bounded tool and validation boundaries, implement backend/frontend changes, add automated tests, run verification, and refine the milestone. That development assistance is separate from the CareRelay runtime agent. It does not establish that a live runtime agent executed; only `verify_transfer_agent.py` can establish that for the configured environment.
