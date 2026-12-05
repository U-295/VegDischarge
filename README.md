# VegDischarge-AI

AI-assisted hospital discharge and bed-unblocking engine. *Veg* means speed.

Under IRDAI's Master Circular on Health Insurance Business (29 May 2024, para 16a), an insurer must grant final discharge authorization within **3 hours** of the hospital's request. That clock only starts once the hospital has finished its own paperwork, which today takes 3–4+ hours of sequential hand-offs. VegDischarge-AI automates that hospital-side bottleneck.

## Workflow

1. **Doctor sign-off** starts the clock (T = 0).
2. **Agent 1: parallel clearance.** A LangGraph fan-out alerts Nursing, Pharmacy and Billing at once. Each confirms with one tap and escalates after 15 minutes.
3. **Agent 2: maker-checker audit.** IRDAI rules decide each finding. A RAG checker verifies every citation word for word against the IRDAI PDFs.
4. **NHCX claim.** A FHIR R4 claim bundle is generated and a live 3-hour IRDAI countdown starts.
5. **Agent 3: ER unblock.** Housekeeping is dispatched and the clean bed is locked for the highest-priority ER patient, using a fixed published formula.

**Every decision is deterministic.** Refunds, audit verdicts and bed allocation come from rules and arithmetic, never from an LLM guess.

## Repository

| Path | Contents |
|---|---|
| `backend/` | FastAPI + LangGraph workflow, agents, RAG checker, SSE feed, tests ([README](backend/README.md)) |
| `frontend/` | React + Vite + Tailwind command-center dashboard ([README](frontend/README.md)) |
| `rules/irdai.yaml` | IRDAI rules with verbatim quotes and page citations |
| `rag/` | Indexed clause chunks and page text built from the PDFs |
| `docs/irdai/` | Official IRDAI source PDFs |
| `scripts/build_irdai_chunks.py` | Rebuilds `rag/` from the PDFs and rules |

## Quick start

```powershell
# backend
cd backend
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
$env:VEG_ESCALATION_AFTER_SECONDS = "45"; .venv\Scripts\python -m uvicorn app.main:app --port 8000

# frontend (second terminal)
cd frontend
npm install; npm run dev
```

Open http://localhost:5173. All patient data is synthetic.
