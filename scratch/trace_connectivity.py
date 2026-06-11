import os
import sys
import ezdxf
from ezdxf.addons import odafc

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")
import cad_extractor
import cad_analyzer

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def trace_file(filepath):
    print(f"\n=========================================")
    print(f"TRACING CONNECTIVITY FOR: {os.path.basename(filepath)}")
    data = cad_extractor.extract_drawing_data(filepath)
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
            
    print("Initial components:")
    for idx, c in enumerate(components):
        print(f"  [{idx}]: bbox={c['bbox']}, entities={len(c['entities'])}")

    merged = True
    step = 0
    while merged:
        merged = False
        i = 0
        while i < len(components):
            j = i + 1
            while j < len(components):
                connected = cad_analyzer._are_components_connected(components[i], components[j], tol=1.0)
                if connected:
                    step += 1
                    print(f"\nStep {step}: Merging index {j} into {i}")
                    print(f"  i={i} bbox={components[i]['bbox']}, entities={len(components[i]['entities'])}")
                    print(f"  j={j} bbox={components[j]['bbox']}, entities={len(components[j]['entities'])}")
                    
                    components[i]['entities'].extend(components[j]['entities'])
                    ix1, iy1, ix2, iy2 = components[i]['bbox']
                    jx1, jy1, jx2, jy2 = components[j]['bbox']
                    components[i]['bbox'] = (min(ix1, jx1), min(iy1, jy1),
                                             max(ix2, jx2), max(iy2, jy2))
                    
                    print(f"  Resulting i={i} bbox={components[i]['bbox']}, entities={len(components[i]['entities'])}")
                    
                    components.pop(j)
                    merged = True
                else:
                    j += 1
            i += 1
            
    print("\nFinal components:")
    for idx, c in enumerate(components):
        print(f"  [{idx}]: bbox={c['bbox']}, entities={len(c['entities'])}")

if __name__ == "__main__":
    trace_file(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.13.1-2.dwg")
