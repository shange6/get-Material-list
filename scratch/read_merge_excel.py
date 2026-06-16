import pandas as pd
import openpyxl
import os

excel_path = r"c:\Users\panzheng\Desktop\check_cad\merge_info_result_new.xlsx"
if os.path.exists(excel_path):
    print("=" * 80)
    print("CHECKING RED-COLORED MISMATCHED CELLS")
    print("=" * 80)
    
    wb = openpyxl.load_workbook(excel_path)
    ws = wb.active
    
    found_any = False
    for r in range(2, ws.max_row + 1):
        row_highlights = []
        for c in range(1, 20):
            cell = ws.cell(row=r, column=c)
            # openpyxl returns color RGB value, red is FFFF0000 (with alpha) or FF0000
            if cell.font and cell.font.color and cell.font.color.rgb in ("FFFF0000", "00FF0000", "FF0000"):
                col_name = ws.cell(row=1, column=c).value
                row_highlights.append(f"Col {c} ({col_name}): {repr(cell.value)}")
        if row_highlights:
            code_val = ws.cell(row=r, column=1).value
            print(f"Row {r} (Code: {code_val}) highlights:")
            for h in row_highlights:
                print(f"  {h}")
            found_any = True
            
    if not found_any:
        print("No red highlighted cells found.")
    print("=" * 80)
else:
    print(f"Error: {excel_path} not found.")
