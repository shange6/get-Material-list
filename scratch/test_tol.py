import os
import sys
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")
import cad_extractor
import cad_analyzer

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def test_tols(filepath):
    print(f"\n=========================================")
    print(f"TESTING TOLERANCES FOR: {os.path.basename(filepath)}")
    data = cad_extractor.extract_drawing_data(filepath)
    
    shapes_count, min_comp, active_components = cad_analyzer.get_shape_count_and_min_area_shape(data.geom_entities)
    
    print("All active components:")
    for idx, c in enumerate(active_components):
        w = c['bbox'][2] - c['bbox'][0]
        h = c['bbox'][3] - c['bbox'][1]
        closed = cad_analyzer._check_component_closed(c['entities'])
        print(f"  [{idx}]: bbox={c['bbox']}, size={w:.1f}x{h:.1f}, area={w*h:.1f}, closed={closed}, entities={len(c['entities'])}")
        for ent in c['entities']:
            print(f"    - ent: dxftype={ent.get('dxftype')}, closed={ent.get('closed')}")

    if not min_comp:
        print("No min_comp found!")
        return
        
    print(f"Min comp bbox: {min_comp['bbox']}, size={min_comp['bbox'][2]-min_comp['bbox'][0]:.1f}x{min_comp['bbox'][3]-min_comp['bbox'][1]:.1f}")
    
    for tol in [3.0, 5.0, 10.0, 15.0, 20.0, 30.0]:
        dims = cad_analyzer.get_dimensions_on_component(data, min_comp, tol=tol)
        numeric_vals = []
        for d in dims:
            d_clean = d.strip()
            if any(sym in d_clean for sym in ('∮', '%%c', 'φ', 'Φ', 'ø', 'Ø', 'ф', 'Ф', '∅', '°', '%%d', '%%D', 'r', 'R', 'm', 'M', 't', 'd', 'delta')):
                continue
            import re
            m = re.match(r'^(\d+(?:\.\d+)?)$', d_clean)
            if m:
                numeric_vals.append(float(m.group(1)))
        numeric_vals.sort(reverse=True)
        print(f"  tol={tol:4.1f} -> raw_dims={dims} -> numeric_vals={numeric_vals}")

if __name__ == "__main__":
    test_tols(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
