import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def dump_all_entities(filepath):
    doc = odafc.readfile(filepath)
    msp = doc.modelspace()
    cache = bbox.Cache()
    
    overall = bbox.extents(msp, cache=cache)
    print(f"Overall modelspace extents: min={overall.extmin}, max={overall.extmax}")
    ow = overall.extmax.x - overall.extmin.x
    oh = overall.extmax.y - overall.extmin.y
    print(f"Overall width={ow:.1f}, height={oh:.1f}")
    
    print("\n--- ALL GEOMETRIC ENTITIES ---")
    for idx, ent in enumerate(msp):
        if ent.dxftype() in {"DIMENSION", "TEXT", "MTEXT", "LEADER", "HATCH", "INSERT"}:
            continue
        ext = bbox.extents([ent], cache=cache)
        if not ext.has_data:
            continue
        ex1, ey1 = ext.extmin.x, ext.extmin.y
        ex2, ey2 = ext.extmax.x, ext.extmax.y
        ew = ex2 - ex1
        eh = ey2 - ey1
        
        # Check if it would be filtered
        ignored_layers = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字"}
        layer_name = ent.dxf.layer.lower()
        is_ignored_layer = any(il in layer_name for il in ignored_layers)
        
        tol = 10.0
        is_border_x = (abs(ex1 - overall.extmin.x) < tol and abs(ex2 - overall.extmax.x) < tol and ew > 0.7 * ow)
        is_border_y = (abs(ey1 - overall.extmin.y) < tol and abs(ey2 - overall.extmax.y) < tol and eh > 0.7 * oh)
        is_too_large = (ew > 0.8 * ow or eh > 0.8 * oh)
        
        filtered_reason = []
        if is_ignored_layer: filtered_reason.append("layer")
        if is_border_x or is_border_y: filtered_reason.append("border")
        if is_too_large: filtered_reason.append("too_large")
        
        print(f"Ent {idx}: type={ent.dxftype()}, layer={ent.dxf.layer}, bbox=({ex1:.1f}, {ey1:.1f}) to ({ex2:.1f}, {ey2:.1f}), w={ew:.1f}, h={eh:.1f}, filtered={filtered_reason}")

if __name__ == "__main__":
    dump_all_entities(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
