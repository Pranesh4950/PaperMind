import json
from pathlib import Path

import faiss
from sentence_transformers import SentenceTransformer


INDEX_PATH = Path("data/index/faiss.index")
STORE_PATH = Path("data/index/chunk_store.json")

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

TOP_K = 5


def main():

    # Load FAISS index
    index = faiss.read_index(str(INDEX_PATH))

    # Load original chunks
    chunks = json.loads(
        STORE_PATH.read_text(encoding="utf-8")
    )

    # Load embedding model
    model = SentenceTransformer(MODEL_NAME)

    print("PaperMind Semantic Search")
    print("Type 'exit' to quit.\n")

    while True:

        query = input("Enter your question: ").strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        # Convert question into embedding
        query_embedding = model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )

        # Search FAISS
        scores, indices = index.search(
            query_embedding,
            TOP_K
        )

        print("\nTop Retrieved Chunks:\n")

        for rank, (score, idx) in enumerate(
            zip(scores[0], indices[0]), start=1
        ):

            if idx == -1:
                continue

            chunk = chunks[idx]

            metadata = chunk.get("metadata", {})
            title = metadata.get("title", {}).get("value", "Unknown")

            print(f"Rank: {rank}")
            print(f"Similarity: {score:.4f}")
            print(f"Chunk ID: {chunk['chunk_id']}")
            print(f"Paper: {title}")
            print(f"Section: {chunk.get('section')}")
            print(f"Pages: {chunk.get('pages')}")
            print(f"Text:\n{chunk['text']}")
            print("-" * 80)


if __name__ == "__main__":
    main()
