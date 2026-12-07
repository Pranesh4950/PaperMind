import json
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer


CHUNKS_DIR = Path("data/papers/chunks")
INDEX_DIR = Path("data/index")

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def load_chunks():

    all_chunks = []

    files = sorted(CHUNKS_DIR.glob("paper_*.json"))

    for file in files:

        data = json.loads(file.read_text(encoding="utf-8"))

        all_chunks.extend(data["chunks"])

    return all_chunks


def main():

    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Load chunks
    chunks = load_chunks()

    print(f"Total chunks: {len(chunks)}")

    # 2. Extract text for embedding
    texts = [chunk["text"] for chunk in chunks]

    # 3. Load embedding model
    print("\nLoading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    # 4. Generate embeddings
    print("Generating embeddings...")

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True
    )

    embeddings = np.asarray(embeddings, dtype="float32")

    print("Embedding shape:", embeddings.shape)

    # 5. Create FAISS index
    dimension = embeddings.shape[1]

    index = faiss.IndexFlatIP(dimension)

    index.add(embeddings)

    # 6. Save FAISS index
    index_path = INDEX_DIR / "faiss.index"

    faiss.write_index(index, str(index_path))

    # 7. Save chunk mapping
    chunk_store_path = INDEX_DIR / "chunk_store.json"

    chunk_store_path.write_text(
        json.dumps(chunks, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nINDEXING COMPLETED")
    print("Vectors stored:", index.ntotal)
    print("Vector dimension:", dimension)
    print("Index saved:", index_path)
    print("Chunk store saved:", chunk_store_path)


if __name__ == "__main__":
    main()
