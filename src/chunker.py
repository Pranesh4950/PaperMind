import json
import re
from pathlib import Path
from collections import Counter

INPUT_DIR = Path("data/papers/structured")
METADATA_DIR = Path("data/papers/metadata")
OUTPUT_DIR = Path("data/papers/chunks")

MAX_CHARS = 2400
OVERLAP_CHARS = 200

SKIP_LABELS = {
    "page_header",
    "page_footer",
    "section_header",
}

CONTENT_LABELS = {
    "text",
    "list",
    "formula",
    "caption",
    "code",
    "key_value_area",
}


def load_metadata(file_stem):
    """Load previously extracted metadata without re-extracting it."""

    metadata_file = METADATA_DIR / f"{file_stem}.json"

    if not metadata_file.exists():
        print(f"WARNING: Metadata missing for {file_stem}")
        return {}

    return json.loads(
        metadata_file.read_text(encoding="utf-8")
    )


def get_source(element):

    return {
        "page": element.get("page"),
        "source_ref": element.get("source_ref"),
        "order": element.get("order"),
        "extraction_method": element.get("extraction_method"),
        "label": element.get("label"),
        "type": element.get("type"),
    }


def build_table_text(element):
    """Reconstruct a table from its extracted cells."""

    table_data = element.get("table_data", {})
    cells = table_data.get("table_cells", [])

    lines = []

    for caption in element.get("captions", []):

        caption_text = caption.get("text", "").strip()

        if caption_text:
            lines.append(f"Table: {caption_text}")

    if not cells:
        return "\n".join(lines)

    rows = {}

    for cell in cells:

        row = cell.get("start_row_offset_idx")
        col = cell.get("start_col_offset_idx")
        value = cell.get("text", "").strip()

        if row is None or col is None or not value:
            continue

        rows.setdefault(row, {})
        rows[row][col] = value

    for row_index in sorted(rows):

        row_values = rows[row_index]
        max_col = max(row_values.keys())

        values = [
            row_values.get(col, "")
            for col in range(max_col + 1)
        ]

        lines.append(" | ".join(values))

    return "\n".join(lines)


def create_chunk(
    paper_id,
    chunk_number,
    text,
    sources,
    metadata,
    section,
    subsection,
    chunk_type="text",
):

    unique_sources = []
    seen = set()

    for source in sources:

        key = (
            source.get("page"),
            source.get("source_ref"),
            source.get("order"),
        )

        if key not in seen:
            seen.add(key)
            unique_sources.append(source)

    pages = sorted({
        source["page"]
        for source in unique_sources
        if source.get("page") is not None
    })

    return {
        "chunk_id": f"{paper_id}_chunk_{chunk_number:04d}",
        "paper_id": paper_id,

        # Previously extracted bibliographic metadata.
        "metadata": metadata,

        "chunk_type": chunk_type,
        "section": section,
        "subsection": subsection,
        "text": text.strip(),
        "pages": pages,
        "sources": unique_sources,
    }


def split_long_text(text):
    """Split oversized paragraphs with a small overlap."""

    parts = []
    start = 0

    while start < len(text):

        end = start + MAX_CHARS
        parts.append(text[start:end])

        if end >= len(text):
            break

        start = end - OVERLAP_CHARS

    return parts


def process_paper(data, file_stem):

    paper_id = "_".join(file_stem.split("_")[:2])

    # Load existing metadata.
    metadata = load_metadata(file_stem)

    chunks = []
    chunk_number = 1

    buffer = []
    buffer_sources = []

    current_section = None
    current_subsection = None

    def flush_buffer():

        nonlocal chunk_number, buffer, buffer_sources

        if not buffer:
            return

        chunk = create_chunk(
            paper_id,
            chunk_number,
            "\n\n".join(buffer),
            buffer_sources,
            metadata,
            current_section,
            current_subsection,
        )

        chunks.append(chunk)
        chunk_number += 1

        buffer = []
        buffer_sources = []

    # Identify table captions to avoid duplicate chunks.
    table_caption_refs = set()

    for element in data.get("elements", []):

        if element.get("type") == "table":

            for caption in element.get("captions", []):

                if caption.get("source_ref"):
                    table_caption_refs.add(caption["source_ref"])

    # Process elements in original document order.
    for element in data.get("elements", []):

        label = element.get("label")
        element_type = element.get("type")

        if label in SKIP_LABELS:
            continue

        # Handle tables separately.
        if element_type == "table":

            flush_buffer()

            table_text = build_table_text(element)

            if table_text.strip():

                sources = [get_source(element)]

                for caption in element.get("captions", []):

                    sources.append({
                        "page": caption.get(
                            "page",
                            element.get("page"),
                        ),
                        "source_ref": caption.get("source_ref"),
                        "order": None,
                        "extraction_method": "docling",
                        "label": "caption",
                        "type": "text",
                    })

                chunks.append(
                    create_chunk(
                        paper_id,
                        chunk_number,
                        table_text,
                        sources,
                        metadata,
                        element.get("section"),
                        element.get("subsection"),
                        chunk_type="table",
                    )
                )

                chunk_number += 1

            continue

        # Pictures remain in the original structured JSON.
        if element_type == "picture":
            continue

        if element_type != "text" or label not in CONTENT_LABELS:
            continue

        # Avoid duplicating table captions.
        if element.get("source_ref") in table_caption_refs:
            continue

        text = element.get("text", "").strip()

        if not text:
            continue

        section = element.get("section")
        subsection = element.get("subsection")

        # Flush when section context changes.
        if (
            section != current_section
            or subsection != current_subsection
        ):

            flush_buffer()

            current_section = section
            current_subsection = subsection

        source = get_source(element)

        # Keep abstract as an independent chunk.
        is_abstract = bool(
            re.match(
                r"^\s*abstract\s*[-:—–]",
                text,
                re.IGNORECASE,
            )
        )

        if is_abstract:

            flush_buffer()

            chunks.append(
                create_chunk(
                    paper_id,
                    chunk_number,
                    text,
                    [source],
                    metadata,
                    current_section,
                    current_subsection,
                )
            )

            chunk_number += 1
            continue

        # Split exceptionally long paragraphs.
        if len(text) > MAX_CHARS:

            flush_buffer()

            for part in split_long_text(text):

                chunks.append(
                    create_chunk(
                        paper_id,
                        chunk_number,
                        part,
                        [source],
                        metadata,
                        current_section,
                        current_subsection,
                    )
                )

                chunk_number += 1

            continue

        current_length = sum(len(item) for item in buffer)

        if buffer and current_length + len(text) > MAX_CHARS:
            flush_buffer()

        buffer.append(text)
        buffer_sources.append(source)

    flush_buffer()

    return {
        "document_id": data.get("document_id"),
        "source": data.get("source"),
        "page_count": data.get("page_count"),
        "chunks": chunks,
    }


def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(INPUT_DIR.glob("paper_*.json"))

    total_chunks = 0
    chunk_types = Counter()
    metadata_missing = 0

    for file in files:

        data = json.loads(
            file.read_text(encoding="utf-8")
        )

        result = process_paper(data, file.stem)

        if not result["chunks"]:
            continue

        if not result["chunks"][0]["metadata"]:
            metadata_missing += 1

        output_file = OUTPUT_DIR / file.name

        output_file.write_text(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        count = len(result["chunks"])
        total_chunks += count

        for chunk in result["chunks"]:
            chunk_types[chunk["chunk_type"]] += 1

        print(f"{file.name}: {count} chunks")

    print("\nCHUNKING COMPLETED")
    print(f"Papers processed: {len(files)}")
    print(f"Total chunks: {total_chunks}")
    print(f"Chunk types: {dict(chunk_types)}")
    print(f"Papers missing metadata: {metadata_missing}")


if __name__ == "__main__":
    main()
