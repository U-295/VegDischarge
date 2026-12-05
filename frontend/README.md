# VegDischarge-AI: Frontend Command Center

React + Vite + Tailwind CSS v4. A live split-screen dashboard driven by the backend's SSE feed.

## Run

```powershell
# terminal 1: backend (a 45-second escalation timer makes the demo visible)
cd D:\Hackbites_5-12-26\backend
$env:VEG_ESCALATION_AFTER_SECONDS = "45"; .venv\Scripts\python -m uvicorn app.main:app --port 8000

# terminal 2: frontend
cd D:\Hackbites_5-12-26\frontend
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to `http://127.0.0.1:8000`. Best viewed at 1440px wide or more, for example a projector. Below 1280px the panels stack.

## Layout

| Left | Centre (selected case) | Right |
|---|---|---|
| Ward discharges (live T+ timers) · Admit a test patient | 5-step stepper · KPI strip | Bed board with release countdowns |
| Live agent feed (SSE) | Case file (itemised bill with live IRDAI flags, document checklist, previews, editors before sign-off) → Step 1 sign-off → Step 2 three department cards (SLA bars, escalation, 1-tap confirm) → Step 3 audit findings + IRDAI citations + invoice diff → Step 4 FHIR bundle + 3-hour ring → Step 5 housekeeping | "Why this patient?" score table · ER casualty queue |

## 3-minute stage script (C-1001)

0. Open the **Case file**. LFT is highlighted *report missing*. Click the chip: the IRDAI page opens with the rule highlighted, and *Open original PDF* jumps to that page.
1. **Approve discharge.** Three cards appear at once (fan-out).
2. Confirm **Pharmacy** and **Billing**. Leave Nursing until it turns red (**Escalated L1**), then confirm it.
3. The audit **blocks**: LFT is billed but its report is missing (IRDAI citation shown). Gloves move to patient-payable; admission kit, gauze and misc charges are stripped.
4. Under "Abdominal belt", the **AI suggestion** proposes IRDAI List I *Abdominal binder*, with a quote verified on PDF p.27. Click **Accept suggestion**. Show the **Patient bill note** and switch it to हिन्दी.
5. **Attach LFT report.** The re-audit passes in milliseconds, the FHIR bundle is generated and the 3-hour IRDAI ring starts.
6. Click **Use a sample query**, then **Raise query**. The AI agent turns it into tasks (USG report, doctor's justification), each with a one-click attach. Attach one; the claim is resubmitted.
7. **Approve final authorization.** The bed goes to *Cleaning* with a countdown.
8. **Mark sanitized.** Bed W3-12 is locked for Lakshmi Rao (ORANGE). The "Why?" table shows the score breakdown.

The header pill shows whether the AI agents are live on Groq or running on the rules fallback.

**If a judge asks to try their own case:** click **Admit a test patient**, pick a template and type a name. In the case file, add a line (say an investigation with no report) or detach a document, then approve. The audit catches exactly what was changed. Every *view source page* button opens the cited IRDAI page.

Use **Reset demo** (top right) between runs.
