import os
import sys
import ezdxf
from ezdxf.addons import odafc

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")
import cad_extractor
import cad_analyzer

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def debug_file(filepath):
    print(f"\n=========================================")
    print(f"DEBUGGING FILE: {os.path.basename(filepath)}")
    data = cad_extractor.extract_drawing_data(filepath)
    entities = data.geom_entities
    print(f"Total geom entities: {len(entities)}")
    
    # 1. Let's see the components before nesting
    # Copy steps 1 and 2 of get_shape_count_and_min_area_shape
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
            
    print(f"Components after overlap grouping: {len(components)}")
    for idx, c in enumerate(components):
        w = c['bbox'][2] - c['bbox'][0]
        h = c['bbox'][3] - c['bbox'][1]
        print(f"  Comp {idx}: bbox={c['bbox']}, size={w:.1f}x{h:.1f}, area={w*h:.1f}, entities={len(c['entities'])}")

    # 2. Connection merge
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
            
    print(f"Components after connectivity merging: {len(components)}")
    for idx, c in enumerate(components):
        w = c['bbox'][2] - c['bbox'][0]
        h = c['bbox'][3] - c['bbox'][1]
        print(f"  Comp {idx}: bbox={c['bbox']}, size={w:.1f}x{h:.1f}, area={w*h:.1f}, entities={len(c['entities'])}")

    # 3. Nesting merge
    components.sort(key=lambda c: (c['bbox'][2] - c['bbox'][0]) * (c['bbox'][3] - c['bbox'][1]), reverse=True)
    merged_components = []
    nested_count = 0
    for comp in components:
        cx1, cy1, cx2, cy2 = comp['bbox']
        placed = False
        for m_comp in merged_components:
            mx1, my1, mx2, my2 = m_comp['bbox']
            comp_in_m = (mx1 <= cx1 and cx2 <= mx2 and my1 <= cy1 and cy2 <= my2)
            if comp_in_m:
                m_comp['entities'].extend(comp['entities'])
                placed = True
                nested_count += 1
                break
        if not placed:
            merged_components.append(comp)
            
    print(f"Nested count during nesting merge: {nested_count}")
    print(f"Components after nesting: {len(merged_components)}")
    for idx, c in enumerate(merged_components):
        w = c['bbox'][2] - c['bbox'][0]
        h = c['bbox'][3] - c['bbox'][1]
        print(f"  Comp {idx}: bbox={c['bbox']}, size={w:.1f}x{h:.1f}, area={w*h:.1f}")

    # Let's see the final output of get_shape_count_and_min_area_shape
    shapes_count, min_comp, active_components = cad_analyzer.get_shape_count_and_min_area_shape(entities)
    print(f"Resulting shapes count: {shapes_count}")
    if min_comp:
        w = min_comp['bbox'][2] - min_comp['bbox'][0]
        h = min_comp['bbox'][3] - min_comp['bbox'][1]
        print(f"Resulting min_comp bbox: {min_comp['bbox']}, size={w:.1f}x{h:.1f}")
        dims = cad_analyzer.get_dimensions_on_component(data, min_comp, tol=30.0)
        print(f"Dimensions on min_comp: {dims}")
    else:
        print("Resulting min_comp: None")

if __name__ == "__main__":
    files = [
        r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg",
        r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.13.1-2.dwg",
        r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.13.1-4.dwg"
    ]
    for f in files:
        if os.path.exists(f):
            debug_file(f)
        else:
            print(f"File not found: {f}")
