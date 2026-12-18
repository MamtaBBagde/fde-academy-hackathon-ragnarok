# Free tools that work tonight

Checked on 18 December 2026. Free tiers change often, so check the provider's own limits page for your account before you depend on it.

## The one constraint that will bite at 3 AM

Free model quotas are small. Groq's rate-limits page showed its free plan at 10 requests a minute and 100 a day per model. OpenRouter's free models allow 50 requests a day until an account has bought 10 dollars of credit, and 1,000 a day after that. One run of the 53 scenario questions can use 100 to 200 calls, and every scanned page or image you read with a vision model is one more. So build a fallback chain across providers from the first hour, cache answers to repeated prompts, and run bulk evaluation on a local model where you can. OpenRouter's daily counter resets at midnight UTC, which is 5:30 AM in India. Keep one model's daily quota unused for your deployed assistant, so it still answers in the morning.

## Language models (OpenAI-compatible APIs)

| Provider | What is free | Note |
|---|---|---|
| Groq | gpt-oss-120b, gpt-oss-20b and a Qwen model on the free plan, with per-model daily caps | Very fast. Its documentation says limits apply per organisation and per model |
| OpenRouter | Model IDs ending in `:free`, 20 requests a minute | 50 a day without credit, 1,000 a day after a one-time 10-dollar purchase |
| Google Gemini API | Several Flash-class models on the free tier | On the unpaid tier Google may use your prompts to improve its products, which is acceptable here because the data is fictional |
| Cloudflare Workers AI | 10,000 neurons a day | Smaller open models |
| Ollama on your laptop | Any small open model, such as a 3B to 8B Qwen or Llama | Slow on a CPU, unlimited, and works when the Wi-Fi does not |

Not available as free APIs: GitHub Models (retired on 30 July 2026), Mistral, OpenAI and Anthropic.

## Retrieval

| Need | Free options |
|---|---|
| Keyword search | `rank_bm25`, or SQLite's built-in FTS5 |
| Embeddings | `sentence-transformers` with a small BGE or E5 model, `nomic-embed-text` through Ollama, or the Gemini embedding API |
| Vector store | Chroma, Qdrant (local), LanceDB, FAISS or `sqlite-vec` |
| Reranking | A local `bge-reranker` model, Cohere's rate-limited trial key, or Jina's free trial tokens |
| Hybrid search | BM25 and embeddings together, merged with reciprocal rank fusion; filter on metadata such as status, version and dates before ranking |
| Parsing | `pypdf` or PyMuPDF for PDFs, `pdfplumber` for tables, `python-docx` for Word, `openpyxl` or pandas for Excel |
| Scans, photos and screenshots | Tesseract through `pytesseract`, RapidOCR or PaddleOCR locally; a free vision model on OpenRouter or Gemini for handwriting and tables in images. Cache what you read by file hash |
| Audio | Groq's Whisper models on the free plan, or `faster-whisper` locally |
| Awkward files | `pypdf` with `cryptography` opens AES-protected PDFs; Python's `codecs` reads other encodings; for tracked changes, read the Word XML yourself; LibreOffice in headless mode, or the `formulas` package, recalculates a spreadsheet saved without its values |

## The database, safely

Open SQLite read-only (`sqlite3.connect("file:lanesure_claims.db?mode=ro", uri=True)`), allow only `SELECT` statements (the `sqlglot` parser helps), and apply the user's role before the query runs, not after.

## Evaluation and observability

RAGAS, DeepEval, promptfoo, Arize Phoenix, Opik and TruLens are all open source. Langfuse can be self-hosted. The strongest evaluation tonight mixes deterministic checks (does the amount match, did the right file come back in the top results, did the SQL return the right rows, did the assistant refuse when it should) with a model judge only where nothing deterministic works.

## Voice

| Need | Free options |
|---|---|
| Speech to text | Groq's Whisper models on the free plan, `faster-whisper` locally, or Chrome's Web Speech API in the browser |
| Text to speech | The browser's `speechSynthesis`, Kokoro-82M locally, ElevenLabs' free plan (10,000 credits a month, about ten minutes, non-commercial) |
| Hinglish speech | Sarvam AI's speech-to-text, with a small sign-up credit |
| Signup credit | Deepgram gives 200 dollars of credit across speech-to-text and text-to-speech |
