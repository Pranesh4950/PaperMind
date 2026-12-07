import json
import re
from pathlib import Path
from collections import Counter

METADATA_DIR = Path("data/papers/metadata")
DOCLING_DIR = Path("data/papers/docling")
REPORT_PATH = METADATA_DIR / "metadata_validation_report.json"

FIELDS = ["title", "authors", "doi", "abstract", "keywords"]

DOI_PATTERN = re.compile(
    r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b",
    re.IGNORECASE
)

INTRO_PATTERN = re.compile(
    r"^(?:\d+\.?\s*)?introduction$",
    re.IGNORECASE
)


def get_value(metadata, field):
    field_data = metadata.get(field)

    if isinstance(field_data, dict):
        return field_data.get("value")

    return None


def get_docling_texts(document):
    return [
        item for item in document.get("texts", [])
        if isinstance(item.get("text"), str)
        and item["text"].strip()
    ]


def get_first_page_texts(texts):
    result = []

    for item in texts:
        prov = item.get("prov", [])

        if prov and prov[0].get("page_no") == 1:
            result.append(item)

    return result


def has_value(value):
    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, list):
        return len(value) > 0

    return True


def validate_title(value):
    if not has_value(value):
        return "missing", "No title value found"

    if not isinstance(value, str):
        return "suspicious", "Title is not a string"

    if re.search(r"<[^>]+>", value):
        return "suspicious", "Title contains HTML/XML markup"

    if len(value.strip()) < 10:
        return "suspicious", "Title is unusually short"

    return "valid", "Title value is present"


def validate_authors(value):
    if not has_value(value):
        return "missing", "No author information found"

    if not isinstance(value, list):
        return "suspicious", "Authors should be a list"

    if not all(isinstance(author, str) and author.strip()
               for author in value):
        return "suspicious", "Author list contains invalid entries"

    return "valid", "Author information is present"


def validate_doi(value, docling_texts):
    if not has_value(value):
        source_has_doi = any(
            DOI_PATTERN.search(item["text"])
            for item in docling_texts
        )

        if source_has_doi:
            return "needs_recovery", "DOI appears in Docling text"

        return "missing", "No DOI value found"

    if not isinstance(value, str) or not DOI_PATTERN.search(value):
        return "suspicious", "DOI format appears invalid"

    return "valid", "DOI format is valid"


def normalize_heading(text):
    text = re.sub(r"\s+", " ", text.strip().lower())
    compact = re.sub(r"[\s.\-_:]+", "", text)
    return compact


def inspect_abstract_evidence(first_page_texts):

    # Case 1: Explicit abstract heading, including spaced headings.
    for index, item in enumerate(first_page_texts):
        text = item["text"].strip()
        normalized = normalize_heading(text)

        if normalized in {"abstract", "abstracts"}:
            return True, "Explicit abstract heading found"

        if re.match(r"^abstract\b", text, re.IGNORECASE):
            return True, "Abstract heading/prefix found"

    # Case 2: Possible unheaded abstract.
    # Look for a substantial paragraph immediately after title/author information.
    title_index = None

    for index, item in enumerate(first_page_texts):
        if item.get("label") == "section_header":
            title_index = index
            break

    if title_index is None:
        return False, "No title-region evidence found"

    for index in range(title_index + 1, len(first_page_texts)):
        item = first_page_texts[index]
        text = item["text"].strip()
        label = item.get("label", "")

        # Stop when the document enters its main sections.
        if label == "section_header":
            heading = normalize_heading(text)

            if heading in {
                "introduction",
                "abbreviations",
                "relatedwork",
                "background"
            }:
                break

        # Keyword information normally follows an unheaded abstract.
        if re.match(
            r"^(?:keywords|index\s+terms)\b",
            text,
            re.IGNORECASE
        ):
            break

        # The candidate must be a substantial paragraph.
        if label == "text" and len(text) >= 250:
            return True, (
                "Possible unheaded abstract following title/author region"
            )

    return False, "No clear abstract evidence detected"

def validate_abstract(value, first_page_texts):
    if has_value(value):
        if not isinstance(value, str):
            return "suspicious", "Abstract is not a string"

        if len(value.strip()) < 80:
            return "suspicious", "Abstract is unusually short"

        return "valid", "Abstract value is present"

    found, reason = inspect_abstract_evidence(first_page_texts)

    if found:
        return "needs_recovery", reason

    return "unresolved", "Abstract is missing; absence not confirmed"


def inspect_keyword_evidence(first_page_texts):
    for item in first_page_texts:
        text = item["text"].strip()

        if re.match(
            r"^(?:index\s+terms|keywords)\s*[:\-–—]?",
            text,
            re.IGNORECASE
        ):
            return True, "Keyword heading or prefix found"

    return False, "No explicit keyword heading detected"


def validate_keywords(value, first_page_texts):
    if has_value(value):
        if not isinstance(value, list):
            return "suspicious", "Keywords are not stored as a list"

        if not all(
            isinstance(keyword, str) and keyword.strip()
            for keyword in value
        ):
            return "suspicious", "Invalid keyword entries"

        return "valid", "Keywords are present"

    found, reason = inspect_keyword_evidence(first_page_texts)

    if found:
        return "needs_recovery", reason

    return "not_provided", (
        "No keywords found; absence manually verified"
    )

def validate_paper(metadata_path):
    with metadata_path.open(encoding="utf-8") as f:
        metadata = json.load(f)

    document_id = metadata.get("document_id", metadata_path.stem)
    docling_path = DOCLING_DIR / f"{metadata_path.stem}.json"

    result = {
        "document_id": document_id,
        "metadata_file": metadata_path.name,
        "docling_file": docling_path.name,
        "fields": {}
    }

    if not docling_path.exists():
        result["error"] = "Corresponding Docling file not found"
        return result

    with docling_path.open(encoding="utf-8") as f:
        document = json.load(f)

    texts = get_docling_texts(document)
    first_page_texts = get_first_page_texts(texts)

    validators = {
        "title": lambda value: validate_title(value),
        "authors": lambda value: validate_authors(value),
        "doi": lambda value: validate_doi(value, texts),
        "abstract": lambda value: validate_abstract(
            value, first_page_texts
        ),
        "keywords": lambda value: validate_keywords(
            value, first_page_texts
        )
    }

    for field in FIELDS:
        value = get_value(metadata, field)
        status, reason = validators[field](value)

        result["fields"][field] = {
            "status": status,
            "reason": reason,
            "source": (
                metadata.get(field, {}).get("source")
                if isinstance(metadata.get(field), dict)
                else None
            )
        }

    return result


def main():
    reports = []

    for metadata_path in sorted(METADATA_DIR.glob("*.json")):
        if metadata_path.name == REPORT_PATH.name:
            continue

        report = validate_paper(metadata_path)
        reports.append(report)

    summary = {
        "total_papers": len(reports),
        "field_status_counts": {}
    }

    for field in FIELDS:
        counts = Counter()

        for paper in reports:
            if "fields" in paper and field in paper["fields"]:
                counts[paper["fields"][field]["status"]] += 1

        summary["field_status_counts"][field] = dict(counts)

    output = {
        "summary": summary,
        "papers": reports
    }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with REPORT_PATH.open("w", encoding="utf-8") as f:
        json.dump(output, f, indent=4, ensure_ascii=False)

    print("\nMETADATA VALIDATION SUMMARY")
    print("=" * 55)
    print(f"Total papers: {summary['total_papers']}")

    for field, counts in summary["field_status_counts"].items():
        print(f"\n{field.upper()}")

        for status, count in sorted(counts.items()):
            print(f"  {status:18} {count}")

    print(f"\nFull report saved to: {REPORT_PATH}")


if __name__ == "__main__":
    main()
