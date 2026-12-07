import json
import re
from pathlib import Path

import faiss
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder

INDEX_PATH = Path("data/index/faiss.index")
STORE_PATH = Path("data/index/chunk_store.json")

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

CANDIDATE_K = 10
FINAL_K = 5
RRF_K = 60


def tokenize(text):
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


def reciprocal_rank_fusion(rankings):
    rrf_scores = {}

    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            rrf_scores[idx] = (
                rrf_scores.get(idx, 0) + 1 / (RRF_K + rank)
            )

    return sorted(
        rrf_scores.items(),
        key=lambda item: item[1],
        reverse=True
    )


def main():
    chunks = json.loads(
        STORE_PATH.read_text(encoding="utf-8")
    )

    index = faiss.read_index(str(INDEX_PATH))

    print("Loading embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL)

    print("Loading Cross-Encoder...")
    reranker = CrossEncoder(RERANKER_MODEL)

    print("Building BM25 index...")
    tokenized_chunks = [
        tokenize(chunk["text"]) for chunk in chunks
    ]
    bm25 = BM25Okapi(tokenized_chunks)

    print("\nPaperMind Hybrid Search + Reranking")
    print("Type 'exit' to quit.\n")

    while True:
        query = input("Enter your question: ").strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        # 1. Dense retrieval
        query_embedding = embedding_model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )

        _, dense_indices = index.search(
            query_embedding, CANDIDATE_K
        )

        dense_ranking = [
            int(idx) for idx in dense_indices[0] if idx != -1
        ]

        # 2. Sparse retrieval
        query_tokens = tokenize(query)
        sparse_scores = bm25.get_scores(query_tokens)

        sparse_ranking = sorted(
            range(len(sparse_scores)),
            key=lambda i: sparse_scores[i],
            reverse=True
        )[:CANDIDATE_K]

        # 3. RRF fusion
        fused_results = reciprocal_rank_fusion(
            [dense_ranking, sparse_ranking]
        )

        candidate_indices = [
            idx for idx, _ in fused_results[:CANDIDATE_K]
        ]

        # 4. Prepare query-chunk pairs
        pairs = [
            [query, chunks[idx]["text"]]
            for idx in candidate_indices
        ]

        # 5. Cross-Encoder scoring
        rerank_scores = reranker.predict(pairs)

        # 6. Sort by Cross-Encoder score
        reranked_results = sorted(
            zip(candidate_indices, rerank_scores),
            key=lambda item: item[1],
            reverse=True
        )

        # 7. Display final results
        print("\nTop Reranked Chunks:\n")

        for rank, (idx, score) in enumerate(
            reranked_results[:FINAL_K], start=1
        ):
            chunk = chunks[idx]
            metadata = chunk.get("metadata", {})
            title = metadata.get("title", {}).get(
                "value", "Unknown"
            )

            print(f"Rank: {rank}")
            print(f"Relevance Score: {score:.4f}")
            print(f"Chunk ID: {chunk['chunk_id']}")
            print(f"Paper: {title}")
            print(f"Section: {chunk.get('section')}")
            print(f"Pages: {chunk.get('pages')}")
            print(f"Text:\n{chunk['text']}")
            print("-" * 80)


if __name__ == "__main__":
    main()

