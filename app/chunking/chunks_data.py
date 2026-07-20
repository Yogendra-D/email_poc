import json
import os

all_chunks = []

SCRAPING_DIR = os.path.join(os.path.dirname(__file__), "..", "scraping")

for filename in ["mirae_data.json", "mstock_data.json", "mstock_data_jina.json"]:
    try:
        filepath = os.path.join(SCRAPING_DIR, filename)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)

        count = 0
        for page in data:
            url = page["url"]
            title = page["title"]
            source = "mirae" if "miraeassetmf" in url else "mstock"

            for para in page["paragraphs"]:
                if len(para) > 50:
                    all_chunks.append({
                        "url": url,
                        "title": title,
                        "text": para,
                        "source": source
                    })
                    count += 1

        print(f"{filename}: {count} chunks extracted")

    except FileNotFoundError:
        print(f"{filename}: not found, skipping")

with open("chunks.json", "w", encoding="utf-8") as f:
    json.dump(all_chunks, f, ensure_ascii=False, indent=2)

print(f"\nTotal chunks: {len(all_chunks)} saved to chunks.json")