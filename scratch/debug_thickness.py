import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "new"))

import cad_extractor
import cad_analyzer

def inspect_file(filename):
    filepath = os.path.join(r"C:\Users\panzheng\Desktop\check_cad\1", filename)
    if not os.path.exists(filepath):
        print(f"File not found: {filepath}")
        return
        
    print(f"\n==================================================")
    print(f"File: {filename}")
    print(f"==================================================")
    data = cad_extractor.extract_drawing_data(filepath)
    print(f"part_name: {repr(data.part_name)}")
    print(f"material_and_spec: {repr(data.material_and_spec)}")
    
    print("\n--- raw_texts ---")
    for i, (raw, clean) in enumerate(data.raw_texts):
        print(f"  [{i}] Raw: {repr(raw)} | Clean: {repr(clean)}")
            
    print("\n--- insert_attributes ---")
    for i, (block, tag, raw, clean) in enumerate(data.insert_attributes):
        print(f"  [{i}] Block: {block} | Tag: {tag} | Raw: {repr(raw)} | Clean: {repr(clean)}")

    print("\n--- dimension_data with points ---")
    for i, (meas, clean_text, dimtype, dp2, dp3, angle) in enumerate(data.dimension_data):
        print(f"  [{i}] Text: {repr(clean_text)} | dp2: {dp2} | dp3: {dp3}")

    print("\n--- Merged components & check_component_closed ---")
    # Simulate the merging logic
    entities = data.geom_entities
    components = []
    for ent in entities:
        ebbox = ent["bbox"]
        merged = False
        for comp in components:
            cx1, cy1, cx2, cy2 = comp['bbox']
            overlap = not (ebbox[2] < cx1 or ebbox[0] > cx2) and \
                      not (ebbox[3] < cy1 or ebbox[1] > cy2)
            if overlap:
                comp['entities'].append(ent)
                comp['bbox'] = (min(cx1, ebbox[0]), min(cy1, ebbox[1]),
                                max(cx2, ebbox[2]), max(cy2, ebbox[3]))
                merged = True
                break
        if not merged:
            components.append({'entities': [ent], 'bbox': ebbox})
    
    # Merge connected components
    merged = True
    while merged:
        merged = False
        i = 0
        while i < len(components):
            j = i + 1
            while j < len(components):
                if cad_analyzer._are_components_connected(components[i], components[j], tol=1.0):
                    components[i]['entities'].extend(components[j]['entities'])
                    ix1, iy1, ix2, iy2 = components[i]['bbox']
                    jx1, jy1, jx2, jy2 = components[j]['bbox']
                    components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1),
                                             max(ix2, jx2), max(iy2, jy2))
                    components.pop(j)
                    merged = True
                else:
                    j += 1
            i += 1
            
    for i, comp in enumerate(components):
        closed = cad_analyzer._check_component_closed(comp['entities'])
        x1, y1, x2, y2 = comp['bbox']
        area = (x2 - x1) * (y2 - y1)
        print(f"  Component [{i}] BBox: {comp['bbox']} | Closed: {closed} | Area: {area:.1f}")
        # Manually compute associated dimensions for different tolerances
        for tol in (15.0, 30.0, 50.0, 100.0):
            dims_tol = []
            cx1, cy1, cx2, cy2 = x1 - tol, y1 - tol, x2 + tol, y2 + tol
            for meas, clean_text, dimtype, dp2, dp3, angle in data.dimension_data:
                in_comp = (cx1 <= dp2[0] <= cx2 and cy1 <= dp2[1] <= cy2) or \
                          (cx1 <= dp3[0] <= cx2 and cy1 <= dp3[1] <= cy2)
                if in_comp:
                    dims_tol.append(clean_text)
            print(f"    Tol={tol}: {dims_tol}")

if __name__ == "__main__":
    import ezdxf
    ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")
    
    inspect_file("WGWF36DH.3.3-5.dwg")
