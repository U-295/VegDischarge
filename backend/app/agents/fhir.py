"""HL7 FHIR R4 claim bundle builder (NHCX-shaped).

Produces a Bundle with Patient, Organization, Coverage, Claim and one
DocumentReference per attachment. Resource ids are uuid5 of the case id, so the
same case always yields the same bundle (deterministic, diff-friendly).
Not yet validated against the NRCeS NHCX profiles; the structure follows base R4.
"""
from __future__ import annotations

import uuid
from typing import Any

from ..config import HOSPITAL
from ..db import iso

NS = uuid.UUID("6f1c2a52-7d1e-4b7a-9a43-0d9a3c1e5b10")


def _id(case_id: str, kind: str, n: int | str = 0) -> str:
    return str(uuid.uuid5(NS, f"{case_id}/{kind}/{n}"))


def _money(v: float) -> dict[str, Any]:
    return {"value": round(v, 2), "currency": "INR"}


def build_claim_bundle(case, clean_invoice: dict[str, Any]) -> dict[str, Any]:
    pid, oid, cid, clid = (_id(case.id, k) for k in ("patient", "org", "coverage", "claim"))
    entries: list[dict[str, Any]] = []

    def add(rid: str, res: dict[str, Any]) -> None:
        entries.append({"fullUrl": f"urn:uuid:{rid}", "resource": {"id": rid, **res}})

    add(pid, {"resourceType": "Patient",
              "identifier": [{"system": "https://hospital.example/uhid", "value": case.uhid}],
              "name": [{"text": case.patient_name}],
              "gender": {"M": "male", "F": "female"}.get(case.sex, "unknown")})
    add(oid, {"resourceType": "Organization", "identifier": [{"value": HOSPITAL["id"]}], "name": HOSPITAL["name"]})
    add(cid, {"resourceType": "Coverage", "status": "active",
              "subscriberId": case.policy_no, "beneficiary": {"reference": f"urn:uuid:{pid}"},
              "payor": [{"display": case.payer_name}]})

    support = []
    for i, a in enumerate(case.attachments):
        did = _id(case.id, "doc", i)
        add(did, {"resourceType": "DocumentReference", "status": "current",
                  "type": {"text": a["type"]}, "description": a["name"],
                  "subject": {"reference": f"urn:uuid:{pid}"}})
        support.append({"sequence": i + 1, "category": {"text": "attachment"},
                        "valueReference": {"reference": f"urn:uuid:{did}"}})

    items = [{"sequence": n, "productOrService": {"coding": [{"code": l["code"]}], "text": l["description"]},
              "quantity": {"value": l["qty"]}, "unitPrice": _money(l["unit_price"]), "net": _money(l["amount"])}
             for n, l in enumerate(clean_invoice["insurer_lines"], 1)]

    claim = {
        "resourceType": "Claim", "status": "active", "use": "claim",
        "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/claim-type", "code": "institutional"}]},
        "patient": {"reference": f"urn:uuid:{pid}"}, "provider": {"reference": f"urn:uuid:{oid}"},
        "created": iso(case.audit_passed_at), "priority": {"coding": [{"code": "normal"}]},
        "insurance": [{"sequence": 1, "focal": True, "coverage": {"reference": f"urn:uuid:{cid}"},
                       "preAuthRef": [case.preauth_id]}],
        "diagnosis": [{"sequence": 1, "diagnosisCodeableConcept": {
            "coding": [{"system": "http://hl7.org/fhir/sid/icd-10", "code": case.icd10}], "text": case.diagnosis}}],
        "supportingInfo": support, "item": items, "total": _money(clean_invoice["claim_amount"]),
    }
    if case.procedure:
        claim["procedure"] = [{"sequence": 1, "procedureCodeableConcept": {"text": case.procedure}}]
    add(clid, claim)

    return {"resourceType": "Bundle", "id": _id(case.id, "bundle"), "type": "collection",
            "timestamp": iso(case.audit_passed_at), "entry": entries}
