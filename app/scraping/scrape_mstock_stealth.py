"""
Stealth scraper for mstock.com — bypasses Radware bot protection.
Uses real Chrome (not headless Chromium) + fingerprint masking.
"""
import asyncio
import json
import random
import httpx
import pdfplumber
import io
from urllib.parse import urlparse
from playwright.async_api import async_playwright

BASE_URL = "https://www.mstock.com/"
SAVE_FILE = "mstock_data_stealth.json"

# Target these sections specifically — these are the help/article pages
PRIORITY_URLS = [
    "https://www.mstock.com/articles/",
    "https://www.mstock.com/help/",
    "https://www.mstock.com/support/",
    "https://www.mstock.com/faq/",
    BASE_URL,
]

DISALLOWED_PATHS = [
    "/bin/", "/Home/WriteLog", "/search-details/",
    "/node_modules/", "/.git/", "/api/",
]

DISALLOWED_EXTENSIONS = [
    ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".woff", ".woff2", ".ttf", ".css", ".js",
    ".ico", ".mp4", ".webp",
]

visited = set()
all_data = []

# JS to inject on every page — hides headless indicators from Radware
STEALTH_JS = """
() => {
    // Hide webdriver flag
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });

    // Fake plugins
    Object.defineProperty(navigator, 'plugins', {
        get: () => [
            { name: 'Chrome PDF Plugin', filename: 'internal-pdf-viewer' },
            { name: 'Chrome PDF Viewer', filename: 'mhjfbmdgcfjbbpaeojofohoefgiehjai' },
            { name: 'Native Client', filename: 'internal-nacl-plugin' },
        ]
    });

    // Fake languages
    Object.defineProperty(navigator, 'languages', { get: () => ['en-IN', 'en-US', 'en'] });

    // Hide automation in chrome object
    window.chrome = {
        runtime: {},
        loadTimes: function() {},
        csi: function() {},
        app: {}
    };

    // Pass permissions check
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : originalQuery(parameters)
    );

    // Fake hardware concurrency
    Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });

    // Fake device memory
    Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
}
"""


def is_same_domain(url):
    parsed = urlparse(url)
    if parsed.netloc not in ("www.mstock.com", "mstock.com"):
        return False
    if any(parsed.path.startswith(d) for d in DISALLOWED_PATHS):
        return False
    if any(parsed.path.lower().endswith(ext) for ext in DISALLOWED_EXTENSIONS):
        return False
    return True


def clean_url(url):
    return url.split("#")[0].rstrip("/") or BASE_URL


def is_pdf(url):
    return ".pdf" in url.lower()


def save_progress():
    with open(SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)
    print(f"  [Saved] {len(all_data)} pages → {SAVE_FILE}")


async def scrape_pdf(url):
    try:
        print(f"  Downloading PDF: {url}")
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            r = await client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36"})
            if r.status_code != 200:
                return None
        chunks = []
        with pdfplumber.open(io.BytesIO(r.content)) as pdf:
            for p in pdf.pages:
                t = p.extract_text()
                if t and t.strip():
                    chunks.append(t.strip())
        text = "\n".join(chunks)
        if not text.strip():
            return None
        return {
            "url": url,
            "title": url.split("/")[-1].replace("-", " ").replace(".pdf", ""),
            "headings": [],
            "paragraphs": [text[:5000]],
            "links_found": []
        }
    except Exception as e:
        print(f"  PDF error {url}: {e}")
        return None


async def scrape_page(page, url):
    try:
        print(f"[{len(all_data)+1}] Scraping: {url}")

        # Block media to speed up
        await page.route(
            "**/*.{png,jpg,jpeg,gif,svg,woff,woff2,ttf,mp4,webp,ico}",
            lambda route: route.abort()
        )

        # Inject stealth before page loads
        await page.add_init_script(STEALTH_JS)

        await page.goto(url, timeout=60000, wait_until="domcontentloaded")

        # Random human-like delay
        await page.wait_for_timeout(random.randint(2000, 4000))

        # Check if Radware blocked us
        title = await page.title()
        if "radware" in title.lower() or "block" in title.lower() or "access denied" in title.lower():
            print(f"  BLOCKED by Radware: {url}")
            return set()

        # Human-like scroll
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.3)")
        await page.wait_for_timeout(random.randint(400, 800))
        await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.7)")
        await page.wait_for_timeout(random.randint(400, 800))
        await page.evaluate("window.scrollTo(0, 0)")

        # Extract content
        headings = await page.eval_on_selector_all(
            "h1, h2, h3",
            "els => els.map(e => e.innerText.trim()).filter(t => t.length > 2)"
        )

        paragraphs = await page.eval_on_selector_all(
            "p, li, td, .content, .article-body, .faq-answer, [class*='answer'], [class*='content']",
            "els => [...new Set(els.map(e => e.innerText.trim()).filter(t => t.length > 30))]"
        )

        raw_links = await page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")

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

        # Scrape PDFs found on this page
        for pdf_url in pdf_links:
            if pdf_url not in visited:
                visited.add(pdf_url)
                pdf_data = await scrape_pdf(pdf_url)
                if pdf_data:
                    all_data.append(pdf_data)

        if headings or paragraphs:
            all_data.append({
                "url": url,
                "title": title,
                "headings": headings,
                "paragraphs": paragraphs,
                "links_found": list(internal_links)[:50]
            })
            print(f"  OK — {len(headings)} headings, {len(paragraphs)} paragraphs, {len(internal_links)} new links")
        else:
            print(f"  Empty page — no content extracted")

        if len(all_data) % 20 == 0:
            save_progress()

        return internal_links

    except Exception as e:
        print(f"  Error on {url}: {e}")
        return set()


async def main():
    async with async_playwright() as p:
        # Use channel="chrome" to launch real installed Chrome — Radware can't detect this
        # Falls back to chromium if Chrome not installed
        try:
            browser = await p.chromium.launch(
                channel="chrome",   # real Chrome, not headless Chromium
                headless=False,     # visible window — hardest for Radware to detect
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-web-security",
                    "--disable-features=IsolateOrigins,site-per-process",
                ]
            )
            print("Using real Chrome browser")
        except Exception:
            browser = await p.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"]
            )
            print("Using Chromium (Chrome not found)")

        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768},
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            # These make it look like a real browser session
            java_script_enabled=True,
            has_touch=False,
            is_mobile=False,
            color_scheme="light",
        )

        page = await context.new_page()

        # Seed with priority URLs first, then crawl from there
        to_visit = list(PRIORITY_URLS)
        for u in to_visit:
            visited.add(u)

        page_count = 0

        while to_visit:
            url = to_visit.pop(0)  # BFS — process priority URLs first
            new_links = await scrape_page(page, url)
            page_count += 1

            for link in new_links:
                if link not in visited:
                    visited.add(link)
                    to_visit.append(link)

            # Rotate context every 30 pages to reset cookies/fingerprint
            if page_count % 30 == 0:
                await context.close()
                context = await browser.new_context(
                    user_agent=f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{random.randint(120,124)}.0.0.0 Safari/537.36",
                    viewport={"width": random.choice([1280, 1366, 1440]), "height": random.choice([720, 768, 900])},
                    locale="en-IN",
                    timezone_id="Asia/Kolkata",
                )
                page = await context.new_page()
                print(f"\n[Context rotated at page {page_count}]")

            # Human-like pacing
            if page_count % 5 == 0:
                delay = random.uniform(8, 15)
                print(f"  [Pause] {delay:.1f}s break...")
                await asyncio.sleep(delay)
            else:
                await asyncio.sleep(random.uniform(2, 5))

        await context.close()
        await browser.close()

    save_progress()
    print(f"\nDone. Total scraped: {len(all_data)} pages")


asyncio.run(main())
