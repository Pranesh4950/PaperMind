import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi


STORE_PATH = Path("data/index/chunk_store.json")

TOP_K = 5


def tokenize(text):
    """Convert text into lowercase word tokens."""
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


def main():

    # Load all chunks
    chunks = json.loads(
        STORE_PATH.read_text(encoding="utf-8")
    )

    print(f"Total chunks loaded: {len(chunks)}")

    # Tokenize every chunk
    tokenized_chunks = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    # Build BM25 index
    bm25 = BM25Okapi(tokenized_chunks)

    print("BM25 index created successfully!\n")
    print("PaperMind BM25 Search")
    print("Type 'exit' to quit.\n")

    while True:

        query = input("Enter your question: ").strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        # Tokenize query
        query_tokens = tokenize(query)

        # Retrieve BM25 scores
        scores = bm25.get_scores(query_tokens)

        # Get top K results
        top_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True
        )[:TOP_K]

        print("\nTop Retrieved Chunks:\n")

        for rank, idx in enumerate(top_indices, start=1):

            chunk = chunks[idx]

            metadata = chunk.get("metadata", {})
            title = metadata.get("title", {}).get(
                "value", "Unknown"
            )

            print(f"Rank: {rank}")
            print(f"BM25 Score: {scores[idx]:.4f}")
            print(f"Chunk ID: {chunk['chunk_id']}")
            print(f"Paper: {title}")
            print(f"Pages: {chunk.get('pages')}")
            print(f"Text:\n{chunk['text']}")
            print("-" * 80)


if __name__ == "__main__":
    main()
