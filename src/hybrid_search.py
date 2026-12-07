import json
import re
from pathlib import Path

import faiss
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

INDEX_PATH = Path("data/index/faiss.index")
STORE_PATH = Path("data/index/chunk_store.json")

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

CANDIDATE_K = 10
FINAL_K = 5
RRF_K = 60


def tokenize(text):
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


def reciprocal_rank_fusion(rankings):
    rrf_scores = {}

    for ranking in rankings:
        for rank, chunk_idx in enumerate(ranking, start=1):
            if chunk_idx not in rrf_scores:
                rrf_scores[chunk_idx] = 0

            rrf_scores[chunk_idx] += 1 / (RRF_K + rank)

    return sorted(
        rrf_scores.items(),
        key=lambda item: item[1],
        reverse=True
    )


def main():
    # Load FAISS index and chunks
    index = faiss.read_index(str(INDEX_PATH))
    chunks = json.loads(STORE_PATH.read_text(encoding="utf-8"))

    # Load embedding model
    print("Loading embedding model...")
    model = SentenceTransformer(MODEL_NAME)

    # Build BM25 index
    print("Building BM25 index...")
    tokenized_chunks = [
        tokenize(chunk["text"]) for chunk in chunks
    ]
    bm25 = BM25Okapi(tokenized_chunks)

    print("\nPaperMind Hybrid Search")
    print("Type 'exit' to quit.\n")

    while True:
        query = input("Enter your question: ").strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        # Dense retrieval: FAISS
        query_embedding = model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )

        dense_scores, dense_indices = index.search(
            query_embedding,
            CANDIDATE_K
        )

        dense_ranking = [
            int(idx) for idx in dense_indices[0] if idx != -1
        ]

        # Sparse retrieval: BM25
        query_tokens = tokenize(query)
        sparse_scores = bm25.get_scores(query_tokens)

        sparse_ranking = sorted(
            range(len(sparse_scores)),
            key=lambda i: sparse_scores[i],
            reverse=True
        )[:CANDIDATE_K]

        # Combine using RRF
        fused_results = reciprocal_rank_fusion(
            [dense_ranking, sparse_ranking]
        )

        print("\nTop Hybrid Retrieved Chunks:\n")

        for rank, (idx, score) in enumerate(
            fused_results[:FINAL_K], start=1
        ):
            chunk = chunks[idx]
            metadata = chunk.get("metadata", {})
            title = metadata.get("title", {}).get(
                "value", "Unknown"
            )

            print(f"Rank: {rank}")
            print(f"RRF Score: {score:.6f}")
            print(f"Chunk ID: {chunk['chunk_id']}")
            print(f"Paper: {title}")
            print(f"Section: {chunk.get('section')}")
            print(f"Pages: {chunk.get('pages')}")
            print(f"Text:\n{chunk['text']}")
            print("-" * 80)


if __name__ == "__main__":
    main()
