import os
import json
import re
try:
    import fitz  # PyMuPDF
except ImportError:
    print("PyMuPDF is required. Please install it.")
    exit(1)

TARGET_KEYWORDS = [
    r"capacitance",
    r"f/g", r"f\s+g-1", r"f\s+g\u22121", r"f\s*\u00b7\s*g\u22121",
    r"a/g", r"a\s+g-1", r"a\s+g\u22121", r"a\s*\u00b7\s*g\u22121",
    r"current\s+density",
    r"\bbet\b",
    r"surface\s+area"
]

# Regex to detect Tables/Figures mentions in text (case-insensitive)
TABLE_PATTERN = r"(?i)\btable\s+\d+"
FIGURE_PATTERN = r"(?i)\bfig(?:ure|\.)?\s+\d+"

def analyze_pdf(pdf_path):
    filename = os.path.basename(pdf_path)
    tables_pages = set()
    plots_pages = set()
    text_pages = set()
    
    try:
        with fitz.open(pdf_path) as doc:
            for page_num in range(len(doc)):
                page = doc[page_num]
                actual_page = page_num + 1  # 1-indexed for human readability
                text = page.get_text()
                
                # Check for target keywords on this page
                has_keywords = False
                for kw in TARGET_KEYWORDS:
                    if re.search(kw, text, re.IGNORECASE):
                        has_keywords = True
                        break
                
                if has_keywords:
                    text_pages.add(actual_page)
                    
                    # 1. Detect Tables
                    has_table = False
                    if hasattr(page, "find_tables"):
                        try:
                            tables = page.find_tables()
                            if tables and len(tables.tables) > 0:
                                has_table = True
                        except Exception:
                            pass
                    
                    if not has_table and re.search(TABLE_PATTERN, text):
                        has_table = True
                        
                    if has_table:
                        tables_pages.add(actual_page)
                        
                    # 2. Detect Plots/Figures
                    has_figure = False
                    # Check if there are images on the page
                    try:
                        images = page.get_images(full=True)
                        if len(images) > 0 and re.search(FIGURE_PATTERN, text):
                            has_figure = True
                    except Exception:
                        pass
                        
                    if not has_figure and re.search(FIGURE_PATTERN, text):
                        has_figure = True
                        
                    if has_figure:
                        plots_pages.add(actual_page)
                        
    except Exception as e:
        print(f"Error reading {pdf_path}: {e}")
        
    return {
        "file": filename,
        "tables_pages": sorted(list(tables_pages)),
        "plots_pages": sorted(list(plots_pages)),
        "text_pages": sorted(list(text_pages))
    }

def main():
    base_dir = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
    input_dir = os.path.join(base_dir, "Included")
    output_file = os.path.join(base_dir, "page_analysis_results.json")
    
    if not os.path.exists(input_dir):
        print(f"Input directory not found: {input_dir}")
        return
        
    pdf_files = [f for f in os.listdir(input_dir) if f.lower().endswith('.pdf')]
    print(f"Analyzing {len(pdf_files)} PDFs in {input_dir}")
    
    results = []
    for i, pdf_file in enumerate(pdf_files, 1):
        pdf_path = os.path.join(input_dir, pdf_file)
        print(f"[{i}/{len(pdf_files)}] Analyzing {pdf_file}...")
        results.append(analyze_pdf(pdf_path))
        
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=4)
        
    print(f"\nAnalysis complete. Results saved to {output_file}")

if __name__ == "__main__":
    main()
