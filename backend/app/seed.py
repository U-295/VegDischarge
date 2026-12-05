"""Synthetic demo data. All names, IDs and policies are fictional."""
from __future__ import annotations

import copy
import random
from datetime import timedelta

from .db import Bed, DischargeCase, ErPatient, SessionLocal, init_db, utcnow


def _line(code, description, category, qty, unit_price, **extra):
    return {"code": code, "description": description, "category": category,
            "qty": qty, "unit_price": unit_price, "amount": round(qty * unit_price, 2), **extra}


def _att(type_, name, **extra):
    return {"type": type_, "name": name, **extra}


BASE_DOCS = lambda: [  # noqa: E731
    _att("claim_form", "Claim form - hospital part"),
    _att("photo_id", "Patient photo ID"),
    _att("admission_rx", "Admission advice"),
    _att("discharge_summary", "Discharge summary"),
]


def demo_cases(now):
    return [
        # ── Case 1: the stage demo. LFT is billed but its report is not attached. ──
        DischargeCase(
            id="C-1001", patient_name="Ramesh Kulkarni", uhid="UHID-558201", age=58, sex="M",
            ward="Ward 3 - Surgery", bed_id="W3-12", payer_type="insurer",
            payer_name="Demo Health Insurance Co.", policy_no="DHI/2026/7781203", preauth_id="PA-99120",
            diagnosis="Calculus of gallbladder with cholecystitis", icd10="K80.10",
            procedure="Laparoscopic cholecystectomy", is_surgical=True,
            attending_doctor="Dr. S. Menon", admitted_at=now - timedelta(days=3, hours=4),
            medications=[
                {"drug": "Inj. Ceftriaxone 1 g", "unit_price": 95.0, "dispensed": 6, "administered": 4, "returnable": True},
                {"drug": "Tab. Pantoprazole 40 mg", "unit_price": 12.0, "dispensed": 10, "administered": 6, "returnable": True},
                {"drug": "Inf. Paracetamol 1 g/100 ml", "unit_price": 180.0, "dispensed": 4, "administered": 4, "returnable": True},
                {"drug": "Inj. Tramadol 50 mg", "unit_price": 28.0, "dispensed": 5, "administered": 3, "returnable": False},
            ],
            invoice_lines=[
                _line("RM-GEN", "Room rent - general ward", "room", 3, 3500),
                _line("PF-SURG", "Surgeon fee - lap cholecystectomy", "professional", 1, 25000),
                _line("PF-ANES", "Anaesthetist fee", "professional", 1, 8000),
                _line("OT-MAJ", "OT charges - major", "procedure", 1, 15000),
                _line("PH-DRUGS", "Pharmacy - drugs dispensed", "pharmacy", 1, 1550),
                _line("LAB-CBC", "CBC - Complete Blood Count", "investigation", 1, 450, test_code="CBC"),
                _line("LAB-LFT", "LFT - Liver Function Test", "investigation", 1, 900, test_code="LFT"),
                _line("RAD-USG", "USG Abdomen", "investigation", 1, 1800, test_code="USG_ABD"),
                _line("CON-GLV", "Surgical gloves (pair)", "consumable", 10, 45),
                _line("CON-ADK", "Admission kit", "consumable", 1, 650),
                _line("CON-GAU", "Gauze swabs 10x10", "consumable", 2, 120),
                _line("CON-ABB", "Abdominal belt (post-op)", "consumable", 1, 850),  # no exact match -> RAG review
                _line("MSC-001", "Misc charges", "misc", 1, 500),
            ],
            attachments=BASE_DOCS() + [
                _att("ot_notes", "OT notes - lap chole"),
                _att("investigation_report", "CBC report", test_code="CBC"),
                _att("investigation_report", "USG abdomen report", test_code="USG_ABD"),
                # LFT report intentionally missing -> RAG maker-checker catch
            ],
            nursing_items=["Remove IV cannula", "Check port-site dressing", "Discharge vitals", "Diet & wound-care education"],
        ),
        # ── Case 2: PM-JAY medical case, clean packet. ──
        DischargeCase(
            id="C-1002", patient_name="Anita Deshpande", uhid="UHID-558377", age=34, sex="F",
            ward="Ward 3 - Medicine", bed_id="W3-14", payer_type="pmjay",
            payer_name="AB PM-JAY (State Health Agency)", policy_no="PMJAY-ABHA-91-2201-7731", preauth_id="PMJ-55120",
            diagnosis="Dengue fever with thrombocytopenia", icd10="A90",
            procedure=None, is_surgical=False,
            attending_doctor="Dr. R. Iyer", admitted_at=now - timedelta(days=4),
            medications=[
                {"drug": "Inf. Normal Saline 500 ml", "unit_price": 40.0, "dispensed": 12, "administered": 10, "returnable": True},
                {"drug": "Tab. Paracetamol 650 mg", "unit_price": 3.0, "dispensed": 15, "administered": 12, "returnable": True},
            ],
            invoice_lines=[
                _line("RM-GEN", "Room rent - general ward", "room", 4, 3000),
                _line("PF-MED", "Physician visits", "professional", 4, 800),
                _line("PH-DRUGS", "Pharmacy - drugs dispensed", "pharmacy", 1, 525),
                _line("LAB-CBC", "CBC - serial platelet counts", "investigation", 4, 450, test_code="CBC"),
                _line("LAB-NS1", "Dengue NS1 antigen", "investigation", 1, 900, test_code="NS1"),
            ],
            attachments=BASE_DOCS() + [
                _att("investigation_report", "CBC reports (x4)", test_code="CBC"),
                _att("investigation_report", "Dengue NS1 report", test_code="NS1"),
            ],
            nursing_items=["Remove IV cannula", "Discharge vitals", "Hydration & warning-sign education"],
        ),
        # ── Case 3: high-value insurer case (> Rs 1 lakh, needs KYC), clean packet. ──
        DischargeCase(
            id="C-1003", patient_name="Mohammed Farooqui", uhid="UHID-558410", age=67, sex="M",
            ward="Ward 3 - Medicine", bed_id="W3-15", payer_type="insurer",
            payer_name="Demo Health Insurance Co.", policy_no="DHI/2025/6620117", preauth_id="PA-99187",
            diagnosis="Community-acquired pneumonia", icd10="J18.9",
            procedure=None, is_surgical=False,
            attending_doctor="Dr. R. Iyer", admitted_at=now - timedelta(days=7),
            medications=[
                {"drug": "Inj. Meropenem 1 g", "unit_price": 1450.0, "dispensed": 21, "administered": 18, "returnable": True},
            ],
            invoice_lines=[
                _line("RM-HDU", "Room rent - HDU", "room", 7, 9500),
                _line("PF-MED", "Physician visits", "professional", 7, 1000),
                _line("PH-DRUGS", "Pharmacy - drugs dispensed", "pharmacy", 1, 30450),
                _line("LAB-CBC", "CBC", "investigation", 3, 450, test_code="CBC"),
                _line("RAD-CXR", "Chest X-ray", "investigation", 2, 600, test_code="CXR"),
                _line("LAB-CS", "Sputum culture & sensitivity", "investigation", 1, 1200, test_code="SPUTUM_CS"),
            ],
            attachments=BASE_DOCS() + [
                _att("investigation_report", "CBC reports", test_code="CBC"),
                _att("investigation_report", "Chest X-ray reports", test_code="CXR"),
                _att("investigation_report", "Sputum C&S report", test_code="SPUTUM_CS"),
                _att("kyc", "Proposer KYC"),
            ],
            nursing_items=["Remove IV cannula", "Discharge SpO2 on room air", "Inhaler technique education"],
        ),
    ]


def demo_beds(now):
    return [
        Bed(id="W3-12", ward="Ward 3", bed_type="general", status="occupied", case_id="C-1001"),
        Bed(id="W3-14", ward="Ward 3", bed_type="general", status="occupied", case_id="C-1002"),
        Bed(id="W3-15", ward="Ward 3", bed_type="general", status="occupied", case_id="C-1003"),
        Bed(id="ICU-02", ward="ICU", bed_type="icu", status="occupied", case_id=None),
        Bed(id="ISO-01", ward="Isolation", bed_type="isolation", status="occupied", case_id=None),
    ]


def demo_er_queue(now):
    return [
        ErPatient(id="ER-201", name="Suresh Patil", complaint="Acute abdominal pain, vomiting",
                  triage="YELLOW", needs_bed_type="general", arrived_at=now - timedelta(minutes=150)),
        ErPatient(id="ER-202", name="Lakshmi Rao", complaint="Diabetic foot infection with fever",
                  triage="ORANGE", needs_bed_type="general", arrived_at=now - timedelta(minutes=40)),
        ErPatient(id="ER-203", name="Arjun Nair", complaint="Chest pain, troponin positive",
                  triage="RED", needs_bed_type="icu", arrived_at=now - timedelta(minutes=10)),
        ErPatient(id="ER-204", name="Kavita Joshi", complaint="Sprained ankle, stable",
                  triage="GREEN", needs_bed_type="general", arrived_at=now - timedelta(minutes=200)),
    ]


# ── templates for cases typed in live during the demo ────────────────────
TEMPLATES = {
    "surgical": ("C-1001", "Ward 4 - Surgery"),
    "medical": ("C-1003", "Ward 4 - Medicine"),
    "pmjay": ("C-1002", "Ward 4 - Medicine"),
}
_COPY = ("payer_type", "payer_name", "preauth_id", "diagnosis", "icd10", "procedure", "is_surgical",
         "attending_doctor", "medications", "invoice_lines", "attachments", "nursing_items")


def from_template(template: str, case_id: str, bed_id: str, now, **fields) -> DischargeCase:
    """A new synthetic case shaped like one of the demo cases; the caller overrides what the user typed."""
    src_id, ward = TEMPLATES[template]
    src = next(c for c in demo_cases(now) if c.id == src_id)
    data = {k: copy.deepcopy(getattr(src, k)) for k in _COPY}
    data |= {k: v for k, v in fields.items() if v not in (None, "")}
    rnd = random.Random(case_id)
    prefix = "PMJAY-ABHA-91" if template == "pmjay" else "DEMO"
    return DischargeCase(
        id=case_id, uhid=f"UHID-{rnd.randint(600000, 699999)}", ward=ward, bed_id=bed_id,
        policy_no=f"{prefix}/{now.year}/{rnd.randint(1000000, 9999999)}", is_medico_legal=False,
        admitted_at=now - timedelta(days=2, hours=rnd.randint(0, 20)), **data)


def seed(reset: bool = True) -> None:
    init_db(drop=reset)
    now = utcnow()
    with SessionLocal.begin() as s:
        s.add_all(demo_cases(now) + demo_beds(now) + demo_er_queue(now))


if __name__ == "__main__":
    seed()
    print("seeded demo data")
