import csv
import json
import re
import time
from pathlib import Path

import faiss
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "evaluation" / "evaluation_dataset.json"
STORE_PATH = ROOT / "data" / "index" / "chunk_store.json"
INDEX_PATH = ROOT / "data" / "index" / "faiss.index"

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Retrieve a larger chunk pool, then rank DISTINCT papers.
# This avoids counting multiple chunks from one paper as multiple results.
CHUNK_POOL_K = 50
PAPER_K = 5
RRF_K = 60


def tokenize(text):
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


def rrf_fusion(rankings):
    scores = {}
    for ranking in rankings:
        for rank, chunk_idx in enumerate(ranking, start=1):
            scores[chunk_idx] = scores.get(chunk_idx, 0.0) + 1.0 / (RRF_K + rank)
    return [idx for idx, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)]


def unique_paper_ranking(chunk_indices, chunks, limit=PAPER_K):
    """Convert ranked chunks to a ranked list of distinct paper IDs."""
    result = []
    seen = set()

    for idx in chunk_indices:
        if idx < 0 or idx >= len(chunks):
            continue
        paper_id = chunks[idx].get("paper_id")
        if paper_id and paper_id not in seen:
            seen.add(paper_id)
            result.append(paper_id)
        if len(result) == limit:
            break

    return result


def precision_at_k(ranking, qrels, k=PAPER_K):
    return sum(qrels.get(pid, 0) >= 2 for pid in ranking[:k]) / k


def recall_at_k(ranking, qrels, k=PAPER_K):
    relevant = {pid for pid, grade in qrels.items() if grade >= 2}
    if not relevant:
        return 0.0
    return sum(pid in relevant for pid in ranking[:k]) / len(relevant)


def reciprocal_rank(ranking, qrels):
    for rank, pid in enumerate(ranking, start=1):
        if qrels.get(pid, 0) >= 2:
            return 1.0 / rank
    return 0.0


def dcg(grades):
    return sum((2 ** grade - 1) / __import__("math").log2(rank + 1)
               for rank, grade in enumerate(grades, start=1))


def ndcg_at_k(ranking, qrels, k=PAPER_K):
    actual = [qrels.get(pid, 0) for pid in ranking[:k]]
    ideal = sorted(qrels.values(), reverse=True)[:k]
    ideal_dcg = dcg(ideal)
    return dcg(actual) / ideal_dcg if ideal_dcg else 0.0


def metric_row(method, query_id, ranking, qrels, latency_ms):
    return {
        "query_id": query_id,
        "method": method,
        "precision_at_5": precision_at_k(ranking, qrels),
        "recall_at_5": recall_at_k(ranking, qrels),
        "mrr": reciprocal_rank(ranking, qrels),
        "ndcg_at_5": ndcg_at_k(ranking, qrels),
        "latency_ms": latency_ms,
        "top_5_papers": " | ".join(ranking),
    }


def main():
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    chunks = json.loads(STORE_PATH.read_text(encoding="utf-8"))
    index = faiss.read_index(str(INDEX_PATH))

    if index.ntotal != len(chunks):
        raise ValueError(
            f"FAISS/chunk mismatch: index has {index.ntotal} vectors "
            f"but chunk store has {len(chunks)} chunks."
        )

    print(f"Loaded {len(dataset['questions'])} questions")
    print(f"Loaded {len(chunks)} chunks and {index.ntotal} FAISS vectors")
    print("Loading embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL)

    print("Loading CrossEncoder (this may take a little while)...")
    reranker = CrossEncoder(RERANKER_MODEL)

    print("Building BM25 index...")
    tokenized_chunks = [tokenize(chunk["text"]) for chunk in chunks]
    bm25 = BM25Okapi(tokenized_chunks)

    pool_k = min(CHUNK_POOL_K, len(chunks))
    rows = []

    for number, item in enumerate(dataset["questions"], start=1):
        query = item["question"]
        query_id = item["id"]
        qrels = item["relevant_papers"]

        # BM25
        start = time.perf_counter()
        bm25_scores = bm25.get_scores(tokenize(query))
        bm25_indices = sorted(
            range(len(bm25_scores)),
            key=lambda i: bm25_scores[i],
            reverse=True
        )[:pool_k]
        bm25_ms = (time.perf_counter() - start) * 1000
        bm25_papers = unique_paper_ranking(bm25_indices, chunks)
        rows.append(metric_row("BM25", query_id, bm25_papers, qrels, bm25_ms))

        # FAISS dense retrieval
        start = time.perf_counter()
        query_embedding = embedding_model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        dense_scores, dense_indices = index.search(query_embedding, pool_k)
        dense_indices = [int(i) for i in dense_indices[0] if i != -1]
        faiss_ms = (time.perf_counter() - start) * 1000
        faiss_papers = unique_paper_ranking(dense_indices, chunks)
        rows.append(metric_row("FAISS", query_id, faiss_papers, qrels, faiss_ms))

        # Hybrid retrieval: RRF over dense and sparse rankings
        start = time.perf_counter()
        hybrid_indices = rrf_fusion([dense_indices, bm25_indices])[:pool_k]
        fusion_ms = (time.perf_counter() - start) * 1000
        # End-to-end hybrid latency includes BM25 + query embedding/FAISS + RRF.
        hybrid_ms = bm25_ms + faiss_ms + fusion_ms
        hybrid_papers = unique_paper_ranking(hybrid_indices, chunks)
        rows.append(metric_row("Hybrid_RRF", query_id, hybrid_papers, qrels, hybrid_ms))

        # Hybrid + CrossEncoder reranking
        start = time.perf_counter()
        candidate_indices = hybrid_indices[:pool_k]
        pairs = [[query, chunks[idx]["text"]] for idx in candidate_indices]
        scores = reranker.predict(pairs, show_progress_bar=False)
        reranked_indices = [
            idx for idx, _ in sorted(
                zip(candidate_indices, scores),
                key=lambda pair: float(pair[1]),
                reverse=True
            )
        ]
        crossencoder_ms = (time.perf_counter() - start) * 1000
        # End-to-end reranking latency includes retrieval, fusion, and reranking.
        total_rerank_ms = hybrid_ms + crossencoder_ms
        reranked_papers = unique_paper_ranking(reranked_indices, chunks)
        rows.append(metric_row(
            "Hybrid_RRF_CrossEncoder",
            query_id,
            reranked_papers,
            qrels,
            total_rerank_ms
        ))

        print(f"[{number}/{len(dataset['questions'])}] {query_id} completed")

    output_dir = ROOT / "evaluation" / "results"
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "retrieval_metrics_per_query.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    methods = []
    for method in dict.fromkeys(row["method"] for row in rows):
        method_rows = [row for row in rows if row["method"] == method]
        methods.append({
            "method": method,
            "queries": len(method_rows),
            "precision_at_5": sum(r["precision_at_5"] for r in method_rows) / len(method_rows),
            "recall_at_5": sum(r["recall_at_5"] for r in method_rows) / len(method_rows),
            "mrr": sum(r["mrr"] for r in method_rows) / len(method_rows),
            "ndcg_at_5": sum(r["ndcg_at_5"] for r in method_rows) / len(method_rows),
            "average_latency_ms": sum(r["latency_ms"] for r in method_rows) / len(method_rows),
        })

    summary_path = output_dir / "retrieval_metrics_summary.json"
    summary_path.write_text(json.dumps(methods, indent=2), encoding="utf-8")

    print("\n=== AVERAGE RESULTS ===")
    for result in methods:
        print(
            f"{result['method']:26s} "
            f"P@5={result['precision_at_5']:.3f}  "
            f"R@5={result['recall_at_5']:.3f}  "
            f"MRR={result['mrr']:.3f}  "
            f"nDCG@5={result['ndcg_at_5']:.3f}  "
            f"Latency={result['average_latency_ms']:.1f} ms"
        )

    print(f"\nSaved per-query results: {csv_path}")
    print(f"Saved summary: {summary_path}")
    print("\nNote: relevance labels are initial abstract-based judgments.")
    print("Latency excludes model/index loading and BM25 index construction.")
    print("Hybrid latency includes BM25 + embedding/FAISS + RRF.")
    print("CrossEncoder latency includes the complete hybrid pipeline + reranking.")
    print("Binary relevance threshold for P@5, R@5, and MRR: grade >= 2.")
    print("nDCG@5 continues to use the original graded relevance labels.")


if __name__ == "__main__":
    main()
