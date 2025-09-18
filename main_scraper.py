"""
Web Scraper for Newegg with CAPTCHA handling and advanced evasion
Author: Python Developer ~ Noman
"""

import asyncio
import sqlite3
import json
import time
import random
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from bs4 import BeautifulSoup
import re
import asyncio
from playwright.async_api import async_playwright


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class ProductInfo:
    """Data class for product information"""
    title: str
    brand: str
    price: str
    rating: float
    review_count: int
    description: str
    scraped_at: str


@dataclass
class ReviewInfo:
    """Data class for review information"""
    reviewer_name: str
    rating: int
    review_title: str
    review_body: str
    review_date: str
    verified_buyer: bool
    helpful_count: int
    scraped_at: str


class RateLimiter:
    """Advanced rate limiter with exponential backoff"""
    
    def __init__(self, requests_per_second: float = 0.2, max_delay: float = 120.0):
        self.requests_per_second = requests_per_second
        self.max_delay = max_delay
        self.last_request_time = 0
        self.request_count = 0
        self.backoff_delay = 5.0  # Start with higher delay
    
    async def acquire(self):
        """Acquire permission to make a request"""
        now = time.time()
        time_since_last = now - self.last_request_time
        min_interval = 1.0 / self.requests_per_second
        
        if time_since_last < min_interval:
            delay = min_interval - time_since_last + random.uniform(2.0, 8.0)  # Longer random delays
            delay = min(delay, self.max_delay)
            logger.info(f"Rate limiting: waiting {delay:.2f}s")
            await asyncio.sleep(delay)
        
        self.last_request_time = time.time()
        self.request_count += 1
    
    def on_error(self):
        """Handle rate limiting errors with exponential backoff"""
        self.backoff_delay = min(self.backoff_delay * 2, self.max_delay)
        return self.backoff_delay
    
    def on_success(self):
        """Reset backoff on successful request"""
        self.backoff_delay = 5.0


class DatabaseManager:
    """Manages SQLite database operations"""
    
    def __init__(self, db_path: str = "newegg_scraper.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Creating products table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    brand TEXT,
                    price TEXT,
                    rating REAL,
                    review_count INTEGER,
                    description TEXT,
                    scraped_at TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Creating reviews table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER,
                    reviewer_name TEXT,
                    rating INTEGER,
                    review_title TEXT,
                    review_body TEXT,
                    review_date TEXT,
                    verified_buyer BOOLEAN,
                    helpful_count INTEGER,
                    scraped_at TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (product_id) REFERENCES products (id)
                )
            """)
            
            # Creating similar_products table (NEW)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS similar_products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER,
                    title TEXT NOT NULL,
                    brand TEXT,
                    current_price TEXT,
                    original_price TEXT,
                    discount_percent TEXT,
                    rating REAL,
                    review_count INTEGER,
                    product_url TEXT,
                    image_url TEXT,
                    promotion TEXT,
                    shipping TEXT,
                    scraped_at TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (product_id) REFERENCES products (id)
                )
            """)
            
            # Create indexes for better performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_scraped_at ON products(scraped_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_scraped_at ON reviews(scraped_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_rating ON reviews(rating)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_similar_products_product_id ON similar_products(product_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_product_id ON reviews(product_id)")

            
            conn.commit()
            logger.info("Database initialized successfully")
    
    def save_product(self, product: ProductInfo) -> int:
        """Save product information to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO products (title, brand, price, rating, review_count, description, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                product.title, product.brand, product.price, product.rating,
                product.review_count, product.description, product.scraped_at
            ))
            return cursor.lastrowid
    
    def save_reviews(self, reviews: List[ReviewInfo], product_id: int):
        """Batch save reviews to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            review_data = [
                (product_id, r.reviewer_name, r.rating, r.review_title, r.review_body,
                 r.review_date, r.verified_buyer, r.helpful_count, r.scraped_at)
                for r in reviews
            ]
            cursor.executemany("""
                INSERT INTO reviews (product_id, reviewer_name, rating, review_title, review_body,
                                   review_date, verified_buyer, helpful_count, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, review_data)
            conn.commit()
            logger.info(f"Saved {len(reviews)} reviews to database")
    
    def save_similar_products(self, similar_products: List[Dict], product_id: int):
        """Save similar products to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            for product in similar_products:
                cursor.execute("""
                    INSERT INTO similar_products 
                    (product_id, title, brand, current_price, original_price, discount_percent,
                     rating, review_count, product_url, image_url, promotion, shipping, scraped_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    product_id,
                    product['title'],
                    product['brand'],
                    product['current_price'],
                    product['original_price'],
                    product['discount_percent'],
                    product['rating'],
                    product['review_count'],
                    product['product_url'],
                    product['image_url'],
                    product['promotion'],
                    product['shipping'],
                    product['scraped_at']
                ))
            
            conn.commit()
            logger.info(f"Saved {len(similar_products)} similar products to database")


class PlaywrightScraper:
    """Browser-based scraper using Playwright for CAPTCHA handling"""
    
    def __init__(self):
        self.db = DatabaseManager()
    
    async def scrape_with_browser(self, url: str) -> Tuple[Optional[ProductInfo], List[ReviewInfo], List[Dict]]:
        """Scrape using real browser to handle CAPTCHAs"""
        async with async_playwright() as p:
            # Launch browser with stealth settings
            browser = await p.chromium.launch(
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-gpu',
                    '--disable-background-timer-throttling',
                    '--disable-backgrounding-occluded-windows',
                    '--disable-renderer-backgrounding',
                    '--disable-features=TranslateUI',
                    '--disable-ipc-flooding-protection',
                ]
            )
            
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080},
                extra_http_headers={
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Accept-Encoding': 'gzip, deflate, br',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
                    'Connection': 'keep-alive',
                    'DNT': '1',
                }
            )
            
            # Add stealth scripts
            await context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined,
                });
                
                // Mock chrome object
                window.chrome = {
                    runtime: {},
                };
                
                // Mock permissions
                const originalQuery = window.navigator.permissions.query;
                window.navigator.permissions.query = (parameters) => (
                    parameters.name === 'notifications' ?
                        Promise.resolve({ state: Notification.permission }) :
                        originalQuery(parameters)
                );
                
                // Mock plugins
                Object.defineProperty(navigator, 'plugins', {
                    get: () => [1, 2, 3, 4, 5],
                });
            """)
            
            page = await context.new_page()
            
            try:
                # Navigate to the page with realistic timing
                logger.info(f"Navigating to {url}")
                await page.goto(url, wait_until='domcontentloaded', timeout=60000)
                
                # Wait like a human 
                await asyncio.sleep(random.uniform(3, 7))
                
                # Checking for CAPTCHA
                captcha_detected = await self.check_and_handle_captcha(page)
                
                if captcha_detected:
                    logger.warning("CAPTCHA detected - manual intervention required")
                    input("Please solve the CAPTCHA manually and press Enter to continue...")
                    # Wait for page to load after CAPTCHA
                    await page.wait_for_load_state('domcontentloaded')
                
                # Waiting for content to load
                await page.wait_for_timeout(random.randint(2000, 5000))
                
                # Scrolling down to ensure carousel loads
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(2)
                
                # Waiting for carousel to load
                try:
                    await page.wait_for_selector('.swiper-container', timeout=10000)
                    logger.info("Similar products carousel found")
                except:
                    logger.info("No similar products carousel detected")
                
                # Getting page content after ensuring carousel is loaded
                html = await page.content()
                
                # Extract product info, reviews, and similar products
                product_info = self.extract_product_info(html)
                reviews = self.extract_reviews(html)
                similar_products = self.extract_similar_products(html)
                
                # Try to load more reviews if available
                additional_reviews = await self.scrape_reviews_with_browser(page)
                reviews.extend(additional_reviews)
                
                return product_info, reviews, similar_products
                
            except Exception as e:
                logger.error(f"Error during browser scraping: {e}")
                return None, [], []
            
            finally:
                await browser.close()
    
    async def check_and_handle_captcha(self, page) -> bool:
        """Check if CAPTCHA is present and handle it"""
        try:
            # Look for common CAPTCHA indicators
            captcha_selectors = [
                'text=Human?',
                '[class*="captcha"]',
                '[id*="captcha"]',
                'text=Are you a robot?',
                'text=Please verify',
                '[src*="captcha"]',
                'iframe[src*="recaptcha"]'
            ]
            
            for selector in captcha_selectors:
                try:
                    element = await page.wait_for_selector(selector, timeout=2000)
                    if element:
                        logger.warning(f"CAPTCHA detected with selector: {selector}")
                        return True
                except:
                    continue
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking for CAPTCHA: {e}")
            return False
    
    async def scrape_reviews_with_browser(self, page) -> List[ReviewInfo]:
        """Scrape all customer reviews using browser automation"""
        reviews = []
        try:
            # ✅ Step 1: Click the Reviews tab directly
            logger.info("Opening the reviews tab...")
            try:
                review_tab = await page.wait_for_selector('a[data-nav-title="Reviews"]', timeout=5000)
                if review_tab:
                    await review_tab.click()
                    await page.wait_for_timeout(3000)  # let reviews load
            except Exception as e:
                logger.warning(f"Could not click reviews tab: {e}")

            # ✅ Step 2: Keep scrolling / loading until all reviews appear
            page_count = 1
            max_pages = 5
            while page_count <= max_pages:  # Changed < to <= to include max_pages
                # Scroll down
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(random.uniform(2, 4))

                # Extract reviews from current page
                html = await page.content()
                page_reviews = self.extract_reviews_newegg(html)
                reviews.extend(page_reviews)
                logger.info(f"Collected {len(page_reviews)} reviews from page {page_count}")

                # Look for Next button
                try:
                    next_button = await page.wait_for_selector('a.paginations-next', timeout=5000)
                    if next_button:
                        # Check if the button is clickable (not disabled)
                        is_disabled = await next_button.evaluate('el => el.classList.contains("disabled") || el.getAttribute("disabled") !== null')
                        
                        if not is_disabled and page_count < max_pages:
                            await next_button.click()
                            logger.info(f"Clicked 'Next' button for page {page_count + 1}")
                            print(f"+++Clicked on next page: moving from page {page_count} to page {page_count + 1}")
                            await asyncio.sleep(random.uniform(3, 5))
                            page_count += 1
                            continue
                        else:
                            logger.info("Next button is disabled or reached max pages - finished")
                            break
                    else:
                        logger.info("No Next button found - reached last page")
                        break
                except Exception as e:
                    logger.info(f"No more pages available: {e}")
                    break

            # Remove duplicates if any (based on reviewer name, title, and date)
            unique_reviews = []
            seen = set()
            for review in reviews:
                key = (review.reviewer_name, review.review_title, review.review_date)
                if key not in seen:
                    seen.add(key)
                    unique_reviews.append(review)
            
            reviews = unique_reviews

        except Exception as e:
            logger.error(f"Error scraping reviews: {e}")

        logger.info(f"Total unique reviews scraped: {len(reviews)}")
        return reviews
    
    def extract_product_info(self, html: str) -> Optional[ProductInfo]:
        """Extract comprehensive product information from HTML"""
        try:
            soup = BeautifulSoup(html, 'html.parser')
            scraped_at = datetime.now().isoformat()
            
            # Enhanced title extraction
            title_selectors = [
                'h1[data-testid="product-title"]',
                'h1.product-title',
                'h1#grpDescrip_h',
                '.product-wrap h1',
                '.product-title-wrap h1',
                'h1'
            ]
            
            title = "N/A"
            for selector in title_selectors:
                title_elem = soup.select_one(selector)
                if title_elem and title_elem.get_text(strip=True) != "Human?":
                    title = title_elem.get_text(strip=True)
                    break
            
            # Enhanced brand extraction with multiple strategies
            brand_selectors = [
                'a[data-testid="product-brand"]',
                '.product-brand a',
                '.brand-name',
                '[class*="brand"]',
                '.product-title .brand',
                'span.brand'
            ]
            
            brand = "N/A"
            for selector in brand_selectors:
                brand_elem = soup.select_one(selector)
                if brand_elem:
                    brand = brand_elem.get_text(strip=True)
                    break
            
            # If brand not found in specific elements, try to extract from title
            if brand == "N/A" and title != "N/A":
                # Common brand patterns in titles
                brand_patterns = [
                    r'^([A-Z][a-zA-Z]+)\s+',  # Brand at start of title
                    r'(AMD|Intel|NVIDIA|MSI|ASUS|Gigabyte|EVGA|Corsair)\b',  # Known tech brands
                ]
                for pattern in brand_patterns:
                    match = re.search(pattern, title)
                    if match:
                        brand = match.group(1)
                        break
            
            # Enhanced price extraction with multiple formats
            price_selectors = [
                '.price-current',
                '[data-testid="price-current"]',
                '.product-price .price-current',
                '.price-group .price-current',
                '.price-map',
                '.product-price'
            ]
            
            price = "N/A"
            for selector in price_selectors:
                price_elem = soup.select_one(selector)
                if price_elem:
                    price_text = price_elem.get_text(strip=True)
                    # Look for various price formats
                    price_patterns = [
                        r'\$[\d,]+\.?\d*',  # Standard $XXX.XX format
                        r'USD\s*[\d,]+\.?\d*',  # USD format
                        r'[\d,]+\.?\d*\s*USD',  # XXX USD format
                    ]
                    for pattern in price_patterns:
                        price_match = re.search(pattern, price_text)
                        if price_match:
                            price = price_match.group()
                            break
                    if price != "N/A":
                        break
            
            # Enhanced rating extraction with multiple sources
            rating = 0.0
            rating_selectors = [
                '[data-testid="product-rating"]',
                '.rating-stars',
                '.product-rating',
                '.star-rating',
                '.rating-value'
            ]
            
            for selector in rating_selectors:
                rating_elem = soup.select_one(selector)
                if rating_elem:
                    # Multiple strategies to find rating
                    rating_sources = [
                        rating_elem.get('aria-label', ''),
                        rating_elem.get('title', ''),
                        rating_elem.get('data-rating', ''),
                        rating_elem.get_text()
                    ]
                    
                    for source in rating_sources:
                        if source:
                            # Various rating patterns
                            rating_patterns = [
                                r'(\d+\.?\d*)\s*(?:out of|\/|of)\s*5',
                                r'(\d+\.?\d*)\s*stars?',
                                r'Rating:\s*(\d+\.?\d*)',
                                r'^(\d+\.?\d*)$'  # Just a number
                            ]
                            for pattern in rating_patterns:
                                rating_match = re.search(pattern, source, re.IGNORECASE)
                                if rating_match:
                                    try:
                                        rating_value = float(rating_match.group(1))
                                        if 0 <= rating_value <= 5:
                                            rating = rating_value
                                            break
                                    except ValueError:
                                        continue
                            if rating > 0:
                                break
                    if rating > 0:
                        break
            
            # Enhanced review count extraction
            review_count = 0
            review_count_selectors = [
                '[data-testid="product-reviews"]',
                '.product-reviews',
                '.review-count',
                '.reviews-count',
                'a[href*="reviews"]',
                '.rating-text'
            ]
            
            for selector in review_count_selectors:
                review_elem = soup.select_one(selector)
                if review_elem:
                    review_text = review_elem.get_text()
                    # Look for numbers followed by review-related words
                    review_patterns = [
                        r'(\d+(?:,\d{3})*)\s*(?:reviews?|ratings?|feedback)',
                        r'(?:reviews?|ratings?):\s*(\d+(?:,\d{3})*)',
                        r'\((\d+(?:,\d{3})*)\)',  # Numbers in parentheses
                    ]
                    for pattern in review_patterns:
                        review_match = re.search(pattern, review_text.replace(',', ''), re.IGNORECASE)
                        if review_match:
                            try:
                                review_count = int(review_match.group(1).replace(',', ''))
                                break
                            except ValueError:
                                continue
                    if review_count > 0:
                        break
            
            # Enhanced description extraction with multiple sources
            description_parts = []
            
            # Strategy 1: Product bullets/features
            desc_selectors = [
                '.product-bullets ul',
                '.product-features ul',
                '.product-overview ul',
                '.key-features ul',
                '.product-highlights ul'
            ]
            
            for selector in desc_selectors:
                desc_elem = soup.select_one(selector)
                if desc_elem:
                    for li in desc_elem.find_all('li')[:8]:  # Limit to 8 features
                        text = li.get_text(strip=True)
                        if text and len(text) > 10:
                            description_parts.append(text)
                    break
            
            # Strategy 2: Product description paragraphs
            if not description_parts:
                desc_selectors = [
                    '.product-description',
                    '.product-overview',
                    '#product-details',
                    '.product-summary'
                ]
                
                for selector in desc_selectors:
                    desc_elem = soup.select_one(selector)
                    if desc_elem:
                        for p in desc_elem.find_all('p')[:3]:  # Limit to 3 paragraphs
                            text = p.get_text(strip=True)
                            if text and len(text) > 20:
                                description_parts.append(text)
                        break
            
            # Strategy 3: Specifications table
            if not description_parts:
                spec_table = soup.find('table', class_=lambda x: x and 'spec' in x.lower())
                if spec_table:
                    for row in spec_table.find_all('tr')[:5]:  # Limit to 5 specs
                        cells = row.find_all(['td', 'th'])
                        if len(cells) >= 2:
                            key = cells[0].get_text(strip=True)
                            value = cells[1].get_text(strip=True)
                            if key and value and len(f"{key}: {value}") > 10:
                                description_parts.append(f"{key}: {value}")
            
            description = ' | '.join(description_parts) if description_parts else "No description available"
            
            product = ProductInfo(
                title=title,
                brand=brand,
                price=price,
                rating=rating,
                review_count=review_count,
                description=description[:500],  # Limit description length
                scraped_at=scraped_at
            )
            
            logger.info(f"Extracted product: {title[:50]}...")
            logger.info(f"Brand: {brand}, Price: {price}, Rating: {rating}/5, Reviews: {review_count}")
            
            return product
            
        except Exception as e:
            logger.error(f"Error extracting product info: {e}")
            return None
    
    def extract_similar_products(self, html: str) -> List[Dict]:
        """Extract similar/related products from the recommendation carousel"""
        similar_products = []
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Use the exact selector that works in JavaScript
            product_items = soup.select('div.item-container.position-relative.item-container-grid')
            logger.info(f"Found {len(product_items)} similar products using specific selector")
            
            # Debug: If no products found, try broader selectors
            if not product_items:
                fallback_selectors = [
                    'div.item-container',
                    'div[class*="item-container"]',
                    'div[id*="item_cell"]'
                ]
                
                for selector in fallback_selectors:
                    items = soup.select(selector)
                    if items:
                        product_items = items
                        logger.info(f"Found {len(product_items)} products using fallback selector: {selector}")
                        break
            
            for idx, item in enumerate(product_items):
                try:
                    # Extract product ID (use item id or generate one)
                    product_id = item.get('id', f'product-{idx + 1}')
                    
                    # Extract title and URL using JavaScript's exact selector
                    title_elem = item.select_one('a.item-title')
                    title = title_elem.get_text(strip=True) if title_elem else "N/A"
                    product_url = title_elem.get('href') if title_elem else "N/A"
                    
                    # Make sure URL is complete
                    if product_url.startswith('/'):
                        product_url = 'https://www.newegg.com' + product_url
                    
                    # Extract brand using JavaScript's selector
                    brand_elem = item.select_one('.item-brand img, .item-branding img')
                    brand = brand_elem.get('alt') if brand_elem else "N/A"
                    
                    # Extract price using JavaScript's exact approach
                    price_elem = item.select_one('li.price-current')
                    current_price = ""
                    if price_elem:
                        price_text = price_elem.get_text(strip=True)
                        # Clean up price text like JavaScript does
                        price_text = re.sub(r'\s+', ' ', price_text)
                        current_price = price_text
                    else:
                        current_price = "N/A"
                    
                    # Extract rating using JavaScript's approach
                    rating_elem = item.select_one('i.rating')
                    rating = 0.0
                    if rating_elem:
                        rating_text = rating_elem.get('aria-label') or rating_elem.get('title') or ""
                        rating_match = re.search(r'rated (\d+\.?\d*) out of 5', rating_text)
                        if rating_match:
                            rating = float(rating_match.group(1))
                    
                    # Extract review count
                    review_elem = item.select_one('.item-rating-num')
                    review_count = 0
                    if review_elem:
                        review_text = review_elem.get_text(strip=True)
                        # Remove parentheses like JavaScript does
                        review_text = re.sub(r'[()]', '', review_text)
                        try:
                            review_count = int(review_text) if review_text.isdigit() else 0
                        except:
                            review_count = 0
                    
                    # Extract shipping info
                    shipping_elem = item.select_one('li.price-ship')
                    shipping_info = shipping_elem.get_text(strip=True) if shipping_elem else "N/A"
                    
                    # Extract image URL
                    img_elem = item.select_one('a.item-img img')
                    image_url = ""
                    if img_elem:
                        image_url = img_elem.get('src', '')
                        if image_url.startswith('//'):
                            image_url = 'https:' + image_url
                    
                    # Extract promotional offers
                    promo_elem = item.select_one('p.item-promo')
                    promo_text = promo_elem.get_text(strip=True) if promo_elem else ""
                    
                    # Extract original price (if on sale)
                    was_price_elem = item.select_one('span.price-was-data')
                    original_price = was_price_elem.get_text(strip=True) if was_price_elem else ""
                    
                    # Extract discount percentage
                    save_elem = item.select_one('span.price-save-percent')
                    discount_percent = save_elem.get_text(strip=True) if save_elem else ""
                    
                    # Only add products with meaningful data (title must not be N/A)
                    if title != "N/A" and current_price != "N/A":
                        product = {
                            'title': title,
                            'brand': brand,
                            'current_price': current_price,
                            'original_price': original_price,
                            'discount_percent': discount_percent,
                            'rating': rating,
                            'review_count': review_count,
                            'product_url': product_url,
                            'image_url': image_url,
                            'promotion': promo_text,
                            'shipping': shipping_info,
                            'scraped_at': datetime.now().isoformat()
                        }
                        similar_products.append(product)
                        logger.info(f"Extracted similar product {idx + 1}: {title[:50]}... - {current_price}")
                        
                except Exception as e:
                    logger.warning(f"Error extracting similar product {idx + 1}: {e}")
                    continue
            
            logger.info(f"Successfully extracted {len(similar_products)} similar products")
            
        except Exception as e:
            logger.error(f"Error extracting similar products: {e}")
        
        return similar_products
    
    def extract_reviews_newegg(self, html: str) -> List[ReviewInfo]:
        """Extract review information from Newegg's specific HTML structure"""
        reviews = []
        try:
            soup = BeautifulSoup(html, 'html.parser')
            scraped_at = datetime.now().isoformat()
            
            # Look for Newegg's specific review containers
            review_containers = soup.find_all('div', class_='comments-cell')
            
            logger.info(f"Found {len(review_containers)} review containers")
            
            for container in review_containers:
                try:
                    # Extract reviewer name
                    reviewer_name = "Anonymous"
                    name_elem = container.find('div', class_='comments-name')
                    if name_elem:
                        # Check if there's a link (named reviewer) or just text (anonymous)
                        link_elem = name_elem.find('a')
                        if link_elem:
                            reviewer_name = link_elem.get_text(strip=True)
                        else:
                            reviewer_name = name_elem.get_text(strip=True)
                    
                    # Extract rating
                    rating = 0
                    rating_elem = container.find('i', class_=lambda x: x and x.startswith('rating rating-'))
                    if rating_elem:
                        # Extract rating number from class like "rating rating-5"
                        class_names = rating_elem.get('class', [])
                        for class_name in class_names:
                            if class_name.startswith('rating-'):
                                rating_match = re.search(r'rating-(\d+)', class_name)
                                if rating_match:
                                    rating = int(rating_match.group(1))
                                    break
                    
                    # Extract review title
                    review_title = ""
                    title_elem = container.find('span', class_='comments-title-content')
                    if title_elem:
                        review_title = title_elem.get_text(strip=True)
                    
                    # Extract review date
                    review_date = ""
                    date_elem = container.find('span', class_='comments-text')
                    if date_elem and not date_elem.find('i'):  # Make sure it's not the verified owner element
                        date_text = date_elem.get_text(strip=True)
                        # Look for date pattern
                        date_match = re.search(r'\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}:\d{2}\s+(AM|PM)', date_text)
                        if date_match:
                            review_date = date_match.group()
                    
                    # Extract review body
                    review_body = ""
                    content_elem = container.find('div', class_='comments-content')
                    if content_elem:
                        # Get all text content but clean it up
                        paragraphs = content_elem.find_all('p')
                        body_parts = []
                        for p in paragraphs:
                            text = p.get_text(strip=True)
                            if text:
                                body_parts.append(text)
                        review_body = ' '.join(body_parts)
                    
                    # Check if verified buyer
                    verified_buyer = bool(container.find('div', class_='comments-verified-owner'))
                    
                    # Extract helpful count
                    helpful_count = 0
                    helpful_elem = container.find('button', title='like')
                    if helpful_elem:
                        helpful_text = helpful_elem.get_text(strip=True)
                        helpful_match = re.search(r'(\d+)', helpful_text)
                        if helpful_match:
                            helpful_count = int(helpful_match.group(1))
                    
                    # Only add reviews with meaningful content
                    if (review_title or review_body) and rating > 0:
                        review = ReviewInfo(
                            reviewer_name=reviewer_name,
                            rating=rating,
                            review_title=review_title,
                            review_body=review_body,
                            review_date=review_date,
                            verified_buyer=verified_buyer,
                            helpful_count=helpful_count,
                            scraped_at=scraped_at
                        )
                        reviews.append(review)
                        logger.info(f"Extracted review: {review_title[:30]}... by {reviewer_name}")
                        
                except Exception as e:
                    logger.warning(f"Error extracting individual review: {e}")
                    continue
            
            logger.info(f"Successfully extracted {len(reviews)} reviews")
            
        except Exception as e:
            logger.error(f"Error extracting reviews: {e}")
        
        return reviews
    
    def extract_reviews(self, html: str) -> List[ReviewInfo]:
        """Extract review information from HTML - fallback method"""
        # Use the new Newegg-specific method
        return self.extract_reviews_newegg(html)


async def main():
    """Main execution function with browser-based scraping"""
    url = "https://www.newegg.com/amd-ryzen-7-9000-series-ryzen-7-9800x3d-granite-ridge-zen-5-socket-am5-desktop-cpu-processor/p/N82E16819113877"
    
    print("Starting enhanced Newegg scraper with CAPTCHA handling...")
    print("This will open a browser window. If a CAPTCHA appears, solve it manually.")
    
    try:
        # Initialize browser-based scraper
        scraper = PlaywrightScraper()
        
        # Scrape the product page
        product_info, reviews, similar_products = await scraper.scrape_with_browser(url)
        
        if product_info and product_info.title != "Human?":
            # Save product information
            product_id = scraper.db.save_product(product_info)
            logger.info(f"Saved product with ID: {product_id}")
            
        else:
            print("❌ Failed to extract valid product information. CAPTCHA may still be blocking access.")
            return
            
        if reviews:
            # Save reviews
            scraper.db.save_reviews(reviews, product_id)
            if reviews:
                rated_reviews = [r for r in reviews if r.rating > 0]
                if rated_reviews:
                    avg_rating = sum(r.rating for r in rated_reviews) / len(rated_reviews)
                    print(f"Average Rating: {avg_rating:.2f}/5")
                verified_count = sum(1 for r in reviews if r.verified_buyer)
                print(f"Verified Buyers: {verified_count}/{len(reviews)}")
                
                # Showing a few sample reviews
                print("\nSample Reviews:")
                for i, review in enumerate(reviews[:3]):
                    print(f"\n{i+1}. {review.reviewer_name} - {review.rating}/5")
                    print(f"   Title: {review.review_title}")
                    print(f"   Body: {review.review_body[:100]}...")
        else:
            print("No reviews found on this page.")
        
        if similar_products:
            # Save similar products
            scraper.db.save_similar_products(similar_products, product_id)
        else:
            print("\nNo similar products found on this page.")
        
        print("✅ Scraping completed successfully!")
        
    except Exception as e:
        logger.error(f"Error in main execution: {e}")
        print(f"❌ An error occurred: {e}")


if __name__ == "__main__":
    asyncio.run(main())