"""
Targeted mstock.com scraper using Jina AI Reader.
Jina bypasses bot protection — just prepend https://r.jina.ai/ to any URL.
No Playwright, no Chrome, no Radware issues.
"""
import asyncio
import json
import httpx
import time

SAVE_FILE = "mstock_data_jina.json"
JINA_BASE = "https://r.jina.ai/"

# All known mstock help/article URLs to scrape
# Add more as you find them
TARGET_URLS = [
    # Account management
    "https://www.mstock.com/articles/how-to-close-demat-account-online",
    "https://www.mstock.com/articles/how-to-open-demat-account",
    "https://www.mstock.com/articles/how-to-open-demat-account-online",
    "https://www.mstock.com/articles/demat-account",
    "https://www.mstock.com/articles/what-is-demat-account",
    "https://www.mstock.com/articles/trading-account",

    # KYC
    "https://www.mstock.com/articles/kyc",
    "https://www.mstock.com/articles/kyc-update",
    "https://www.mstock.com/articles/how-to-do-kyc-online",
    "https://www.mstock.com/articles/e-kyc",

    # Funds
    "https://www.mstock.com/articles/how-to-add-funds",
    "https://www.mstock.com/articles/how-to-withdraw-funds",
    "https://www.mstock.com/articles/fund-withdrawal",
    "https://www.mstock.com/articles/upi-fund-transfer",

    # MTF / Margin
    "https://www.mstock.com/articles/margin-trading-facility",
    "https://www.mstock.com/articles/mtf",
    "https://www.mstock.com/articles/pay-later",
    "https://www.mstock.com/articles/margin-trading",
    "https://www.mstock.com/articles/what-is-margin-trading",

    # Orders
    "https://www.mstock.com/articles/how-to-place-order",
    "https://www.mstock.com/articles/how-to-buy-stocks",
    "https://www.mstock.com/articles/how-to-sell-stocks",
    "https://www.mstock.com/articles/gtt-order",
    "https://www.mstock.com/articles/basket-order",
    "https://www.mstock.com/articles/intraday-trading",
    "https://www.mstock.com/articles/stop-loss",

    # IPO
    "https://www.mstock.com/articles/ipo",
    "https://www.mstock.com/articles/how-to-apply-ipo",
    "https://www.mstock.com/articles/ipo-allotment",
    "https://www.mstock.com/articles/ipo-subscription",

    # Mutual Funds
    "https://www.mstock.com/articles/mutual-funds",
    "https://www.mstock.com/articles/how-to-invest-mutual-funds",
    "https://www.mstock.com/articles/sip",
    "https://www.mstock.com/articles/what-is-sip",

    # General
    "https://www.mstock.com/articles/how-to-invest-in-stock-market",
    "https://www.mstock.com/articles/what-is-stock-market",
    "https://www.mstock.com/articles/demat-account-charges",
    "https://www.mstock.com/articles/brokerage-charges",
    "https://www.mstock.com/articles/stock-market-basics",
    "https://www.mstock.com/articles/personal-finance",
    "https://www.mstock.com/articles/tax",
    "https://www.mstock.com/articles/long-term-capital-gains",
    "https://www.mstock.com/articles/short-term-capital-gains",

    # Pricing
    "https://www.mstock.com/pricing",

    # Main pages
    "https://www.mstock.com/",
    "https://www.mstock.com/help/",
    "https://www.mstock.com/support/",
]


async def fetch_jina(client, url):
    jina_url = JINA_BASE + url
    try:
        print(f"  Fetching: {url}")
        r = await client.get(
            jina_url,
            headers={
                "Accept": "text/plain",
                "X-No-Cache": "true",
            },
            timeout=30,
        )
        if r.status_code != 200:
            print(f"  FAILED ({r.status_code}): {url}")
            return None

        text = r.text.strip()
        if not text or len(text) < 100:
            print(f"  EMPTY: {url}")
            return None

        # Split into paragraphs — Jina returns markdown
        lines = [l.strip() for l in text.split("\n") if l.strip() and len(l.strip()) > 30]
        headings = [l.lstrip("#").strip() for l in lines if l.startswith("#")]
        paragraphs = [l for l in lines if not l.startswith("#")]

        print(f"  OK — {len(headings)} headings, {len(paragraphs)} paragraphs")
        return {
            "url": url,
            "title": headings[0] if headings else url.split("/")[-1].replace("-", " "),
            "headings": headings[:20],
            "paragraphs": paragraphs[:100],
            "links_found": []
        }

    except Exception as e:
        print(f"  ERROR {url}: {e}")
        return None


async def main():
    all_data = []

    async with httpx.AsyncClient(follow_redirects=True) as client:
        for i, url in enumerate(TARGET_URLS):
            print(f"\n[{i+1}/{len(TARGET_URLS)}]")
            result = await fetch_jina(client, url)
            if result:
                all_data.append(result)

            # Small delay between requests — be polite to Jina
            await asyncio.sleep(1.5)

            # Save every 10 pages
            if (i + 1) % 10 == 0:
                with open(SAVE_FILE, "w", encoding="utf-8") as f:
                    json.dump(all_data, f, ensure_ascii=False, indent=2)
                print(f"\n[Checkpoint] {len(all_data)} pages saved.")

    with open(SAVE_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)

    print(f"\nDone. {len(all_data)}/{len(TARGET_URLS)} pages scraped → {SAVE_FILE}")


asyncio.run(main())
