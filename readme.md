# PaperMind --- Research Paper Intelligence System

PaperMind is a Retrieval-Augmented Generation (RAG) application for
searching, exploring, and asking questions about a curated collection of
research papers. It combines keyword retrieval, semantic vector
retrieval, hybrid ranking, and optional neural reranking to find
relevant paper content before generating an answer with Gemini.

The current collection focuses on UAV path planning and obstacle
avoidance.

## Key Features

-   Research-paper extraction and structure processing with Docling.
-   Metadata extraction and validation.
-   Structure-aware chunking of text and table content.
-   Semantic retrieval using Sentence Transformers and FAISS.
-   Keyword retrieval using BM25.
-   Hybrid retrieval using Reciprocal Rank Fusion (RRF).
-   Optional CrossEncoder reranking.
-   Gemini answer generation using retrieved context and source
    references.
-   Vue 3 frontend, FastAPI backend, and PostgreSQL conversation
    persistence.

> PaperMind assists research exploration; it does not replace checking
> claims against original papers. Citation-label validation confirms
> that a source label exists, not that the cited passage semantically
> supports every claim.

## Architecture

``` text
Research PDFs
    |
    v
Docling extraction
    |
    v
Metadata extraction and validation
    |
    v
Normalization and section assignment
    |
    v
Structure-aware chunking
    |
    v
SentenceTransformer embeddings
    |
    +---------------------> FAISS vector index
    |
    +---------------------> BM25 keyword index (built for retrieval)

At query time:
Question -> BM25 + FAISS -> RRF fusion -> optional CrossEncoder
         -> retrieved paper context -> Gemini -> answer and sources
```

## Technology Stack

  Component             Technology
  --------------------- ------------------------------------------
  Document extraction   Docling
  Embeddings            `sentence-transformers/all-MiniLM-L6-v2`
  Embedding dimension   384
  Vector search         FAISS `IndexFlatIP`
  Keyword search        BM25 (`rank-bm25`)
  Rank fusion           Reciprocal Rank Fusion, `k = 60`
  Reranker              `cross-encoder/ms-marco-MiniLM-L-6-v2`
  Answer generation     Google Gemini (`google-genai`)
  Backend               FastAPI
  Frontend              Vue 3, Vite
  Persistence           PostgreSQL, SQLAlchemy, Psycopg

## Dataset and Prepared Index

The prepared collection contains:

-   20 research papers
-   735 chunks: 623 text chunks and 112 table chunks
-   735 FAISS vectors of 384 dimensions

The repository includes the prepared FAISS index, chunk store, and paper
metadata needed for ordinary application querying. Original research
PDFs and reproducible intermediate extraction outputs are excluded. Only
redistribute PDFs when their licenses and copyright permissions allow
it.

The FAISS index and `data/index/chunk_store.json` must correspond to one
another: each vector must map to the matching chunk-store entry.

## Repository Structure

``` text
PaperMind/
├── backend/
│   ├── database.py
│   ├── main.py
│   └── models.py
├── data/
│   ├── index/
│   │   ├── faiss.index
│   │   └── chunk_store.json
│   └── papers/
│       ├── metadata/
│       └── PaperMind_curated/
├── evaluation/
│   ├── evaluation_dataset.json
│   ├── evaluate_retrieval.py
│   └── results/
│       ├── retrieval_metrics_per_query.csv
│       └── retrieval_metrics_summary.json
├── frontend/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── src/
│   ├── batch_ingest.py
│   ├── bm25_search.py
│   ├── build_index.py
│   ├── chunker.py
│   ├── content_extractor.py
│   ├── generate_answer.py
│   ├── hybrid_search.py
│   ├── metadata_extractor.py
│   ├── metadata_validator.py
│   ├── reranker.py
│   ├── search.py
│   └── section_assigner.py
├── .env.example
├── .gitignore
└── requirements.txt
```

## Setup and Run

### 1. Clone the repository

``` bash
git clone https://github.com/<YOUR_USERNAME>/PaperMind.git
cd PaperMind
```

Replace `<YOUR_USERNAME>` with the GitHub account hosting the
repository.

### 2. Create the Python environment

Python 3.10 or later is recommended.

``` bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure environment variables

``` bash
cp .env.example .env
```

Set the values in `.env`:

``` dotenv
DATABASE_URL=postgresql+psycopg://USERNAME:PASSWORD@localhost:5432/papermind
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
```

Create/configure the PostgreSQL database and provide a valid Gemini API
key. Never commit `.env`, API keys, database passwords, or other
credentials.

### 4. Run the backend

From the repository root, with the virtual environment activated:

``` bash
uvicorn backend.main:app --reload
```

The API is expected at `http://localhost:8000`; interactive
documentation is normally available at `http://localhost:8000/docs`.

### 5. Run the frontend

In a second terminal:

``` bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (commonly `http://localhost:5173`).

### Runtime data

The application expects the prepared files in `data/index/` and metadata
JSON files in `data/papers/metadata/`. These are included in the project
data. Original PDFs are not required for ordinary querying when the
prepared index and metadata are present.

To rebuild the index, obtain the papers with appropriate usage rights,
place them in the input directory expected by the ingestion scripts, and
run the pipeline under `src/`. Follow the paths configured in those
scripts.

## Retrieval Evaluation

Four retrieval configurations were evaluated:

1.  **BM25:** keyword-based retrieval.
2.  **FAISS:** dense semantic retrieval using sentence embeddings.
3.  **Hybrid RRF:** combines BM25 and FAISS ranked lists using
    Reciprocal Rank Fusion.
4.  **Hybrid RRF + CrossEncoder:** reranks hybrid candidates using a
    CrossEncoder.

### Evaluation setup

-   25 evaluation queries.
-   Up to 50 candidate chunks retrieved per query.
-   Final evaluation uses the top 5 **distinct papers** per query.
-   Relevance grades are supplied in
    `evaluation/evaluation_dataset.json` on a 0--3 scale.
-   Precision, Recall, and MRR treat grade `>= 2` as relevant.
-   nDCG uses the original graded relevance values.
-   RRF uses `k = 60`.

The evaluator converts ranked chunks into a ranked list of distinct
paper IDs. This prevents multiple chunks from the same paper from
occupying multiple positions in the final paper-level ranking.

### Metrics: how they are calculated

All metrics are calculated per query and then averaged over the 25
queries.

#### Precision@5

The proportion of the five returned papers that are relevant (grade \>=
2).

``` text
Precision@5 = Relevant papers in top 5 / 5
```

Higher precision means fewer non-relevant papers in the top five.

#### Recall@5

The proportion of all relevant papers for a query that appear in the top
five.

``` text
Recall@5 = Relevant papers in top 5 / Total relevant papers for the query
```

Higher recall means more of the known relevant papers were retrieved.

#### Mean Reciprocal Rank (MRR)

For each query, the reciprocal rank is the inverse of the rank of the
first relevant paper. If no relevant paper is retrieved, that query
receives zero.

``` text
RR(query) = 1 / rank of first relevant paper
MRR = Mean reciprocal rank across all queries
```

MRR rewards placing the first relevant result near the top.

#### Normalized Discounted Cumulative Gain (nDCG@5)

nDCG evaluates the ordering of the top five papers using graded
relevance (0--3). The implementation uses exponential gain and
logarithmic rank discount:

``` text
DCG@5 = sum((2^relevance_grade - 1) / log2(rank + 1))
nDCG@5 = DCG@5 / Ideal_DCG@5
```

`Ideal_DCG@5` is calculated by sorting the query's relevance grades from
highest to lowest and taking the top five. nDCG ranges from 0 to 1; a
higher value indicates a ranking closer to the ideal graded-relevance
order.

#### Average retrieval latency

The elapsed retrieval time for each query is measured in milliseconds
and averaged across the 25 queries.

``` text
Average latency = Sum of per-query latency / Number of queries
```

Latency depends on hardware and runtime environment. The CrossEncoder
configuration includes the additional reranking computation.

### Evaluation Results

Values below are from
`evaluation/results/retrieval_metrics_summary.json`.

  --------------------------------------------------------------------------------
  Retrieval        Precision@5     Recall@5          MRR       nDCG@5      Average
  method                                                                   latency
  -------------- ------------- ------------ ------------ ------------ ------------
  BM25                  41.60%       68.69%       0.8233       0.7109     12.12 ms

  FAISS                 36.00%       64.88%       0.7880       0.6746     34.91 ms

  Hybrid RRF            40.80%   **68.78%**       0.8467   **0.7227**     47.21 ms

  Hybrid RRF +          38.40%       67.71%   **0.9280**       0.7115 12,260.77 ms
  CrossEncoder                                                        
  --------------------------------------------------------------------------------

### Results and interpretation

-   **BM25 achieved the highest Precision@5 (41.60%)** and the lowest
    average latency (12.12 ms) in this evaluation.
-   **Hybrid RRF achieved the highest Recall@5 (68.78%) and nDCG@5
    (0.7227)**, giving it the strongest overall balance among the
    reported retrieval-quality metrics without the CrossEncoder stage.
-   **Hybrid RRF + CrossEncoder achieved the highest MRR (0.9280)**,
    indicating that it most consistently placed the first relevant paper
    near the top.
-   The CrossEncoder configuration took **12.26 seconds per query on
    average**, a substantial latency cost compared with the other
    methods.
-   FAISS alone scored lower than BM25 and Hybrid RRF on all four
    reported ranking metrics in this particular experiment. This is an
    observation about this dataset and setup, not a universal conclusion
    about dense retrieval.

Overall, hybrid retrieval improved ranking quality over FAISS alone in
this experiment. CrossEncoder reranking improved the
first-relevant-result ranking (MRR), but with a large latency increase.
The best configuration depends on whether first-result ranking quality
or response speed is the priority.

### Reproducing the evaluation

From the repository root, activate the Python environment and run:

``` bash
python evaluation/evaluate_retrieval.py
```

The evaluation uses the evaluation questions, chunk store, FAISS index,
embedding model, BM25, and CrossEncoder. It writes per-query and summary
results under `evaluation/results/`. The first run may download the
embedding and reranking models.

Ensure that the prepared FAISS index and chunk store are present and
consistent before running the evaluation.

## Limitations

-   The evaluation uses a curated collection and 25 questions; results
    may not generalize to other domains or query distributions.
-   Extraction may be imperfect for complex layouts, tables, equations,
    and scanned pages.
-   Chunking can separate information that should be interpreted
    together.
-   Keyword and embedding similarity do not guarantee that a passage
    answers a question.
-   CrossEncoder reranking has a substantial latency cost in the
    measured setup.
-   Citation-label validation does not prove that a citation
    semantically supports a claim.
-   Gemini may omit, misinterpret, or add unsupported information.
    Verify important claims against the original papers.

## Future Improvements

-   Expand the evaluation set with more diverse research questions.
-   Evaluate answer faithfulness and semantic citation support
    separately from retrieval ranking.
-   Investigate ways to reduce CrossEncoder latency.
-   Test retrieval configurations on additional research domains and
    document collections.

## License and Research Material

Add a project license before accepting reuse or contributions.
Research-paper PDFs may have separate copyright and license terms.
Obtain source documents legitimately and follow their applicable terms.

------------------------------------------------------------------------

**PaperMind** --- Retrieve research evidence, understand the literature,
and explore papers through conversational question answering.
