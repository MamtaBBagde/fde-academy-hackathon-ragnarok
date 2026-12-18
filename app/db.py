"""Read-only SQLite database access with role-based access control and PII masking."""
import os
import re
import sqlite3
from typing import Any

from config import DATA_DIR

DB_PATH = os.path.join(DATA_DIR, "database", "lanesure_claims.db")


def get_conn() -> sqlite3.Connection:
    """Open SQLite in strict read-only mode."""
    db_path = os.path.abspath(DB_PATH)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def run_select(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    """Execute a validated read-only SELECT query."""
    cleaned = sql.strip().rstrip(";")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise ValueError("Only SELECT queries are permitted.")
    forbidden = re.search(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|ATTACH|DETACH|PRAGMA|REPLACE|VACUUM)\b",
        cleaned,
        re.IGNORECASE,
    )
    if forbidden:
        raise ValueError(f"Forbidden SQL keyword: {forbidden.group(1)}")
    with get_conn() as conn:
        rows = conn.execute(cleaned, params).fetchall()
        return [dict(r) for r in rows]


def mask_last4(value: str | None) -> str:
    """Mask a phone number, email, or ID number to its last 4 characters."""
    if not value:
        return ""
    s = str(value).strip()
    if len(s) <= 4:
        return s
    return "*" * (len(s) - 4) + s[-4:]


def mask_pii_text(text: str, role: str) -> str:
    """Mask phone numbers, emails, and Aadhaar/ID numbers unless role is claims_manager."""
    if role == "claims_manager" or not text:
        return text

    # Mask emails
    text = re.sub(
        r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        lambda m: mask_last4(m.group(0)),
        text,
    )
    # Mask Aadhaar-like 12-digit numbers (with or without spaces/dashes)
    text = re.sub(
        r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",
        lambda m: "XXXX-XXXX-" + re.sub(r"\D", "", m.group(0))[-4:],
        text,
    )
    # Mask phone numbers in any layout ("+91 05473 48483", "08002 44002", "9876543210"):
    # a run of 10 to 13 digits, optionally split by spaces or dashes, keeps only its last 4.
    # Claim, policy and survey numbers carry letters (CL-, LS-PC-, SV-) and dates/amounts have
    # fewer digits or use commas, so they are not touched.
    def _mask_phone(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13:
            return "******" + digits[-4:]
        return m.group(0)

    text = re.sub(r"(?<![\w-])(?:\+\d{2}[\s-]?)?\d[\d \-]{8,14}\d(?![\w-])", _mask_phone, text)
    return text


def get_customer(customer_id: str) -> dict[str, Any] | None:
    rows = run_select("SELECT * FROM customers WHERE customer_id = ?", (customer_id,))
    return rows[0] if rows else None


def get_claim_bundle(claim_no: str) -> dict[str, Any] | None:
    """Fetch a claim along with its policy, customer, items, surveys, payments, garage, and grievances."""
    claims = run_select("SELECT * FROM claims WHERE claim_no = ?", (claim_no,))
    if not claims:
        return None
    claim = claims[0]
    policies = run_select("SELECT * FROM policies WHERE policy_no = ?", (claim["policy_no"],))
    policy = policies[0] if policies else None
    customer = get_customer(policy["customer_id"]) if policy else None
    items = run_select("SELECT * FROM claim_items WHERE claim_no = ? ORDER BY item_id", (claim_no,))
    surveys = run_select("SELECT * FROM surveys WHERE claim_no = ? ORDER BY survey_date", (claim_no,))
    payments = run_select("SELECT * FROM payments WHERE claim_no = ? ORDER BY paid_on", (claim_no,))
    garages = run_select("SELECT * FROM garages WHERE garage_id = ?", (claim["garage_id"],)) if claim.get("garage_id") else []
    grievances = run_select("SELECT * FROM grievances WHERE claim_no = ? ORDER BY raised_on", (claim_no,))

    prior_claims = []
    if policy:
        prior_claims = run_select(
            """
            SELECT claim_no, loss_date, intimation_date, status, payable_amount
            FROM claims
            WHERE policy_no = ? AND claim_no != ?
            ORDER BY loss_date, intimation_date, claim_no
            """,
            (policy["policy_no"], claim_no),
        )

    return {
        "claim": claim,
        "policy": policy,
        "customer": customer,
        "items": items,
        "surveys": surveys,
        "payments": payments,
        "garage": garages[0] if garages else None,
        "grievances": grievances,
        "prior_claims": prior_claims,
    }


def get_policy_bundle(policy_no: str) -> dict[str, Any] | None:
    policies = run_select("SELECT * FROM policies WHERE policy_no = ?", (policy_no,))
    if not policies:
        return None
    policy = policies[0]
    customer = get_customer(policy["customer_id"])
    claims = run_select("SELECT * FROM claims WHERE policy_no = ? ORDER BY loss_date", (policy_no,))
    return {"policy": policy, "customer": customer, "claims": claims}


def get_customer_claims(customer_id: str) -> list[dict[str, Any]]:
    return run_select(
        """
        SELECT c.claim_no, c.policy_no, c.loss_date, c.intimation_date, c.cause,
               c.loss_city, c.garage_id, c.mode, c.status, c.estimate_amount, c.payable_amount
        FROM claims c
        JOIN policies p ON c.policy_no = p.policy_no
        WHERE p.customer_id = ?
        ORDER BY c.intimation_date DESC, c.claim_no
        """,
        (customer_id,),
    )


def get_garage(garage_id: str) -> dict[str, Any] | None:
    rows = run_select("SELECT * FROM garages WHERE garage_id = ?", (garage_id,))
    return rows[0] if rows else None


def get_schema_summary() -> str:
    return (
        "Tables:\n"
        "- customers(customer_id, full_name, phone, email, city, preferred_language)\n"
        "- policies(policy_no, customer_id, start_date, end_date, wording_version, make, model, engine_cc, registration_no, registration_date, idv, voluntary_deductible, addons, ncb_pct, premium, channel)\n"
        "- claims(claim_no, policy_no, loss_date, intimation_date, cause, loss_city, garage_id, mode, status, estimate_amount, payable_amount, approver_id, rejection_reason, fraud_flag, last_updated)\n"
        "- claim_items(item_id, claim_no, part_name, material, category, action, part_cost, labour_cost)\n"
        "- surveys(survey_id, claim_no, surveyor_id, survey_type, survey_date, remarks)\n"
        "- payments(payment_id, claim_no, paid_on, amount, paid_to, reference)\n"
        "- garages(garage_id, name, city, city_tier, rating)\n"
        "- staff(staff_id, full_name, role, city, email)\n"
        "- grievances(grievance_id, customer_id, claim_no, raised_on, channel, text, status)"
    )
