#!/usr/bin/env python3
"""
=============================================================================
 Biomass Supercapacitor — Google Scholar Downloader
=============================================================================
 
 WARNING: Google Scholar explicitly forbids automated scraping and will issue
 an HTTP 429 (Too Many Requests) CAPTCHA block if you make too many requests 
 without rotating residential proxies. 
 
 Furthermore, while a query might return "40,000 results", Google Scholar 
 strictly caps pagination at 100 pages (max 1000 accessible results total).
 
 This script uses standard `requests` and `BeautifulSoup` to fulfill the 
 user requirements natively. If you get blocked, consider switching the 
 endpoints back to OpenAlex or SemanticScholar as seen in `litdownload.py`.
=============================================================================
"""

import os
import time
import re
import csv
import logging
import urllib.parse
from bs4 import BeautifulSoup

try:
    import requests
    import pandas as pd
except ImportError as e:
    print(f"[ERROR] Missing dependency: {e}")
    print("Please install: pip install requests pandas bs4")
    exit(1)

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------
BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
PDF_DIR = os.path.join(BASE_DIR, "PDFs")
METADATA_FILE = os.path.join(BASE_DIR, "metadata.csv")
LOG_FILE = os.path.join(BASE_DIR, "download_log.txt")

# Google Scholar limits UI search to 100 pages (1000 items)
MAX_RESULTS = 1000
SEARCH_QUERY = "biomass derived carbon supercapacitor capacitance"

os.makedirs(PDF_DIR, exist_ok=True)

# ---------------------------------------------------------
# LOGGING SETUP
# ---------------------------------------------------------
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
console = logging.StreamHandler()
console.setLevel(logging.INFO)
logging.getLogger("").addHandler(console)

def log(msg, level="info"):
    if level == "info":
        logging.info(msg)
    elif level == "error":
        logging.error(msg)
    elif level == "warning":
        logging.warning(msg)

# ---------------------------------------------------------
# LOGIC / UTILS
# ---------------------------------------------------------
def check_keywords(title, abstract):
    """
    Filter papers based on strict keyword logical rules:
    (biomass OR biochar OR activated carbon) AND 
    (supercapacitor OR EDLC) AND 
    (capacitance)
    """
    text = f"{title} {abstract}".lower()
    
    has_carbon = bool(re.search(r'\b(biomass|biochar|activated carbon)\b', text))
    has_supercap = bool(re.search(r'\b(supercapacitor|edlc)\b', text))
    has_capacitance = bool(re.search(r'\b(capacitance)\b', text))
    
    return has_carbon and has_supercap and has_capacitance

def get_doi_from_crossref(title):
    """
    Google Scholar search results typically lack explictly labeled DOIs.
    We ping the free Crossref API with the title to retrieve the DOI natively.
    """
    if not title:
        return ""
    try:
        url = "https://api.crossref.org/works"
        params = {"query.title": title, "rows": 1, "mailto": "researcher@example.com"}
        r = requests.get(url, params=params, timeout=5)
        if r.status_code == 200:
            items = r.json().get("message", {}).get("items", [])
            if items:
                return items[0].get("DOI", "")
    except Exception as e:
        log(f"Crossref DOI error for '{title[:20]}': {e}", "warning")
    return ""

def download_pdf(pdf_url, save_path):
    """
    Attempts to download the PDF with a retry mechanism and polite wait delays.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) width/1920 height/1080",
        "Accept": "application/pdf"
    }
    
    for attempt in range(3): # Retry mechanism (up to 3 times)
        try:
            r = requests.get(pdf_url, headers=headers, stream=True, timeout=20)
            r.raise_for_status()
            
            # Check content type if possible (Warning: some servers send generic stream)
            content_type = r.headers.get('Content-Type', '').lower()
            if 'html' in content_type:
                log(f"  -> Link points to HTML page (paywall), not a PDF.", "warning")
                return False
                
            with open(save_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
                    
            # Confirm file has PDF magic bytes '%PDF'
            if os.path.exists(save_path) and os.path.getsize(save_path) > 1000:
                with open(save_path, 'rb') as f:
                    header = f.read(4)
                    if header != b'%PDF':
                        os.remove(save_path) # Delete fake PDF
                        return False
                return True
            else:
                if os.path.exists(save_path): os.remove(save_path)
                return False
                
        except requests.exceptions.RequestException as e:
            if attempt < 2:
                time.sleep(2)  # Wait before retry
            else:
                log(f"  -> Failed to download PDF: {e}", "warning")
                
    return False

# ---------------------------------------------------------
# GOOGLE SCHOLAR SEARCH LOGIC
# ---------------------------------------------------------
def fetch_scholar_page(query, start_index):
    """
    Scrape a single page of Google Scholar results (10 items per page).
    """
    url = f"https://scholar.google.com/scholar?q={urllib.parse.quote(query)}&start={start_index}"
    
    # Must use browser-like headers, otherwise Google Scholar blocks you instantly
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) width/1920 height/1080",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/web,*/*;q=0.8"
    }
    
    try:
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code == 429:
            log("HTTP 429 Too Many Requests: Google Scholar has blocked this IP. Try again later or use proxies.", "error")
            return None
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        results = []
        
        # Each paper result block
        for item in soup.select('.gs_ri'):
            title_elem = item.select_one('.gs_rt a')
            if not title_elem:
                title_elem = item.select_one('.gs_rt')  # Citation / no link
            title = title_elem.text.replace("[HTML]", "").replace("[PDF]", "").strip() if title_elem else ""
            
            # Author, Journal, Year string
            author_div = item.select_one('.gs_a')
            authors, journal, year = "", "", ""
            if author_div:
                author_text = author_div.text
                parts = author_text.split('-')
                authors = parts[0].strip() if len(parts) > 0 else ""
                
                if len(parts) > 1:
                    journal_year = parts[1].strip()
                    year_match = re.search(r'\b(19|20)\d{2}\b', journal_year)
                    if year_match:
                        year = year_match.group(0)
                        journal = journal_year.replace(year, "").strip(", ")
                    else:
                        journal = journal_year
                    
            abstract_div = item.select_one('.gs_rs')
            abstract = abstract_div.text if abstract_div else ""
            
            # PDF Link check (Side-link [PDF] block)
            parent_container = item.parent
            pdf_link = ""
            pdf_div = parent_container.select_one('.gs_or_ggsm a')
            if pdf_div:
                href = pdf_div.get('href')
                if href and href.endswith('.pdf'):
                    pdf_link = href
                
            results.append({
                "title": title,
                "authors": authors,
                "year": year,
                "journal": journal,
                "abstract": abstract,
                "openAccessPdf": pdf_link
            })
            
        return results
        
    except Exception as e:
        log(f"Error fetching Google Scholar page: {e}", "error")
        return []

# ---------------------------------------------------------
# MAIN PIPELINE RUNNER
# ---------------------------------------------------------
def main():
    log("==================================================")
    log("   Google Scholar Open-Access Paper Downloader    ")
    log("==================================================")
    log(f"Query: {SEARCH_QUERY}")
    log(f"Saving PDFs to: {PDF_DIR}")
    
    # Track existing DOIs to avoid duplicate downloads
    existing_dois = set()
    if os.path.exists(METADATA_FILE):
        try:
            df_existing = pd.read_csv(METADATA_FILE)
            if 'DOI' in df_existing.columns:
                existing_dois = set(df_existing['DOI'].dropna().astype(str))
                log(f"Loaded {len(existing_dois)} DOIs from metadata to prevent duplicates.")
        except Exception as e:
            log(f"Warning: Could not read {METADATA_FILE}: {e}", "warning")
            
    downloaded_papers = []
    page = 0
    papers_processed = 0
    
    while papers_processed < MAX_RESULTS:
        start_idx = page * 10
        log(f"\n[Page {page + 1}] Processing results {start_idx} to {start_idx + 10}...")
        
        results = fetch_scholar_page(SEARCH_QUERY, start_index=start_idx)
        
        # Abort if HTTP 429 triggered
        if results is None:
            break
            
        # Break if no more results returned by Google Scholar
        if not results:
            log("No more results available from search.")
            break
            
        for paper in results:
            title = paper['title']
            
            if not title:
                continue
            
            # 1. Open Access Check
            pdf_url = paper['openAccessPdf']
            if not pdf_url:
                log(f"SKIP [No PDF]: {title[:50]}...")
                continue
                
            # 2. Keyword Filter Check
            if not check_keywords(paper['title'], paper['abstract']):
                log(f"SKIP [Keyword Mismatch]: {title[:50]}...")
                continue
                
            # 3. DOI & Duplicate Detection
            doi = get_doi_from_crossref(title)
            paper['DOI'] = doi
            if doi and doi in existing_dois:
                log(f"SKIP [Duplicate DOI]: {title[:50]}...")
                continue
                
            # 4. Download PDF
            safe_name = re.sub(r"[^\w\-]", "_", title[:50]) + ".pdf"
            save_path = os.path.join(PDF_DIR, safe_name)
            
            log(f"DOWNLOADING PDF: {title[:60]}...")
            success = download_pdf(pdf_url, save_path)
            
            if success:
                log(f"  -> SUCCESS! Saved as {safe_name}")
                if doi: existing_dois.add(doi)
                downloaded_papers.append(paper)
                
                # Immediately update CSV to prevent loss if script crashes/blocks
                df_temp = pd.DataFrame([paper])
                df_temp.to_csv(METADATA_FILE, mode='a', header=not os.path.exists(METADATA_FILE), index=False)
            
            # Polite Request Delay between file downloads
            time.sleep(1.5)
            
        papers_processed += 10
        page += 1
        
        # Polite Request Delay between Scholar pagination clicks (CRITICAL)
        log("Sleeping 3 seconds before next search page...")
        time.sleep(3.0)
        
    log("==================================================")
    log(f"Job Complete. Successfully downloaded {len(downloaded_papers)} new OA papers.")
    log(f"Metadata recorded at: {METADATA_FILE}")
    log("==================================================")

if __name__ == "__main__":
    main()
