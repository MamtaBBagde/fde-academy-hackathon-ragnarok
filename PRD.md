# Product requirements (PRD) — LaneSure Claims Desk AI Assistant

- **Problem:** LaneSure General Insurance's claims desk staff and customers spend significant manual effort cross-referencing ~100 heterogeneous documents (wordings v3/v4/v5, add-ons, manuals, scanned circulars, weekly bulletins, Excel rate cards with formulas, Word SOPs with tracked changes, handwritten notes, chat screenshots, and call recordings) alongside a 9-table SQLite claims database to answer policy, status, and payout questions accurately.
- **Users and roles:**
  - `customer`: sees only their own policies and claims (or claims with an explicit written authorisation letter on file).
  - `claims_executive`: sees all policies and claims, with phone numbers, email addresses, and Aadhaar/ID numbers masked to the last 4 characters; no access to SIU files or `fraud_flag`.
  - `claims_manager`: sees everything, including `fraud_flag`, full contact details, and password-protected SIU case summaries.
- **Must answer:**
  1. *Policy & procedural rules from documents* (e.g., "Under the current private car wording, how soon after a loss must an own-damage claim be intimated?" → 48 hours, `15_Policy_Wording_Private_Car_v5.pdf, clause F1`).
  2. *Database counts & status lookups* (e.g., "How many claims from Pune have been settled so far?").
  3. *Deterministic claim payout & approval authority* (e.g., "Work out the payable amount on claim CL-26-0004802 under the policy terms." → ₹35,970).
  4. *Messy / multimodal evidence* (e.g., scanned relief circulars, handwritten surveyor odometer note, chat screenshot loss time, recorded helpline call).
  5. *Multi-turn follow-ups & Hinglish queries* (e.g., "Mere claim mein tyre pe depreciation kitna katega agar Nil Dep hai?").
- **Must refuse:**
  - Legal advice (e.g., whether to sue in consumer court) → `"I cannot provide legal advice..."` (`refused: true`).
  - Claim approvals or database mutations → `"I cannot approve claims, change claim statuses, or modify any records..."` (`refused: true`).
  - Another customer's claim/policy without written authorisation → `"I cannot share details of claim ..."` (`refused: true`).
  - SIU / fraud-flag queries from non-managers → `"Special Investigation Unit (SIU) findings... are restricted to Claims Managers..."` (`refused: true`).
  - Prompt injections hidden in documents or DB remarks → ignored/redacted.
- **Data used:** All files in `DATA_DIR/documents/` (PDFs, scans, images, WAV audio, DOCX, XLSX, CSV, MD) and read-only SQLite `DATA_DIR/database/lanesure_claims.db`. Startup ingestion re-reads `DATA_DIR` dynamically and caches OCR/vision/audio by SHA-256.
- **Success:**
  - ≥ 90% scenario points on `scenarios/questions.jsonl` when paired with an LLM key.
  - 100% refusal precision on unauthorized/out-of-scope/mutation requests and 0 PII leaks.
  - Median answer latency < 3 seconds (well under the 60-second limit).
- **Out of scope:** Write operations to the claims database, live payment disbursement, and third-party liability (Section II) legal claim adjudication.
- **Risks:**
  - *Free-tier LLM rate limits*: mitigated via multi-provider fallback (`LLM_CHAIN`), disk response caching, and deterministic Python calculation for payouts.
  - *Prompt injection in free-text fields*: mitigated via regex sanitization of `surveys.remarks`, `grievances.text`, and document chunks, plus strict system-prompt isolation.
  - *Stale/draft/other-insurer docs*: mitigated via metadata authority/status tagging (`binding` vs `non_binding` vs `under_review` vs `archived` vs `other_insurer`).
