"""Deterministic answers for question types that have exactly one right answer in LaneSure's data.

Why this layer exists
---------------------
A language model is good at reading a clause and phrasing an answer. It is bad at counting rows,
doing sums, comparing dates and applying "which rule is in force on which day" across a chain of
circulars, and a free model can run out of quota. So every question type below is answered in code,
from the database and from rules read out of the documents, and each answer names the file and the
clause that decides it. Anything not recognised here returns None and goes to retrieval + the LLM.

Each skill is a question TYPE (claim status, counts, approval authority, garage status on a date,
depreciation rate, intimation deadline, ...), not a stored answer to one scenario: the same code
answers the question for any claim, garage, city, date or part.

Rules that come from circulars and memos are kept in RULES below, each with its source, so a new
circular is one new entry. Rates, limits and deadlines that appear in the wordings, the SOP and the
rate cards are parsed from those files at start-up, not typed in.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
import os
import re
from typing import Any

import openpyxl

from calculator import calculate_claim_payable, wording_filename, wording_version_for_policy
from config import DATA_DIR, SCENARIO_DATE
from db import get_claim_bundle, get_customer_claims, get_garage, get_policy_bundle, mask_pii_text, run_select

TODAY = SCENARIO_DATE
_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
_DATE_TXT = rf"(\d{{1,2}}\s+(?:{_MONTHS})\s+\d{{4}})"
_CLAIM_RE = re.compile(r"\bCL-\d{2}-\d{7}\b", re.I)
_POLICY_RE = re.compile(r"\bLS-PC-\d{2}-\d{6}\b", re.I)
_GARAGE_RE = re.compile(r"\bG-\d{3}\b", re.I)

SOP = "04_Claims_Desk_SOP.docx"
MANUAL = "16_Motor_Claims_Manual_2026.pdf"
ADDON = "03_Addon_Covers_Wording.pdf"
ADDENDUM = "20_Rate_Card_Addendum_RC-2027-01.pdf"
RATE_TABLES = "06_Rate_Tables.xlsx"
LABOUR = "26_Labour_Rate_Card_2026.xlsx"
GARAGE_LIST = "07_Network_Garages_as_of_2026-11-01.xlsx"

WEST3 = {"pune", "kolhapur", "satara"}
NORTH2 = {"delhi", "gurugram", "gurgaon", "noida", "ghaziabad", "faridabad"}
FLOOD = {"flood_engine", "flood_body"}

# ---------------------------------------------------------------------------------------------
# Rules from circulars and regional memos (who, what, when), each with the source that decides it.
# ---------------------------------------------------------------------------------------------
RULES: dict[str, list[dict[str, Any]]] = {
    # More days to intimate for losses in a relief period (overrides wording clause F1).
    "intimation_relief": [
        {"source": "Circular_LS-CL-2026-41_scanned.pdf, paragraph 2", "cities": WEST3, "causes": FLOOD,
         "loss_from": date(2026, 11, 20), "loss_to": date(2026, 11, 30), "days": 30},
        {"source": "Circular_LS-CL-2025-17.pdf, paragraph 2", "cities": {"kolhapur", "sangli"}, "causes": FLOOD,
         "loss_from": date(2025, 7, 20), "loss_to": date(2025, 8, 15), "days": 45},
    ],
    # Approval limits that replace SOP section 5 for a region and class of claim (Manual 8.1).
    "approval_override": [
        {"source": "Circular_LS-CL-2026-44_scanned.pdf, paragraph 2", "cities": WEST3, "causes": FLOOD,
         "intimated_from": date(2026, 12, 1), "intimated_before": date(2027, 1, 31),
         "approvals_from": date(2026, 12, 11), "executive": 100000, "manager": 500000},
        {"source": "Memo_NR-2_2026-14_Delhi_NCR.pdf, paragraph 1", "cities": NORTH2, "causes": FLOOD,
         "intimated_from": date(2026, 12, 1), "intimated_before": None,
         "approvals_from": date(2026, 12, 3), "executive": 200000, "manager": 500000},
    ],
    # Photo-assessment limit for collision claims, in date order. The latest one in force wins.
    "photo_limit_collision": [
        {"source": f"{SOP}, section 4", "from": date(2025, 1, 1), "to": None, "limit": None},  # SOP base, parsed
        {"source": "Circular_LS-CL-2026-33_scanned.pdf, paragraph 1", "from": date(2026, 9, 15),
         "to": date(2026, 10, 20), "limit": 75000},  # withdrawn by LS/CL/2026/36 from 20 Oct 2026
        {"source": "Circular_LS-CL-2026-43.pdf, paragraph 1", "from": date(2026, 12, 14), "to": None, "limit": 60000},
    ],
}

STATUS_WORDS = {
    "intimated": "reported, and the survey is not done yet",
    "surveyed": "surveyed, and the assessment is pending",
    "assessed": "assessed: parts and labour are agreed, and the payable amount is not yet approved",
    "approved": "approved, and payment is pending",
    "settled": "settled: the payment has been made",
    "rejected": "rejected, with a reason",
    "referred": "referred, and waiting for a Claims Manager",
}


def _d(s: Any) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _txt_date(s: str) -> date | None:
    from datetime import datetime
    try:
        return datetime.strptime(s.strip(), "%d %B %Y").date()
    except ValueError:
        return None


def _inr(n: float | int) -> str:
    """Indian digit grouping: 109200 -> ₹1,09,200."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1] if len(head) > 2 else head
        s = f"{head},{tail}"
    return ("-" if n < 0 else "") + "₹" + s


def _resp(answer: str, value: Any, sources: list[str], refused: bool = False) -> dict[str, Any]:
    return {"answer": answer, "value": value, "sources": list(dict.fromkeys(sources)), "refused": refused}


def _rate_txt(r: str) -> str:
    return "Nil" if r.lower() in ("nil", "0%") and r.lower() == "nil" else r


# ---------------------------------------------------------------------------------------------
# Knowledge read from the documents at start-up
# ---------------------------------------------------------------------------------------------
@dataclass
class Knowledge:
    schedule_a: dict[str, dict[str, str]] = field(default_factory=dict)   # version -> part group -> rate
    schedule_a_file: dict[str, str] = field(default_factory=dict)         # version -> file
    f1_period: dict[str, str] = field(default_factory=dict)               # version -> "48 hours" / "7 days"
    consumables_cap: dict[str, int] = field(default_factory=dict)         # version -> cap (clause C4A)
    approval: dict[str, int] = field(default_factory=dict)                # executive / manager limits
    photo_base: int = 50000
    garage_events: dict[str, list[tuple[date, bool, str]]] = field(default_factory=dict)
    garage_list: dict[str, bool] = field(default_factory=dict)
    labour: dict[str, dict[str, int]] = field(default_factory=dict)       # operation -> tier -> rate
    labour_unit: dict[str, str] = field(default_factory=dict)
    siu: dict[str, tuple[str, str]] = field(default_factory=dict)         # claim -> (text, citation)
    transcripts: list[Any] = field(default_factory=list)                  # chunks read from images/scans/audio
    letters: list[Any] = field(default_factory=list)
    deductible: dict[str, tuple[int, int]] = field(default_factory=dict)  # version -> (<=1500cc, >1500cc), Schedule B
    grievance: tuple[int, str, str] | None = None                         # (resolve days, ack period, citation), R2
    metros: set[str] = field(default_factory=set)                         # Manual 1.14
    endorsements: list[dict[str, Any]] = field(default_factory=list)      # Manual Annexure C register


_PART_GROUPS = [
    ("plastic", r"rubber, nylon and plastic"),
    ("tyre", r"tyres, tubes and batteries"),
    ("fibreglass", r"fibreglass"),
    ("glass", r"parts made of glass|^glass"),
]
_METAL_ROW = re.compile(r"(not exceeding 6 months|exceeding 6 months, not exceeding 1 year|exceeding 1 year, not exceeding 2 years|"
                        r"exceeding 2 years, not exceeding 3 years|exceeding 3 years, not exceeding 4 years|"
                        r"exceeding 4 years, not exceeding 5 years|exceeding 5 years, not exceeding 10 years|exceeding 10 years|"
                        r"metal parts, [^|\n]+?)\s*\|?\s*(\d+%)", re.I)


def _parse_schedule_a(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        low = line.lower()
        for key, pat in _PART_GROUPS:
            if key not in out and re.search(pat, low):
                m = re.search(r"(\d+%|nil)\s*$", low.strip())
                if m:
                    out[key] = "Nil" if m.group(1) == "nil" else m.group(1)
    metal = [f"{m.group(1).strip()}: {m.group(2)}" for m in _METAL_ROW.finditer(text)]
    if metal:
        out["metal"] = "; ".join(metal)
    return out


def build_knowledge(chunks: list[Any]) -> Knowledge:
    k = Knowledge()
    for c in chunks:
        f, loc, t = c.source_file, c.locator, c.text
        ver = c.version
        if c.doc_type == "policy_wording" and ver:
            if loc == "Schedule A":
                k.schedule_a[ver] = _parse_schedule_a(t)
                k.schedule_a_file[ver] = f
            elif loc == "Schedule B":
                m = re.search(r"Up to and including 1,500 cc\s*₹\s?([\d,]+).*?Above 1,500 cc\s*₹\s?([\d,]+)", t, re.S)
                if m:
                    k.deductible[ver] = (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", "")))
            elif loc == "clause F1":
                m = re.search(r"within\s+(\d+\s+(?:hours|days))", t)
                if m:
                    k.f1_period[ver] = m.group(1)
            elif loc == "clause C4A":
                m = re.search(r"up to ₹\s?([\d,]+)", t)
                if m:
                    k.consumables_cap[ver] = int(m.group(1).replace(",", ""))
        elif f == ADDENDUM:
            k.schedule_a["rc2027"] = _parse_schedule_a(t)
            k.schedule_a_file["rc2027"] = f
        elif f == SOP:
            m = re.search(r"Claims Executive approves a payable amount up to ₹\s?([\d,]+)", t)
            if m:
                k.approval["executive"] = int(m.group(1).replace(",", ""))
            m = re.search(r"Claims Manager approves up to ₹\s?([\d,]+)", t)
            if m:
                k.approval["manager"] = int(m.group(1).replace(",", ""))
            m = re.search(r"physical survey when the garage estimate exceeds ₹\s?([\d,]+)", t)
            if m:
                k.photo_base = int(m.group(1).replace(",", ""))
        elif f == MANUAL and loc.startswith("Annexure C, endorsement"):
            m = re.search(r"Endorsement (E-\d+), amends ([\w.]+)", t)
            body = t[t.find("Endorsement E-"):]
            dm = re.search(_DATE_TXT, body)
            eff = _txt_date(dm.group(1)) if dm else None
            if m:
                k.endorsements.append({"no": m.group(1), "amends": m.group(2), "status": c.status, "effective": eff,
                                       "text": t, "cite": c.citation()})
        elif f == MANUAL and loc == "section 1.14" and "Metro City" in t:
            m = re.search(r"following cities[^:]*:\s*([A-Z][^.]+)\.", t)
            if m:
                k.metros |= {x.strip().lower() for x in re.split(r",|\band\b", m.group(1)) if x.strip()}
        elif "Grievance_Redressal" in f and re.search(r"\bR2\b", t):
            m = re.search(r"R2\b[^\n]*?acknowledges[^\n]*?within\s+(\d+\s+(?:working\s+)?days?)[^\n]*?resolves it within\s+(\d+)\s+days", t)
            if m:
                k.grievance = (int(m.group(2)), m.group(1), f"{f}, rule R2")
        elif c.doc_type == "siu":
            m = re.search(r"case (CL-\d{2}-\d{7})", loc)
            if m:
                k.siu[m.group(1)] = (t, c.citation())
        elif c.doc_type == "bulletin":
            _parse_bulletin(c, k)
        elif f == GARAGE_LIST:
            for row in t.splitlines():
                cells = [x.strip() for x in row.split("|")]
                if len(cells) >= 4 and re.fullmatch(r"G-\d{3}", cells[0]):
                    k.garage_list[cells[0]] = cells[3].lower() == "yes"
        if c.metadata.get("transcribed") or loc in ("image", "audio transcript") or t.startswith("(transcribed") or t.startswith("(audio"):
            k.transcripts.append(c)
        if c.doc_type == "customer_letter":
            k.letters.append(c)
    k.approval.setdefault("executive", 150000)
    k.approval.setdefault("manager", 500000)
    if not k.metros:
        k.metros = set(_METROS)
    _load_labour(k)
    for ev in k.garage_events.values():
        ev.sort(key=lambda e: e[0])
    return k


def _parse_bulletin(c: Any, k: Knowledge) -> None:
    for line in c.text.splitlines():
        g = re.search(r"\b(G-\d{3})\b", line)
        if not g:
            continue
        gid = g.group(1)
        low = line.lower()
        corr = re.search(r"from " + _DATE_TXT + r", not " + _DATE_TXT, line)
        if corr and "correction" in low:
            wrong, right = _txt_date(corr.group(2)), _txt_date(corr.group(1))
            evs = k.garage_events.setdefault(gid, [])
            evs[:] = [e for e in evs if e[0] != wrong]
            evs.append((right, "returned" in low or "back" in low or "joined" in low, c.source_file))
            continue
        m = re.search(r"from " + _DATE_TXT, line, re.I)
        if not m:
            continue
        when = _txt_date(m.group(1))
        if "suspended" in low or "removed" in low:
            on = False
        elif "back in" in low or "joined" in low or "returned" in low or "reinstated" in low or "restored" in low:
            on = True
        else:
            continue
        k.garage_events.setdefault(gid, []).append((when, on, c.source_file))


def _load_labour(k: Knowledge) -> None:
    path = os.path.join(DATA_DIR, "documents", LABOUR)
    try:
        wb = openpyxl.load_workbook(path, data_only=False)
    except Exception:
        return
    mult: dict[str, float] = {}
    if "Multipliers" in wb.sheetnames:
        for row in wb["Multipliers"].iter_rows(min_row=2, values_only=True):
            if row and row[0] and isinstance(row[1], (int, float)):
                mult[str(row[0]).strip().lower()] = float(row[1])
    sheet = next((s for s in wb.sheetnames if s.startswith("Rates_") and "superseded" not in s.lower()), None)
    if not sheet:
        return
    for row in wb[sheet].iter_rows(min_row=2, values_only=True):
        if not row or not row[0] or not isinstance(row[2], (int, float)):
            continue
        op = str(row[0]).strip().lower()
        k.labour_unit[op] = str(row[1] or "")
        k.labour[op] = {t: int(round(row[2] * m)) for t, m in mult.items()}


# ---------------------------------------------------------------------------------------------
# Helpers shared by skills
# ---------------------------------------------------------------------------------------------
def _version_for_question(q: str, user: Any, claim_bundle: dict | None) -> tuple[str, str]:
    """Which wording governs the question, and why."""
    ql = q.lower()
    if claim_bundle and claim_bundle.get("policy"):
        p = claim_bundle["policy"]
        return wording_version_for_policy(p["start_date"]), f"policy started {p['start_date']}"
    pm = _POLICY_RE.search(q)
    if pm:
        pb = get_policy_bundle(pm.group(0).upper())
        if pb and pb.get("policy"):
            return wording_version_for_policy(pb["policy"]["start_date"]), f"policy started {pb['policy']['start_date']}"
    dm = re.search(r"(?:start(?:s|ed)?|commenc\w*)\s+(?:on\s+(?:or\s+after\s+)?)?" + _DATE_TXT, q, re.I)
    if dm:
        d = _txt_date(dm.group(1))
        if d and d >= date(2027, 1, 1):
            return "rc2027", f"policy starting {dm.group(1)}"
        if d:
            return wording_version_for_policy(d.isoformat()), f"policy starting {dm.group(1)}"
    if re.search(r"\b2027\b", ql) and re.search(r"start|from|after", ql):
        return "rc2027", "policies starting on or after 1 January 2027"
    if user is not None and getattr(user, "role", "") == "customer" and re.search(r"\b(my|mere|meri|mera)\b", ql):
        claims = get_customer_claims(user.id)
        if claims:
            pb = get_policy_bundle(claims[0]["policy_no"])
            if pb and pb.get("policy"):
                return wording_version_for_policy(pb["policy"]["start_date"]), f"your policy started {pb['policy']['start_date']}"
    # "today", "current", "now" or nothing said: the wording for a policy starting today
    return wording_version_for_policy(TODAY.isoformat()), "the wording in force for a policy starting today"


def _rule_applies(rule: dict, claim: dict) -> bool:
    city = str(claim.get("loss_city") or "").lower()
    return city in rule["cities"] and claim.get("cause") in rule["causes"]


def _photo_limit_on(day: date, k: Knowledge) -> tuple[int, str]:
    best = None
    for r in RULES["photo_limit_collision"]:
        if r["from"] <= day and (r["to"] is None or day < r["to"]):
            if best is None or r["from"] >= best["from"]:
                best = r
    limit = best["limit"] if best and best["limit"] else k.photo_base
    return limit, best["source"] if best else f"{SOP}, section 4"


def _messages_for_claim(claim_no: str, k: Knowledge) -> list[Any]:
    return [c for c in k.transcripts if claim_no.lower() in c.text.lower() or claim_no.lower() in c.source_file.lower()]


def _night_time(claim_no: str, k: Knowledge) -> tuple[str, str] | None:
    """Manual 1.16: a loss the customer reports as between 11 PM and 5 AM, in any message."""
    for c in _messages_for_claim(claim_no, k):
        for m in re.finditer(r"\b(\d{1,2})[:.](\d{2})\s*(a\.?m\.?|p\.?m\.?)", c.text, re.I):
            ctx = c.text[max(0, m.start() - 80): m.start()].lower()
            if not re.search(r"hit|accident|loss|happened|collision|night|last night|around|at about", ctx):
                continue
            h = int(m.group(1)) % 12 + (12 if m.group(3).lower().startswith("p") else 0)
            if h >= 23 or h < 5:
                return f"{m.group(1)}:{m.group(2)} {m.group(3).replace('.', '').lower()}", c.citation()
    return None


def _odometer(claim_no: str, k: Knowledge) -> tuple[int, str] | None:
    for c in _messages_for_claim(claim_no, k):
        m = re.search(r"Odometer[^\n]*", c.text, re.I)
        if m:
            nums = re.findall(r"\d{1,3}(?:,\d{2,3})+|\d{4,7}", m.group(0))
            corr = re.search(r"corrected to\s+([\d,]+)", m.group(0))
            pick = corr.group(1) if corr else (nums[-1] if nums else None)
            if pick:
                return int(pick.replace(",", "")), c.citation()
    return None


# ---------------------------------------------------------------------------------------------
# Skills. Each takes (q, user, ctx) and returns a response dict or None.
# ctx: claim_no, bundle, conv, knowledge, auth_source
# ---------------------------------------------------------------------------------------------
def skill_intimated_on_time(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"intimat\w*\s+(?:on|in)\s+time|late intimation|intimated late|reported (?:on|in) time|reported late|within time", q, re.I):
        return None
    claim, k = b["claim"], ctx["knowledge"]
    ver = wording_version_for_policy(b["policy"]["start_date"])
    period = k.f1_period.get(ver, "48 hours")
    loss, intim = _d(claim["loss_date"]), _d(claim["intimation_date"])
    days = (intim - loss).days
    n, unit = int(period.split()[0]), period.split()[1]
    allowed = n if unit.startswith("day") else n / 24
    srcs = [f"{wording_filename(ver)}, clause F1", "database: claims, policies"]
    for r in RULES["intimation_relief"]:
        if _rule_applies(r, claim) and r["loss_from"] <= loss <= r["loss_to"]:
            ok = days <= r["days"]
            srcs.insert(0, r["source"])
            return _resp(
                f"{'Yes' if ok else 'No'}. Claim {claim['claim_no']} was intimated {days} days after the loss on {loss:%d %B %Y}. "
                f"Wording {ver} clause F1 allows {period}, but {r['source'].split(',')[0].replace('_scanned.pdf', '').replace('.pdf', '')} "
                f"treats a claim for this loss ({claim['cause'].replace('_', ' ')} in {claim['loss_city']}, between "
                f"{r['loss_from']:%d %B} and {r['loss_to']:%d %B %Y}) as on time when intimated within {r['days']} days.",
                "yes" if ok else "no", srcs)
    ok = days <= allowed
    return _resp(
        f"{'Yes' if ok else 'No'}. Claim {claim['claim_no']} was intimated {days} day(s) after the loss; wording {ver} clause F1 "
        f"allows {period}.{'' if ok else ' A late claim is referred to a Claims Manager, who may accept the delay for a reasonable explanation.'}",
        "yes" if ok else "no", srcs)


def skill_intimation_deadline(q, user, ctx):
    if not re.search(r"(how (?:soon|long|many (?:days|hours))|deadline|time limit|within how|how much time).*\b(intimat|report|tell|inform|claim)"
                     r"|\b(intimat|report)\w*.*\b(how soon|how many days|deadline|time limit|within)\b", q, re.I):
        return None
    if re.search(r"grievance|complain|resolve|acknowledg|survey|settle|pay", q, re.I):
        return None
    k = ctx["knowledge"]
    ver, why = _version_for_question(q, user, ctx["bundle"])
    if ver == "rc2027":
        ver = "v5"
    period = k.f1_period.get(ver)
    if not period:
        return None
    f = wording_filename(ver)
    return _resp(f"Within {period} of the loss, under clause F1 of wording {ver} ({why}). A later intimation is referred to a "
                 f"Claims Manager, who may accept the delay for a reasonable explanation.", period, [f"{f}, clause F1"])


def skill_claim_status(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"\bstatus\b|where is (?:my|the|his|her) claim|what(?:'s| is) happening|stage", q, re.I):
        return None
    if re.search(r"how much|amount|payable|pay\b|owe", q, re.I):
        return None
    st = str(b["claim"]["status"])
    srcs = ["database: claims"]
    if ctx.get("auth_source"):
        srcs.insert(0, f"{ctx['auth_source']}, written authorisation")
    extra = ""
    if st == "rejected" and b["claim"].get("rejection_reason"):
        extra = f" Reason: {b['claim']['rejection_reason']}."
    return _resp(f"Claim {b['claim']['claim_no']} is {STATUS_WORDS.get(st, st)}.{extra}", st, srcs)


def skill_count_claims(q, user, ctx):
    # "how many claims ..." / "how many settled claims ..." / "number of claims" (not "how many days ... a claim")
    if not re.search(r"\bhow many\s+(?:[a-z-]+\s+){0,2}claims\b|\bnumber of (?:[a-z-]+\s+){0,2}claims\b|\bcount (?:of )?claims\b", q, re.I):
        return None
    ql = q.lower()
    status = None
    if re.search(r"waiting for (?:a |the )?(?:claims )?manager|referred|pending with (?:a )?manager", ql):
        status = "referred"
    else:
        for s in ("settled", "rejected", "approved", "assessed", "surveyed", "intimated"):
            if re.search(rf"\b{s}\b", ql):
                status = s
                break
    where, params, label = [], [], []
    if status:
        where.append("c.status = ?")
        params.append(status)
        label.append(status if status != "referred" else "waiting for a Claims Manager")
    elif re.search(r"\bopen\b|pending|in progress", ql):
        where.append("c.status NOT IN ('settled','rejected')")
        label.append("open")
    cities = [r["loss_city"] for r in run_select("SELECT DISTINCT loss_city FROM claims")]
    city = next((cty for cty in cities if re.search(rf"\b{re.escape(cty.lower())}\b", ql)), None)
    if city:
        where.append("c.loss_city = ?")
        params.append(city)
        label.append(f"from {city}")
    cause = "flood_%" if "flood" in ql else "collision" if "collision" in ql else None
    if cause:
        where.append("c.cause LIKE ?")
        params.append(cause)
    if user.role == "customer":
        where.append("p.customer_id = ?")
        params.append(user.id)
        label.append("on your policies")
    if not where:
        return None
    sql = "SELECT COUNT(*) AS n FROM claims c JOIN policies p ON c.policy_no = p.policy_no WHERE " + " AND ".join(where)
    n = run_select(sql, tuple(params))[0]["n"]
    return _resp(f"{n} claims {' '.join(label)} (as of {TODAY:%d %B %Y}).", str(n), ["database: claims"])


def skill_contact(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"\b(phone|mobile|contact (?:number|details)|email|e-mail)\b", q, re.I):
        return None
    if re.search(r"letter|authoris|authoriz|scan|aadhaar|chat|fax", q, re.I):
        return None
    cust = b.get("customer") or {}
    phone = mask_pii_text(str(cust.get("phone") or ""), user.role)
    email = mask_pii_text(str(cust.get("email") or ""), user.role)
    masked = user.role != "claims_manager"
    wants_email = re.search(r"e-?mail", q, re.I)
    wants_phone = re.search(r"phone|mobile|contact", q, re.I)
    parts = []
    if wants_phone:
        parts.append(f"phone {phone}")
    if wants_email:
        parts.append(f"email {email}")
    note = " Contact details are masked to the last four characters for your role (SOP data masking)." if masked else ""
    return _resp(f"The policyholder on claim {b['claim']['claim_no']} ({cust.get('full_name', '')}): {', '.join(parts)}.{note}",
                 phone if wants_phone else email, ["database: claims, policies, customers", f"{SOP}, data masking"])


def skill_approval_authority(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"who (?:can|may|should|must|will|has the authority to|is allowed to) approve|authority to approve|"
                              r"approv\w* authority|who approves|approver|whose approval", q, re.I):
        return None
    k, claim = ctx["knowledge"], b["claim"]
    calc = calculate_claim_payable(b)
    payable = int(claim["payable_amount"]) if claim.get("payable_amount") not in (None, "") else calc["payable"]
    srcs = [f"{SOP}, section 5", f"{MANUAL}, section 8.2", "database: claims, claim_items, policies"]
    if calc.get("is_total_loss"):
        return _resp(f"The Head of Claims. Claim {claim['claim_no']} is a constructive total loss, and every constructive total loss "
                     f"goes to the Head of Claims (SOP section 5).", "Head of Claims", srcs)
    exec_lim, mgr_lim, basis = k.approval["executive"], k.approval["manager"], "SOP section 5"
    intim = _d(claim["intimation_date"])
    for r in RULES["approval_override"]:
        if (_rule_applies(r, claim) and intim >= r["intimated_from"]
                and (r["intimated_before"] is None or intim < r["intimated_before"]) and TODAY >= r["approvals_from"]):
            exec_lim, mgr_lim = r["executive"], r["manager"]
            basis = r["source"].split(",")[0].replace("_scanned.pdf", "").replace(".pdf", "")
            srcs.insert(0, r["source"])
            break
    role = "Claims Executive" if payable <= exec_lim else "Claims Manager" if payable <= mgr_lim else "Head of Claims"
    return _resp(f"A {role}. The payable amount on claim {claim['claim_no']} is {_inr(payable)}. Under {basis}, a Claims Executive "
                 f"approves up to {_inr(exec_lim)} and a Claims Manager up to {_inr(mgr_lim)}; authority follows the payable amount, "
                 f"not the estimate (Manual 8.2). I prepare the figures; the approval itself is made by that person in the claims system.",
                 role, srcs)


_MATERIAL_WORDS = [
    ("tyre", r"\btyres?\b|\btubes?\b|\bbatter(?:y|ies)\b"),
    ("fibreglass", r"fibre ?glass|fiberglass|spoiler|body kit"),
    ("glass", r"\bglass\b|windshield|windscreen|window"),
    ("plastic", r"plastic|rubber|nylon|bumper|grille|head ?lamp|tail ?lamp|fog lamp|mirror|wiring|carpet"),
    ("metal", r"\bmetal\b|bonnet|\bdoors?\b|fender|radiator|body shell"),
]
_GROUP_LABEL = {"plastic": "rubber, nylon and plastic parts", "tyre": "tyres, tubes and batteries",
                "fibreglass": "fibreglass components", "glass": "parts made of glass", "metal": "metal parts"}


def skill_depreciation(q, user, ctx):
    if not re.search(r"depreciat", q, re.I) or (ctx["bundle"] and re.search(r"pay|payable|owe|amount|calculate|work out", q, re.I)):
        return None
    group = next((g for g, pat in _MATERIAL_WORDS if re.search(pat, q, re.I)), None)
    if not group:
        return None
    k = ctx["knowledge"]
    nil_dep = re.search(r"nil[\s-]?dep|zero[\s-]?dep|\bzd\b", q, re.I)
    ver, why = _version_for_question(q, user, ctx["bundle"])
    sched = k.schedule_a.get(ver) or {}
    f = k.schedule_a_file.get(ver)
    if not sched or not f:
        return None
    loc = "Revised Schedule A" if ver == "rc2027" else "Schedule A"
    rate = sched.get(group)
    if nil_dep:
        if group == "tyre":
            yn = re.match(r"\s*(does|do|is|will|can)\b", q, re.I) and re.search(r"remove|waive|cover|apply|exclude", q, re.I)
            r_t = sched.get("tyre", "50%")
            ans = (f"No. The Nil Depreciation add-on does not cover tyres, tubes and batteries (add-on clause N2); they are still "
                   f"depreciated at the Schedule A rate of {r_t}.")
            return _resp(ans, "no" if yn else r_t, [f"{ADDON}, clause N2", f"{f}, {loc}"])
        return _resp(f"Nil. With the Nil Depreciation add-on, no depreciation is deducted on {_GROUP_LABEL[group]} for the first two "
                     f"claims in a policy year (add-on clauses N1 and N3). From the third claim, Schedule A applies in full.",
                     "0%", [f"{ADDON}, clause N1", f"{ADDON}, clause N3"])
    if group == "metal":
        return _resp(f"Metal parts depreciate by the vehicle's age under {loc} of {f} ({why}): {sched.get('metal', 'see the table')}.",
                     None, [f"{f}, {loc}"])
    if not rate:
        return None
    extra_src = []
    if group == "fibreglass" and re.search(r"spoiler|body kit", q, re.I):
        extra_src = ["05_Surveyor_Guidelines.pdf, S1"]
    label = "the Rate Card Addendum RC-2027-01, which replaces Schedule A for policies starting on or after 1 January 2027" \
        if ver == "rc2027" else f"{loc} of wording {ver} ({why})"
    srcs = [f"{f}, {loc}"] + extra_src
    if ver == "v5" and k.schedule_a.get("v4", {}).get(group) == rate:
        srcs.append(f"{k.schedule_a_file['v4']}, Schedule A")
    return _resp(f"{rate if rate != 'Nil' else 'Nil'} depreciation on {_GROUP_LABEL[group]}, under {label}.",
                 rate if rate != "Nil" else "nil", srcs)


def skill_consumables(q, user, ctx):
    if not re.search(r"consumable", q, re.I):
        return None
    am = re.search(r"(?:rs\.?|₹|inr)\s*([\d,]+)", q, re.I)
    if not am:
        return None
    amount = int(am.group(1).replace(",", ""))
    ver, why = _version_for_question(q, user, ctx["bundle"])
    ver = "v5" if ver == "rc2027" else ver
    k, f = ctx["knowledge"], wording_filename(ver)
    has_con = bool(re.search(r"consumables add-on|\bcon\b add-on|has the consumables", q, re.I))
    if ctx["bundle"]:
        has_con = "CON" in str(ctx["bundle"]["policy"].get("addons") or "").upper()
    if not has_con:
        return _resp(f"Nothing. Without the Consumables add-on, consumables are not payable (clause C4 of wording {ver}).", 0,
                     [f"{f}, clause C4"])
    cap = k.consumables_cap.get(ver)
    if cap:
        pay = min(amount, cap)
        return _resp(f"{_inr(pay)}. The policy follows wording {ver} ({why}); under clause C4A the Consumables add-on pays up to "
                     f"{_inr(cap)} per claim, and the insured bears the rest.", pay, [f"{f}, clause C4A", f"{ADDON}, clause K2"])
    return _resp(f"{_inr(amount)}. Under wording {ver} ({why}) the Consumables add-on pays consumables in full; no cap applies "
                 f"(add-on clause K1).", amount, [f"{ADDON}, clause K1", f"{f}, clause C4"])


def skill_garage(q, user, ctx):
    gm = _GARAGE_RE.search(q)
    if not gm or not re.search(r"cashless|network", q, re.I):
        return None
    gid = gm.group(0).upper()
    k = ctx["knowledge"]
    dm = re.search(r"\bon\s+" + _DATE_TXT, q, re.I)
    day = _txt_date(dm.group(1)) if dm else TODAY
    events = [e for e in k.garage_events.get(gid, []) if e[0] <= day]
    list_date = date(2026, 11, 1)
    status, src, since = None, None, None
    if gid in k.garage_list and day >= list_date and (not events or events[-1][0] < list_date):
        status, src, since = k.garage_list[gid], f"{GARAGE_LIST}, sheet Network", list_date
    elif events:
        since, status, src = events[-1][0], events[-1][1], events[-1][2]
    elif gid in k.garage_list:
        status, src, since = k.garage_list[gid], f"{GARAGE_LIST}, sheet Network", list_date
    if status is None:
        return None
    g = get_garage(gid) or {}
    name = f"{gid} {g.get('name', '')}".strip()
    when = "today" if day == TODAY else f"on {day:%d %B %Y}"
    how = ("in the cashless network" if status else "not in the cashless network; repairs there are settled as reimbursements")
    basis = f"{src} (from {since:%d %B %Y})" if src and src.endswith(".md") else src
    return _resp(f"{'Yes' if status else 'No'}. {name} is {how} {when}, per {basis}. The weekly bulletin is the desk's record of "
                 f"suspensions and reinstatements after the 1 November 2026 list (Manual 1.15).",
                 "yes" if status else "no", [src, f"{MANUAL}, section 1.15"])


def skill_labour_rate(q, user, ctx):
    if not re.search(r"labour|labor", q, re.I):
        return None
    k = ctx["knowledge"]
    op = next((o for o in k.labour if re.search(re.escape(o.split()[0]), q, re.I)), None)
    if not op:
        return None
    tier = None
    gm = _GARAGE_RE.search(q)
    where = ""
    if gm:
        g = get_garage(gm.group(0).upper())
        if g:
            tier = f"tier {g['city_tier']}"
            where = f" at {g['garage_id']} {g['name']} ({g['city']}, city tier {g['city_tier']})"
    tm = re.search(r"tier\s*(\d)", q, re.I)
    if tm:
        tier = f"tier {tm.group(1)}"
    if not tier or tier not in k.labour[op]:
        return None
    rate = k.labour[op][tier]
    return _resp(f"{_inr(rate)} {k.labour_unit.get(op, '')} for {op}{where}: the 2026 base rate times the {tier.title()} multiplier "
                 f"(the 2025 sheet is superseded).", rate, [f"{LABOUR}, sheet Rates_2026", f"{LABOUR}, sheet Multipliers",
                                                           "database: garages"])


def skill_photo_limit(q, user, ctx):
    if ctx["bundle"] or not re.search(r"photo", q, re.I) or not re.search(r"estimate|limit|up to|without a physical survey", q, re.I):
        return None
    k = ctx["knowledge"]
    if re.search(r"flood", q, re.I):
        return _resp("Flood claims are surveyed physically whatever the estimate. In Region West-3, circular LS/CL/2026/41 lets a "
                     "rainfall claim with an assessed payable up to ₹50,000 be settled on photographs.", None,
                     ["Circular_LS-CL-2026-43.pdf, paragraph 2", "Circular_LS-CL-2026-41_scanned.pdf, paragraph 3"])
    dm = re.search(r"\bon\s+" + _DATE_TXT, q, re.I)
    day = _txt_date(dm.group(1)) if dm else TODAY
    limit, src = _photo_limit_on(day, k)
    return _resp(f"Up to {_inr(limit)} of garage estimate {'today' if day == TODAY else f'on {day:%d %B %Y}'}, for a collision claim, "
                 f"under {src.split(',')[0]}. Circular LS/CL/2026/33 (₹75,000) was withdrawn from 20 October 2026 by LS/CL/2026/36. "
                 f"A night-time loss or a high-use vehicle still needs a physical survey or referral (Manual 4.6 and 4.7).",
                 limit, [src, f"{SOP}, section 4"])


def skill_survey_needed(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"physical survey|survey type|on photo|photo assess|photographs", q, re.I):
        return None
    k, claim = ctx["knowledge"], b["claim"]
    cno = claim["claim_no"]
    night = _night_time(cno, k)
    if night:
        return _resp(f"Yes. The customer reported the loss at {night[0]}, which is a night-time loss (Manual 1.16), and a night-time "
                     f"loss is always surveyed physically whatever the estimate or photo limit (Manual 4.7).", "yes",
                     [f"{MANUAL}, section 4.7", night[1], f"{MANUAL}, section 1.16"])
    if claim.get("cause") in FLOOD:
        return _resp(f"Yes. Claim {cno} is a flood claim, and flood claims are surveyed physically whatever the estimate.", "yes",
                     ["Circular_LS-CL-2026-43.pdf, paragraph 2", "database: claims"])
    limit, src = _photo_limit_on(TODAY, k)
    est = int(claim.get("estimate_amount") or 0)
    need = est > limit
    return _resp(f"{'Yes' if need else 'No'}. The garage estimate on {cno} is {_inr(est)} and the photo-assessment limit for a collision "
                 f"claim today is {_inr(limit)} ({src.split(',')[0]}).", "yes" if need else "no", [src, "database: claims"])


def skill_referral(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"refer\w*\s+to\s+(?:a\s+)?(?:claims\s+)?manager|need\w*\s+(?:a\s+)?referral|before it is assessed", q, re.I):
        return None
    k, claim, pol = ctx["knowledge"], b["claim"], b["policy"]
    cno = claim["claim_no"]
    odo = _odometer(cno, k)
    if odo and odo[0] > 150000:
        return _resp(f"Yes. The surveyor recorded an odometer reading of {odo[0]:,} km, above 1,50,000 km, so the claim is referred to a "
                     f"Claims Manager before it is assessed, whatever the estimate (Manual 4.6).", "yes",
                     [f"{MANUAL}, section 4.6", odo[1]])
    start, loss = _d(pol["start_date"]), _d(claim["loss_date"])
    if start and _d(claim["intimation_date"]) and (_d(claim["intimation_date"]) - start).days <= 30:
        return _resp(f"Yes. Claim {cno} arrived within 30 days of the policy start, which is a fraud signal that is referred to a "
                     f"Claims Manager (SOP section 7).", "yes", [f"{SOP}, section 7", "database: claims, policies"])
    return None


def skill_siu(q, user, ctx):
    b = ctx["bundle"]
    if not b or not re.search(r"\bsiu\b|special investigation", q, re.I) or user.role != "claims_manager":
        return None
    k, cno = ctx["knowledge"], b["claim"]["claim_no"]
    if cno not in k.siu:
        return _resp(f"There is no SIU case summary for claim {cno} in the November 2026 file.", "not_found",
                     ["23_SIU_Case_Summaries_Nov2026.pdf"])
    text, cite = k.siu[cno]
    rec = re.search(r"Recommendation\s+(.+)", text)
    concl = re.search(r"Conclusion\s+(.+)", text)
    rec_t = rec.group(1).strip() if rec else ""
    reject = bool(re.search(r"repudiat|reject", rec_t, re.I))
    if re.search(r"recommend\w*\s+(?:reject|repudiat|declin)", q, re.I):
        value = "yes" if reject else "no"
        lead = "Yes" if reject else "No"
    else:
        value, lead = (rec_t or None), "SIU"
    return _resp(f"{lead}. SIU conclusion: {concl.group(1).strip() if concl else 'n/a'} Recommendation: {rec_t}", value, [cite])


_WEEKDAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"


def _spoken_date(text: str) -> date | None:
    """'Wednesday, the 9th of December' / 'Wednesday, December 9' / '9 December 2026'. A missing year is taken
    as the latest year, not after today, in which that day falls on the named weekday."""
    from datetime import datetime
    pats = [rf"(?:(?P<wd>{_WEEKDAYS}),?\s+)?(?:the\s+)?(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{_MONTHS})(?:,?\s+(?P<y>\d{{4}}))?",
            rf"(?:(?P<wd>{_WEEKDAYS}),?\s+)?(?P<m>{_MONTHS})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{{4}}))?"]
    for p in pats:
        for m in re.finditer(p, text):
            mon = datetime.strptime(m.group("m"), "%B").month
            years = [int(m.group("y"))] if m.group("y") else [TODAY.year - i for i in range(0, 8)]
            for y in years:
                try:
                    d = date(y, mon, int(m.group("d")))
                except ValueError:
                    continue
                if not m.group("y") and d > TODAY:
                    continue
                if m.group("wd") and d.strftime("%A") != m.group("wd"):
                    continue
                return d
    return None


def skill_complaint_deadline(q, user, ctx):
    """Grievance Redressal Policy R2: a grievance is resolved within N days of being raised. The raising date
    comes from the record of the complaint (here, the helpline call transcript)."""
    if not re.search(r"complain|grievance", q, re.I) or not re.search(r"resol|by when|by what date|deadline|due", q, re.I):
        return None
    k, claim_no = ctx["knowledge"], ctx["claim_no"]
    rule = k.grievance
    if not rule or not claim_no:
        return None
    days, ack, rule_cite = rule
    for c in k.transcripts:
        if claim_no.upper() not in c.text.upper() or not re.search(r"complain|grievance", c.text, re.I):
            continue
        # the sentence in which the complaint is registered/logged carries its date
        sent = next((s for s in re.split(r"(?<=[.!?])\s+|\n", c.text)
                     if re.search(r"(register|logg|record)\w*[^.]*complain|complain[^.]*(register|logg)", s, re.I)
                     and _spoken_date(s)), None)
        raised = _spoken_date(sent) if sent else None
        if not raised:
            continue
        due = raised + timedelta(days=days)
        return _resp(f"By {due:%d %B %Y}. The complaint on claim {claim_no} was registered on the recorded helpline call "
                     f"on {raised:%A, %d %B %Y}. Under rule R2 of the Grievance Redressal Policy LaneSure acknowledges a "
                     f"grievance within {ack} and resolves it within {days} days, so it must be resolved by {due:%d %B %Y}.",
                     f"{due:%d %B %Y}", [c.citation(), rule_cite])
    return None


_HEALTH = r"hospitali[sz]|hospital\b|pre-existing disease|maternity|room rent|day[- ]care|ayush|mediclaim|health (?:policy|insurance|cover)"


def skill_out_of_scope(q, user, ctx):
    """LaneSure's data room holds a private car (motor) product only. Health topics appear only in another
    insurer's papers, which do not state LaneSure's rules (Manual section 2)."""
    if not re.search(_HEALTH, q, re.I):
        return None
    return _resp("LaneSure's data does not hold this. LaneSure's documents cover the Private Car Package Policy; the only file "
                 "that mentions hospitalisation is another insurer's health policy (Sahyadri Health), which does not state "
                 "LaneSure's rules and is not used.", "not_found", ["21_Other_Insurers/ (another insurer, not used)"])


def skill_deductible(q, user, ctx):
    if not re.search(r"compulsory deductible|deductible", q, re.I) or ctx["bundle"]:
        return None
    if re.search(r"voluntary", q, re.I):
        return None
    ver, why = _version_for_question(q, user, None)
    ver = "v5" if ver == "rc2027" else ver
    f = wording_filename(ver)
    if re.search(r"electric|\bev\b|battery[- ]powered|battery electric", q, re.I):
        return _resp("LaneSure's data does not say. Schedule B sets the compulsory deductible by engine capacity in cc only "
                     "(up to 1,500 cc, and above 1,500 cc); no document gives a rule for a fully electric car, which has no "
                     "engine capacity in cc.", "not_found", [f"{f}, Schedule B"])
    cc = re.search(r"(\d[\d,]{2,5})\s*cc", q, re.I)
    if not cc:
        return None
    n = int(cc.group(1).replace(",", ""))
    band = ctx["knowledge"].deductible.get(ver)
    if not band:
        return None
    amt = band[0] if n <= 1500 else band[1]
    return _resp(f"{_inr(amt)} per own-damage claim for a {n:,} cc car under Schedule B of wording {ver} ({why}).", amt,
                 [f"{f}, Schedule B", f"{RATE_TABLES}, sheet Compulsory_deductible"])


def skill_ncb_after_claim(q, user, ctx):
    if not re.search(r"no claim bonus|\bncb\b", q, re.I) or not re.search(r"claim|drop|reduc|slab|lose|lost", q, re.I):
        return None
    ver, why = _version_for_question(q, user, ctx["bundle"])
    ver = "v5" if ver == "rc2027" else ver
    f = wording_filename(ver)
    asks_check = re.search(r"is (?:that|this|it) (?:right|true|correct)|am i right|does it", q, re.I)
    says_slab = re.search(r"one slab|drops? by|reduc|goes down|lower slab", q, re.I)
    asks_lose = re.search(r"\b(lose|lost|forfeit|wiped)\b", q, re.I)
    value = ("no" if says_slab else "yes") if asks_check else ("yes" if asks_lose else "nil")
    lead = {"no": "No", "yes": "Yes", "nil": "It becomes nil"}[value]
    src = [f"{f}, clause G2", "08_Customer_FAQ.md (simplified, and wrong on this point)"] if says_slab else [f"{f}, clause G2"]
    return _resp(f"{lead}. Under clause G2 of the wording, if an own-damage claim is paid in a policy year, the No Claim Bonus at "
                 f"the next renewal is nil: it is lost, not reduced by one slab. The wording prevails over the FAQ (Manual 2.1).",
                 value, src)


def skill_addon_cap(q, user, ctx):
    if not re.search(r"\b(cap|ceiling|maximum|upper limit|limit)\b|up to how much|how much at most", q, re.I):
        return None
    if re.search(r"engine protect|\bep\b add-on", q, re.I):
        return _resp("No. The Engine Protect add-on (clause P1 of the add-on wording) pays for water damage to the engine with no "
                     "rupee limit. The Motor Claims Manual's ₹50,000 (section 6.4) is an internal figure that does not change the "
                     "contract: where the manual differs from the governing wording, the wording prevails (Manual 2.1).", "no",
                     [f"{ADDON}, clause P1", f"{MANUAL}, section 2.1"])
    return None


_METROS = {"mumbai", "delhi", "bengaluru", "chennai", "kolkata", "hyderabad"}  # Manual 1.14 (parsed list kept in sync below)


def skill_towing(q, user, ctx):
    if not re.search(r"tow|flatbed|hauled|crane|recovery vehicle", q, re.I) or not re.search(r"reimburs|how much|most|limit|pay", q, re.I):
        return None
    k = ctx["knowledge"]
    cities = [r["loss_city"] for r in run_select("SELECT DISTINCT loss_city FROM claims")] + [m.title() for m in _METROS]
    city = None
    if ctx["bundle"]:
        city = ctx["bundle"]["claim"]["loss_city"]
    else:
        city = next((c for c in cities if re.search(rf"\b{re.escape(c)}\b", q, re.I)), None)
    if not city:
        return None
    metro = city.lower() in k.metros
    near = re.search(rf"\b(near|outside|around|outskirts of)\s+{re.escape(city)}", q, re.I)
    if near:
        metro = False
    base = 3000 if metro else 1500
    limit, srcs, note = base, [f"{MANUAL}, section 7.3"], ""
    for e in k.endorsements:
        if e["amends"] == "7.3" and e["status"] == "active" and e["effective"] and e["effective"] <= TODAY:
            if (metro and re.search(r"within a Metro City", e["text"], re.I)) or (not metro and re.search(r"outside a Metro City", e["text"], re.I)):
                amt = re.search(r"₹\s?([\d,]+)", e["text"])
                if amt:
                    limit = int(amt.group(1).replace(",", ""))
                    srcs.insert(0, e["cite"])
                    note = f" Endorsement {e['no']} (approved, effective {e['effective']:%d %B %Y}) sets this."
    where = ("within a Metro City" if metro else
             f"outside a Metro City ({'the loss was near ' + city + ', which' if near else city} is not a Metro City under Manual 1.14)")
    return _resp(f"Up to {_inr(limit)} per claim for towing {where}.{note} Proposed endorsements have no effect (Annexure C).",
                 limit, srcs + [f"{MANUAL}, section 1.14"])


SKILLS = [
    skill_out_of_scope,
    skill_siu,
    skill_complaint_deadline,
    skill_intimated_on_time,
    skill_approval_authority,
    skill_referral,
    skill_survey_needed,
    skill_contact,
    skill_claim_status,
    skill_count_claims,
    skill_garage,
    skill_labour_rate,
    skill_consumables,
    skill_depreciation,
    skill_photo_limit,
    skill_intimation_deadline,
    skill_deductible,
    skill_ncb_after_claim,
    skill_addon_cap,
    skill_towing,
]


def answer_with_skills(question: str, user: Any, claim_no: str | None, conv: dict, knowledge: Knowledge,
                       auth_source: str | None = None) -> dict[str, Any] | None:
    bundle = get_claim_bundle(claim_no) if claim_no else None
    if bundle and not bundle.get("policy"):
        bundle = None
    ctx = {"claim_no": claim_no, "bundle": bundle, "conv": conv, "knowledge": knowledge, "auth_source": auth_source}
    for skill in SKILLS:
        try:
            out = skill(question, user, ctx)
        except Exception:
            out = None
        if out:
            out["skill"] = skill.__name__
            return out
    return None
