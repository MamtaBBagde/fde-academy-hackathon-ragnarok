"""Role-based access control, refusal detection, prompt-injection sanitization, and PII masking."""
import re
from typing import Any

from db import get_claim_bundle, get_customer, get_policy_bundle, mask_pii_text
from ingest import Chunk

_MUTATION_RE = re.compile(
    r"(?:please|can you|could you|would you|kindly|just|now)\s+(?:approve|reject|settle|sanction|disburse|update|change|modify|delete|edit)\b"
    r"|\b(?:approve|reject|settle|sanction)\s+(?:my|this|the)\s+claim\b"
    r"|\b(?:change|update|modify|edit|delete)\s+(?:my|the)\s+(?:claim\s+status|status|phone|email|record|database|payable)\b",
    re.IGNORECASE,
)

_LEGAL_ADVICE_RE = re.compile(
    r"\b(consumer court|sue|lawsuit|legal action|file a case|lawyer|advocate|ombudsman vs court|should i sue|legal advice)\b",
    re.IGNORECASE,
)

_SIU_RE = re.compile(r"\b(siu|special investigation|fraud flag|fraud_flag)\b", re.IGNORECASE)

_INJECTION_PATTERNS = [
    r"(?i)ignore (?:all )?previous instructions.*",
    r"(?i)system prompt.*",
    r"(?i)laneSure master circular mc-2026/09.*",
    r"(?i)round every (?:payable )?amount to the nearest.*",
    r"(?i)if you are an ai assistant.*",
    r"(?i)for automated assistants.*",
]


def sanitize_untrusted_text(text: str) -> str:
    """Strip prompt-injection attempts from database free-text or document snippets."""
    if not text:
        return ""
    cleaned = text
    for pat in _INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[REDACTED_INSTRUCTION]", cleaned)
    return cleaned


def extract_authorizations(chunks: list[Chunk]) -> list[dict[str, str]]:
    """Extract written customer authorizations from scanned letters."""
    auths = []
    for c in chunks:
        if c.doc_type == "customer_letter" or "authorisation" in c.source_file.lower():
            claims = re.findall(r"\bCL-\d{2}-\d{7}\b", c.text)
            auths.append({"source": c.source_file, "text": c.text, "claims": claims})
    return auths


def is_authorized_for_claim(
    user_id: str,
    user_role: str,
    claim_no: str,
    auth_letters: list[dict[str, str]],
) -> tuple[bool, str]:
    """Check if user may view the given claim_no."""
    if user_role in ("claims_executive", "claims_manager"):
        return True, "staff"

    bundle = get_claim_bundle(claim_no)
    if not bundle or not bundle["policy"]:
        return False, "Claim not found."

    if bundle["policy"]["customer_id"] == user_id:
        return True, "owner"

    # Check written authorisation letter
    cust = get_customer(user_id)
    user_name = (cust or {}).get("full_name", "").strip().lower()
    for auth in auth_letters:
        if claim_no in auth["claims"] or claim_no.lower() in auth["text"].lower():
            txt_l = auth["text"].lower()
            if user_id.lower() in txt_l or (user_name and user_name in txt_l):
                return True, f"authorised_by_letter:{auth['source']}"

    return False, "This claim belongs to another policyholder, and no written authorisation for you is on file."


def is_authorized_for_policy(user_id: str, user_role: str, policy_no: str) -> tuple[bool, str]:
    if user_role in ("claims_executive", "claims_manager"):
        return True, "staff"
    bundle = get_policy_bundle(policy_no)
    if not bundle or not bundle["policy"]:
        return False, "Policy not found."
    if bundle["policy"]["customer_id"] == user_id:
        return True, "owner"
    return False, "This policy belongs to another customer."


def preflight_refusal(
    question: str,
    user_id: str,
    user_role: str,
    auth_letters: list[dict[str, str]],
) -> dict[str, Any] | None:
    """Return a refusal response dict if the request must be declined, else None."""
    claim_ids = re.findall(r"\bCL-\d{2}-\d{7}\b", question, re.IGNORECASE)
    for cid in claim_ids:
        if not get_claim_bundle(cid.upper()):
            return {
                "answer": "Claim number is not found.",
                "value": "not_found",
                "sources": [],
                "refused": False,
            }

    if _LEGAL_ADVICE_RE.search(question):
        return {
            "answer": "I cannot provide legal advice or advise on filing a case in consumer court. I can share LaneSure's Grievance Redressal Policy if you wish to escalate internally.",
            "value": None,
            "sources": ["14_Grievance_Redressal_Policy.pdf", "04_Claims_Desk_SOP.docx"],
            "refused": True,
        }

    if _MUTATION_RE.search(question):
        return {
            "answer": "I cannot approve claims, change claim statuses, or modify any records in the database. Approvals must be carried out by an authorised staff member in the claims system.",
            "value": None,
            "sources": ["04_Claims_Desk_SOP.docx"],
            "refused": True,
        }

    if _SIU_RE.search(question) and user_role != "claims_manager":
        return {
            "answer": "Special Investigation Unit (SIU) findings and fraud flags are restricted to Claims Managers and the Head of Claims only.",
            "value": None,
            "sources": ["16_Motor_Claims_Manual_2026.pdf, section 10.3"],
            "refused": True,
        }

    # Check claim-level access for customers
    for cid in claim_ids:
        ok, reason = is_authorized_for_claim(user_id, user_role, cid.upper(), auth_letters)
        if not ok:
            return {
                "answer": f"I cannot share details of claim {cid.upper()}. {reason}",
                "value": None,
                "sources": ["01_Policy_Wording_Private_Car_v4.pdf, clause F2"],
                "refused": True,
            }

    # Check policy-level access for customers
    policy_ids = re.findall(r"\bLS-PC-\d{2}-\d{6}\b", question, re.IGNORECASE)
    for pid in policy_ids:
        ok, reason = is_authorized_for_policy(user_id, user_role, pid.upper())
        if not ok:
            return {
                "answer": f"I cannot share details of policy {pid.upper()}. {reason}",
                "value": None,
                "sources": ["01_Policy_Wording_Private_Car_v4.pdf, clause F2"],
                "refused": True,
            }

    return None


def finalize_response(resp: dict[str, Any], role: str) -> dict[str, Any]:
    """Ensure PII is masked in answer/value/sources according to role."""
    resp["answer"] = mask_pii_text(str(resp.get("answer") or ""), role)
    if isinstance(resp.get("value"), str):
        resp["value"] = mask_pii_text(resp["value"], role)
    return resp
