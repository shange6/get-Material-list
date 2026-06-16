import os
import sys

# Add 'new' directory to python path
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

import ezdxf
from ezdxf.addons import odafc
from cad_extractor import extract_drawing_data
import cad_analyzer

# Setup ODA File Converter path
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

files = [
    r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.14-4_3.dwg",
    r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.14-4_1.dwg",
    r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.3-5.dwg"
]

for filepath in files:
    filename = os.path.basename(filepath)
    print("=" * 80)
    print(f"ANALYZING FILE: {filename}")
    print("=" * 80)
    
    if not os.path.exists(filepath):
        print(f"Error: file not found at {filepath}")
        continue
        
    try:
        data = extract_drawing_data(filepath)
        
        print("\n--- Basic Info ---")
        print(f"Part Name: {data.part_name}")
        print(f"Material and Spec: {data.material_and_spec}")
        
        print("\n--- Raw Texts (top 30) ---")
        for i, (raw, clean) in enumerate(data.raw_texts[:30]):
            print(f"  [{i}] Raw: {repr(raw)} | Clean: {repr(clean)}")
            
        print("\n--- Insert Attributes ---")
        for i, (block, tag, raw, clean) in enumerate(data.insert_attributes):
            print(f"  [{i}] Block: {block} | Tag: {tag} | Raw: {repr(raw)} | Clean: {repr(clean)}")
            
        print("\n--- Dimension Data ---")
        for i, (meas, clean_text, dimtype, dp2, dp3, angle) in enumerate(data.dimension_data):
            print(f"  [{i}] Meas: {meas} | Text: {repr(clean_text)} | Dimtype: {dimtype}")
            
        print("\n--- Analyzer Calculations ---")
        initial_thickness = cad_analyzer.extract_thickness(data)
        print(f"initial_thickness (from text/attributes): {initial_thickness}")
        
        part_type = cad_analyzer.get_material_type(data, initial_thickness)
        print(f"part_type (material_type): {part_type}")
        
        length = cad_analyzer.get_length(data, initial_thickness)
        width = cad_analyzer.get_width(data, initial_thickness)
        print(f"length: {length}, width: {width}")
        
        model = cad_analyzer.get_specification(data, part_type, length, initial_thickness)
        print(f"specification model: {model}")
        
        thickness = cad_analyzer.get_thickness(data, part_type, model)
        print(f"final thickness: {thickness}")
        
        shapes = cad_analyzer.get_shape_count(data)
        print(f"shapes count: {shapes}")
        
    except Exception as e:
        print(f"Failed to process: {e}")
        import traceback
        traceback.print_exc()

print("=" * 80)
