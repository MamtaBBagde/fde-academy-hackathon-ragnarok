"""Hybrid retrieval (BM25 + TF-IDF cosine + RRF + metadata boosting + cross-ref following)."""
from collections import Counter
import math
import re

from rank_bm25 import BM25Okapi

from ingest import Chunk

try:
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False

_SYNONYMS = {
    "hinglish": {
        "katega": "depreciation deduct",
        "kitna": "how much rate percent",
        "tyre": "tyre rubber",
        "nil dep": "nil depreciation zero dep",
        "batao": "tell",
        "mera": "my",
        "paisa": "amount payable",
        "gaadi": "vehicle car",
    },
    "domain": {
        "rc book": "registration certificate digilocker",
        "flatbed": "towing haulage",
        "towed": "towing haulage",
        "hauled": "towing haulage",
        "hospitalisation": "health hospitalisation",
        "hospitalization": "health hospitalisation",
        "consumer court": "legal advice court sue",
        "night": "night-time physical survey",
        "odometer": "odometer high-use",
        "painting": "painting labour rate card",
    },
}


def expand_query(query: str) -> str:
    ql = query.lower()
    extra = []
    for group in _SYNONYMS.values():
        for k, v in group.items():
            if k in ql:
                extra.append(v)
    return f"{query} {' '.join(extra)}".strip()


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _pure_tfidf_scores(docs: list[str], query: str) -> list[float]:
    """Lightweight pure-Python TF-IDF cosine similarity for serverless environments."""
    n_docs = len(docs)
    doc_tfs = [Counter(_tokenize(d)) for d in docs]
    df: Counter[str] = Counter()
    for tf in doc_tfs:
        for term in tf:
            df[term] += 1
    idf = {t: math.log((1 + n_docs) / (1 + c)) + 1.0 for t, c in df.items()}

    q_tf = Counter(_tokenize(query))
    q_vec = {t: cnt * idf.get(t, 0.0) for t, cnt in q_tf.items() if t in idf}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scores = []
    for tf in doc_tfs:
        dot = sum(cnt * idf[t] * q_vec[t] for t, cnt in tf.items() if t in q_vec)
        d_norm = math.sqrt(sum((cnt * idf[t]) ** 2 for t, cnt in tf.items())) or 1.0
        scores.append(dot / (d_norm * q_norm))
    return scores


class HybridRetriever:
    """Combines BM25, TF-IDF cosine similarity, metadata authority weighting, and cross-ref following."""

    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.docs = [f"{c.source_file} {c.locator} {c.doc_type} {c.text}" for c in chunks]
        self.bm25 = BM25Okapi([_tokenize(d) for d in self.docs]) if self.docs else None
        if _HAS_SKLEARN and self.docs:
            self.tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=40000, sublinear_tf=True)
            self.tfidf_matrix = self.tfidf.fit_transform(self.docs)
        else:
            self.tfidf = None
            self.tfidf_matrix = None

    def search(
        self,
        query: str,
        user_role: str,
        top_k: int = 8,
        include_non_binding: bool = False,
        include_other_insurer: bool = False,
    ) -> list[tuple[Chunk, float]]:
        if not self.chunks or self.bm25 is None:
            return []

        expanded = expand_query(query)
        q_tokens = _tokenize(expanded)
        bm25_scores = list(self.bm25.get_scores(q_tokens))
        if _HAS_SKLEARN and self.tfidf is not None:
            q_vec = self.tfidf.transform([expanded])
            tfidf_scores = list(cosine_similarity(q_vec, self.tfidf_matrix)[0])
        else:
            tfidf_scores = _pure_tfidf_scores(self.docs, expanded)

        bm25_order = sorted(range(len(bm25_scores)), key=lambda i: -bm25_scores[i])
        tfidf_order = sorted(range(len(tfidf_scores)), key=lambda i: -tfidf_scores[i])

        bm25_rank = [0.0] * len(self.chunks)
        for rank, idx in enumerate(bm25_order, 1):
            bm25_rank[idx] = float(rank)

        tfidf_rank = [0.0] * len(self.chunks)
        for rank, idx in enumerate(tfidf_order, 1):
            tfidf_rank[idx] = float(rank)

        ql = query.lower()
        wants_faq = "faq" in ql or "brochure" in ql
        wants_other = "hospital" in ql or "sahyadri" in ql or "other insurer" in ql or include_other_insurer
        wants_draft = "draft" in ql or "tracked change" in ql or "under review" in ql

        scored: list[tuple[int, float]] = []
        for i, c in enumerate(self.chunks):
            if c.restricted_role and c.restricted_role != user_role:
                continue
            if c.authority == "archived" and "archive" not in ql:
                continue

            rrf = (1.0 / (60.0 + bm25_rank[i])) + (1.0 / (60.0 + tfidf_rank[i]))
            if bm25_scores[i] <= 0 and tfidf_scores[i] <= 0:
                continue

            mult = 1.0
            if c.authority == "binding":
                mult = 1.25
            elif c.authority == "non_binding":
                mult = 1.0 if (wants_faq or include_non_binding) else 0.55
            elif c.authority == "under_review":
                mult = 0.9 if wants_draft else 0.45
            elif c.authority == "other_insurer":
                mult = 1.0 if wants_other else 0.25

            if c.status in ("superseded", "withdrawn", "lapsed"):
                mult *= 0.65
            elif c.doc_type == "circular" and c.status == "active":
                mult *= 1.15  # an in-force circular changes the base rule it names (PRIMER rule 7)

            for token in re.findall(r"\b(?:CL-\d+-\d+|LS-PC-\d+-\d+|G-\d+|LS/CL/\d+/\d+|SV-\d+-\d+)\b", query, re.I):
                if token.lower() in c.text.lower() or token.lower() in c.source_file.lower():
                    mult *= 2.0

            scored.append((i, rrf * mult))

        scored.sort(key=lambda x: -x[1])
        top_indices = [idx for idx, _ in scored[:top_k]]
        results = [(self.chunks[idx], score) for idx, score in scored[:top_k]]

        seen = set(top_indices)
        extra: list[tuple[Chunk, float]] = []
        for idx in top_indices[:3]:
            txt = self.chunks[idx].text
            refs = re.findall(
                r"(?:LS/CL/\d{4}/\d+|Endorsement\s+E-\d+|Section\s+\d+\.\d+|Annexure\s+[A-Z]|clause\s+[A-G]\d+[A-Z]?)",
                txt,
                re.IGNORECASE,
            )
            for ref in refs[:3]:
                ref_norm = ref.lower().replace("/", "-")
                for j, cand in enumerate(self.chunks):
                    if j in seen:
                        continue
                    if cand.restricted_role and cand.restricted_role != user_role:
                        continue
                    if cand.authority == "archived":
                        continue
                    if ref.lower() in cand.text.lower() or ref_norm in cand.source_file.lower() or ref.lower() in cand.locator.lower():
                        seen.add(j)
                        extra.append((cand, 0.01))
                        break

        return (results + extra)[: top_k + 3]
