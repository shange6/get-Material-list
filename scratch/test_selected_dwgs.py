import os
import sys
import re

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")

import ezdxf
from ezdxf.addons import odafc
from cad_extractor import extract_drawing_data
import cad_analyzer

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

files = [
    "WGWF36DH.3.12-1.dwg",
    "WGWF36DH.3.13.1-2.dwg",
    "WGWF36DH.3.13.1-4.dwg"
]

target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"

for fname in files:
    path = os.path.join(target_dir, fname)
    if not os.path.exists(path):
        print(f"File not found: {path}")
        continue
    print("=" * 80)
    print(f"Analyzing {fname}...")
    data = extract_drawing_data(path)
    print(f"Part Name: {data.part_name}")
    print(f"Profile Type: {cad_analyzer.get_profile_type(data)}")
    
    # Run dimensions analysis
    thickness = cad_analyzer.extract_thickness(data)
    part_type = cad_analyzer.classify_part_type(data, thickness)
    length, width, shapes_count, fallback_thickness = cad_analyzer.analyze_dimensions(data, thickness)
    print(f"Length: {length}, Width: {width}, Shapes count: {shapes_count}, Fallback thickness: {fallback_thickness}")
    
    # Run the get_profile_specification
    spec_str = cad_analyzer.get_profile_specification(data, length, thickness)
    print(f"Resulting Spec Str: {spec_str}")
    
    # Debug: print out components from get_shape_count_and_min_area_shape
    shapes_count, min_comp, active_components = cad_analyzer.get_shape_count_and_min_area_shape(data.geom_entities)
    print(f"Found {len(active_components)} active components:")
    for idx, comp in enumerate(active_components):
        bbox = comp['bbox']
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        area = w * h
        closed = cad_analyzer._check_component_closed(comp['entities'])
        dims = cad_analyzer.get_dimensions_on_component(data, comp, tol=30.0)
        dims_tol_15 = cad_analyzer.get_dimensions_on_component(data, comp, tol=15.0)
        
        print(f"  Component {idx}: bbox={bbox}, w={w:.2f}, h={h:.2f}, area={area:.2f}, closed={closed}")
        print(f"    Dimensions (tol=30): {dims}")
        print(f"    Dimensions (tol=15): {dims_tol_15}")
        
    if min_comp:
        print(f"Min component chosen: bbox={min_comp['bbox']}")
    else:
        print("No min component chosen")
