import asyncio
import json
import random
import httpx
import pdfplumber
import io
from urllib.parse import urlparse
from playwright.async_api import async_playwright

BASE_URL = "https://www.mstock.com/"
visited = set()
all_data = []
SAVE_FILE = "mstock_data.json"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/120.0.0.0 Safari/537.36",
]

DISALLOWED = ["/bin/", "/Home/WriteLog", "/search-details/"]

def is_same_domain(url):
    parsed = urlparse(url)
    if parsed.netloc not in ("www.mstock.com", "mstock.com"):
        return False
    if any(parsed.path.startswith(d) for d in DISALLOWED):
        return False
    return True

def clean_url(url):
    return url.split("#")[0].rstrip("/") or BASE_URL

def is_pdf(url):
    return url.lower().endswith(".pdf") or ".pdf?" in url.lower()

def save_progress():
    with open(SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    print(f"  [Saved] {len(all_data)} pages saved to {SAVE_FILE}")

async def scrape_pdf(url, headers):
    try:
        print(f"  Downloading PDF: {url}")
        async with httpx.AsyncClient(headers=headers, timeout=30, follow_redirects=True) as client:
            response = await client.get(url)
            if response.status_code != 200:
                return None

        text_chunks = []
        with pdfplumber.open(io.BytesIO(response.content)) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text and text.strip():
                    text_chunks.append(text.strip())

        full_text = "\n".join(text_chunks)
        if not full_text.strip():
            return None

        return {
            "url": url,
            "title": url.split("/")[-1].replace("-", " ").replace(".pdf", ""),
            "headings": [],
            "paragraphs": [full_text[:4000]],
            "links_found": []
        }
    except Exception as e:
        print(f"  PDF error on {url}: {e}")
        return None

async def scrape_page(page, url, headers):
    try:
        print(f"[{len(all_data)+1}] Scraping: {url}")

        await page.route(
            "**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf}",
            lambda route: route.abort()
        )

        # Fixed: domcontentloaded + longer timeout
        await page.goto(url, timeout=60000, wait_until="domcontentloaded")
        await page.wait_for_timeout(random.randint(3000, 5000))

        await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
        await page.wait_for_timeout(random.randint(500, 1000))
        await page.evaluate("window.scrollTo(0, 0)")

        title = await page.title()

        headings = await page.eval_on_selector_all(
            "h1, h2, h3",
            "els => els.map(e => e.innerText.trim()).filter(t => t)"
        )

        paragraphs = await page.eval_on_selector_all(
            "p",
            "els => els.map(e => e.innerText.trim()).filter(t => t)"
        )

        raw_links = await page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => e.href)"
        )

        internal_links = set()
        pdf_links = set()
        for href in raw_links:
            full_url = clean_url(href)
            if not full_url.startswith("http"):
                continue
            if is_pdf(full_url) and full_url not in visited:
                pdf_links.add(full_url)
            elif is_same_domain(full_url) and full_url not in visited:
                internal_links.add(full_url)

        for pdf_url in pdf_links:
            if pdf_url not in visited:
                visited.add(pdf_url)
                pdf_data = await scrape_pdf(pdf_url, headers)
                if pdf_data:
                    all_data.append(pdf_data)
                    print(f"  PDF scraped: {pdf_url}")

        data = {
            "url": url,
            "title": title,
            "headings": headings,
            "paragraphs": paragraphs,
            "links_found": list(internal_links)
        }

        all_data.append(data)
        print(f"  Found {len(internal_links)} new links | Total scraped: {len(all_data)}")

        if len(all_data) % 50 == 0:
            save_progress()

        return internal_links

    except Exception as e:
        print(f"  Error on {url}: {e}")
        return set()


async def main():
    page_count = 0
    context = None
    headers = {"User-Agent": USER_AGENTS[0]}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        to_visit = {BASE_URL}
        visited.add(BASE_URL)

        while to_visit:
            if page_count % 20 == 0:
                if context:
                    await context.close()
                ua = random.choice(USER_AGENTS)
                context = await browser.new_context(
                    user_agent=ua,
                    viewport={
                        "width": random.choice([1280, 1366, 1440, 1920]),
                        "height": random.choice([720, 768, 800, 1080])
                    },
                    locale="en-IN",
                    timezone_id="Asia/Kolkata"
                )
                page = await context.new_page()
                headers = {"User-Agent": ua}
                print(f"\n[Context rotated] New user agent: {ua[:60]}...")

            url = to_visit.pop()
            new_links = await scrape_page(page, url, headers)
            page_count += 1

            for link in new_links:
                if link not in visited:
                    visited.add(link)
                    to_visit.add(link)

            if page_count % 10 == 0:
                delay = random.uniform(5, 10)
                print(f"  [Break] Waiting {delay:.1f}s...")
                await asyncio.sleep(delay)
            else:
                await asyncio.sleep(random.uniform(1, 3))

        if context:
            await context.close()
        await browser.close()

    save_progress()
    print(f"\nDone. Scraped {len(all_data)} total pages+PDFs.")

asyncio.run(main())