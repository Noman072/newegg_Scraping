# Newegg Scraper — CAPTCHA-aware, Playwright + BeautifulSoup

**Author:** Noman

A browser-driven Newegg product scraper built with Playwright and BeautifulSoup. It handles CAPTCHAs (manual fallback), extracts product details, customer reviews, and similar/recommended products, and persists them into an SQLite database. It includes an advanced rate limiter, stealth browser settings, and structured data classes for clean storage.

---

## Features

* Uses Playwright (Chromium) for real-browser scraping and better CAPTCHA handling.
* Stealth scripts to reduce detection (`navigator.webdriver`, `plugins`, `chrome.runtime`, permissions shim).
* Extracts:

  * Product info (title, brand, price, rating, review count, description)
  * Customer reviews (reviewer, rating, title, body, verified buyer, helpful count)
  * Similar/recommended products from carousels
* Saves data to SQLite with three tables: `products`, `reviews`, `similar_products`.
* Advanced `RateLimiter` with random delays and exponential backoff to reduce bot-like patterns.
* Logging to both console and `scraper.log`.

---

## Requirements

* **Python:** 3.9+
* **Packages:**

  * `playwright`
  * `beautifulsoup4`

> The script uses standard library modules like `sqlite3`, `asyncio`, `re`, `logging`, and `dataclasses`.

---

## Quick Setup

1. Clone your project or place the script in a working directory.

2. Create a virtual environment and activate it:

```bash
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
```

3. Install dependencies:
Use requirements.txt file with this command: `pip install -r requirements.txt`
```

---

## How to run

```bash
python scraper_script.py
```

> The script will open a Chromium browser window (the code launches `headless=False` by default). If a CAPTCHA appears, you'll be prompted to solve it manually in the opened browser and press Enter in the console to continue.

Example `main()` in the script already contains a sample Newegg product URL and demonstrates saving to SQLite.

---

## Configuration / Common Edits

* **Headless mode:** The example uses `headless=False` for manual CAPTCHA solving and debugging. For fully automated runs you can set `headless=True`, but CAPTCHAs are more likely.

* **User agent & headers:** `context` is created with a custom user-agent and headers. Customize them to match your target environment (but keep them realistic).

* **Rate limiter:** `RateLimiter(requests_per_second=0.2, max_delay=120)` — tune `requests_per_second` and `max_delay` to be more/less aggressive.

* **Database path:** Change in `DatabaseManager(db_path="newegg_scraper.db")` if you want a different location or file name.

* **Logging:** Log file is created as `scraper.log`. Adjust `logging.basicConfig` if you prefer different log levels or file rotation.

* **Similar products:** The scraper looks for Newegg-specific selectors like `.swiper-container` and `div.item-container...`. If Newegg updates their markup, update the selectors in `extract_similar_products`.

* **Max review pages:** `scrape_reviews_with_browser` has a `max_pages` limit set to 5. Increase/decrease as needed.

* **Proxy support (not included):** To add proxies, pass them through Playwright context launch via `proxy={ 'server': 'http://user:pass@host:port' }` or use rotating proxy pools.

---

## Database Schema Summary

* **products**

  * `id, title, brand, price, rating, review_count, description, scraped_at, created_at`

* **reviews**

  * `id, product_id (FK), reviewer_name, rating, review_title, review_body, review_date, verified_buyer, helpful_count, scraped_at, created_at`

* **similar\_products**

  * `id, product_id (FK), title, brand, current_price, original_price, discount_percent, rating, review_count, product_url, image_url, promotion, shipping, scraped_at, created_at`

Indexes are created on scraped dates and key lookup columns for performance.

---

## Key Points in the Script (explanations)

* **`RateLimiter`**: Prevents making requests too quickly. Uses a random jitter and exponential backoff to mimic human-like timing and handle temporary throttling.

* **`DatabaseManager`**: Handles all DB creation and inserts. Uses `sqlite3` and commits in batches for reviews and similar products.

* **`PlaywrightScraper.scrape_with_browser`**:

  * Launches a Chromium browser with several `--disable-*` flags to reduce automation detection.
  * Adds an `add_init_script` to spoof `navigator.webdriver`, `plugins`, and `chrome.runtime` to make the browser appear more like a real user.
  * Detects common CAPTCHA indicators and falls back to manual solving (the script prints a message and waits for the user to press Enter).
  * Extracts page HTML after content loads and delegates parsing to BeautifulSoup functions.

* **`check_and_handle_captcha`**: Looks for a variety of CAPTCHA markers (iframes, id/class names, typical text). If detected, it returns `True` prompting manual solve.

* **`scrape_reviews_with_browser`**: Attempts to click the Reviews tab and paginate, collecting reviews from multiple pages. It tries to detect the `Next` button and stops when it's disabled or max pages reached.

* **Extraction helper methods**:

  * `extract_product_info` — multi-strategy extraction for titles, brands, prices, ratings, review counts, and descriptions using a prioritized list of selectors and regex fallbacks.
  * `extract_similar_products` — tries very specific Newegg selectors first, falls back to broader selectors, and normalizes extracted fields (URLs, images, prices).
  * `extract_reviews_newegg` — parses Newegg's `.comments-cell` structure and attempts to capture reviewer details, rating (from classes like `rating-5`), verified buyer badges, and helpful counts.

---

## CAPTCHA Handling Notes

* This repository chooses *manual* CAPTCHA resolution for reliability. Automated CAPTCHA solving services exist, but they are external paid services and can introduce legal and ethical considerations.

* If you must automate CAPTCHAs, do so carefully and review terms of service for the target site.

* When asked to solve manually, the script waits for console input before continuing. Keep the browser visible and solve the challenge in the opened browser window.

---

## Troubleshooting

* **No data extracted**: Check `scraper.log` for errors, verify selectors used in the extraction functions, and confirm page layout hasn’t changed.

* **CAPTCHA triggers constantly**: Lower request rate, add longer random delays, use residential proxies, or switch to a headful browser with human-like interactions (mouse movements, typing delays).

* **Playwright errors about missing browsers**: Run `python -m playwright install`.

* **SQLite `database is locked` errors**: Ensure connections/transactions are short and not overlapping. Use connection pooling or move to a server DB (Postgres) for heavy concurrent workloads.

---

## Extending the Script (ideas)

* Add proxy rotation with a tested proxy pool and health checks.
* Add automatic retry logic around `page.goto` and in `scrape_reviews_with_browser` using the `RateLimiter.on_error()` backoff delay.
* Export results to CSV, JSON or push directly to a remote DB (Postgres, BigQuery).
* Add unit tests for the extraction functions using saved HTML fixtures.
* Integrate a headless-browser fingerprinting mitigation library or service for extra stealth.

---

## Contributing

1. Fork the repo
2. Create a branch for your feature
3. Open a pull request with a detailed description and sample HTML fixtures if changing extractors
