import sys
import os
import json

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

import spec_info

dwg_file = r"C:\Users\panzheng\Desktop\check_cad\明细表.dwg"
data = spec_info.extract_drawing_data_and_structure(dwg_file)
standard_list = spec_info.get_standard_list(data)

print("=" * 80)
print("TRACING SPEC INFO FOR 3.14-4")
print("=" * 80)

for item in standard_list:
    code = item.get("code", "")
    if "3.14-4" in code:
        print(f"\nItem Code: {code}")
        print(f"  Raw Item: {item}")
        print(f"  get_material_name: {repr(spec_info.get_material_name(item))}")
        print(f"  true_material in item: {repr(item.get('true_material'))}")

print("\n--- After merge ---")
dedup_list = spec_info.step6_merge_items_by_code(standard_list)
for item in dedup_list:
    code = item.get("code", "")
    if "3.14-4" in code:
        print(f"\nMerged Item Code: {code}")
        print(f"  Merged Item: {item}")

print("=" * 80)
