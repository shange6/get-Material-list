import pandas as pd
import os

cad_excel = r"c:\Users\panzheng\Desktop\check_cad\cad_info_result.xlsx"
spec_excel = r"c:\Users\panzheng\Desktop\check_cad\spec_info_result.xlsx"

print("=" * 80)
print("CHECKING EXCEL OUTPUTS")
print("=" * 80)

if os.path.exists(cad_excel):
    print(f"\n--- {os.path.basename(cad_excel)} ---")
    df_cad = pd.read_excel(cad_excel)
    print("Columns:", list(df_cad.columns))
    
    # Filter rows containing WGWF36DH.3.14-4
    rows = df_cad[df_cad["图纸文件名"].astype(str).str.contains("WGWF36DH.3.14-4")]
    if not rows.empty:
        print(rows.to_string())
    else:
        print("No matching rows found.")
else:
    print(f"Error: {cad_excel} not found.")

if os.path.exists(spec_excel):
    print(f"\n--- {os.path.basename(spec_excel)} ---")
    df_spec = pd.read_excel(spec_excel)
    print("Columns:", list(df_spec.columns))
    
    # Filter rows containing WGWF36DH.3.14-4
    rows = df_spec[df_spec["物料编码"].astype(str).str.contains("WGWF36DH.3.14-4|3.14-4")]
    if not rows.empty:
        print(rows.to_string())
    else:
        print("No matching rows found.")
else:
    print(f"Error: {spec_excel} not found.")

print("=" * 80)
