import json
from pathlib import Path

INPUT_DIR = Path("data/papers/docling")
OUTPUT_DIR = Path("data/papers/normalized")


def resolve_ref(ref, data):
    if not ref or not ref.startswith("#/"):
        return None

    obj = data

    try:
        for part in ref[2:].split("/"):
            obj = obj[int(part)] if isinstance(obj, list) else obj[part]
        return obj
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def get_provenance(item):
    prov = item.get("prov", [])

    if not prov:
        return {"page": None, "bbox": None}

    return {
        "page": prov[0].get("page_no"),
        "bbox": prov[0].get("bbox")
    }


def resolve_captions(item, data):
    captions = []

    for ref in item.get("captions", []):
        caption = resolve_ref(ref.get("$ref"), data)

        if caption:
            captions.append({
                "text": caption.get("text", ""),
                "source_ref": ref.get("$ref"),
                "page": get_provenance(caption)["page"]
            })

    return captions


def resolve_group_children(item, data):
    children = []

    for child in item.get("children", []):
        ref = child.get("$ref")
        resolved = resolve_ref(ref, data)

        if not resolved:
            continue

        provenance = get_provenance(resolved)

        children.append({
            "source_ref": ref,
            "label": resolved.get("label"),
            "text": resolved.get("text", ""),
            "page": provenance["page"],
            "bbox": provenance["bbox"]
        })

    return children


def normalize_document(data):
    elements = []

    for position, child in enumerate(
        data.get("body", {}).get("children", [])
    ):
        ref = child.get("$ref")
        item = resolve_ref(ref, data)

        if not item:
            continue

        element_type = ref.split("/")[1].rstrip("s")
        provenance = get_provenance(item)

        element = {
            "order": position,
            "type": element_type,
            "label": item.get("label", element_type),
            "page": provenance["page"],
            "bbox": provenance["bbox"],
            "source_ref": ref,
            "text": item.get("text", ""),
            "extraction_method": "docling"
        }

        if element_type in ("table", "picture"):
            element["captions"] = resolve_captions(item, data)

        if element_type == "table":
            element["table_data"] = item.get("data", {})

        if element_type == "picture":
            element["children"] = resolve_group_children(item, data)

        if element_type == "group":
            element["children"] = resolve_group_children(item, data)

        elements.append(element)

    return {
        "document_id": data.get("name"),
        "source": data.get("origin", {}).get("filename"),
        "page_count": len(data.get("pages", {})),
        "elements": elements
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    files = sorted(INPUT_DIR.glob("paper_*.json"))
    print(f"Found {len(files)} Docling files")

    for index, file in enumerate(files, 1):
        with open(file, encoding="utf-8") as f:
            data = json.load(f)

        normalized = normalize_document(data)

        output_file = OUTPUT_DIR / file.name

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(normalized, f, indent=2, ensure_ascii=False)

        print(
            f"[{index}/{len(files)}] "
            f"{file.name} | {len(normalized['elements'])} elements"
        )

    print("\nNormalization completed.")


if __name__ == "__main__":
    main()
