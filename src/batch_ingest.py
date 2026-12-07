import json
from pathlib import Path
from docling.document_converter import DocumentConverter

PDF_DIR = Path("data/papers/PaperMind_curated/selected_20")
OUTPUT_DIR = Path("data/papers/docling")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

converter = DocumentConverter()

pdf_files = sorted(PDF_DIR.glob("*.pdf"))

report = []

for index, pdf_path in enumerate(pdf_files, start=1):
    print(f"\n[{index}/{len(pdf_files)}] Processing {pdf_path.name}")

    try:
        result = converter.convert(str(pdf_path))
        document = result.document.export_to_dict()

        output_path = OUTPUT_DIR / f"{pdf_path.stem}.json"

        with open(output_path, "w", encoding="utf-8") as file:
            json.dump(document, file, indent=2, ensure_ascii=False)

        report.append({
            "filename": pdf_path.name,
            "status": "success",
            "output": str(output_path)
        })

        print("SUCCESS")

    except Exception as error:
        report.append({
            "filename": pdf_path.name,
            "status": "failed",
            "error": str(error)
        })

        print(f"FAILED: {error}")

with open(OUTPUT_DIR / "ingestion_report.json", "w", encoding="utf-8") as file:
    json.dump(report, file, indent=2)

successful = sum(item["status"] == "success" for item in report)
failed = len(report) - successful

print("\n========== INGESTION SUMMARY ==========")
print(f"Total papers : {len(report)}")
print(f"Successful   : {successful}")
print(f"Failed       : {failed}")
print("=======================================")
