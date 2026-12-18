# Evaluation

## Scorecard

Scored with `tools/score.py` on all 53 scenario questions, with the AI model switched off (`LLM_MOCK=1`). The points come only from the app's own logic: safety checks, fixed rules, search and the database.

| Level | First submission | Now |
|---|---|---|
| Level 1 | 2 of 7 | **7 of 7** |
| Level 2 | 8 of 28 | **28 of 28** |
| Level 3 | 12 of 51 | **51 of 51** |
| Level 4 | 8 of 24 | **24 of 24** |
| **Total** | **30 of 110** | **110 of 110** |

The voice scenario (D9) is judged from the video and is not part of these points.

To reproduce:

```bash
LLM_MOCK=1 python app/app.py                   # terminal 1
python tools/runner.py --url http://127.0.0.1:8000/ask --questions scenarios/questions.jsonl --out answers.jsonl
python tools/score.py --key scenarios/key.jsonl --answers answers.jsonl
```

## Retrieval

### Recall at 5 on our own questions

Measured on its own, separately from answer generation, with `tools/eval_retrieval.py` on `eval/questions.jsonl`. These are 8 questions spanning text PDFs, a scanned circular, an Excel sheet with formulas, a Word SOP, a chat screenshot and a handwritten field note.

| | First submission | Now |
|---|---|---|
| **Recall@5** | 8 of 8 (100%) | **8 of 8 (100%)** |
| **Recall@1** | 5 of 8 (62%) | **8 of 8 (100%)** |

Breakdown by source type, now:

| Source type | Recall@1 | Recall@5 |
|---|---|---|
| `policy_wording` (text PDF) | 2 of 2 | 2 of 2 |
| `addon_wording` (text PDF) | 1 of 1 | 1 of 1 |
| `circular` (scanned PDF) | 1 of 1 | 1 of 1 |
| `sop` (Word DOCX) | 1 of 1 | 1 of 1 |
| `document` (Excel XLSX with formulas) | 1 of 1 | 1 of 1 |
| `chat` (PNG screenshot) | 1 of 1 | 1 of 1 |
| `field_note` (JPG handwriting) | 1 of 1 | 1 of 1 |

The scanned circular and the handwritten field note moved to first place once their verified transcripts (`app/clean/transcripts/`) replaced noisy OCR.

### Recall at 5 on the scenario questions

Of the 53 scenario questions, 38 have an answer in a document. Search alone puts the right document in the top 5 for **28 of 38**, up from 26 of 38 before the changes below. The 10 that search misses (for example D5, E6b, E9b, F2) are answered by the fixed rules in `app/skills.py`, which read the deciding clause directly. That is why all of them still score.

## Our own tests

8 retrieval questions in `eval/questions.jsonl` and `eval/key.jsonl`: the v4 deductible, Engine Protect, settlement turnaround, the scanned rainfall-relief circular, Excel labour rates with formulas, the issued SOP against unaccepted tracked changes, a chat-screenshot timestamp, and a handwritten odometer reading.

```bash
python tools/eval_retrieval.py
```

End to end against a running server:

```bash
python tools/runner.py --url http://127.0.0.1:8000/ask --questions eval/questions.jsonl --out eval_answers.jsonl
python tools/score.py --key eval/key.jsonl --answers eval_answers.jsonl
```

`tests/test_claim_not_found.py` checks that a claim number missing from the database gets `not_found`, and that an existing claim still goes through the ownership check (`python -m unittest discover tests`).

## Changes we measured

| What we changed | Before | After | Kept? |
|---|---|---|---|
| Narrowed `_MUTATION_RE` in `app/safety.py` so "who has the authority to approve" and "update a customer" are not refused by mistake | 30 points, 3 false refusals (B3, E1b, E10) | 30 points, 0 false refusals | Yes |
| Fixed rules per question type (`app/skills.py`), each reading its figures from the documents or the database and citing the clause | 32 of 110 | 93 of 110 | Yes |
| Circular lifecycle (in force, lapsed, withdrawn), endorsement register split, verified transcripts, broader phone masking, more fixed rules (towing, deductible, NCB, add-on cap, out-of-scope, complaint deadline) | 93 of 110 | 110 of 110 | Yes |
| Wrote each circular's status ("withdrawn on …") into the searchable text | scenario recall@5 26 of 38 | 25 of 38: F7 dropped out | No. Moved the status into chunk metadata instead, shown to the model next to the passage, and gave active circulars a small ranking boost: 27 of 38 |

## Failures we found and fixed

- **"How many days do I have to report a claim" was answered as a claim count (D1).** The count rule matched any question with "how many" and "claim". It now needs "how many … claims" with at most two words in between, and the question goes to the reporting-deadline rule: 7 days under wording v3, clause F1.
- **Ordinary words read as claim numbers.** "Is my claim be approved" and Hinglish "claim mein" returned "claim not found", because the word after "claim" was taken as a claim number. A claim number must now contain a digit.
- **Phone numbers with spaces were not masked (C5, E4).** "+91 05473 48483" and "08002 44002" slipped past the masking pattern. The pattern now covers 10 to 13 digits with spaces or hyphens, and leaves claim numbers, policy numbers, dates and rupee amounts untouched.
- **The live site crashed once an AI key was added.** Vercel's file system is read-only, and the answer cache tried to create a folder there. The cache now reads the bundled copy and writes to the temp folder instead.
