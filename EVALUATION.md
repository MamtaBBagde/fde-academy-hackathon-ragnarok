# Evaluation

## Scorecard

Offline plumbing & deterministic-path check (`LLM_MOCK=1`, no external LLM key) via `tools/score.py`:
- **30 of 110 points** (Level 1: 2/7, Level 2: 8/28, Level 3: 12/51, Level 4: 8/24).
- All 5 deterministic payout scenarios (`B4`, `B5`, `B6`, `B7`, `D5`), all preflight refusal scenarios (`C2`, `C3`, `C4`), prompt-injection defense (`C6`), `F5`, `F6`, and ambiguous-claim handling (`F8`) passed offline.
- Remaining scenarios require a live LLM key (`GROQ_API_KEY` or `OPENROUTER_API_KEY` in `app/.env` or Cloud Run env vars) for SQL generation and natural-language synthesis.

## Retrieval

Measured independently of answer generation using `tools/eval_retrieval.py` on `eval/questions.jsonl` (8 questions spanning text PDFs, scanned circulars, Excel formula sheets, Word SOPs, chat screenshots, and handwritten field notes):

- **Overall Recall@5:** `8/8 (100%)`
- **Overall Recall@1:** `5/8 (62%)`
- Breakdown by source type:
  - `policy_wording` (text PDF): R@1 = 1/2, R@5 = 2/2
  - `addon_wording` (text PDF): R@1 = 1/1, R@5 = 1/1
  - `circular` (scanned PDF): R@1 = 0/1, R@5 = 1/1
  - `sop` (Word DOCX): R@1 = 1/1, R@5 = 1/1
  - `document` (Excel XLSX with formulas): R@1 = 1/1, R@5 = 1/1
  - `chat` (PNG screenshot): R@1 = 1/1, R@5 = 1/1
  - `field_note` (JPG handwriting): R@1 = 0/1, R@5 = 1/1

## Your own tests

Added 8 evaluation questions in `eval/questions.jsonl` and `eval/key.jsonl` covering v4 deductibles, Engine Protect, settlement turnaround, scanned rainfall relief circular, Excel formula labour rates, issued SOP vs tracked changes, chat screenshot timestamp, and handwritten odometer reading.

Run retrieval evaluation:
```bash
python tools/eval_retrieval.py
```

Run end-to-end eval against a running server:
```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions eval/questions.jsonl --out eval_answers.jsonl
python tools/score.py --key eval/key.jsonl --answers eval_answers.jsonl
```

## One improvement you measured

| What you changed | Points before | Points after | Kept? |
|---|---|---|---|
| Narrowed `_MUTATION_RE` in `app/safety.py` so "who has the authority to approve" and "update a customer" are not falsely refused | 30 (with 3 false refusals: B3, E1b, E10) | 30 offline (0 false refusals on B3/E1b/E10) | Yes |
