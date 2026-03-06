import os
import json
import re
import csv
import itertools
import fitz  # PyMuPDF

BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
INCLUDED_DIR = os.path.join(BASE_DIR, "Included")
ANALYSIS_JSON = os.path.join(BASE_DIR, "page_analysis_results.json")
OUTPUT_CSV = os.path.join(BASE_DIR, "plot_extracted_data.csv")
LOG_CSV = os.path.join(BASE_DIR, "extraction_log.csv")

# Standard columns as requested
COLUMNS = [
    "SSA", "PV", "Vmicro", "Smicro", "PS",
    "C", "N", "O", "C/O", "IDIG",
    "Scan_rate", "Potential_window", "Current_density",
    "Electrolyte", "Capacitance", "source_file"
]

def extract_plot_data_from_text_heuristic(text, filename, log_entries):
    """
    Since actual image-to-data plot digitization (like WebPlotDigitizer) requires 
    complex OCR + computer vision + axis mapping models which we don't have here,
    we will rely on the fact that numerical data from plots is often embedded as 
    vector text (SVG-like) inside the PDF. 
    
    We look for sequences of numbers that follow a decreasing trend (Capacitance vs Current Density)
    or just pairs of (X, Y) near an axis label.
    """
    rows = []
    
    # Text cleaning
    text = text.replace("−", "-").replace("·", ".")
    
    # 1. Grab contextual info if available in caption or near plot (Electrolyte, Potential Window)
    context = {}
    elec_m = re.search(r"(?i)(\d{1,2}\s*M\s*(?:KOH|H2SO4|Na2SO4|Li2SO4|hydrochloric acid|potassium hydroxide))", text)
    if elec_m: context["Electrolyte"] = elec_m.group(1)
        
    pot_m = re.search(r"(?i)potential window.*?(\d\.\d{1,2})\s*V", text)
    if pot_m: context["Potential_window"] = pot_m.group(1)
    
    # 2. Heuristically find standalone sequences of numbers that represent the axes ticks or data labels.
    # A common signature in PDF text for plots:
    # 0.5 1 2 5 10 20 (Current densities)
    # 350 320 280 210 150 100 (Capacitances)
    
    # Let's extract all numbers from the page string
    # We will look for explicit pairs mentioned in the text like "(x, y)" or "at X A/g it is Y F/g"
    # as well as sequences that look like plot points.
    
    # Explicit text mentions of specific points in captions or text:
    explicit_matches = re.finditer(r"(\d{2,4}(?:\.\d+)?)\s*(?:F/?g|F\s*g-1).*?(?:at|@).*?(\d+(?:\.\d+)?)\s*(?:A/?g|A\s*g-1|mA/cm2)", text, re.IGNORECASE)
    for m in explicit_matches:
        cap_val = float(m.group(1))
        cd_val = float(m.group(2))
        
        # QC
        if cap_val > 1500:
            log_entries.append([filename, "FLAG", f"Capacitance > 1500 F/g: {cap_val}"])
            continue
        if cd_val < 0:
            log_entries.append([filename, "DISCARD", f"Current density < 0: {cd_val}"])
            continue
            
        row = {col: "" for col in COLUMNS}
        row["source_file"] = filename
        row["Capacitance"] = cap_val
        row["Current_density"] = cd_val
        row["Electrolyte"] = context.get("Electrolyte", "")
        row["Potential_window"] = context.get("Potential_window", "")
        rows.append(row)
        
    # We also attempt to find sequences of numbers that might be Current Densities and Capacitances
    # Very crude heuristic: lines with just space-separated numbers.
    lines = text.split('\n')
    num_lists = []
    for line in lines:
        # Find lines that are mostly numbers
        nums = re.findall(r"\b\d+(?:\.\d+)?\b", line)
        if len(nums) >= 3 and len(nums) == len(line.split()):
            num_lists.append([float(x) for x in nums])
            
    # If we find a list that matches typical current densities (e.g. [0.5, 1, 2, 5, 10, 20])
    # and another that matches typical capacitance trends (e.g. descending [300, 250, 200, 150, 100, 50])
    # we can try to pair them.
    cd_candidates = []
    cap_candidates = []
    
    for lst in num_lists:
        if all(x <= 100 for x in lst) and len(lst) >= 3:
            # check if monotonic increasing
            if all(lst[i] <= lst[i+1] for i in range(len(lst)-1)):
                cd_candidates.append(lst)
        elif any(x > 50 for x in lst) and all(x <= 1500 for x in lst) and len(lst) >= 3:
            # check if monotonic decreasing (Capacitance drops with rate)
            if all(lst[i] >= lst[i+1] for i in range(len(lst)-1)):
                cap_candidates.append(lst)
                
    # Pair them up if lengths match
    if cd_candidates and cap_candidates:
        # Try to pair the best matching length
        for caps in cap_candidates:
            matched_cd = None
            for cds in cd_candidates:
                if len(cds) == len(caps):
                    matched_cd = cds
                    break
            
            if matched_cd:
                for cd, cap in zip(matched_cd, caps):
                    row = {col: "" for col in COLUMNS}
                    row["source_file"] = filename
                    row["Capacitance"] = cap
                    row["Current_density"] = cd
                    row["Electrolyte"] = context.get("Electrolyte", "")
                    row["Potential_window"] = context.get("Potential_window", "")
                    
                    # Avoid duplicates
                    if not any(r["Capacitance"] == cap and r["Current_density"] == cd for r in rows):
                        rows.append(row)
                        log_entries.append([filename, "INFO", f"Heuristically extracted curve point: CD={cd} A/g, Cap={cap} F/g"])
    
    return rows

def process_pdfs():
    with open(ANALYSIS_JSON, 'r', encoding='utf-8') as f:
        analysis_data = json.load(f)
        
    all_rows = []
    log_entries = [["File", "Severity", "Message"]]
    
    for item in analysis_data:
        filename = item["file"]
        pdf_path = os.path.join(INCLUDED_DIR, filename)
        
        if not os.path.exists(pdf_path):
            continue
            
        plots_pages = item.get("plots_pages", [])
        if not plots_pages:
            continue
            
        try:
            with fitz.open(pdf_path) as doc:
                for page_num in plots_pages:
                    if 0 <= page_num - 1 < len(doc):
                        page = doc[page_num - 1]
                        text = page.get_text()
                        
                        extracted_rows = extract_plot_data_from_text_heuristic(text, filename, log_entries)
                        all_rows.extend(extracted_rows)
                        
        except Exception as e:
            log_entries.append([filename, "ERROR", f"Failed to read PDF: {e}"])
            continue

    # De-duplicate rows across pages in the same file
    unique_rows = []
    seen = set()
    for r in all_rows:
        # Create a unique tuple
        key = (r["source_file"], r["Capacitance"], r["Current_density"])
        if key not in seen:
            seen.add(key)
            unique_rows.append(r)
            
    # Save to CSV
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in unique_rows:
            writer.writerow(row)
            
    with open(LOG_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(log_entries)
            
    print(f"Plot digitization complete. Extracted {len(unique_rows)} datapoints.")
    print(f"Data saved to: {OUTPUT_CSV}")
    print(f"Log saved to: {LOG_CSV}")

if __name__ == "__main__":
    process_pdfs()
