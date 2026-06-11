import sys
import os
import json

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

import get_t_l_w
from new import check_cad_info as check_dwg_info

def run_comparison():
    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    
    dwg_files = sorted([
        os.path.join(target_dir, f) for f in os.listdir(target_dir)
        if f.lower().endswith(".dwg")
    ])[:15]
    
    print("Running original get_t_l_w...")
    old_rows = {}
    for filepath in dwg_files:
        row = next(get_t_l_w.process_dwgs_generator(target_dir, filter_name=os.path.basename(filepath)))
        old_rows[row[1]] = row

    print("\nRunning refactored check_dwg_info...")
    new_rows = {}
    for filepath in dwg_files:
        row = next(check_dwg_info.process_dwgs_generator(target_dir, filter_name=os.path.basename(filepath)))
        new_rows[row[1]] = row

    print("\nComparing results...")
    diff_count = 0
    common_thicknesses = {1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 30, 32, 35, 40, 45, 50, 60}
    
    for filename in sorted(old_rows.keys()):
        old_row = old_rows[filename]
        new_row = new_rows.get(filename)
        if not new_row:
            print(f"[-] File {filename} missing in new outputs!")
            diff_count += 1
            continue
            
        # Check if they match. If not, analyze why.
        if old_row != new_row:
            # Let's inspect the differences
            print(f"\n[*] Diff for {filename}:")
            print(f"  Old row: {old_row}")
            print(f"  New row: {new_row}")
            
            # Check if it was because of decimal or non-standard calculated thickness
            old_thick_str = old_row[5]
            new_thick_str = new_row[5]
            old_remark = old_row[10]
            new_remark = new_row[10]
            
            # If the thickness was not specified in the drawing, the old code might have extracted a non-standard thickness
            is_expected = False
            if old_remark == "计算厚度":
                try:
                    val = float(old_thick_str)
                    is_int = val.is_integer()
                    val_int = int(val) if is_int else 0
                    # If it's a decimal or not in common thicknesses, new code should set it to '未标明' and status '正常'
                    if (not is_int) or (val_int not in common_thicknesses):
                        if new_thick_str == "未标明" and new_remark == "正常":
                            print(f"  [Expected Diff]: Non-standard/decimal calculated thickness {old_thick_str} was correctly cleared to '未标明' in new version.")
                            is_expected = True
                except ValueError:
                    pass
            
            if not is_expected:
                print("  [Unexpected Diff] Please check logic details!")
                diff_count += 1
        else:
            # Match
            pass

    print(f"\nVerification finished. Unexpected diffs count: {diff_count}")
    if diff_count == 0:
        print("[SUCCESS] All differences are fully expected per the new thickness filtering rules!")
    else:
        print("[FAILED] Found unexpected differences.")

if __name__ == "__main__":
    run_comparison()
