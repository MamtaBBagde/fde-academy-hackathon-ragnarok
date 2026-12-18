"""Measure retrieval recall@1 and recall@5 across source types on eval/key.jsonl."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from ingest import ingest_documents
from retrieval import HybridRetriever


def main():
    chunks = ingest_documents()
    retriever = HybridRetriever(chunks)
    key_rows = [json.loads(l) for l in open("eval/key.jsonl", encoding="utf-8") if l.strip()]
    q_rows = {q["id"]: q for q in (json.loads(l) for l in open("eval/questions.jsonl", encoding="utf-8") if l.strip())}

    r1, r5, total = 0, 0, 0
    by_type = {}
    for k in key_rows:
        q = q_rows[k["id"]]
        wanted_files = k["expect"].get("sources") or [g[0] for g in k["expect"].get("cite", [])]
        if not wanted_files:
            continue
        total += 1
        results = retriever.search(q["question"], user_role=q["user"]["role"], top_k=5)
        top_files = [c.source_file for c, _ in results]
        hit1 = any(w.lower() in top_files[0].lower() for w in wanted_files) if top_files else False
        hit5 = any(w.lower() in f.lower() for w in wanted_files for f in top_files[:5])
        r1 += int(hit1)
        r5 += int(hit5)
        src_type = next((c.doc_type for c in chunks if any(w.lower() in c.source_file.lower() for w in wanted_files)), "unknown")
        st = by_type.setdefault(src_type, [0, 0, 0])
        st[0] += int(hit1)
        st[1] += int(hit5)
        st[2] += 1
        print(f"{k['id']} ({src_type}): R@1={hit1} R@5={hit5} | top3={top_files[:3]}")

    print(f"\nOverall: Recall@1 = {r1}/{total} ({r1/total:.0%}), Recall@5 = {r5}/{total} ({r5/total:.0%})")
    for t, (h1, h5, n) in sorted(by_type.items()):
        print(f"  {t}: R@1={h1}/{n}, R@5={h5}/{n}")


if __name__ == "__main__":
    main()
