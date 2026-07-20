import os
import uuid
import fitz
import concurrent.futures
from app.core.image_supportmain import extract_image_text


def pdf_to_images(pdf_path: str, output_folder: str = "processed_images", dpi: int = 300):
    """Convert each PDF page to a JPG image."""
    os.makedirs(output_folder, exist_ok=True)
    doc = fitz.open(pdf_path)
    paths = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=dpi)
        out = os.path.join(output_folder, f"page_{i+1}_{uuid.uuid4()}.jpg")
        pix.save(out)
        paths.append(out)
    doc.close()
    return paths


def extract_text_from_images(pdf_path: str):
    """Extract text from all pages of a PDF via vision model."""
    image_paths = pdf_to_images(pdf_path)
    total_cost, total_tokens, full_text = 0, 0, ""
    for img in image_paths:
        cost, tokens, text = extract_image_text(img)
        total_cost += cost
        total_tokens += tokens
        full_text += text
    return total_cost, total_tokens, full_text


def read_and_chunk_text(file_path: str, chunk_size: int = 1000):
    """Read a text file and split into chunks."""
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        while end > start and text[end - 1] not in (" ", ".", "\n"):
            end -= 1
        if end == start:
            end = min(start + chunk_size, len(text))
        chunks.append(text[start:end].strip())
        start = end
    return chunks
