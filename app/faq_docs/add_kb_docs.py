"""
Ingests two sources into Milvus:
  1. Mirae - KB_v2_FAWs_MAQs.docx  — structured KB articles (heading + body)
  2. Audit_Data xlsx                — 56 real customer query + ideal response pairs
"""

import re
import openpyxl
from xml.etree import ElementTree as ET
from pymilvus import MilvusClient
from sentence_transformers import SentenceTransformer

COLLECTION = "mirae_chunks"
DOCX_XML = r"C:\Users\kanwa\Downloads\Email poc\unpacked_kb\word\document.xml"
XLSX_PATH = r"C:\Users\kanwa\Downloads\Email poc\Audit_Data_19_11_2024 (1).xlsx"

client = MilvusClient(uri="http://localhost:19530")
model = SentenceTransformer("all-MiniLM-L6-v2")


# ── 1. Parse KB document ──────────────────────────────────────────────────────

def parse_kb_docx(xml_path):
    """
    Extracts (heading, body) pairs from the KB docx XML.
    Headings are identified by w:pStyle containing 'Heading' or bold single-line paragraphs.
    Falls back to splitting by any short paragraph followed by a long one.
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

    paragraphs = []
    for para in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        # Extract style
        pPr = para.find("w:pPr", ns)
        style = ""
        is_bold = False
        if pPr is not None:
            pStyle = pPr.find("w:pStyle", ns)
            if pStyle is not None:
                style = pStyle.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val", "")
            rPr = pPr.find("w:rPr", ns)
            if rPr is not None and rPr.find("w:b", ns) is not None:
                is_bold = True

        # Extract text
        texts = []
        for r in para.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"):
            if r.text:
                texts.append(r.text)
        text = " ".join(texts).strip()

        if text:
            is_heading = "heading" in style.lower() or (is_bold and len(text) < 120)
            paragraphs.append((is_heading, text))

    # Group into (heading, body) chunks
    chunks = []
    current_heading = None
    current_body = []

    for is_heading, text in paragraphs:
        if is_heading:
            if current_heading and current_body:
                chunks.append((current_heading, " ".join(current_body)))
            current_heading = text
            current_body = []
        else:
            current_body.append(text)

    if current_heading and current_body:
        chunks.append((current_heading, " ".join(current_body)))

    return chunks


kb_chunks = parse_kb_docx(DOCX_XML)
print(f"KB articles extracted: {len(kb_chunks)}")

kb_rows_text = []
kb_rows_meta = []
for heading, body in kb_chunks:
    combined = f"Topic: {heading}\n\n{body}"
    kb_rows_text.append(combined)
    kb_rows_meta.append({"url": "internal://kb-docx", "title": heading[:499], "text": combined[:4999]})


# ── 2. Parse Audit Excel ──────────────────────────────────────────────────────

def parse_audit_xlsx(xlsx_path):
    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb["Sheet2"]
    pairs = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        # cols: sr, category, type, subtype, iMediaId, subject, email_text, paste_text, interactionType, revised_draft, remarks
        customer_email = str(row[7] or "").strip()
        revised_draft = str(row[9] or "").strip()
        subject = str(row[5] or "").strip()
        if revised_draft and revised_draft.lower() != "none":
            pairs.append((subject, customer_email, revised_draft))
    return pairs


audit_pairs = parse_audit_xlsx(XLSX_PATH)
print(f"Audit examples extracted: {len(audit_pairs)}")

audit_rows_text = []
audit_rows_meta = []
for subject, customer_email, ideal_response in audit_pairs:
    combined = f"Customer Query ({subject}):\n{customer_email}\n\nIdeal Response:\n{ideal_response}"
    audit_rows_text.append(combined)
    audit_rows_meta.append({
        "url": "internal://audit-examples",
        "title": f"Example: {subject}"[:499],
        "text": combined[:4999]
    })


# ── 3. Embed and Insert ───────────────────────────────────────────────────────

all_texts = kb_rows_text + audit_rows_text
all_meta = kb_rows_meta + audit_rows_meta

print(f"\nEmbedding {len(all_texts)} total entries...")
embeddings = model.encode(all_texts, show_progress_bar=True)

rows = []
for i, meta in enumerate(all_meta):
    def trim_utf8(s, max_bytes):
        encoded = s.encode("utf-8")[:max_bytes]
        return encoded.decode("utf-8", errors="ignore")

    rows.append({
        "url": meta["url"],
        "title": trim_utf8(meta["title"], 499),
        "text": trim_utf8(meta["text"], 4990),
        "embedding": embeddings[i].tolist()
    })

BATCH = 500
for i in range(0, len(rows), BATCH):
    client.insert(COLLECTION, rows[i:i+BATCH])
    print(f"Inserted {min(i+BATCH, len(rows))}/{len(rows)}")

print(f"\nDone. Added {len(kb_chunks)} KB articles + {len(audit_pairs)} audit examples to Milvus.")
