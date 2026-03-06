#!/usr/bin/env python3
"""
=============================================================================
 Biomass Supercapacitor — Federated Academic API Downloader
=============================================================================
 
 Aggregates search results across 6 major academic search engines:
 1. Google Scholar (HTML Scraping - Fragile to IP Blocks)
 2. arXiv (API)
 3. DOAJ - Directory of Open Access Journals (API)
 4. CrossRef (API)
 5. CORE API (API)
 6. PubMed Central / Europe PMC (API)
 
 This script applies the user's strict keyword logic locally and saves the
 open-access PDFs into the PDFs directory, logging metadata into a CSV.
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

# Broad query passed to the engines
SEARCH_QUERY = "biomass carbon supercapacitor capacitance"

os.makedirs(PDF_DIR, exist_ok=True)

# ---------------------------------------------------------
# LOGGING SETUP
# ---------------------------------------------------------
logging.basicConfig(filename=LOG_FILE, level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
console = logging.StreamHandler()
console.setLevel(logging.INFO)
logging.getLogger("").addHandler(console)

def log(msg, level="info"):
    if level == "info": logging.info(msg)
    elif level == "error": logging.error(msg)
    elif level == "warning": logging.warning(msg)

# ---------------------------------------------------------
# FILTERING LOGIC
# ---------------------------------------------------------
def check_keywords(title, abstract):
    text = f"{title or ''} {abstract or ''}".lower()
    has_carbon = bool(re.search(r'\b(biomass|biochar|activated carbon)\b', text))
    has_supercap = bool(re.search(r'\b(supercapacitor|edlc)\b', text))
    has_capacitance = bool(re.search(r'\b(capacitance)\b', text))
    return has_carbon and has_supercap and has_capacitance

# ---------------------------------------------------------
# DOWNLOADER LOGIC
# ---------------------------------------------------------
def download_pdf(pdf_url, save_path):
    # Only try to download if it explicitly looks like a PDF or a resolving endpoint
    if not pdf_url or "paywall" in pdf_url.lower(): return False
    
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) width/1920 height/1080"}
    for attempt in range(2):
        try:
            r = requests.get(pdf_url, headers=headers, stream=True, timeout=15, allow_redirects=True)
            if r.status_code != 200: return False
            content_type = r.headers.get('Content-Type', '').lower()
            if 'text/html' in content_type: return False
                
            with open(save_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    f.write(chunk)
                    
            if os.path.exists(save_path) and os.path.getsize(save_path) > 1000:
                with open(save_path, 'rb') as f:
                    if f.read(4) != b'%PDF':
                        os.remove(save_path)
                        return False
                return True
            else:
                if os.path.exists(save_path): os.remove(save_path)
                return False
        except requests.exceptions.RequestException:
            time.sleep(1)
    return False

def save_paper(paper, existing_dois, downloaded_papers):
    title = paper['title']
    if not title: return False
    pdf_url = paper['openAccessPdf']
    if not pdf_url: return False
    if not check_keywords(title, paper.get('abstract', '')): return False
        
    doi = paper.get('DOI', '')
    if doi and doi in existing_dois: return False
        
    safe_name = re.sub(r"[^\w\-]", "_", title[:60]) + ".pdf"
    save_path = os.path.join(PDF_DIR, safe_name)
    
    log(f"[{paper['Source Engine']}] Found candidate: {title[:50]}...")
    if download_pdf(pdf_url, save_path):
        log(f"  -> SUCCESS! Saved as {safe_name}")
        if doi: existing_dois.add(doi)
        
        paper_save = paper.copy()
        paper_save.pop('abstract', None) 
        downloaded_papers.append(paper_save)
        
        df_temp = pd.DataFrame([paper_save])
        if not os.path.exists(METADATA_FILE):
            df_temp.to_csv(METADATA_FILE, index=False)
        else:
            df_temp.to_csv(METADATA_FILE, mode='a', header=False, index=False)
        return True
    return False

# ---------------------------------------------------------
# API SEARCH ENGINES - IMPLEMENTATIONS
# ---------------------------------------------------------

def run_arxiv(query, limit=500):
    log("\n--- Starting arXiv API Pass ---")
    url = f"http://export.arxiv.org/api/query?search_query=all:{urllib.parse.quote(query)}&start=0&max_results={limit}"
    
    try:
        r = requests.get(url, timeout=20)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, 'xml')
        results = []
        for entry in soup.find_all('entry'):
            pdf_link = ""
            for link in entry.find_all('link'):
                if link.get('title') == 'pdf':
                    pdf_link = link.get('href')
                    break
            
            # ArXiv abstracts are explicitly provided
            results.append({
                "title": entry.title.text.strip() if entry.title else "",
                "authors": ", ".join(author.find('name').text for author in entry.find_all('author')),
                "year": entry.published.text[:4] if entry.published else "",
                "journal": "arXiv",
                "abstract": entry.summary.text.strip() if entry.summary else "",
                "DOI": "", # Arxiv doesn't natively supply DOI in atom feed reliably
                "openAccessPdf": pdf_link,
                "Source Engine": "arXiv"
            })
        return results
    except Exception as e:
        log(f"arXiv API error: {e}", "warning")
        return []

def run_semantic_scholar(query, limit=500):
    log("\n--- Starting Semantic Scholar API Pass ---")
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    all_results = []
    headers = {"User-Agent": "BiomassResearchBot/1.0 (academic)"}
    
    try:
        for offset in range(0, limit, 100):
            params = {
                "query": query, "limit": 100, "offset": offset,
                "fields": "title,year,authors,externalIds,openAccessPdf,journal,abstract"
            }
            response = requests.get(url, params=params, headers=headers, timeout=20)
            if response.status_code == 429: # Rate limited
                log("Semantic Scholar API Rate Limit Hit... Skipping...", "warning")
                break
                
            response.raise_for_status()
            data = response.json()
            items = data.get("data", [])
            if not items: break
            
            for item in items:
                pdf_url = (item.get("openAccessPdf") or {}).get("url", "")
                doi = (item.get("externalIds") or {}).get("DOI", "")
                journal = (item.get("journal") or {}).get("name", "")
                authors = ", ".join(a["name"] for a in (item.get("authors") or []))
                
                all_results.append({
                    "title": item.get("title", ""),
                    "authors": authors,
                    "year": item.get("year", ""),
                    "journal": journal,
                    "abstract": item.get("abstract", ""),
                    "DOI": doi,
                    "openAccessPdf": pdf_url,
                    "Source Engine": "Semantic Scholar"
                })
            time.sleep(1.5)
    except Exception as e:
        log(f"Semantic Scholar search error: {e}", "warning")
    return all_results

def run_europepmc(query, limit=500):
    log("\n--- Starting PubMed Central (Europe PMC) API Pass ---")
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    params = {"query": query, "format": "json", "pageSize": limit, "cursorMark": "*", "resultType": "core"}
    headers = {"User-Agent": "BiomassResearchBot/1.0 (academic)"}
    
    all_results = []
    try:
        while len(all_results) < limit:
            response = requests.get(url, params=params, headers=headers, timeout=20)
            response.raise_for_status()
            data = response.json()
            items = data.get("resultList", {}).get("result", [])
            for item in items:
                if item.get("isOpenAccess", "N") != "Y": continue
                pmcid = item.get("pmcid", "")
                pdf_url = f"https://europepmc.org/articles/{pmcid}?pdf=render" if pmcid else ""
                
                all_results.append({
                    "title": item.get("title", ""),
                    "authors": item.get("authorString", ""),
                    "year": item.get("pubYear", ""),
                    "journal": item.get("journalTitle", ""),
                    "abstract": item.get("abstractText", ""),
                    "DOI": item.get("doi", ""),
                    "openAccessPdf": pdf_url,
                    "Source Engine": "PubMed Central / Europe PMC"
                })
                
            next_cursor = data.get("nextCursorMark", "")
            if not items or params["cursorMark"] == next_cursor: break
            params["cursorMark"] = next_cursor
            time.sleep(1)
            
    except Exception as e:
        log(f"Europe PMC search error: {e}", "warning")
    return all_results

def run_crossref(query, limit=500):
    log("\n--- Starting CrossRef API Pass ---")
    url = "https://api.crossref.org/works"
    params = {"query": query, "rows": limit, "select": "DOI,title,author,link,abstract,published"}
    all_results = []
    
    try:
        r = requests.get(url, params=params, timeout=20)
        r.raise_for_status()
        items = r.json().get("message", {}).get("items", [])
        for item in items:
            pdf_url = ""
            for link in item.get('link', []):
                if link.get('content-type') == 'application/pdf':
                    pdf_url = link.get('URL', '')
                    break
            
            title = item.get("title", [""])[0]
            authors = ", ".join(f"{a.get('given','')} {a.get('family','')}" for a in item.get("author", []))
            
            pub = item.get("published", {}).get("date-parts", [[""]])
            year = pub[0][0] if pub and pub[0] else ""
            
            all_results.append({
                "title": title,
                "authors": authors,
                "year": year,
                "journal": "CrossRef",
                "abstract": item.get("abstract", ""),
                "DOI": item.get("DOI", ""),
                "openAccessPdf": pdf_url, # Usually missing unless explicitly OA in metadata
                "Source Engine": "CrossRef"
            })
    except Exception as e:
        log(f"CrossRef API error: {e}", "warning")
    return all_results

def run_core(query, limit=500):
    log("\n--- Starting CORE API Pass ---")
    url = "https://api.core.ac.uk/v3/search/works"
    params = {"q": query, "limit": 100} # Max CORE chunk limit
    all_results = []
    
    try:
        for offset in range(0, limit, 100):
            params["offset"] = offset
            r = requests.get(url, params=params, timeout=20)
            if r.status_code == 401 or r.status_code == 429:
                log("CORE API key required or Rate Limited. Skipping CORE.", "warning")
                break
            r.raise_for_status()
            
            data = r.json().get("results", [])
            if not data: break
            
            for item in data:
                pdf_url = item.get("downloadUrl")
                if not pdf_url: continue
                doi = next((i["identifier"] for i in (item.get("identifiers") or []) if i.get("identifier", "").startswith("10.")), "")
                
                all_results.append({
                    "title": item.get("title", ""),
                    "authors": ", ".join(a.get("name", "") for a in item.get("authors", [])),
                    "year": item.get("yearPublished", ""),
                    "journal": item.get("publisher", ""),
                    "abstract": item.get("abstract", ""),
                    "DOI": doi,
                    "openAccessPdf": pdf_url,
                    "Source Engine": "CORE"
                })
            time.sleep(1)
    except Exception as e:
        log(f"CORE API error: {e}", "warning")
    return all_results

def run_doaj(query, limit=500):
    log("\n--- Starting DOAJ API Pass ---")
    url = "https://doaj.org/api/search/articles"
    # DOAJ query structure sometimes needs specialized syntax, standard phrase query here
    all_results = []
    try:
        for page in range(1, (limit // 100) + 2):
            r = requests.get(url, params={"search_query": query, "pageSize": 100, "page": page}, timeout=20)
            r.raise_for_status()
            data = r.json().get("results", [])
            if not data: break
            
            for item in data:
                bib = item.get("bibjson", {})
                link = next((l.get("url") for l in bib.get("link", []) if l.get("type") == "fulltext"), "")
                # DOAJ provides the landing page, not the PDF directly natively. 
                # This will often cause download_pdf to fail due to HTML checking, but we include the endpoint per instructions.
                
                all_results.append({
                    "title": bib.get("title", ""),
                    "authors": ", ".join(a.get("name", "") for a in bib.get("author", [])),
                    "year": bib.get("year", ""),
                    "journal": bib.get("journal", {}).get("title", ""),
                    "abstract": bib.get("abstract", ""),
                    "DOI": next((i.get("id") for i in bib.get("identifier", []) if i.get("type") == "doi"), ""),
                    "openAccessPdf": link,
                    "Source Engine": "DOAJ"
                })
            time.sleep(1)
    except Exception as e:
         log(f"DOAJ API error: {e}", "warning")
    return all_results

def run_google_scholar_scraper(query, limit=200):
    log("\n--- Starting Google Scholar HTML Scraper Pass ---")
    # Scholar severely limits without proxies. This implements the 10-page run.
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) width/1920 height/1080"}
    all_results = []
    
    for page in range(0, limit, 10):
        url = f"https://scholar.google.com/scholar?q={urllib.parse.quote(query)}&start={page}"
        try:
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code == 429:
                log("Google Scholar Blocked IP (HTTP 429). Terminating Scholar scrape.", "warning")
                break
            r.raise_for_status()
            soup = BeautifulSoup(r.text, 'html.parser')
            
            blocks = soup.select('.gs_ri')
            if not blocks: break
                
            for item in blocks:
                title_elem = item.select_one('.gs_rt a') or item.select_one('.gs_rt')
                title = title_elem.text.replace("[HTML]", "").replace("[PDF]", "").strip() if title_elem else ""
                
                pdf_link = ""
                pdf_div = item.parent.select_one('.gs_or_ggsm a')
                if pdf_div and pdf_div.get('href', '').endswith('.pdf'):
                    pdf_link = pdf_div.get('href')
                
                # We skip missing PDFs aggressively on Scholar to avoid getting blocked tracking HTML pages
                if not pdf_link: continue 
                    
                abstract = getattr(item.select_one('.gs_rs'), 'text', '')
                
                all_results.append({
                    "title": title,
                    "authors": "", "year": "", "journal": "Google Scholar",
                    "abstract": abstract,
                    "DOI": "", # CrossRef lookup was extremely slow on Scholar so omitted in federated
                    "openAccessPdf": pdf_link,
                    "Source Engine": "Google Scholar"  
                })
            log("Sleeping 3 seconds before next Scholar pagination click...")
            time.sleep(3)
        except Exception as e:
            log(f"Google Scholar error: {e}", "warning")
            break
            
    return all_results

# ---------------------------------------------------------
# ORCHESTRATOR
# ---------------------------------------------------------
def main():
    log("==================================================")
    log("   Federated Academic API Paper Downloader        ")
    log("==================================================")
    log(f"Query: {SEARCH_QUERY}")
    
    existing_dois = set()
    if os.path.exists(METADATA_FILE):
        try:
            df_existing = pd.read_csv(METADATA_FILE)
            if 'DOI' in df_existing.columns:
                existing_dois = set(df_existing['DOI'].dropna().astype(str))
                log(f"Loaded {len(existing_dois)} DOIs from memory.")
        except Exception:
            pass
            
    downloaded_papers = []
    
    # Run the federated search
    try:
        # ARXIV
        for paper in run_arxiv(SEARCH_QUERY, 1000): save_paper(paper, existing_dois, downloaded_papers)
            
        # SEMANTIC SCHOLAR
        for paper in run_semantic_scholar(SEARCH_QUERY, 1000): save_paper(paper, existing_dois, downloaded_papers)
            
        # EUROPE PMC (PUBMED CENTRAL)
        for paper in run_europepmc(SEARCH_QUERY, 1000): save_paper(paper, existing_dois, downloaded_papers)
            
        # DOAJ
        for paper in run_doaj(SEARCH_QUERY, 1000): save_paper(paper, existing_dois, downloaded_papers)
            
        # CROSSREF
        for paper in run_crossref(SEARCH_QUERY, 500): save_paper(paper, existing_dois, downloaded_papers)
            
        # CORE 
        for paper in run_core(SEARCH_QUERY, 500): save_paper(paper, existing_dois, downloaded_papers)
            
        # GOOGLE SCHOLAR
        for paper in run_google_scholar_scraper(SEARCH_QUERY, 100): save_paper(paper, existing_dois, downloaded_papers)
            
    except KeyboardInterrupt:
        log("\nFederated extraction manually terminated by User.")
        
    log("==================================================")
    log(f"Job Complete. Successfully downloaded {len(downloaded_papers)} new OA papers.")
    log(f"Metadata recorded at: {METADATA_FILE}")
    log("==================================================")

if __name__ == "__main__":
    main()
