import json
import re
from pathlib import Path

INPUT_DIR = Path("data/papers/normalized")
OUTPUT_DIR = Path("data/papers/structured")

ROMAN = re.compile(
    r"^(?:I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII)\.\s+"
)
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+")


def classify_heading(text):
    text = text.strip()

    if ROMAN.match(text):
        return 1

    match = NUMBERED.match(text)
    if match:
        depth = match.group(1).count(".") + 1

        if depth == 1:
            return 1
        if depth == 2:
            return 2

    return None


def assign_sections(data):
    current_section = None
    current_subsection = None

    for element in data.get("elements", []):

        element["heading_level"] = None
        element["section"] = current_section
        element["subsection"] = current_subsection

        if element.get("label") != "section_header":
            continue

        text = element.get("text", "").strip()
        level = classify_heading(text)

        element["heading_level"] = level

        if level == 1:
            current_section = text
            current_subsection = None

        elif level == 2:
            current_subsection = text

        element["section"] = current_section
        element["subsection"] = current_subsection

    return data


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(INPUT_DIR.glob("paper_*.json"))

    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))

        data = assign_sections(data)

        output_file = OUTPUT_DIR / file.name
        output_file.write_text(
            json.dumps(data, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )

        print(f"Processed: {file.name}")

    print(f"\nCompleted: {len(files)} papers")


if __name__ == "__main__":
    main()
