import os
import json
import re
import csv
import fitz  # PyMuPDF

BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
INCLUDED_DIR = os.path.join(BASE_DIR, "Included")
ANALYSIS_JSON = os.path.join(BASE_DIR, "page_analysis_results.json")
OUTPUT_CSV = os.path.join(BASE_DIR, "extracted_data.csv")

# Standard columns
COLUMNS = [
    "File", "SSA", "PV", "Vmicro", "Smicro", "PS",
    "C", "N", "O", "C/O", "IDIG",
    "Scan_rate", "Potential_window", "Current_density",
    "Electrolyte", "Capacitance"
]

def extract_features_from_text(text):
    features = {col: "" for col in COLUMNS if col != "File"}
    
    # Text cleaning
    text = text.replace("−", "-").replace("·", ".")
    
    # 1. SSA (m2/g) -> looking for values typically 500-3500
    ssa_m = re.search(r"(?i)(?:BET\s+surface\s+area|SSA|S_{?BET}?|specific\s+surface\s+area)[^\d]*(\d{3,4}(?:\.\d+)?)", text)
    if ssa_m: features["SSA"] = ssa_m.group(1)
        
    # 2. PV (cm3/g) -> looking for values 0.1 - 4.0
    pv_m = re.search(r"(?i)(?:pore volume|V_{?total}?|V_{?t}?|total pore volume)[^\d]*(\d\.\d{1,3})", text)
    if pv_m: features["PV"] = pv_m.group(1)
        
    # 3. Vmicro (cm3/g)
    vmicro_m = re.search(r"(?i)(?:V_{?micro}?|micropore volume)[^\d]*(\d\.\d{1,3})", text)
    if vmicro_m: features["Vmicro"] = vmicro_m.group(1)
        
    # 4. Smicro (m2/g)
    smicro_m = re.search(r"(?i)(?:S_{?micro}?|micropore (?:surface )?area)[^\d]*(\d{2,4}(?:\.\d+)?)", text)
    if smicro_m: features["Smicro"] = smicro_m.group(1)
        
    # 5. PS (nm) -> pore size
    ps_m = re.search(r"(?i)(?:pore size|average pore diameter)[^\d]*(\d+(?:\.\d{1,2})?)\s*nm", text)
    if ps_m: features["PS"] = ps_m.group(1)

    # 6-8. C, N, O (at.%)
    c_m = re.search(r"(?i)(?:C|Carbon)\s*(?:content)?\s*(?:of|is|:|: )?\s*(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", text)
    if c_m: features["C"] = c_m.group(1)
        
    n_m = re.search(r"(?i)(?:N|Nitrogen)\s*(?:content)?\s*(?:of|is|:|: )?\s*(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", text)
    if n_m: features["N"] = n_m.group(1)
        
    o_m = re.search(r"(?i)(?:O|Oxygen)\s*(?:content)?\s*(?:of|is|:|: )?\s*(\d{1,2}(?:\.\d+)?)\s*(?:at\.?%|%)", text)
    if o_m: features["O"] = o_m.group(1)
        
    # 10. ID/IG
    idig_m = re.search(r"(?i)(?:I_{?D}?/I_{?G}?|ID/IG|I_{?D}?\/I_{?G}?)[^\d]*(\d\.\d{1,2})", text)
    if idig_m: features["IDIG"] = idig_m.group(1)
        
    # 11. Scan rate (mV/s)
    scan_m = re.search(r"(?i)(\d{1,4})\s*mV\s*/\s*s", text)
    if scan_m: features["Scan_rate"] = scan_m.group(1)

    # 12. Potential window (V)
    pot_m = re.search(r"(?i)potential window.*?(\d\.\d{1,2})\s*V", text)
    if pot_m: features["Potential_window"] = pot_m.group(1)

    # 14. Electrolyte
    elec_m = re.search(r"(?i)(\d{1,2}\s*M\s*(?:KOH|H2SO4|Na2SO4|Li2SO4|hydrochloric acid|potassium hydroxide))", text)
    if elec_m: features["Electrolyte"] = elec_m.group(1)
        
    # 9. C/O ratio
    if features["C"] and features["O"]:
        try:
            features["C/O"] = f"{(float(features['C']) / float(features['O'])):.2f}"
        except:
            pass
            
    # Parse Capacitances and Current Densities
    # Match sentences like: 350 F/g at 1 A/g or 250 F g-1 at 0.5 A g-1
    pairs = []
    # Broad pattern capturing Value1 F/g ... at ... Value2 A/g
    pair_matches = re.finditer(r"(\d{2,4}(?:\.\d+)?)\s*(?:F/?g|F\s*g-1).*?(?:at|@).*?(\d+(?:\.\d+)?)\s*(?:A/?g|A\s*g-1|mA/cm2)", text, re.IGNORECASE)
    
    for match in pair_matches:
        cap_val = match.group(1)
        cd_val = match.group(2)
        pairs.append({"Capacitance": cap_val, "Current_density": cd_val})
        
    if not pairs:
        # Fallback to isolated values
        cap_match = re.search(r"(?i)(\d{2,4}(?:\.\d+)?)\s*(?:F/?g|F\s*g-1)", text)
        cd_match = re.search(r"(?i)(?:at|@)\s*(\d+(?:\.\d+)?)\s*(?:A/?g|A\s*g-1)", text)
        if cap_match:
            features["Capacitance"] = cap_match.group(1)
        if cd_match:
            features["Current_density"] = cd_match.group(1)
        return [features]
    else:
        results = []
        for pair in pairs:
            # Create a separate row for each pair to meet requirement: "Each current density condition = separate row"
            row = features.copy()
            row["Capacitance"] = pair["Capacitance"]
            row["Current_density"] = pair["Current_density"]
            results.append(row)
        return results

def process_pdfs():
    with open(ANALYSIS_JSON, 'r', encoding='utf-8') as f:
        analysis_data = json.load(f)
        
    all_rows = []
    
    for item in analysis_data:
        filename = item["file"]
        pdf_path = os.path.join(INCLUDED_DIR, filename)
        
        if not os.path.exists(pdf_path):
            continue
            
        text_content = ""
        
        # Combine text from tables_pages, plots_pages, and text_pages to form a corpus for extraction
        pages_to_check = set(item.get("tables_pages", []) + item.get("plots_pages", []) + item.get("text_pages", []))
        
        try:
            with fitz.open(pdf_path) as doc:
                for page_num in pages_to_check:
                    # PyMuPDF is 0-indexed, pages in json are 1-indexed
                    if 0 <= page_num - 1 < len(doc):
                        page = doc[page_num - 1]
                        
                        # Extract raw text
                        text_content += page.get_text() + "\n"
                        
                        # Try to extract tables and stringify them so regex can pick them up
                        try:
                            tables = page.find_tables()
                            for table in tables:
                                for row in table.extract():
                                    row_str = " ".join([str(c) if c else "" for c in row])
                                    text_content += row_str + "\n"
                        except:
                            pass
                            
        except Exception as e:
            print(f"Error reading {filename}: {e}")
            continue
            
        # Parse the aggregated text for this document
        if text_content:
            extracted_rows = extract_features_from_text(text_content)
            for r in extracted_rows:
                r["File"] = filename
                
            # Filter rows to only keep ones that have at least some data (e.g. Capacitance or SSA)
            # If no capacitance is found, we can still include it but it's less useful. The user asked for all the features.
            for r in extracted_rows:
                if any(r[k] for k in COLUMNS if k not in ["File"]):
                    all_rows.append(r)
                
    # Save to CSV
    with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        for row in all_rows:
            writer.writerow(row)
            
    print(f"Data extraction complete. Extracted {len(all_rows)} rows to {OUTPUT_CSV}")

if __name__ == "__main__":
    process_pdfs()
