import os
import json
import re
from pathlib import Path
try:
    import fitz  # PyMuPDF
except ImportError:
    print("PyMuPDF (fitz) is not installed. Please install it using: pip install pymupdf")
    exit(1)

# Paths
BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
INPUT_DIR = os.path.join(BASE_DIR, "PDFs")
OUTPUT_DIR = os.path.join(BASE_DIR, "2_Screening_Results")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "screening_results.json")

# Keyword Sets (Adding \b for exact matches where helpful, using lower case for flexibility)
MUST_HAVE = [
    r"supercapacitor", r"edlc", r"electrochemical capacitor",
    r"double-layer capacitor", r"electric double layer",
    r"electric double-layer"
]

MATERIAL_KEYWORDS = [
    r"biomass", r"biochar", r"activated carbon",
    r"biomass-derived", r"bio-waste", r"agricultural waste",
    r"lignocellulosic", r"plant-based carbon"
]

PERFORMANCE_KEYWORDS = [
    r"capacitance", r"specific capacitance", r"gravimetric capacitance",
    r"f/g", r"f\s+g-1", r"f\s+g−1", r"f\s*·\s*g−1", r"f\s*g-1",
    r"energy density", r"power density", r"cycling stability"
]

CHARACTERIZATION = [
    r"\bssa\b", r"specific surface area", r"\bbet\b",
    r"pore volume", r"pore size", r"micropore", r"mesopore"
]

ELECTROCHEMICAL_CONDITIONS = [
    r"current density", r"a/g", r"a\s+g-1", r"a\s+g−1", r"a\s*·\s*g−1",
    r"scan rate", r"mv/s", r"mv\s+s-1", r"mv\s+s−1", r"mv\s*·\s*s−1",
    r"potential window", r"\bv\b"
]

EXCLUSION_KEYWORDS = [
    r"battery", r"lithium-ion", r"sodium-ion", r"li-ion", r"na-ion"
]

REVIEW_KEYWORDS = [
    r"\breview\b", r"overview", r"perspective", r"\bprogress\b", r"recent advances"
]

# Using a generic regex for matching things like "150 F/g", "250.5 F g-1", "300 F g−1"
NUMERIC_CAPACITANCE_PATTERN = r"\d+\.?\d*\s*(?:F/g|F\s+g-1|F\s+g−1|F\s*·\s*g−1)"

def get_matches(text, pattern_list):
    """Return a list of matched keywords from the pattern_list."""
    hits = set()
    for pattern in pattern_list:
        # re.IGNORECASE already passed in main search block, but we apply it here
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for _ in matches:
            hits.add(pattern.replace(r"\b", ""))
    return list(hits)

def extract_text_from_pdf(pdf_path):
    """Extract all text from a PDF file using PyMuPDF."""
    text = ""
    try:
        with fitz.open(pdf_path) as doc:
            for page in doc:
                text += page.get_text() + "\n"
    except Exception as e:
        print(f"Error reading {pdf_path}: {e}")
        return None
    return text

def screen_paper(pdf_path):
    filename = os.path.basename(pdf_path)
    text = extract_text_from_pdf(pdf_path)
    
    if text is None:
         return {
            "file": filename,
            "include": False,
            "keyword_hits": {
                "must_have": [], "material": [], "performance": [],
                "characterization": [], "electrochemical": []
            },
            "data_evidence": "none",
            "paper_type": "unknown",
            "reason": "Failed to extract text from PDF."
        }
    
    # 1. Gather all keyword hits
    hits_must = get_matches(text, MUST_HAVE)
    hits_mat = get_matches(text, MATERIAL_KEYWORDS)
    hits_perf = get_matches(text, PERFORMANCE_KEYWORDS)
    hits_char = get_matches(text, CHARACTERIZATION)
    hits_elec = get_matches(text, ELECTROCHEMICAL_CONDITIONS)
    
    keyword_hits = {
        "must_have": hits_must,
        "material": hits_mat,
        "performance": hits_perf,
        "characterization": hits_char,
        "electrochemical": hits_elec
    }
    
    # 2. Check Exclusions & Document Type
    is_review_hit = get_matches(text, REVIEW_KEYWORDS)
    is_battery_hit = get_matches(text, EXCLUSION_KEYWORDS)
    
    # Check for direct numeric capacitance evidence (e.g. 150 F/g)
    has_numeric_cap = bool(re.search(NUMERIC_CAPACITANCE_PATTERN, text, re.IGNORECASE))
    
    # Simple heuristic to classify paper type
    text_lower = text.lower()
    is_simulation = "simulation" in text_lower or "density functional theory" in text_lower or "dft" in get_matches(text, [r"\bdft\b"])
    
    paper_type = "experimental"
    if is_review_hit and not has_numeric_cap and len(is_review_hit) >= 2:
        paper_type = "review"
    elif is_simulation and not has_numeric_cap:
        paper_type = "simulation"
        
    data_evidence = "text_or_table_with_numbers" if has_numeric_cap else "none"
    
    # 3. Apply Screening Logic combining inclusion and exclusion criteria
    include = True
    reasons = []
    
    if not hits_must:
        include = False
        reasons.append("Missing MUST_HAVE keywords.")
    if not hits_mat:
        include = False
        reasons.append("Missing MATERIAL keywords.")
    if not hits_perf:
        include = False
        reasons.append("Missing PERFORMANCE keywords.")
    if not hits_char:
        include = False
        reasons.append("Missing CHARACTERIZATION keywords.")
    if not hits_elec:
        include = False
        reasons.append("Missing ELECTROCHEMICAL_CONDITIONS keywords.")
        
    if paper_type == "review":
        include = False
        reasons.append("Identified as a review article without numeric capacitance extraction.")
    elif paper_type == "simulation":
        include = False
        reasons.append("Identified as pure simulation without numeric experimental capacitance.")
        
    # Analyze if it's primarily a battery paper
    if is_battery_hit:
        battery_count = sum(text_lower.count(k.replace(r"\b", "")) for k in EXCLUSION_KEYWORDS)
        supercap_count = sum(text_lower.count(k.replace(r"\b", "")) for k in MUST_HAVE)
        if battery_count > supercap_count:
            include = False
            reasons.append("Focus seems to be on batteries (mentions battery more than supercapacitor).")
            
    # Check if there's no actual numeric values
    if include and not has_numeric_cap:
        # Sometimes tables are images and can't be parsed, or the units are weird. We'll be strict as requested:
        # "No numeric capacitance values" -> Exclude if ANY of the following
        include = False
        reasons.append("No explicit numeric capacitance values detected in text (e.g., '150 F/g').")
        
    final_reason = "All criteria met." if include else " | ".join(reasons)
    
    if include:
        data_evidence = "numeric values found"

    return {
        "file": filename,
        "include": include,
        "keyword_hits": keyword_hits,
        "data_evidence": data_evidence,
        "paper_type": paper_type,
        "reason": final_reason
    }

def main():
    if not os.path.exists(INPUT_DIR):
        print(f"Directory not found: {INPUT_DIR}")
        return
        
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    pdf_files = [f for f in os.listdir(INPUT_DIR) if f.lower().endswith('.pdf')]
    print(f"Found {len(pdf_files)} PDF files. Starting screening...")
    
    results = []
    included_count = 0
    
    for i, pdf_file in enumerate(pdf_files, 1):
        pdf_path = os.path.join(INPUT_DIR, pdf_file)
        print(f"Processing [{i}/{len(pdf_files)}]: {pdf_file}")
        
        result = screen_paper(pdf_path)
        results.append(result)
        
        if result["include"]:
            included_count += 1
            print(f"  -> INCLUDED: {result['file']}")
            
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=4)
        
    print("\n--- Screening Complete ---")
    print(f"Total Processed: {len(pdf_files)}")
    print(f"Total Included: {included_count}")
    print(f"Total Excluded: {len(pdf_files) - included_count}")
    print(f"Results saved to: {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
