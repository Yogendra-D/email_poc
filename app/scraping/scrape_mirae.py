import asyncio
import json
import random
from urllib.parse import urlparse
from playwright.async_api import async_playwright

BASE_URL = "https://www.miraeassetmf.co.in/"
visited = set()
all_data = []

def is_same_domain(url):
    parsed = urlparse(url)
    return parsed.netloc in ("[www.miraeassetmf.co.in](https://www.miraeassetmf.co.in)", "miraeassetmf.co.in")

def clean_url(url):
    return url.split("#")[0].rstrip("/") or BASE_URL

async def scrape_page(page, url):
    try:
        print(f"Scraping: {url}")
        await page.goto(url, timeout=40000, wait_until="networkidle")
        await page.wait_for_timeout(random.randint(1000, 2000))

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
        for href in raw_links:
            full_url = clean_url(href)
            if is_same_domain(full_url) and full_url not in visited and full_url.startswith("http"):
                internal_links.add(full_url)

        data = {
            "url": url,
            "title": title,
            "headings": headings,
            "paragraphs": paragraphs,
            "links_found": list(internal_links)
        }

        all_data.append(data)
        print(f"  Found {len(internal_links)} new links | Total scraped: {len(all_data)}")
        return internal_links

    except Exception as e:
        print(f"  Error on {url}: {e}")
        return set()


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = await context.new_page()

        to_visit = {BASE_URL}
        visited.add(BASE_URL)

        MAX_PAGES = 200

        while to_visit and len(all_data) < MAX_PAGES:
            url = to_visit.pop()
            new_links = await scrape_page(page, url)

            for link in new_links:
                if link not in visited:
                    visited.add(link)
                    to_visit.add(link)

        await browser.close()

    with open("mirae_data.json", "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)

    print(f"\nDone. Scraped {len(all_data)} pages. Data saved to mirae_data.json")

asyncio.run(main())
