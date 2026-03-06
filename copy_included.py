import json
import os
import shutil

base_dir = r"c:\Users\vijay\OneDrive\Desktop\Biomass_Capacitors"
json_file = os.path.join(base_dir, "2_Screening_Results", "screening_results.json")
source_dir = os.path.join(base_dir, "PDFs")
target_dir = os.path.join(base_dir, "Included")

if not os.path.exists(target_dir):
    os.makedirs(target_dir)

with open(json_file, 'r', encoding='utf-8') as f:
    results = json.load(f)

included_files = [item['file'] for item in results if item.get('include') is True]

copied_count = 0
for filename in included_files:
    src_path = os.path.join(source_dir, filename)
    dst_path = os.path.join(target_dir, filename)
    if os.path.exists(src_path):
        shutil.copy2(src_path, dst_path)
        copied_count += 1
    else:
        print(f"Warning: File not found {src_path}")

print(f"Total papers marked 'include=true': {len(included_files)}")
print(f"Total papers successfully copied: {copied_count}")
print("\nList of included files:")
for f in included_files:
    print(f" - {f}")
