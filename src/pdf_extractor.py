import json
import pymupdf

# Path of the research paper
pdf_path = "data/papers/research.pdf"

# Open PDF
document = pymupdf.open(pdf_path)

# Create an empty list to store page information
pages = []

# Extract text from every page
for page_number, page in enumerate(document, start=1):

    text = page.get_text()

    # Create a dictionary for the current page
    page_data = {
        "page_number": page_number,
        "text": text
    }

    # Add dictionary to the pages list
    pages.append(page_data)

# Close PDF
document.close()

# Display extracted information
print("Total pages extracted:", len(pages))

print("\nFirst page information:")
print(pages[0])

# Create structured paper information
paper_data = {
    "filename": "research.pdf",
    "total_pages": len(pages),
    "pages": pages
}

# Save the data into a JSON file
with open("data/paper_extracted.json", "w", encoding="utf-8") as file:

    json.dump(paper_data, file, indent=4, ensure_ascii=False)

print("PDF extraction completed!")
