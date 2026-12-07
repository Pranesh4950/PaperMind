import json
import re
import time
import os

import faiss
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, CrossEncoder
from google import genai
from google.genai import types
from dotenv import load_dotenv

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

INDEX_PATH = "data/index/faiss.index"
STORE_PATH = "data/index/chunk_store.json"

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

LLM_MODEL = "gemini-3.5-flash-lite"

CANDIDATE_K = 10
FINAL_K = 5
RRF_K = 60

MAX_CHARS_PER_CHUNK = 1800


# --------------------------------------------------
# GEMINI CLIENT
# --------------------------------------------------
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError(
        "GEMINI_API_KEY not found. Set it before running PaperMind."
    )

client = genai.Client(api_key=API_KEY)


# --------------------------------------------------
# TOKENIZATION
# --------------------------------------------------

def tokenize(text):
    return re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())


# --------------------------------------------------
# RECIPROCAL RANK FUSION
# --------------------------------------------------

def reciprocal_rank_fusion(rankings):

    rrf_scores = {}

    for ranking in rankings:

        for rank, idx in enumerate(ranking, start=1):

            rrf_scores[idx] = (
                rrf_scores.get(idx, 0)
                + 1 / (RRF_K + rank)
            )

    return sorted(
        rrf_scores.items(),
        key=lambda item: item[1],
        reverse=True
    )


# --------------------------------------------------
# RETRIEVAL: FAISS + BM25 + RRF
# --------------------------------------------------

def retrieve_chunks(query, index, chunks, embedding_model, bm25):

    # Dense retrieval

    query_embedding = embedding_model.encode(
        [query],
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    _, dense_indices = index.search(
        query_embedding,
        CANDIDATE_K
    )

    dense_ranking = [
        int(idx)
        for idx in dense_indices[0]
        if idx != -1
    ]

    # Sparse retrieval

    query_tokens = tokenize(query)

    sparse_scores = bm25.get_scores(query_tokens)

    sparse_ranking = sorted(
        range(len(sparse_scores)),
        key=lambda i: sparse_scores[i],
        reverse=True
    )[:CANDIDATE_K]

    # Hybrid retrieval using RRF

    fused_results = reciprocal_rank_fusion(
        [dense_ranking, sparse_ranking]
    )

    return [
        idx
        for idx, _ in fused_results[:CANDIDATE_K]
    ]


# --------------------------------------------------
# CROSS-ENCODER RERANKING
# --------------------------------------------------

def rerank_chunks(query, candidate_indices, chunks, reranker):

    pairs = [
        [query, chunks[idx]["text"]]
        for idx in candidate_indices
    ]

    scores = reranker.predict(pairs)

    reranked = sorted(
        zip(candidate_indices, scores),
        key=lambda item: item[1],
        reverse=True
    )

    return reranked[:FINAL_K]


# --------------------------------------------------
# METADATA
# --------------------------------------------------

def get_paper_title(chunk):

    metadata = chunk.get("metadata", {})
    title = metadata.get("title", {})

    if isinstance(title, dict):
        return title.get("value") or "Unknown paper"

    return title or "Unknown paper"


# --------------------------------------------------
# BUILD CONTEXT
# --------------------------------------------------

def build_context(reranked_results, chunks):

    context = []
    sources = {}

    for source_number, (idx, score) in enumerate(
        reranked_results,
        start=1
    ):

        chunk = chunks[idx]

        title = get_paper_title(chunk)
        pages = chunk.get("pages", [])

        source_label = f"[{source_number}]"

        sources[source_label] = {
            "title": title,
            "pages": pages,
            "chunk_id": chunk["chunk_id"]
        }

        chunk_text = chunk["text"][:MAX_CHARS_PER_CHUNK]

        context.append(
            f"""
Source {source_label}

Paper: {title}
Pages: {pages}

Content:
{chunk_text}
"""
        )

    return "\n".join(context), sources

def validate_citations(answer, sources):
    valid_labels = set(sources.keys())

    citations = re.findall(r'\[(\d+)\]', answer)

    invalid = [
        citation for citation in citations
        if f"[{citation}]" not in valid_labels
    ]

    return invalid
# --------------------------------------------------
# GEMINI ANSWER GENERATION
# --------------------------------------------------

def generate_answer(query, context):

    system_prompt = """
You are PaperMind, a research paper question-answering assistant.

Answer questions using ONLY the supplied research paper context.

STRICT RULES:

1. Give only the final answer.
2. Do not show analysis or reasoning.
3. Do not use outside knowledge.
4. Do not invent methods, experiments, results, or technical details.
5. Every factual claim must be supported by the supplied context.
6. Cite claims using the provided source labels, such as [1], [2], and [3].
7. Use a citation only when that source supports the claim.
8. If the context is insufficient, explicitly say so.
9. Keep answers concise and understandable.
10. Provide detailed explanations, approximately 250–350 words when the question requires it.
11. Use headings and bullet points when they improve readability.
12. Explain technical concepts clearly without unnecessary repetition.

Return only the final answer.
"""

    user_prompt = f"""
RESEARCH PAPER CONTEXT:

{context}


USER QUESTION:

{query}


Answer using the research context and include appropriate citations.
CITATION RULES:
1. Use ONLY the source labels explicitly provided in the context.
2. Never invent citation numbers.
3. Never use reference numbers from the original research papers as PaperMind citations.
4. Every factual claim based on the context must have an appropriate PaperMind citation.
5. If the context does not support an answer, clearly state that the available papers do not provide sufficient information.
6. Do not cite a source unless it supports the claim.
"""

    print("\nPaperMind is generating your answer:\n")

    start_time = time.time()

    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,
            max_output_tokens=800
        )
    )

    elapsed = time.time() - start_time

    answer = response.text or ""

    print(answer)

    print(
        "\nGeneration time: {:.2f} seconds".format(elapsed)
    )

    # Generation diagnostics

    print("\n========== GENERATION DIAGNOSTICS ==========")

    if response.usage_metadata:

        print(
            "Input tokens:",
            response.usage_metadata.prompt_token_count
        )

        print(
            "Output tokens:",
            response.usage_metadata.candidates_token_count
        )

    if response.candidates:

        print(
            "Finish reason:",
            response.candidates[0].finish_reason
        )

    print("============================================")

    if not answer.strip():
        print("Warning: Gemini returned an empty response.")

    return answer.strip()

# --------------------------------------------------
# REUSABLE RAG PIPELINE
# --------------------------------------------------

def load_rag_resources():

    print("Loading PaperMind resources...")

    index = faiss.read_index(INDEX_PATH)

    with open(STORE_PATH, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    print("Total chunks:", len(chunks))

    embedding_model = SentenceTransformer(EMBEDDING_MODEL)

    reranker = CrossEncoder(RERANKER_MODEL)

    tokenized_chunks = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    bm25 = BM25Okapi(tokenized_chunks)

    print("PaperMind resources loaded!")

    return index, chunks, embedding_model, reranker, bm25


def ask_papermind(query, resources):

    index, chunks, embedding_model, reranker, bm25 = resources

    # 1. Hybrid retrieval

    candidate_indices = retrieve_chunks(
        query,
        index,
        chunks,
        embedding_model,
        bm25
    )

    # 2. Reranking

    reranked_results = rerank_chunks(
        query,
        candidate_indices,
        chunks,
        reranker
    )

    # 3. Context construction

    context, sources = build_context(reranked_results, chunks)

    answer = generate_answer(query, context)

    invalid_citations = validate_citations(answer, sources)

    if invalid_citations:
        print("WARNING: Invalid citations detected:", invalid_citations)
    else:
        print("Citation validation passed!")

    return {
        "answer": answer,
        "sources": sources
    }
# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("Loading PaperMind resources...")

    # Load FAISS index

    index = faiss.read_index(INDEX_PATH)

    # Load chunks

    with open(STORE_PATH, "r", encoding="utf-8") as file:
        chunks = json.load(file)

    print("Total chunks:", len(chunks))

    # Load embedding model

    print("\nLoading embedding model...", flush=True)

    embedding_model = SentenceTransformer(
        EMBEDDING_MODEL
    )

    print("Embedding model loaded!")

    # Load reranker

    print("\nLoading reranker...", flush=True)

    reranker = CrossEncoder(
        RERANKER_MODEL
    )

    print("Reranker loaded!")

    # Build BM25 index

    print("\nBuilding BM25 index...", flush=True)

    tokenized_chunks = [
        tokenize(chunk["text"])
        for chunk in chunks
    ]

    bm25 = BM25Okapi(tokenized_chunks)

    print("\nPaperMind is ready!")
    print("Type 'exit' to quit.\n")

    # Question-answering loop

    while True:

        query = input("Ask PaperMind: ").strip()

        if query.lower() == "exit":
            break

        if not query:
            continue

        try:

            # 1. RETRIEVAL

            start = time.time()

            candidate_indices = retrieve_chunks(
                query,
                index,
                chunks,
                embedding_model,
                bm25
            )

            retrieval_time = time.time() - start

            # 2. RERANKING

            start = time.time()

            reranked_results = rerank_chunks(
                query,
                candidate_indices,
                chunks,
                reranker
            )

            reranking_time = time.time() - start

            # 3. CONTEXT CONSTRUCTION

            context, sources = build_context(
                reranked_results,
                chunks
            )

            print(
                "\nRetrieval time: {:.2f} seconds".format(
                    retrieval_time
                )
            )

            print(
                "Reranking time: {:.2f} seconds".format(
                    reranking_time
                )
            )

            print("Chunks sent to LLM:", len(sources))

            print("Context characters:", len(context))

            # 4. ANSWER GENERATION

            answer = generate_answer(
                query,
                context
            )

            # 5. SOURCE REFERENCES

            print("\n" + "=" * 80)

            print("SOURCE REFERENCES")

            print("=" * 80)

            for label, source in sources.items():

                print(f"\n{label} {source['title']}")

                print(f"Pages: {source['pages']}")

                print(f"Chunk ID: {source['chunk_id']}")

            print("\n" + "=" * 80)

        except Exception as error:

            print("\nPaperMind error:", error)


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    main()
