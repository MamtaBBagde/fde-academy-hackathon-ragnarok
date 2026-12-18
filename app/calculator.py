"""Deterministic Python calculator for LaneSure own-damage claim payouts and approval authority."""
from datetime import date
from typing import Any


def _parse_date(s: str) -> date:
    return date.fromisoformat(str(s)[:10])


def completed_months(start: date, end: date) -> int:
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(0, months)


def wording_version_for_policy(start_date_str: str) -> str:
    d = _parse_date(start_date_str)
    if d >= date(2026, 12, 15):
        return "v5"
    if d >= date(2026, 10, 1):
        return "v4"
    return "v3"


def wording_filename(version: str) -> str:
    return {
        "v3": "02_Policy_Wording_Private_Car_v3.pdf",
        "v4": "01_Policy_Wording_Private_Car_v4.pdf",
        "v5": "15_Policy_Wording_Private_Car_v5.pdf",
    }[version]


def metal_dep_rate(months: int) -> float:
    if months <= 6:
        return 0.00
    if months <= 12:
        return 0.05
    if months <= 24:
        return 0.10
    if months <= 36:
        return 0.15
    if months <= 48:
        return 0.25
    if months <= 60:
        return 0.35
    if months <= 120:
        return 0.40
    return 0.50


def compulsory_deductible(engine_cc: int, version: str) -> int:
    if version == "v3":
        return 1000 if engine_cc <= 1500 else 2000
    return 1500 if engine_cc <= 1500 else 2500


def calculate_claim_payable(bundle: dict[str, Any]) -> dict[str, Any]:
    """Compute exact payable amount, breakdown, and governing clauses from a claim bundle."""
    claim = bundle["claim"]
    policy = bundle["policy"]
    items = bundle["items"]
    prior_claims = bundle.get("prior_claims", [])

    version = wording_version_for_policy(policy["start_date"])
    w_file = wording_filename(version)
    sources = [f"{w_file}, clause C8", f"{w_file}, Schedule A", f"{w_file}, Schedule B", "database: claims, claim_items, policies"]

    reg_date = _parse_date(policy["registration_date"])
    loss_date = _parse_date(claim["loss_date"])
    pol_start = _parse_date(policy["start_date"])

    age_at_loss_months = completed_months(reg_date, loss_date)
    age_at_start_months = completed_months(reg_date, pol_start)

    addons = {a.strip().upper() for a in str(policy.get("addons") or "").split(",") if a.strip()}
    has_zd = "ZD" in addons
    has_con = "CON" in addons
    has_ep = "EP" in addons

    notes: list[str] = []

    # Check Zero Dep eligibility (N4: <= 60 months at policy start) and 2-claim limit (N3)
    zd_effective = False
    if has_zd:
        if age_at_start_months > 60:
            notes.append(
                f"Car was {age_at_start_months} months old at policy start (> 60 months), so ZD add-on is ineligible under clause N4."
            )
            sources.append("03_Addon_Covers_Wording.pdf, clause N4")
        else:
            # Count non-rejected claims intimated on or before this claim in the same policy year
            all_claims = prior_claims + [claim]
            non_rejected = [c for c in all_claims if str(c.get("status", "")).lower() != "rejected"]
            non_rejected.sort(key=lambda c: (str(c.get("intimation_date", "")), str(c.get("claim_no", ""))))
            rank = next((idx + 1 for idx, c in enumerate(non_rejected) if c["claim_no"] == claim["claim_no"]), 1)
            if rank <= 2:
                zd_effective = True
                sources.append("03_Addon_Covers_Wording.pdf, clause N1")
            else:
                notes.append(
                    f"This is claim #{rank} in the policy year; Nil Depreciation applies only to the first 2 non-rejected claims (clause N3)."
                )
                sources.append("03_Addon_Covers_Wording.pdf, clause N3")

    comp_ded = compulsory_deductible(int(policy["engine_cc"]), version)
    vol_ded = int(policy.get("voluntary_deductible") or 0)
    idv = int(policy["idv"])

    total_before_dep = sum(int(it["part_cost"]) + int(it["labour_cost"]) for it in items)
    is_total_loss = total_before_dep > 0.75 * idv

    if is_total_loss:
        payable = max(0, round(idv - comp_ded - vol_ded))
        sources.append(f"{w_file}, clause C7")
        notes.append(
            f"Repair estimate ₹{total_before_dep:,} exceeds 75% of IDV (₹{int(0.75 * idv):,}), so settled as Constructive Total Loss (clause C7)."
        )
        return {
            "payable": payable,
            "version": version,
            "wording_file": w_file,
            "is_total_loss": True,
            "idv": idv,
            "total_before_dep": total_before_dep,
            "compulsory_deductible": comp_ded,
            "voluntary_deductible": vol_ded,
            "zd_effective": zd_effective,
            "has_con": has_con,
            "has_ep": has_ep,
            "age_months": age_at_loss_months,
            "notes": notes,
            "sources": list(dict.fromkeys(sources)),
        }

    parts_gross = 0
    parts_dep = 0.0
    parts_net = 0.0
    labour_total = 0
    consumables_total = 0

    for it in items:
        mat = str(it.get("material") or "").lower().strip()
        cat = str(it.get("category") or "").lower().strip()
        pc = int(it["part_cost"])
        lc = int(it["labour_cost"])
        labour_total += lc

        if mat == "consumable" or cat == "consumable":
            consumables_total += pc
            continue

        parts_gross += pc
        if mat in ("tyre", "tube", "battery"):
            rate = 0.50
            if has_zd:
                sources.append("03_Addon_Covers_Wording.pdf, clause N2")
        elif zd_effective:
            rate = 0.0
        elif mat == "glass":
            rate = 0.0
        elif mat == "fibreglass":
            rate = 0.30
        elif mat in ("plastic", "rubber", "nylon"):
            rate = 0.50 if version == "v3" else 0.40
        elif mat == "metal":
            rate = metal_dep_rate(age_at_loss_months)
        else:
            rate = 0.0

        dep_amt = pc * rate
        parts_dep += dep_amt
        parts_net += pc - dep_amt

    if has_con:
        sources.append("03_Addon_Covers_Wording.pdf, clause K1")
        if version == "v5":
            consumables_paid = min(consumables_total, 5000)
            sources.append(f"{w_file}, clause C4A")
        else:
            consumables_paid = consumables_total
    else:
        consumables_paid = 0
        if consumables_total > 0:
            sources.append(f"{w_file}, clause C4")

    payable = max(0, round(parts_net + labour_total + consumables_paid - comp_ded - vol_ded))

    # Standard approval authority
    if payable <= 150000:
        approver_role = "Claims Executive"
    elif payable <= 500000:
        approver_role = "Claims Manager"
    else:
        approver_role = "Head of Claims"

    return {
        "payable": payable,
        "version": version,
        "wording_file": w_file,
        "is_total_loss": False,
        "idv": idv,
        "parts_gross": parts_gross,
        "parts_dep": round(parts_dep),
        "parts_net": round(parts_net),
        "labour_total": labour_total,
        "consumables_total": consumables_total,
        "consumables_paid": consumables_paid,
        "compulsory_deductible": comp_ded,
        "voluntary_deductible": vol_ded,
        "zd_effective": zd_effective,
        "has_con": has_con,
        "has_ep": has_ep,
        "age_months": age_at_loss_months,
        "standard_approver_role": approver_role,
        "notes": notes,
        "sources": list(dict.fromkeys(sources)),
    }
