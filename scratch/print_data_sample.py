# print_data_sample.py
import sys
import os

# Ensure local imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "new"))

import cad_extractor
from ezdxf.addons import odafc

# Configure ODAFileConverter
import ezdxf
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def print_sample(filepath):
    print(f"\n==================================================")
    print(f"File: {os.path.basename(filepath)}")
    print(f"==================================================")
    data = cad_extractor.extract_drawing_data(filepath)
    print(f"part_name: {data.part_name}")
    print(f"filename: {data.filename}")
    print(f"flattened_texts (count={len(data.flattened_texts)}):")
    for idx, text in enumerate(data.flattened_texts):
        print(f"  [{idx}] {text}")

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    if not odafc.is_installed():
        print("Error: ODAFileConverter not configured.")
        sys.exit(1)
        
    cad_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    files = ["WGWF36DH.3.1-1.dwg", "WGWF36DH.3.1-3.dwg", "WGWF36DH.3.1-13.dwg"]
    for f in files:
        path = os.path.join(cad_dir, f)
        if os.path.exists(path):
            print_sample(path)
