import re
import json
import html
import logging
from pathlib import Path
from html.parser import HTMLParser
import requests


# ============================================================
# CONFIGURATION
# ============================================================

INPUT_DIR = Path("data/papers/docling")
OUTPUT_DIR = Path("data/papers/metadata")

CROSSREF_API = "https://api.crossref.org/works/"

HEADERS = {
    "User-Agent": "PaperMind/1.0 (research-paper metadata extraction)"
}

TIMEOUT = 15
OLLAMA_API = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "qwen3:4b"  # Override with PAPER_MIND_OLLAMA_MODEL if needed.
OLLAMA_TIMEOUT = 600
OLLAMA_MAX_PAGES = 2

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)


# ============================================================
# HELPER FUNCTIONS
# ============================================================

class MetadataHTMLParser(HTMLParser):
    """Extract text while discarding HTML/XML markup."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def get_text(self):
        return "".join(self.parts)


def clean_text(text):
    """Remove markup, decode entities and normalize whitespace."""

    if not text:
        return None

    text = html.unescape(str(text))

    parser = MetadataHTMLParser()
    parser.feed(text)

    text = "".join(parser.parts)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)

    return text.strip() or None

def get_page_number(item):
    """Get the page number associated with a Docling element."""

    provenance = item.get("prov", [])

    if not provenance:
        return None

    return provenance[0].get("page_no")


def split_keywords(text):
    """Convert a keyword string into a clean list."""

    if not text:
        return []

    return [
        keyword.strip().rstrip(".")
        for keyword in re.split(r"[,;]", text)
        if keyword.strip()
    ]


# ============================================================
# DOI EXTRACTION
# ============================================================

def extract_doi(texts):
    """
    Find a DOI from Docling text elements.

    Supports DOI formats such as:
        10.1109/TIV.2024.3367771
        https://doi.org/10.1109/TIV.2024.3367771
        doi:10.1109/TIV.2024.3367771
    """

    doi_pattern = re.compile(
        r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b",
        re.IGNORECASE
    )

    for item in texts:

        text = item.get("text", "")

        match = doi_pattern.search(text)

        if match:

            doi = match.group(0).rstrip(".,;)]}")

            return doi

    return None


# ============================================================
# CROSSREF API
# ============================================================

def fetch_crossref_metadata(doi):
    """
    Retrieve bibliographic metadata from Crossref.

    Returns:
        metadata dictionary and status string.
    """

    if not doi:
        return None, "doi_not_found"

    try:

        response = requests.get(
            CROSSREF_API + doi,
            headers=HEADERS,
            timeout=TIMEOUT
        )

        response.raise_for_status()

        data = response.json()

        message = data.get("message", {})

        if not message:
            return None, "empty_response"

        return normalize_crossref(message), "success"

    except requests.Timeout:

        logger.warning("Crossref timeout for DOI: %s", doi)

        return None, "timeout"

    except requests.RequestException as error:

        logger.warning(
            "Crossref request failed for DOI %s: %s",
            doi,
            error
        )

        return None, "request_failed"

    except (ValueError, KeyError, TypeError) as error:

        logger.warning(
            "Invalid Crossref response for DOI %s: %s",
            doi,
            error
        )

        return None, "invalid_response"


# ============================================================
# CROSSREF NORMALIZATION
# ============================================================

def extract_crossref_date(data):
    """
    Extract publication date from Crossref date fields.

    Priority:
        published-online
        published-print
        published
        created is intentionally NOT treated as publication date.
    """

    date_fields = [
        "published-online",
        "published-print",
        "published"
    ]

    for field in date_fields:

        date_info = data.get(field, {})

        date_parts = date_info.get("date-parts", [])

        if date_parts and date_parts[0]:

            parts = date_parts[0]

            year = parts[0]
            month = parts[1] if len(parts) > 1 else None
            day = parts[2] if len(parts) > 2 else None

            return {
                "year": year,
                "month": month,
                "day": day,
                "source_field": field
            }

    return None


def normalize_crossref(data):
    """Normalize Crossref response into PaperMind metadata."""

    title_list = data.get("title", [])
    title = title_list[0] if title_list else None

    authors = []

    for author in data.get("author", []):
        given = author.get("given", "")
        family = author.get("family", "")

        full_name = clean_text(f"{given} {family}")

        if full_name:
            authors.append(full_name)

    abstract = clean_text(data.get("abstract"))

    keywords = [
        clean_text(keyword)
        for keyword in data.get("subject", [])
        if clean_text(keyword)
    ]

    container_titles = data.get("container-title", [])
    journal = container_titles[0] if container_titles else None

    return {
        "title": clean_text(title),
        "authors": authors,
        "doi": clean_text(data.get("DOI")),
        "abstract": abstract,
        "keywords": keywords,
        "journal": clean_text(journal),
        "publisher": clean_text(data.get("publisher")),
        "publication_date": extract_crossref_date(data),
        "volume": data.get("volume"),
        "issue": data.get("issue"),
        "pages": data.get("page"),
        "reference_count": data.get("reference-count")
    }

def normalize_heading(text):
    """Normalize headings, including letters separated by spaces."""
    text = clean_text(text)
    if not text:
        return ""
    return re.sub(r"\s+", "", text).casefold()

# ============================================================
# DOCLING METADATA EXTRACTION
# ============================================================

def normalize_heading(text):
    """Normalize headings, including spaced headings such as A B S T R A C T."""
    text = clean_text(text)
    if not text:
        return ""
    return re.sub(r"\s+", "", text).casefold()


def get_first_page_items(texts):
    """Return elements on the earliest page number actually present."""
    page_numbers = [
        get_page_number(item)
        for item in texts
        if isinstance(get_page_number(item), int)
    ]
    if not page_numbers:
        return texts
    first_page_number = min(page_numbers)
    return [item for item in texts if get_page_number(item) == first_page_number]


def extract_unheaded_abstract(texts, keywords_pattern):
    """
    Recover a likely unheaded abstract conservatively.

    A substantial first-page paragraph is accepted only when the next
    meaningful element is a keyword/index-terms line.
    """
    first_page_items = get_first_page_items(texts)

    for index, item in enumerate(first_page_items):
        text = clean_text(item.get("text"))

        if not text or item.get("label") != "text" or len(text) < 300:
            continue

        for next_item in first_page_items[index + 1:]:
            next_text = clean_text(next_item.get("text"))
            if not next_text:
                continue

            normalized_next = normalize_heading(next_text)
            if (
                keywords_pattern.match(next_text)
                or normalized_next in {"keywords", "indexterms"}
            ):
                return text

            # Do not skip another meaningful element.
            break

    return None


def extract_docling_metadata(document):
    """
    Extract title, abstract and keywords from Docling JSON.

    Handles ordinary and spaced headings:
      Abstract: ...
      A B S T R A C T
      Keywords: ...
      K E Y W O R D S
      Index Terms: ...
    """
    texts = document.get("texts", [])
    title = None
    abstract = None
    keywords = []

    # Flexible whitespace handles both normal and spaced-out headings.
    abstract_pattern = re.compile(
        r"^\s*a\s*b\s*s\s*t\s*r\s*a\s*c\s*t\s*[:\-–—]?\s*",
        re.IGNORECASE
    )
    keywords_pattern = re.compile(
        r"^\s*(?:k\s*e\s*y\s*w\s*o\s*r\s*d\s*s|"
        r"i\s*n\s*d\s*e\s*x\s*t\s*e\s*r\s*m\s*s)"
        r"\s*[:\-–—]?\s*",
        re.IGNORECASE
    )
    numbered_heading_pattern = re.compile(
        r"^(?:[IVXLCDM]+\.|[0-9]+[.)])\s+",
        re.IGNORECASE
    )

    generic_labels = {
        "research article", "review article", "original article",
        "original research", "editorial", "open access", "article"
    }

    # TITLE: explicit Docling title label.
    for item in texts:
        if item.get("label") == "title":
            candidate = clean_text(item.get("text"))
            if candidate:
                title = candidate
                break

    # TITLE: first-page fallback.
    if not title:
        candidates = []

        for item in get_first_page_items(texts):
            if item.get("label") != "section_header":
                continue

            candidate = clean_text(item.get("text"))
            if not candidate:
                continue
            if candidate.casefold() in generic_labels:
                continue
            if numbered_heading_pattern.match(candidate):
                continue
            if candidate.isupper() or len(candidate) < 15:
                continue

            provenance = item.get("prov", [])
            bbox = provenance[0].get("bbox", {}) if provenance else {}
            height = abs(bbox.get("t", 0) - bbox.get("b", 0))

            candidates.append({
                "text": candidate,
                "height": height,
                "length": len(candidate)
            })

        if candidates:
            best_candidate = max(
                candidates,
                key=lambda candidate: (
                    candidate["height"], candidate["length"]
                )
            )
            title = best_candidate["text"]

    # ABSTRACT AND KEYWORD EXTRACTION.
    abstract_parts = []
    collecting_abstract = False

    for item in texts:
        text = clean_text(item.get("text"))
        if not text:
            continue

        label = item.get("label", "")
        normalized_text = normalize_heading(text)

        is_abstract_heading = (
            label == "section_header" and normalized_text == "abstract"
        )
        is_keyword_heading = (
            label == "section_header"
            and normalized_text in {"keywords", "indexterms"}
        )

        # A new section header terminates abstract collection.
        if collecting_abstract and label == "section_header":
            if not is_abstract_heading:
                collecting_abstract = False

        # Standalone spaced abstract heading.
        if is_abstract_heading:
            collecting_abstract = True
            continue

        # Abstract heading and text in the same element.
        abstract_match = abstract_pattern.match(text)
        if abstract_match:
            collecting_abstract = True
            content = text[abstract_match.end():].strip()
            if content:
                abstract_parts.append(content)
            continue

        # Standalone keyword heading.
        if is_keyword_heading:
            collecting_abstract = False
            continue

        # Keyword heading and values in the same element.
        keyword_match = keywords_pattern.match(text)
        if keyword_match:
            collecting_abstract = False
            keyword_text = text[keyword_match.end():].strip()
            if keyword_text:
                keywords = split_keywords(keyword_text)
            continue

        if collecting_abstract:
            abstract_parts.append(text)

    if abstract_parts:
        abstract = clean_text(" ".join(abstract_parts))

    # Conservative fallback for an abstract without an explicit heading.
    if not abstract:
        abstract = extract_unheaded_abstract(texts, keywords_pattern)

    # Keyword fallback, in case the keyword line appeared outside the
    # abstract extraction sequence.
    if not keywords:
        for item in texts:
            text = clean_text(item.get("text"))
            if not text:
                continue

            match = keywords_pattern.match(text)
            if match:
                keyword_text = text[match.end():].strip()
                if keyword_text:
                    keywords = split_keywords(keyword_text)
                break

    return {
        "title": title,
        "abstract": abstract,
        "keywords": keywords
    }


# ============================================================
# OLLAMA MISSING-FIELD RECOVERY
# ============================================================

def field_is_missing(value):
    'Treat None, empty strings and empty lists as missing.'
    return value is None or value == "" or value == []


def build_source_text(texts):
    """Build Ollama input from Docling pages 1 and 2 only."""
    parts = []
    for item in texts:
        page_number = get_page_number(item)
        if page_number not in (1, 2):
            continue
        value = clean_text(item.get("text"))
        if value:
            parts.append(value)
    return "\n".join(parts)


def parse_ollama_json(response_text):
    'Parse Ollama JSON response, tolerating accidental code fences.'
    text = (response_text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Ollama did not return a JSON object")
    return json.loads(text[start:end + 1])


def validate_ollama_value(field, value, source_text):
    'Conservative evidence check: accept only values traceable to PDF text.'
    if field == "authors":
        if not isinstance(value, list) or not value:
            return None
        accepted = []
        normalized_source = re.sub(r"\s+", " ", source_text).casefold()
        for author in value:
            if not isinstance(author, str) or not author.strip():
                continue
            author = clean_text(author)
            # Require the complete author name to occur in the extracted PDF text.
            normalized_author = re.sub(r"\s+", " ", author).casefold()
            if normalized_author in normalized_source:
                accepted.append(author)
        return accepted or None

    if field == "keywords":
        if not isinstance(value, list):
            return None
        normalized_source = re.sub(r"\s+", " ", source_text).casefold()
        accepted = []
        for keyword in value:
            if not isinstance(keyword, str) or not keyword.strip():
                continue
            keyword = clean_text(keyword)
            normalized_keyword = re.sub(r"\s+", " ", keyword).casefold()
            if normalized_keyword and normalized_keyword in normalized_source:
                accepted.append(keyword)
        return accepted or None

    if field in {"title", "abstract"}:
        if not isinstance(value, str) or not value.strip():
            return None
        value = clean_text(value)
        normalized_source = re.sub(r"\s+", " ", source_text).casefold()
        normalized_value = re.sub(r"\s+", " ", value).casefold()
        if normalized_value and normalized_value in normalized_source:
            return value
        return None

    return None


def recover_missing_with_ollama(docling_document, metadata):
    'Ask Ollama only for currently missing fields, using PDF text alone.'
    texts = docling_document.get("texts", [])
    source_text = build_source_text(texts)
    if not source_text:
        return metadata

    recoverable_fields = ["title", "authors", "abstract", "keywords"]
    missing_fields = [
        field for field in recoverable_fields
        if field_is_missing(metadata[field]["value"])
    ]
    if not missing_fields:
        return metadata

    prompt = f'''Extract only these missing bibliographic fields from the supplied research-paper text: {", ".join(missing_fields)}.

Rules:
- Use only information explicitly present in the supplied text.
- Copy title and abstract verbatim; do not summarize or rewrite.
- Return author names exactly as printed.
- Return keywords only when explicitly listed as keywords/index terms.
- Do not infer, identify, search for, or guess the paper from its title or topic.
- If a field is not explicitly available, return null (or [] for authors/keywords).
- Output one valid JSON object with only the requested field names.

SUPPLIED PDF TEXT:
{source_text}
'''

    model = __import__("os").environ.get("PAPER_MIND_OLLAMA_MODEL", OLLAMA_MODEL)
    try:
        response = requests.post(
            OLLAMA_API,
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "think": False,
                "options": {"temperature": 0}
            },
            timeout=OLLAMA_TIMEOUT
        )
        response.raise_for_status()
        payload = response.json()
        message = payload.get("message", {})
        generated = parse_ollama_json(message.get("content", ""))
    except (requests.RequestException, ValueError, TypeError, json.JSONDecodeError) as error:
        logger.warning("Ollama fallback failed: %s", error)
        return metadata

    for field in missing_fields:
        candidate = validate_ollama_value(field, generated.get(field), source_text)
        if candidate is not None:
            metadata[field] = make_field(candidate, "ollama")

    return metadata


# ============================================================
# FIELD-LEVEL PROVENANCE
# ============================================================

def make_field(value, source):
    """Wrap a metadata value with its source."""

    return {
        "value": value,
        "source": source
    }


def choose_field(crossref_value, docling_value):
    """
    Prefer Crossref when a usable value exists.
    Otherwise use Docling.
    """

    if crossref_value is not None:

        if crossref_value != "":
            if crossref_value != []:
                return make_field(crossref_value, "crossref")

    if docling_value is not None:

        if docling_value != "":
            if docling_value != []:
                return make_field(docling_value, "docling")

    return make_field(None, None)


# ============================================================
# SINGLE PAPER METADATA EXTRACTION
# ============================================================

def extract_metadata(json_path):
    """
    Extract metadata for one Docling JSON document.

    Combines:
        1. Docling metadata
        2. DOI extraction
        3. Crossref metadata
        4. Field-level provenance

    Saves one metadata JSON file per paper.
    """

    json_path = Path(json_path)

    with json_path.open("r", encoding="utf-8") as file:

        document = json.load(file)

    texts = document.get("texts", [])

    # --------------------------------------------------------
    # DOCLING EXTRACTION
    # --------------------------------------------------------

    docling_metadata = extract_docling_metadata(document)

    # --------------------------------------------------------
    # DOI EXTRACTION
    # --------------------------------------------------------

    doi = extract_doi(texts)

    # --------------------------------------------------------
    # CROSSREF ENRICHMENT
    # --------------------------------------------------------

    crossref_metadata, crossref_status = (
        fetch_crossref_metadata(doi)
    )

    if crossref_metadata is None:

        crossref_metadata = {}

    # --------------------------------------------------------
    # MERGE METADATA
    # --------------------------------------------------------

    metadata = {
        "document_id": json_path.stem,
        "title": choose_field(crossref_metadata.get("title"), docling_metadata.get("title")),
        "authors": make_field(crossref_metadata.get("authors") or None,
                               "crossref" if crossref_metadata.get("authors") else None),
        "doi": choose_field(crossref_metadata.get("doi"), doi),
        "abstract": choose_field(crossref_metadata.get("abstract"), docling_metadata.get("abstract")),
        "keywords": choose_field(crossref_metadata.get("keywords"), docling_metadata.get("keywords")),
        "journal": make_field(crossref_metadata.get("journal"),
                               "crossref" if crossref_metadata.get("journal") else None),
        "publisher": make_field(crossref_metadata.get("publisher"),
                                 "crossref" if crossref_metadata.get("publisher") else None),
        "publication_date": make_field(crossref_metadata.get("publication_date"),
                                        "crossref" if crossref_metadata.get("publication_date") else None),
        "volume": make_field(crossref_metadata.get("volume"),
                             "crossref" if crossref_metadata.get("volume") else None),
        "issue": make_field(crossref_metadata.get("issue"),
                            "crossref" if crossref_metadata.get("issue") else None),
        "pages": make_field(crossref_metadata.get("pages"),
                            "crossref" if crossref_metadata.get("pages") else None),
        "reference_count": make_field(crossref_metadata.get("reference_count"),
                                       "crossref" if crossref_metadata.get("reference_count") is not None else None),
        "crossref_status": crossref_status
    }

    # Recover only missing paper-level fields. Existing Crossref/Docling values stay intact.
    metadata = recover_missing_with_ollama(document, metadata)

    # --------------------------------------------------------
    # SAVE METADATA
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_path = OUTPUT_DIR / f"{json_path.stem}.json"

    with output_path.open("w", encoding="utf-8") as file:

        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False
        )

    logger.info("Metadata saved: %s", output_path)

    return metadata


# ============================================================
# BATCH METADATA EXTRACTION
# ============================================================

def batch_extract_metadata():
    """
    Process all Docling JSON files in INPUT_DIR.

    Generates:
        - One metadata JSON per paper
        - metadata_report.json
    """

    INPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    json_files = sorted(INPUT_DIR.glob("paper_*.json"))

    total = len(json_files)

    successful = 0
    failed = 0

    crossref_status_counts = {}

    failed_files = []

    logger.info("Found %d Docling JSON files", total)

    for index, json_path in enumerate(json_files, start=1):

        logger.info(
            "[%d/%d] Processing %s",
            index,
            total,
            json_path.name
        )

        try:

            metadata = extract_metadata(json_path)

            successful += 1

            status = metadata.get(
                "crossref_status",
                "unknown"
            )

            crossref_status_counts[status] = (
                crossref_status_counts.get(status, 0) + 1
            )

        except Exception as error:

            failed += 1

            failed_files.append({
                "file": json_path.name,
                "error": str(error)
            })

            logger.exception(
                "Failed to process %s",
                json_path.name
            )

    # --------------------------------------------------------
    # GENERATE BATCH REPORT
    # --------------------------------------------------------

    report = {

        "total_papers": total,

        "successful": successful,

        "failed": failed,

        "crossref_status_breakdown": crossref_status_counts,

        "failed_files": failed_files
    }

    report_path = OUTPUT_DIR / "metadata_report.json"

    with report_path.open("w", encoding="utf-8") as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    print("\n========== METADATA EXTRACTION REPORT ==========")

    print(f"Total papers : {total}")
    print(f"Successful   : {successful}")
    print(f"Failed       : {failed}")

    print("\nCrossref status breakdown:")

    for status, count in crossref_status_counts.items():

        print(f"{status:20}: {count}")

    print("\nReport saved:", report_path)

    print("================================================\n")

    return report


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    batch_extract_metadata()
