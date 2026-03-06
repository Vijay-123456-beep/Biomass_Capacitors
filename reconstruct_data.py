#!/usr/bin/env python3
"""
=============================================================================
 Biomass Supercapacitor — Data Reconstruction and Validation
=============================================================================
 
 Reconstructs missing values in the master dataset using ONLY strict
 physical and stoichiometric formulas. Flags invalid and extreme values
 without automatically deleting rows.
=============================================================================
"""

import pandas as pd
import numpy as np
import os

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------
BASE_DIR = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
INPUT_FILE = os.path.join(BASE_DIR, "Biomass_Supercapacitor_Master_Dataset.csv")
OUTPUT_FILE = os.path.join(BASE_DIR, "reconstructed_dataset.csv")

def main():
    print("==================================================")
    print("   Data Reconstruction and Validation System      ")
    print("==================================================")
    
    if not os.path.exists(INPUT_FILE):
        print(f"[ERROR] Input file not found: {INPUT_FILE}")
        return
        
    df = pd.read_csv(INPUT_FILE)
    print(f"Loaded {len(df)} rows from {INPUT_FILE}\n")
    
    # Track reconstructions
    features_to_track = ['SSA', 'PV', 'PS', 'Vmicro', 'Smicro', 'C', 'C/O']
    for f in features_to_track:
        df[f'{f}_reconstructed_flag'] = False
    df['formula_used'] = ""
    
    reconstruct_counts = {f: 0 for f in features_to_track}
    
    # ---------------------------------------------------------
    # RECONSTRUCTION LOGIC
    # ---------------------------------------------------------
    for idx, row in df.iterrows():
        formulas = []
        
        # 1. SSA = (4000 * PV) / PS
        if pd.isna(row.get('SSA')) and pd.notna(row.get('PV')) and pd.notna(row.get('PS')) and row['PS'] > 0:
            val = (4000.0 * float(row['PV'])) / float(row['PS'])
            df.at[idx, 'SSA'] = round(val, 2)
            df.at[idx, 'SSA_reconstructed_flag'] = True
            formulas.append("SSA=(4000*PV)/PS")
            reconstruct_counts['SSA'] += 1
            row['SSA'] = val # Update local row for downstream formulas
            
        # 2. PV = (SSA * PS) / 4000
        if pd.isna(row.get('PV')) and pd.notna(row.get('SSA')) and pd.notna(row.get('PS')):
            val = (float(row['SSA']) * float(row['PS'])) / 4000.0
            df.at[idx, 'PV'] = round(val, 4)
            df.at[idx, 'PV_reconstructed_flag'] = True
            formulas.append("PV=(SSA*PS)/4000")
            reconstruct_counts['PV'] += 1
            row['PV'] = val
            
        # 3. PS = (4000 * PV) / SSA
        if pd.isna(row.get('PS')) and pd.notna(row.get('SSA')) and pd.notna(row.get('PV')) and row['SSA'] > 0:
            val = (4000.0 * float(row['PV'])) / float(row['SSA'])
            df.at[idx, 'PS'] = round(val, 2)
            df.at[idx, 'PS_reconstructed_flag'] = True
            formulas.append("PS=(4000*PV)/SSA")
            reconstruct_counts['PS'] += 1
            row['PS'] = val
            
        # 4. Vmicro = PV * micropore_fraction
        if pd.isna(row.get('Vmicro')) and pd.notna(row.get('PV')) and 'micropore_fraction' in df.columns and pd.notna(row.get('micropore_fraction')):
            val = float(row['PV']) * float(row['micropore_fraction'])
            df.at[idx, 'Vmicro'] = round(val, 4)
            df.at[idx, 'Vmicro_reconstructed_flag'] = True
            formulas.append("Vmicro=PV*frac")
            reconstruct_counts['Vmicro'] += 1
            row['Vmicro'] = val
            
        # 5. Smicro = (4000 * Vmicro) / micropore_diameter
        if pd.isna(row.get('Smicro')) and pd.notna(row.get('Vmicro')) and 'micropore_diameter' in df.columns and pd.notna(row.get('micropore_diameter')) and row['micropore_diameter'] > 0:
            val = (4000.0 * float(row['Vmicro'])) / float(row['micropore_diameter'])
            df.at[idx, 'Smicro'] = round(val, 2)
            df.at[idx, 'Smicro_reconstructed_flag'] = True
            formulas.append("Smicro=(4000*Vmicro)/dmicro")
            reconstruct_counts['Smicro'] += 1
            row['Smicro'] = val
            
        # 6. C/O = C / O
        if pd.isna(row.get('C/O')) and pd.notna(row.get('C')) and pd.notna(row.get('O')) and row['O'] > 0:
            val = float(row['C']) / float(row['O'])
            df.at[idx, 'C/O'] = round(val, 3)
            df.at[idx, 'C/O_reconstructed_flag'] = True
            formulas.append("C/O=C/O")
            reconstruct_counts['C/O'] += 1
            row['C/O'] = val
            
        # 7. C = 100 - (N + O)
        if pd.isna(row.get('C')) and pd.notna(row.get('N')) and pd.notna(row.get('O')):
            # Assume no other elements if C, N, O are the only tracked ones
            val = 100.0 - (float(row['N']) + float(row['O']))
            if val > 0: # Only apply if it makes sense physically
                df.at[idx, 'C'] = round(val, 2)
                df.at[idx, 'C_reconstructed_flag'] = True
                formulas.append("C=100-(N+O)")
                reconstruct_counts['C'] += 1
                row['C'] = val
                
                # Check C/O again now that C is reconstructed
                if pd.isna(row.get('C/O')) and row['O'] > 0:
                    val_co = val / float(row['O'])
                    df.at[idx, 'C/O'] = round(val_co, 3)
                    df.at[idx, 'C/O_reconstructed_flag'] = True
                    formulas.append("C/O=C/O(sub)")
                    reconstruct_counts['C/O'] += 1
                
        if formulas:
            existing = df.at[idx, 'formula_used']
            if pd.isna(existing) or existing == "":
                df.at[idx, 'formula_used'] = "; ".join(formulas)
            else:
                df.at[idx, 'formula_used'] = str(existing) + "; " + "; ".join(formulas)
                
    # ---------------------------------------------------------
    # VALIDATION LOGIC
    # ---------------------------------------------------------
    df['invalid_physical_value_flag'] = False
    df['extreme_value_flag'] = False
    df['manual_review_reasons'] = ""
    
    numeric_cols = ['SSA', 'PV', 'Vmicro', 'Smicro', 'PS', 'C', 'N', 'O', 'C/O', 'Scan_rate', 'Potential_window', 'Current_density', 'Capacitance']
    
    invalid_count = 0
    extreme_count = 0
    
    for idx, row in df.iterrows():
        invalid_reasons = []
        extreme_reasons = []
        
        # 1. Any numeric value < 0
        for col in numeric_cols:
            if col in df.columns and pd.notna(row[col]):
                val = float(row[col])
                if val < 0 and col not in ['Potential_window']: # Note: Some potential windows can be negative locally e.g. -1 to 0V, but the range is positive. If the column represents the range, it must be >0. Assuming range here.
                     invalid_reasons.append(f"{col}<0")
                     
        if invalid_reasons:
            df.at[idx, 'invalid_physical_value_flag'] = True
            invalid_count += 1
            
        # 2. Extreme but possible values
        if pd.notna(row.get('SSA')) and float(row['SSA']) > 5000:
            extreme_reasons.append("SSA>5000")
        if pd.notna(row.get('PV')) and float(row['PV']) > 5:
            extreme_reasons.append("PV>5")
        if pd.notna(row.get('PS')) and float(row['PS']) > 50:
            extreme_reasons.append("PS>50")
        if pd.notna(row.get('Capacitance')) and float(row['Capacitance']) > 1500:
            extreme_reasons.append("Capacitance>1500")
            
        if extreme_reasons:
            df.at[idx, 'extreme_value_flag'] = True
            extreme_count += 1
            
        reasons = invalid_reasons + extreme_reasons
        if reasons:
            df.at[idx, 'manual_review_reasons'] = "; ".join(reasons)
            
    # ---------------------------------------------------------
    # OUTPUT AND SUMMARY
    # ---------------------------------------------------------
    df.to_csv(OUTPUT_FILE, index=False)
    
    print("\n--- Summary Report ---")
    print(f"Total Rows: {len(df)}")
    print("\n1. Reconstructions per feature:")
    for f in features_to_track:
        print(f"  - {f}: {reconstruct_counts[f]}")
        
    print("\n2. Remaining Missing Percentage per feature:")
    for f in features_to_track:
        if f in df.columns:
            missing = df[f].isna().sum()
            pct = (missing / len(df)) * 100
            print(f"  - {f}: {missing} rows ({pct:.1f}%)")
            
    print("\n3. Validation Flags:")
    print(f"  - Invalid physical value flags (e.g. < 0): {invalid_count}")
    print(f"  - Extreme but possible value flags: {extreme_count}")
    
    manual_review_df = df[(df['invalid_physical_value_flag'] == True) | (df['extreme_value_flag'] == True)]
    print(f"\n  - Total rows needing manual review: {len(manual_review_df)}")
    
    print(f"\nSaved reconstructed and validated dataset to: {OUTPUT_FILE}")
    print("==================================================")
    
if __name__ == "__main__":
    main()
