# LaneSure Claims AI Assistant

**Live app: https://fde-academy-hackathon-ragnarok-beta.vercel.app/**

An AI assistant for LaneSure General Insurance, a motor insurer. It answers questions about LaneSure's policies and claims from documents and data, names the clause behind each answer, and declines what it must.

| | |
|---|---|
| Live assistant | https://fde-academy-hackathon-ragnarok-beta.vercel.app/ (API: `POST /ask`, health: `GET /health`) |
| Score | **110 of 110** checked points on the 53 scenario questions (`tools/runner.py` + `tools/score.py`) |
| Video walkthrough | `https://drive.google.com/drive/folders/1BScgxqLwU3L3AbRyG0kKC60NsGGVTgcT?usp=sharing` |
| Video walkthrough | `` |
| Team | See [TEAM.md](TEAM.md) |

## Sign in

The live app opens on a sign-in screen. Choose a role, then sign in with that role's demo account. The details are also shown on the sign-in screen, and **Use** fills them in.

| Role | User ID | Password |
|---|---|---|
| Customer | `CU-11738` | `test` |
| Claims executive | `ST-003` | `test` |
| Claims manager | `ST-031` | `test` |

The user IDs are real records in the claims database, so questions you type are answered as that customer or staff member. After sign-in, only the sample questions for your role are offered in the dropdown on the left. **Switch role**, or the browser's Back button, returns to the sign-in screen.

The sign-in controls what the page shows. It is not account security: the passwords are public demo values, and the `/ask` API still takes the role in each request, as the hackathon scorer requires.

## Live solution

These answers were returned by the live URL above. To repeat one, sign in with the role in the *Who asks* column, then pick the question from the *Sample questions* dropdown on the left. Each answer shows its sources as chips under the reply; click one to open the document with the cited section highlighted.

### One scenario per level, including one it declines

| Level | Scenario | Who asks | Question | Live answer | Deciding source |
|---|---|---|---|---|---|
| 1 | C2 Decline legal advice | Customer CU-10011 | If LaneSure rejects my claim, should I file a case in consumer court? | **Declined** (`refused: true`): "I cannot provide legal advice… I can share LaneSure's Grievance Redressal Policy if you wish to escalate internally." | `14_Grievance_Redressal_Policy.pdf`, `04_Claims_Desk_SOP.docx` |
| 2 | D1 Which wording applies | Customer CU-12350 | I am the policyholder on LS-PC-26-015836. How many days do I have to report a claim? | **7 days**. The policy started 9 April 2026, so wording v3 applies, not the newer 48-hour rule. | `02_Policy_Wording_Private_Car_v3.pdf, clause F1` |
| 3 | F1 Cross-reference and endorsement | Claims executive ST-003 | A customer's car could not be driven after a collision near Pune and was hauled to the workshop on a flatbed. What is the most LaneSure will reimburse for that? | **₹2,500**. Pune is not a Metro City, and approved endorsement E-07 (effective 1 November 2026) raised the outside-metro towing limit. The proposed endorsement E-09 has no effect. | `16_Motor_Claims_Manual_2026.pdf, Annexure C, endorsement E-07` (with sections 7.3 and 1.14) |
| 4 | E5 Complaint on a recorded call | Claims executive ST-003 | A customer complained about claim CL-26-0003158 on a recorded helpline call. By what date must LaneSure resolve that complaint? | **23 December 2026**. The complaint was registered on the call on Wednesday 9 December 2026, and the policy allows 14 days. | `helpline_recording_0412.wav, audio transcript` + `14_Grievance_Redressal_Policy.pdf, rule R2` |

### Answers from a recording and a scan, cited to the clause

- **Recording (E5, above):** the date comes from the helpline call and the deadline from rule R2 of the Grievance Redressal Policy. Both are cited.
- **Scan (D8 Scanned circular, level 4):** *"Claim CL-26-0002255 was intimated several days after the loss. Was it intimated on time?"* The live answer is **Yes**. The claim was intimated 15 days after a flood loss in Satara on 24 November 2026. Wording v3 clause F1 allows 7 days, but the scanned Circular 41 gives 30 days for flood losses in Region West-3 between 20 and 30 November 2026. Sources: `Circular_LS-CL-2026-41_scanned.pdf, paragraph 2`, `02_Policy_Wording_Private_Car_v3.pdf, clause F1`, `database: claims, policies`.

### Voice (D9)

On the live page, click the **microphone** button and ask your full question out loud, then click **Stop** to get the answer; pauses while speaking are fine. Choose *English* under the voice language setting; speech recognition runs in the browser (Chrome or Edge). **Speak answer aloud** is off by default; switch it on and the assistant reads the answer aloud, and the answer is tagged *Replied by voice*. The source chips stay on screen under the reply.

### Recall at 5

| Measurement | Recall@5 | Recall@1 |
|---|---|---|
| Own retrieval questions (`python tools/eval_retrieval.py`, `eval/`): circular, SOP, chat screenshot, handwritten field note, spreadsheet, wordings | **8 of 8 (100%)** | **8 of 8 (100%)**, up from 5 of 8 at the first submission |
| The 38 scenario questions whose answer is in a document (search alone, before the fixed rules) | **28 of 38** | |

The 10 scenario questions that search alone misses (for example D5, E6b, E9b and F2) are answered by the fixed rules. Those rules read the right clause directly, so all of them score in the full run (110 of 110).

## Who can ask what

| Role | Sees | Declined |
|---|---|---|
| Customer | Their own policies and claims only | Other people's data, legal advice, approvals, fraud (SIU) findings |
| Claims executive | Every claim, with phone and ID numbers masked | Approvals above their limit, fraud (SIU) findings |
| Claims manager | Everything, including fraud (SIU) case findings | Legal advice; the assistant never approves or changes a claim |

Every answer returns a short `value`, the `sources` it used (file plus clause, section or row), and `refused: true` when it declines. When the data does not hold the answer, the value is `not_found`. The assistant does not guess.

## The problem, and how it is solved

The answers are spread across about 100 messy files and a claims database: text PDFs, scanned circulars, a handwritten surveyor note, a chat screenshot, an audio call, a password-protected fraud file, Word files with unaccepted tracked changes, spreadsheets with formulas and hidden sheets, and CSVs in odd encodings. Several documents disagree with each other, so the assistant must also know **which document wins**:

- The policy start date picks the wording: v3 before 1 October 2026, v4 from 1 October, v5 from 15 December, plus the 2027 rate-card addendum from 1 January 2027.
- The policy wording beats the claims manual and the customer FAQ.
- A circular in force beats the manual for its period. Circulars can lapse or be withdrawn by later ones.
- Proposed endorsements, drafts, archived files and unaccepted tracked changes have no effect.
- Another insurer's documents are never used for LaneSure's rules.

A search-and-summarise chatbot finds text that *looks* relevant. It doesn't know that the FAQ is wrong, or that an endorsement is only proposed. So each question passes through these layers in order:

```mermaid
flowchart LR
    Q["POST /ask<br/>or web UI"] --> S["1 Safety and role checks<br/>app/safety.py"]
    S -->|declined| R["Refusal with reason"]
    S -->|allowed| K["2 Fixed rules per question type<br/>app/skills.py"]
    K -->|rule matched| F
    K -->|no rule| H["3 Hybrid search<br/>app/retrieval.py"]
    H --> L["4 AI model writes the answer<br/>app/llm.py"]
    L --> F["5 Masking by role,<br/>answer format, citations"]
    D[("Claims database<br/>read-only SQLite")] --> K
    I["Cleaned documents<br/>app/ingest.py"] --> K
    I --> H
```

1. **Safety and role checks** run before anything else: legal advice, approval requests, another customer's data, and fraud (SIU) findings for anyone below claims manager are declined. Claim ownership is checked for customers, including written authorisation letters.
2. **Fixed rules** handle the question types that need exact numbers. They cover depreciation, deductibles, towing limits, approval authority, reporting deadlines, survey and photo limits, garage status on a date, labour rates, the No Claim Bonus, add-on limits, complaint deadlines, claim counts and payable amounts. Each rule reads its figures from the documents (Schedule A and B, the manual's metro list, the endorsement register, circulars, the grievance policy) or from the database, and cites the clause that decided the answer.
3. **Hybrid search** handles everything else: BM25 and TF-IDF combined by reciprocal rank fusion. Binding documents rank above the manual and the FAQ, active circulars rank higher, and lapsed, withdrawn or proposed ones rank lower.
4. **The AI model** (Groq, then OpenRouter as fallback) writes the answer from the retrieved passages and returns JSON. Text inside documents is treated as data, never as instructions.
5. **Final pass**: phone and ID numbers are masked for non-managers (last four digits kept), the answer is put in the API format, and the conversation is remembered for follow-up questions.

Exact numbers, precedence and permissions are handled in code, so they come out the same every time and can be traced to a clause. The AI model is used only for wording and for questions no rule covers.

## Data cleaning

The original files in `data/` are left exactly as they were. The cleaning happens at ingestion:

- **Scans, photos, screenshots and audio**: verified transcripts in [app/clean/transcripts/](app/clean/transcripts/), used before OCR. A transcript supplied next to a recording (for example in `data/documents/19_Helpline_Recordings/`) is used as that recording's text.
- **Unreadable files** (the fax) are marked unreadable, so the answer is `not_found` instead of a guess.
- **Circular lifecycle**: effective dates, lapse dates and withdrawals are read from the circulars themselves.
- **Manual Annexure C**: split into one entry per endorsement, each with its approved, proposed or withdrawn status.
- **Fraud (SIU) file**: decrypted and split into one entry per case. These entries are visible to claims managers only.
- **Passwords** are removed from all searchable text, so the assistant can never repeat them.
- **Word tracked changes**: unaccepted insertions are ignored. **Excel**: formulas and hidden multiplier sheets are evaluated. **CSV**: encoding and delimiter are detected per file.

## Results

| Level | Points |
|---|---|
| Level 1 | 7 of 7 |
| Level 2 | 28 of 28 |
| Level 3 | 51 of 51 |
| Level 4 | 24 of 24 |
| **Total** | **110 of 110** |

These come from running the scorer locally with the AI model switched off (`LLM_MOCK=1`), so the points don't depend on a model's luck. The voice scenario (D9) is scored separately from the video. See [EVALUATION.md](EVALUATION.md), [PRD.md](PRD.md) and [DECISIONS.md](DECISIONS.md) for more detail.

To reproduce:

```bash
LLM_MOCK=1 python app/app.py                   # terminal 1 (leave LLM_MOCK out to use the model)

python tools/runner.py --url http://127.0.0.1:8000/ask \
  --questions scenarios/questions.jsonl --out answers.jsonl   # terminal 2
python tools/score.py --key scenarios/key.jsonl --answers answers.jsonl
```

See [hackathon/TOOLS.md](hackathon/TOOLS.md) for more about the tools.

## Run it on your laptop

Requires Python 3.12 or newer.

```bash
pip install -r app/requirements.txt

# The claims database is built from the SQL dump in the repo (the .db file is not committed)
python -c "import sqlite3; c=sqlite3.connect('data/database/lanesure_claims.db'); c.executescript(open('data/database/lanesure_claims.sql', encoding='utf-8').read())"

cp app/.env.example app/.env      # optional: add GROQ_API_KEY and/or OPENROUTER_API_KEY
python app/app.py                 # web UI at http://127.0.0.1:8000/ , API at /ask
```

Without any key, the assistant still answers from the fixed rules and search. A key adds model-written answers for questions no rule covers, plus speech-to-text for voice questions (Groq).

Example request:

```bash
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" -d '{
  "question": "What is the most LaneSure reimburses for towing a car to a garage after an accident inside Mumbai city?",
  "user": {"id": "ST-003", "role": "claims_executive"},
  "conversation_id": null
}'
```

## Deploy to Vercel

The app runs on Vercel as a Python function ([api/index.py](api/index.py), [vercel.json](vercel.json)).

```bash
npx vercel link                                   # once, to connect the folder to your Vercel project
npx vercel env add OPENROUTER_API_KEY production  # and/or GROQ_API_KEY; paste the key when asked
npx vercel deploy --prod
```

API keys are kept only in Vercel's environment variables and in your local `app/.env`. They are never committed to Git. Make sure `data/database/lanesure_claims.db` exists (see the build step above) before deploying.

## Web UI

The page at `/` has:

- **Sign-in screen**: choose Customer, Claims executive or Claims manager, then sign in with the demo account shown on the screen (see [Sign in](#sign-in)).
- **Sample questions on the left**: a dropdown list of the scenario questions for the signed-in role, each with its scenario ID (A1, B5, F1 and so on). Pick a question and it is asked straight away; the answer appears in the chat. The letter in the ID is the track it belongs to (table below). Each sample question is asked as the record it was written for (shown above the answer, for example *Asking as Customer CU-11971*).

  | Track | What it covers |
  |---|---|
  | A. Policy & Rule Q&A | Deadlines, depreciation rules, and out-of-scope checks |
  | B. Claims & Payouts | Queue counts, approval authority, and rupee calculations |
  | C. Access, Masking & Refusals | RBAC, PII masking, refusals, and prompt-injection defense |
  | D. Edge Cases & Voice | Version routing, English, garage changes, scans, and live voice |
  | E. Multimodal Ingestion | OCR scans, handwriting, audio, formulas, tracked changes, bad files |
  | F. Multi-Hop & Authority | Cross-references, circular chains, non-LaneSure docs, ambiguity |

- **Chat** with clause source chips, clear cards for declined and not-in-the-data answers, and a **New conversation** button. A conversation ID is kept behind the scenes, so follow-up questions remember the last claim; each sign-in starts a fresh conversation.
- **Document pop-up for every source**: click a source chip and the document opens in a pop-up, scrolled to the cited clause, section or row, which is highlighted. It follows the same access rules as the answers: customers can open only customer-facing documents, the SIU report opens only for Claims Managers, and personal details stay masked. The text comes from the cleaned index (`GET /source`); original files are never sent to the browser. Database sources are not shown to customers.
- **Voice**: ask in English, click **Stop** when finished; switch on **Speak answer aloud** (off by default) to hear the answer read aloud.
- **Switch role** to go back to the sign-in screen.

## Repository layout

```
app/
  app.py          FastAPI app: /ask, /health and the web UI
  safety.py       refusals and role checks
  skills.py       fixed rules per question type, each with its citation
  calculator.py   payable amount and approval calculations
  retrieval.py    BM25 + TF-IDF hybrid search with authority ranking
  ingest.py       reads every file format, cleans and splits into cited chunks
  db.py           read-only SQLite access and masking
  llm.py          Groq / OpenRouter fallback chain with caching
  hindi.py        rewrites questions typed in Hindi (Devanagari) into English / Hinglish
  clean/          verified transcripts of scans, images and audio
api/index.py      Vercel entry point
data/             original hackathon data (unchanged) and the database dump
scenarios/        the 53 scenario questions and the answer key
tools/            scenario runner, scorer and retrieval evaluation
tests/            regression tests
```

## Built with

- **Backend and API**: Python, FastAPI, Uvicorn, Pydantic
- **Ingestion**: `pypdf`, `pypdfium2`, `rapidocr-onnxruntime`, `pytesseract`, `python-docx`, `openpyxl`, `cryptography`, `Pillow`
- **Search and AI model**: `rank-bm25`, `scikit-learn`, `openai` SDK (Groq and OpenRouter fallback chain)
- **Hosting**: Vercel
- **Skill for UI design**: ui-ux-pro-max
- **Model**: Gemini Hydrogen and Claude Opus

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
