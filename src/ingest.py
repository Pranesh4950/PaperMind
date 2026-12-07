import pymupdf
import json
import re
import unicodedata

pdf_path = "data/papers/research.pdf"

document = pymupdf.open(pdf_path)

metadata = document.metadata

pages = []

for page_number, page in enumerate(document, start=1):
    raw_text = page.get_text()

    cleaned_text = unicodedata.normalize("NFKC", raw_text)
    cleaned_text = re.sub(r"[ \t]+", " ", cleaned_text)
    cleaned_text = re.sub(r"\n{3,}", "\n\n", cleaned_text)

    pages.append({
        "page_number": page_number,
        "raw_text": raw_text,
        "cleaned_text": cleaned_text.strip()
    })

paper_data = {
    "filename": pdf_path.split("/")[-1],
    "metadata": metadata,
    "total_pages": len(document),
    "pages": pages
}

with open("data/papers/research.json", "w", encoding="utf-8") as file:
    json.dump(paper_data, file, indent=4, ensure_ascii=False)

document.close()

print("PDF ingestion completed!")
