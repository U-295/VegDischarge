# VegDischarge-AI

AI-assisted hospital discharge and bed-unblocking engine. *Veg* means speed.

Under IRDAI's Master Circular on Health Insurance Business (29 May 2024, para 16a), an insurer must grant final discharge authorization within **3 hours** of the hospital's request. That clock only starts once the hospital has finished its own paperwork, which today takes 3–4+ hours of sequential hand-offs. VegDischarge-AI automates that hospital-side bottleneck.

## Workflow

1. **Doctor sign-off** starts the clock (T = 0).
2. **Agent 1: parallel clearance.** A LangGraph fan-out alerts Nursing, Pharmacy and Billing at once. Each confirms with one tap and escalates after 15 minutes.
3. **Agent 2: maker-checker audit.** IRDAI rules decide each finding. A RAG checker verifies every citation word for word against the IRDAI PDFs. An LLM agent (Groq) proposes how to classify look-alike bill items, turns insurer queries into tasks and writes a patient bill note in English or Hindi.
4. **NHCX claim.** A FHIR R4 claim bundle is generated and a live 3-hour IRDAI countdown starts.
5. **Agent 3: ER unblock.** Housekeeping is dispatched and the clean bed is locked for the highest-priority ER patient, using a fixed published formula.

**AI agents read and write; rules decide, retrieval proves, people approve.** Refunds, audit verdicts and bed allocation come from rules and arithmetic. LLM output is only ever a proposal: its quotes are verified against the IRDAI PDFs, its tasks are limited to documents and tests that exist for the case, and any amount it writes must match the bill. Without a Groq key every AI step falls back to a deterministic version, so the demo never depends on the network.

## Show your work

Judges can check every step in the dashboard:

- **Source viewer.** Every citation and AI quote has a *view source page* button. It opens the IRDAI page text with the quote highlighted, plus *Open original PDF at p.N*. The highlight uses the same check as the audit.
- **Case file.** The itemised bill is checked live against the rules. Flagged lines are highlighted (report missing, patient pays, subsumed, look-alike), with the IRDAI checklist for the claim and a preview of each attached document. The previews are generated from the synthetic case record and are labelled as demo data.
- **Live input.** Before sign-off you can add or remove bill lines and documents, or admit a new test patient from a template (surgical, medical, PM-JAY). The audit then runs on exactly what was typed. Insurer queries are free text.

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
copy .env.example .env   # then put your GROQ_API_KEY in backend\.env (optional, gitignored)
$env:VEG_ESCALATION_AFTER_SECONDS = "45"; .venv\Scripts\python -m uvicorn app.main:app --port 8000

# frontend (second terminal)
cd frontend
npm install; npm run dev
```

Open http://localhost:5173. All patient data is synthetic.
