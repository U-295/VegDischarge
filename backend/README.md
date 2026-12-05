# VegDischarge-AI — Backend (FastAPI + LangGraph)

## Run

```powershell
cd D:\Hackbites_5-12-26\backend
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs. Demo data (3 cases, 5 beds, 4 ER patients, all fictional) is seeded on first start.

For a stage demo, shorten the 15-minute escalation timer first: `$env:VEG_ESCALATION_AFTER_SECONDS = "30"`.

## Workflow (LangGraph)

```
sign_off ─┬─ nursing_prep ──┐
          ├─ pharmacy_prep ─┼─ dispatch_join ─ clearance_barrier ⟲ (1-tap confirm ×3)
          └─ billing_prep ──┘                         │
                         finalize_invoice ─ audit ⇄ audit_fix_gate
                                              │
                         submit_claim ─ insurer_gate (query → audit_fix_gate)
                                              │
                         patient_exit ─ housekeeping_gate ─ bed_lock ─ END
```

Every `*_gate` / `clearance_barrier` is a LangGraph `interrupt()`: the case waits for a human,
and the SQLite checkpointer keeps it across server restarts. `GET /api/workflow/graph` returns a Mermaid diagram.

## Demo script (curl / Swagger)

| # | Call | What happens |
|---|---|---|
| 1 | `POST /api/cases/C-1001/sign-off` | T = 0; 3 department tasks created in parallel with 15-min timers |
| 2 | `POST /api/cases/C-1001/departments/{nursing,pharmacy,billing}/confirm` | Barrier waits for all 3; pharmacy credit merged into bill |
| 3 | (automatic) | Audit **blocks**: LFT billed, report missing. Gloves → patient-payable; admission kit, gauze, misc → stripped |
| 4 | `POST /api/cases/C-1001/audit/fix` `{"attachments":[{"type":"investigation_report","name":"LFT report","test_code":"LFT"}]}` | Re-audit passes → FHIR bundle → IRDAI 3-h clock |
| 5 | `POST /api/cases/C-1001/insurer/decision` `{"decision":"approved"}` | Patient exits, housekeeping dispatched |
| 6 | `POST /api/cases/C-1001/housekeeping/done` | Bed W3-12 locked for ER-202 (ORANGE beats long-waiting YELLOW; RED needs ICU) |

Live feed: `GET /api/events/stream` (SSE). Reset: `POST /api/demo/reset`.

## Design rules

- **Deterministic decisions only.** Refunds and invoices are arithmetic, audit verdicts come from `rules/irdai.yaml`, and bed allocation is a fixed score (triage weight + 0.25 × minutes waited).
- **Every audit finding carries a verbatim IRDAI citation** (document, clause, page).
- `workflow_events` is an append-only audit trail and also feeds the SSE stream.

## RAG maker-checker (Agent 2)

The **maker** is the rules engine (`agents/audit.py` + `rules/irdai.yaml`). It decides every verdict.
The **checker** (`rag/`) never changes a verdict. It adds proof and flags:

| Check | How |
|---|---|
| Citation verification | Every quote is searched word for word in the PDF page text (`rag/corpus/irdai_pages.jsonl`), ignoring spacing and line breaks. The result says `verified: true` and the page it was found on. A test checks all 10 rule quotes, 10 document texts and 146 list items. |
| Evidence | BM25 retrieval over 552 clause chunks, filtered to the cited document. Only strong hits are kept, and chunks from the verified page come first. |
| Look-alike review | Consumable or misc lines that don't match exactly are compared against the IRDAI item lists, e.g. "Abdominal belt" ≈ ABDOMINAL BINDER. The line is marked `severity: review` for a person to decide. It never blocks and never auto-fixes. |

BM25 is a deliberate choice: the same query always gives the same ranking, it needs no model download, and exact legal terms matter in this text.
An embedding or pgvector backend can sit behind the same `Retriever.search()` interface later.

Endpoints: `GET /api/rag/search?q=…`, `GET /api/rag/verify?doc=…&quote=…`, `GET /api/rag/stats`.
To rebuild the index after changing the rules or PDFs: `python scripts/build_irdai_chunks.py` (run from the project root).

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

## Next steps

- Validate the FHIR bundle against the NRCeS NHCX profiles.
- Add PM-JAY HBP package rules once the NHA package file is in `docs/pmjay/`.
