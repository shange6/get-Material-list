import sys
import os

# Ensure imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "new"))

import cad_info

if __name__ == "__main__":
    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    output_excel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_excel_output.xlsx")
    
    print("Testing Excel export with 2 files limit...")
    cad_info.save_result_to_excel(target_dir, output_excel, limit=2)
    print("Excel export complete!")
    
    if os.path.exists(output_excel):
        print(f"Verified: Excel file created at {output_excel}")
    else:
        print("Error: Excel file was not created.")
