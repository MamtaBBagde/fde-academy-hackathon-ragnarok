# LaneSure Claims Desk AI Assistant

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

An AI claims desk assistant for LaneSure General Insurance that ingests ~100 messy documents (PDFs, scans, images, audio, Word with tracked changes, Excel with formulas, and non-UTF-8 CSVs), queries a read-only SQLite claims database, computes payouts deterministically in Python, enforces role-based access control, and cites exact deciding clauses.

| | |
|---|---|
| Live assistant | Deploy to Cloud Run using the commands below, then paste `https://YOUR-URL/ask` and `https://YOUR-URL/docs` |
| Video walkthrough | `[link, 8 to 10 minutes, see hackathon/VIDEO.md]` |
| Team | `[Your name and GitHub handle]` |

## What it does

- **Multimodal & messy-file ingestion (`app/ingest.py`)**: Reads text PDFs with clause-level splitting, decrypts password-protected SIU PDFs (restricted to `claims_manager`), OCRs scanned PDFs and images (`RapidOCR` + `Tesseract` + cached Vision LLM), transcribes WAV audio via Groq Whisper, parses Word XML tracked changes (`w:ins`/`w:del`), evaluates Excel formulas across hidden sheets, and auto-detects CSV encodings (`cp1252`, `utf-8`, `;` delimiter).
- **Hybrid retrieval & cross-reference following (`app/retrieval.py`)**: Combines BM25 and TF-IDF (1–2 grams) via Reciprocal Rank Fusion, Hinglish/domain query expansion, metadata authority weighting (`binding` > `non_binding` > `under_review` > `archived`/`other_insurer`), and 1-hop cross-reference following.
- **Deterministic payout & RBAC safety (`app/calculator.py`, `app/safety.py`, `app/db.py`)**: Computes exact claim payouts and approval authority in Python, enforces `customer` / `claims_executive` / `claims_manager` permissions, masks PII to the last 4 characters for non-managers, and strips prompt-injection attempts from untrusted text.

## How it works

```mermaid
flowchart LR
    Q["POST /ask & Voice UI"] --> S["Preflight Safety & RBAC<br/>(app/safety.py)"]
    S -->|Refused| R["Refusal JSON"]
    S -->|Allowed| D["Read-Only SQLite &<br/>Python Calculator"]
    S -->|Allowed| H["Hybrid Retrieval<br/>BM25 + TF-IDF + RRF"]
    D --> L["LLM Fallback Chain<br/>(Groq / OpenRouter)"]
    H --> L
    L --> P["PII Masking &<br/>Clause Citations"]
```

## Run it on your laptop

```bash
pip install -r app/requirements.txt
cp app/.env.example app/.env        # paste GROQ_API_KEY and/or OPENROUTER_API_KEY into app/.env
python app/app.py                   # serves http://127.0.0.1:8000/ask and Voice UI at /
```

## Deploy to Google Cloud Run

In **Google Cloud Shell** (or any terminal with `gcloud` authenticated):

```bash
gcloud run deploy fde-academy-hackathon-ragnarok \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --memory 1Gi \
  --timeout 60 \
  --set-env-vars GROQ_API_KEY=YOUR_GROQ_KEY,OPENROUTER_API_KEY=YOUR_OPENROUTER_KEY
```

## Results

| Test | Result |
|---|---|
| Retrieval Recall@5 (`python tools/eval_retrieval.py`) | **8/8 (100%)** across PDFs, scans, Excel, Word, and images |
| Offline plumbing & deterministic payouts (`LLM_MOCK=1`) | **30 of 110 points** (run `runner.py` + `score.py` with live keys for full score) |

The details are in [EVALUATION.md](EVALUATION.md), the product brief in [PRD.md](PRD.md) and the key decisions in [DECISIONS.md](DECISIONS.md).

## Built with

- **Backend & API**: Python 3.12, FastAPI, Uvicorn, Pydantic
- **Ingestion**: `pypdf`, `pypdfium2`, `rapidocr-onnxruntime`, `pytesseract`, `python-docx`, `openpyxl`, `cryptography`, `Pillow`
- **Retrieval & LLM**: `rank-bm25`, `scikit-learn`, `openai` SDK (Groq & OpenRouter free-tier fallback chain)
- **Cloud**: Google Cloud Run (`Dockerfile`)

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
