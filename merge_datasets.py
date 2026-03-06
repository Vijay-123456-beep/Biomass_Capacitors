import os
import pandas as pd
import numpy as np

BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
TABLE_CSV = os.path.join(BASE_DIR, "extracted_data.csv")
PLOT_CSV = os.path.join(BASE_DIR, "plot_extracted_data.csv")
TEXT_CSV = os.path.join(BASE_DIR, "text_extracted_data.csv")
OUTPUT_MASTER = os.path.join(BASE_DIR, "Biomass_Supercapacitor_Master_Dataset.csv")
OUTPUT_LOG = os.path.join(BASE_DIR, "removal_log.csv")

COLUMNS = [
    "SSA", "PV", "Vmicro", "Smicro", "PS",
    "C", "N", "O", "C/O", "IDIG",
    "Scan_rate", "Potential_window", "Current_density",
    "Electrolyte", "Capacitance", "source_file"
]

def map_electrolyte(val):
    if pd.isna(val):
        return val
    val_str = str(val).upper().strip()
    val_str = val_str.replace("MOL", "M").replace(" ", "")
    if "MKOH" in val_str:
        num = val_str.split("M")[0]
        return f"{num}M KOH"
    if "MH2SO4" in val_str:
        num = val_str.split("M")[0]
        return f"{num}M H2SO4"
    if "MNA2SO4" in val_str:
        num = val_str.split("M")[0]
        return f"{num}M Na2SO4"
    return str(val)

def process_datasets():
    # 1. Load data
    dfs = []
    
    # Rename "File" to "source_file" in table data if needed
    if os.path.exists(TABLE_CSV):
        df_table = pd.read_csv(TABLE_CSV)
        if "File" in df_table.columns:
            df_table.rename(columns={"File": "source_file"}, inplace=True)
        dfs.append(df_table)
        
    if os.path.exists(PLOT_CSV):
        df_plot = pd.read_csv(PLOT_CSV)
        dfs.append(df_plot)
        
    if os.path.exists(TEXT_CSV):
        df_text = pd.read_csv(TEXT_CSV)
        dfs.append(df_text)
        
    if not dfs:
        print("No input datasets found.")
        return
        
    master_df = pd.concat(dfs, ignore_index=True)
    
    # Ensure all required columns exist
    for col in COLUMNS:
        if col not in master_df.columns:
            master_df[col] = np.nan
            
    master_df = master_df[COLUMNS]
    initial_rows = len(master_df)
    
    # Track removals
    removal_log = []
    
    # Convert numerical columns
    numeric_cols = ["SSA", "PV", "Vmicro", "Smicro", "PS", "C", "N", "O", "C/O", "IDIG", "Scan_rate", "Potential_window", "Current_density", "Capacitance"]
    for col in numeric_cols:
        master_df[col] = pd.to_numeric(master_df[col], errors='coerce')
        
    # Standardize Electrolyte
    master_df['Electrolyte'] = master_df['Electrolyte'].apply(map_electrolyte)
    
    # Missing C/O calc
    mask_calc_co = master_df['C/O'].isna() & master_df['C'].notna() & master_df['O'].notna() & (master_df['O'] > 0)
    master_df.loc[mask_calc_co, 'C/O'] = master_df.loc[mask_calc_co, 'C'] / master_df.loc[mask_calc_co, 'O']
    
    # VALIDATION
    valid_mask = pd.Series(True, index=master_df.index)
    
    # Rule 1: Capacitance is missing
    missing_cap = master_df['Capacitance'].isna()
    for idx, row in master_df[missing_cap].iterrows():
        removal_log.append({"RowIndex": idx, "File": row['source_file'], "Reason": "Missing Capacitance"})
    valid_mask &= ~missing_cap
    
    # Rule 2: Current_density AND Scan_rate both missing
    missing_both = master_df['Current_density'].isna() & master_df['Scan_rate'].isna()
    for idx, row in master_df[missing_both & valid_mask].iterrows():
        removal_log.append({"RowIndex": idx, "File": row['source_file'], "Reason": "Missing both Current_density and Scan_rate"})
    valid_mask &= ~missing_both
    
    # Rule 3: Capacitance > 1500
    high_cap = master_df['Capacitance'] > 1500
    for idx, row in master_df[high_cap & valid_mask].iterrows():
        removal_log.append({"RowIndex": idx, "File": row['source_file'], "Reason": f"Capacitance > 1500 ({row['Capacitance']})"})
    valid_mask &= ~high_cap
    
    # Rule 4: SSA > 5000
    high_ssa = master_df['SSA'] > 5000
    for idx, row in master_df[high_ssa & valid_mask].iterrows():
        removal_log.append({"RowIndex": idx, "File": row['source_file'], "Reason": f"SSA > 5000 ({row['SSA']})"})
    valid_mask &= ~high_ssa
    
    # Rule 5: Negative numeric values
    neg_mask = pd.Series(False, index=master_df.index)
    for col in numeric_cols:
        neg_mask |= (master_df[col] < 0)
    for idx, row in master_df[neg_mask & valid_mask].iterrows():
        removal_log.append({"RowIndex": idx, "File": row['source_file'], "Reason": "Negative numerical value found"})
    valid_mask &= ~neg_mask
    
    filtered_df = master_df[valid_mask].copy()
    
    # DEDUPLICATION
    # We want to identify duplicates based on ['source_file', 'Current_density', 'Scan_rate', 'Capacitance']
    # If duplicates exist, keep the one with the fewest NaNs.
    
    filtered_df['non_null_count'] = filtered_df.notna().sum(axis=1)
    
    # Fill NAs in subset columns temporarily with -1 to safely group them
    subset_cols = ['source_file', 'Current_density', 'Scan_rate', 'Capacitance']
    temp_subset = filtered_df[subset_cols].fillna(-1)
    
    # Sort by non_null_count descending so drop_duplicates keeps the first (most complete)
    filtered_df_sorted = filtered_df.assign(
        temp_Current_density=temp_subset['Current_density'],
        temp_Scan_rate=temp_subset['Scan_rate'],
        temp_Capacitance=temp_subset['Capacitance']
    ).sort_values(by=['non_null_count'], ascending=False)
    
    deduped_df = filtered_df_sorted.drop_duplicates(
        subset=['source_file', 'temp_Current_density', 'temp_Scan_rate', 'temp_Capacitance'],
        keep='first'
    )
    
    # Cleanup temp columns
    deduped_df = deduped_df.drop(columns=['non_null_count', 'temp_Current_density', 'temp_Scan_rate', 'temp_Capacitance'])
    
    duplicates_removed = len(filtered_df) - len(deduped_df)
    final_rows = len(deduped_df)
    
    # Save datasets
    deduped_df.to_csv(OUTPUT_MASTER, index=False)
    pd.DataFrame(removal_log).to_csv(OUTPUT_LOG, index=False)
    
    # Summary Statistics
    missing_pct = (deduped_df.isna().sum() / len(deduped_df)) * 100
    
    print("\n" + "="*50)
    print("MASTER DATASET CONSTRUCTED")
    print("="*50)
    print(f"Total rows before merge: {initial_rows}")
    print(f"Rows removed by validation rules: {initial_rows - len(filtered_df)}")
    print(f"Duplicate rows removed: {duplicates_removed}")
    print(f"Total rows after cleaning (Final): {final_rows}")
    print("\nMissing Values Percentage:")
    print(missing_pct.round(2).to_string())
    print("="*50)
    print(f"Master dataset saved to: {OUTPUT_MASTER}")
    print(f"Removal log saved to: {OUTPUT_LOG}")

if __name__ == "__main__":
    process_datasets()
