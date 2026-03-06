import pandas as pd
import numpy as np

def run_diagnostics():
    df = pd.read_csv('reconstructed_dataset.csv')
    
    print("=======================================")
    print("STEP 1 - TARGET VARIABLE ANALYSIS")
    print("=======================================")
    cap = df['Capacitance'].dropna()
    print(f"Minimum: {cap.min()}")
    print(f"Maximum: {cap.max()}")
    print(f"Mean: {cap.mean():.2f}")
    print(f"Standard deviation: {cap.std():.2f}")
    print(f"Skewness: {cap.skew():.2f}")
    print(f"Extreme values (>1200 F/g): {(cap > 1200).sum()}")
    
    print("\n=======================================")
    print("STEP 2 - CURRENT DENSITY ANALYSIS")
    print("=======================================")
    cd = df['Current_density'].dropna()
    if not cd.empty:
        print(f"Minimum: {cd.min()}")
        print(f"Maximum: {cd.max()}")
        print(f"Median: {cd.median()}")
        print(f"Range: {cd.max() - cd.min()}")
    else:
        print("No Current_density values found.")
        
    print("\n=======================================")
    print("STEP 3 - MISSING VALUE ANALYSIS")
    print("=======================================")
    features = ['SSA', 'PV', 'PS', 'Vmicro', 'Smicro', 'C', 'N', 'O', 'C/O', 'ID/IG', 'Scan_rate', 'Potential_window', 'Current_density', 'Electrolyte']
    missing_data = []
    for f in features:
        if f in df.columns:
            missing_count = df[f].isna().sum()
            missing_pct = (missing_count / len(df)) * 100
            missing_data.append((f, missing_count, missing_pct))
    
    for f, cnt, pct in sorted(missing_data, key=lambda x: x[2], reverse=True):
        print(f"{f}: {cnt} missing ({pct:.1f}%)")
        
    print("\n=======================================")
    print("STEP 4 - CORRELATION ANALYSIS (Spearman)")
    print("=======================================")
    numeric_df = df.select_dtypes(include=[np.number])
    correlations = numeric_df.corr(method='spearman')['Capacitance'].drop('Capacitance', errors='ignore')
    for feat, corr in correlations.sort_values(key=abs, ascending=False).items():
        if feat in features:
            print(f"{feat}: {corr:.3f}")
            
    print("\n=======================================")
    print("STEP 5 - HETEROGENEITY CHECK")
    print("=======================================")
    if 'Electrolyte' in df.columns:
        print("Electrolytes:")
        print(df['Electrolyte'].value_counts())
    
    if 'Potential_window' in df.columns:
        pw = df['Potential_window'].dropna()
        if not pw.empty:
            print(f"Potential Window Mean: {pw.mean():.2f}, Std: {pw.std():.2f}, Min: {pw.min()}, Max: {pw.max()}")

if __name__ == "__main__":
    run_diagnostics()
