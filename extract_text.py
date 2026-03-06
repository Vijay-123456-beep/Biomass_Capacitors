import os
import json
import re
import csv
import fitz

BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
INCLUDED_DIR = os.path.join(BASE_DIR, "Included")
ANALYSIS_JSON = os.path.join(BASE_DIR, "page_analysis_results.json")
OUTPUT_CSV = os.path.join(BASE_DIR, "text_extracted_data.csv")
LOG_CSV = os.path.join(BASE_DIR, "text_extraction_log.csv")

COLUMNS = [
    "SSA", "PV", "Vmicro", "Smicro", "PS",
    "C", "N", "O", "C/O", "IDIG",
    "Scan_rate", "Potential_window", "Current_density",
    "Electrolyte", "Capacitance", "source_file"
]

def clean_text(text):
    text = text.replace("−", "-").replace("·", ".").replace("\n", " ")
    text = re.sub(r'\s+', ' ', text)
    return text

def extract_material_name(sentence):
    # Heuristically find a material code like AC-800, BC-KOH, NC-900, etc.
    match = re.search(r"(?:\b(?:for|of|the)\s+)?([A-Z]{1,4}(?:-[A-Za-z0-9]+)+)", sentence)
    if match:
        return match.group(1)
    return ""

def is_simulation(sentence):
    lower = sentence.lower()
    return "density functional theory" in lower or " dft " in lower or "simulation" in lower or "molecular dynamics" in lower

def extract_text_data(text, filename, log_entries):
    text = clean_text(text)
    
    # Split text into sentences
    sentences = re.split(r'(?<=\.)\s+', text)
    
    rows = []
    
    # Global properties for the paper/page
    page_features = {
        "SSA": "", "PV": "", "Vmicro": "", "Smicro": "", "PS": "",
        "C": "", "N": "", "O": "", "C/O": "", "IDIG": "",
        "Electrolyte": "", "Potential_window": ""
    }
    
    # First pass: find global material properties & conditions
    for sentence in sentences:
        if is_simulation(sentence):
            continue
            
        ssa_m = re.search(r"(?i)(?:BET\s+surface\s+area|surface\s+area).*?(\d{3,4}(?:\.\d+)?)\s*m2[ /]g", sentence)
        if ssa_m: 
            val = float(ssa_m.group(1))
            if val <= 5000:
                page_features["SSA"] = val
            else:
                log_entries.append([filename, "FLAG", f"SSA > 5000: {val}"])
                
        pv_m = re.search(r"(?i)(?:pore volume).*?(\d\.\d{1,3})\s*cm3[ /]g", sentence)
        if pv_m: page_features["PV"] = pv_m.group(1)
            
        vm_m = re.search(r"(?i)(?:micropore volume).*?(\d\.\d{1,3})\s*cm3[ /]g", sentence)
        if vm_m: page_features["Vmicro"] = vm_m.group(1)
            
        sm_m = re.search(r"(?i)(?:micropore area|micropore surface area).*?(\d{2,4}(?:\.\d+)?)\s*m2[ /]g", sentence)
        if sm_m: page_features["Smicro"] = sm_m.group(1)
            
        ps_m = re.search(r"(?i)(?:pore size|pore diameter).*?(\d+(?:\.\d{1,2})?)\s*nm", sentence)
        if ps_m: page_features["PS"] = ps_m.group(1)
            
        c_m = re.search(r"(?i)(?:C|Carbon)\s*(?:content)?.*?(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", sentence)
        if c_m: page_features["C"] = float(c_m.group(1))
            
        n_m = re.search(r"(?i)(?:N|Nitrogen)\s*(?:content)?.*?(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", sentence)
        if n_m: page_features["N"] = float(n_m.group(1))
            
        o_m = re.search(r"(?i)(?:O|Oxygen)\s*(?:content)?.*?(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", sentence)
        if o_m: page_features["O"] = float(o_m.group(1))
            
        idig_m = re.search(r"(?i)(?:ID/IG|I_{?D}?/I_{?G}?).*?(\d\.\d{1,2})", sentence)
        if idig_m: page_features["IDIG"] = idig_m.group(1)
            
        elec_m = re.search(r"(?i)(\d{1,2}\s*M\s*(?:KOH|H2SO4|Na2SO4|Li2SO4|hydrochloric acid|potassium hydroxide))", sentence)
        if elec_m: page_features["Electrolyte"] = elec_m.group(1)
            
        pot_m = re.search(r"(?i)potential window.*?(\d\.\d{1,2})\s*V", sentence)
        if pot_m: page_features["Potential_window"] = pot_m.group(1)

    # Calculate C/O
    if page_features["C"] and page_features["O"]:
        try:
            page_features["C/O"] = round(float(page_features["C"]) / float(page_features["O"]), 2)
        except:
            pass

    # Second pass: Extract capacitance performance and create rows
    for sentence in sentences:
        if is_simulation(sentence):
            continue
            
        # Pattern: XXX F/g at Y A/g
        cap_cd_matches = re.finditer(r"(\d{2,4}(?:\.\d+)?)\s*(?:F/?g|F\s*g-1).*?(?:at|@).*?(\d+(?:\.\d+)?)\s*(?:A/?g|A\s*g-1)", sentence, re.IGNORECASE)
        
        # Pattern: XXX F/g at Y mV/s
        cap_scan_matches = re.finditer(r"(\d{2,4}(?:\.\d+)?)\s*(?:F/?g|F\s*g-1).*?(?:at|@).*?(\d{1,4}(?:\.\d+)?)\s*(?:mV/?s|mV\s*s-1)", sentence, re.IGNORECASE)
        
        found_any = False
        
        for m in cap_cd_matches:
            cap_val = float(m.group(1))
            cd_val = float(m.group(2))
            
            if cap_val > 1500 or cap_val < 0 or cd_val < 0:
                log_entries.append([filename, "FLAG", f"Unrealistic values - Cap: {cap_val}, CD: {cd_val}"])
                continue
                
            material = extract_material_name(sentence)
            
            row = {col: page_features.get(col, "") for col in COLUMNS}
            row["Capacitance"] = cap_val
            row["Current_density"] = cd_val
            row["Scan_rate"] = ""
            row["source_file"] = filename
            
            rows.append(row)
            found_any = True
            
        for m in cap_scan_matches:
            cap_val = float(m.group(1))
            scan_val = float(m.group(2))
            
            if cap_val > 1500 or cap_val < 0 or scan_val < 0:
                log_entries.append([filename, "FLAG", f"Unrealistic values - Cap: {cap_val}, Scan: {scan_val}"])
                continue
                
            material = extract_material_name(sentence)
            
            row = {col: page_features.get(col, "") for col in COLUMNS}
            row["Capacitance"] = cap_val
            row["Current_density"] = ""
            row["Scan_rate"] = scan_val
            row["source_file"] = filename
            
            rows.append(row)
            found_any = True
            
    return rows

def main():
    with open(ANALYSIS_JSON, 'r', encoding='utf-8') as f:
        analysis_data = json.load(f)
        
    all_rows = []
    log_entries = [["File", "Severity", "Message"]]
    
    for item in analysis_data:
        filename = item["file"]
        pdf_path = os.path.join(INCLUDED_DIR, filename)
        
        if not os.path.exists(pdf_path):
            continue
            
        text_pages = item.get("text_pages", [])
        if not text_pages:
            continue
            
        try:
            with fitz.open(pdf_path) as doc:
                text_corpus = ""
                for page_num in text_pages:
                    if 0 <= page_num - 1 < len(doc):
                        page = doc[page_num - 1]
                        text_corpus += page.get_text() + " "
                
                if text_corpus:
                    extracted_rows = extract_text_data(text_corpus, filename, log_entries)
                    all_rows.extend(extracted_rows)
                    
        except Exception as e:
            log_entries.append([filename, "ERROR", f"Failed to read PDF: {e}"])
            continue

    # Deduplicate completely identical rows
    unique_rows = []
    seen = set()
    for r in all_rows:
        row_tuple = tuple(str(r[col]) for col in COLUMNS)
        if row_tuple not in seen:
            seen.add(row_tuple)
            unique_rows.append(r)

    # Save CSV
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(unique_rows)
        
    with open(LOG_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(log_entries)
        
    print(f"Text mining complete. Extracted {len(unique_rows)} datapoints.")
    print(f"Data saved to {OUTPUT_CSV}")
    print(f"Log saved to {LOG_CSV}")

if __name__ == "__main__":
    main()
