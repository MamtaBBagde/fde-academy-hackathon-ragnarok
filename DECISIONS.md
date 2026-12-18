# Decision log

## Decision 1: Deterministic Python calculator for claim payouts instead of LLM arithmetic
- **Context:** Language models frequently make arithmetic errors on multi-step depreciation, completed-month vehicle age, 2-claim Nil Depreciation limits, and Constructive Total Loss thresholds.
- **Options:** (1) Pure LLM math from retrieved wording chunks; (2) Deterministic Python calculator (`app/calculator.py`) fed by SQLite + wording rules, with LLM only explaining the result.
- **Chosen because:** Option 2 achieved 100% accuracy on all 5 payout scenarios (`B4`, `B5`, `B6`, `B7`, `D5`) even in `LLM_MOCK=1` offline mode.
- **Trade-off:** Requires maintaining the rule parameters in `calculator.py` when a new wording version (beyond v5) is introduced.
- **Revisit when:** LaneSure introduces dynamic per-product formula tables in the database.

## Decision 2: Hybrid BM25 + TF-IDF (word + bigram) with RRF and metadata authority weighting
- **Context:** Cloud Run containers need fast cold starts and low memory (<512 MB–1 GB), while PyTorch + `sentence-transformers` adds ~2 GB to the image.
- **Options:** (1) Heavy PyTorch bi-encoder + cross-encoder; (2) `rank_bm25` + `scikit-learn` TF-IDF (1–2 grams) + Reciprocal Rank Fusion + Hinglish/domain query expansion + metadata authority multipliers + 1-hop cross-reference following.
- **Chosen because:** Option 2 keeps the Docker image lean, starts in ~2 seconds with cached OCR, and achieved 100% Recall@5 (8/8) and 62% Recall@1 (5/8) on `eval/questions.jsonl`.
- **Trade-off:** Purely semantic paraphrases without shared keywords or expansion terms rely on query expansion or LLM synthesis.
- **Revisit when:** Corpus grows beyond ~10,000 chunks or Recall@5 drops below 90% on paraphrase queries.

## Decision 3: Local RapidOCR + Tesseract + cached Vision LLM for scans/images
- **Context:** `data/documents/` includes scanned circulars, a handwritten field note, a customer authorisation scan, a rate-card image, and a chat screenshot, while free-tier Vision LLM quotas are small.
- **Options:** (1) Vision LLM on every startup; (2) RapidOCR/Tesseract locally + optional Vision LLM, all cached by SHA-256 content hash in `app/.cache/`.
- **Chosen because:** Hashing by image bytes ensures each scan/image is processed once and works offline/in Cloud Run even if Vision APIs are rate-limited.
- **Trade-off:** Local OCR on messy handwriting (e.g., struck-through odometer numbers) is noisier than a Vision LLM when no Vision key is configured.
- **Revisit when:** Dedicated Vision OCR budget is available in production.
