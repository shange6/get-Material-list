import os
import sys
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def dump_file(filepath):
    print(f"\n=========================================")
    print(f"DUMPING ENTITIES FOR: {os.path.basename(filepath)}")
    doc = odafc.readfile(filepath)
    msp = doc.modelspace()
    cache = bbox.Cache()
    overall = bbox.extents(msp, cache=cache)
    print(f"Overall bbox: {overall.extmin} to {overall.extmax}")
    
    ignored_types = {"DIMENSION", "TEXT", "MTEXT", "LEADER", "HATCH", "INSERT"}
    ignored_layers = {"defpoints", "中心线", "尺寸标注", "标注层", "标注线", "文字标注", "文字"}
    
    for ent in msp:
        dtype = ent.dxftype()
        layer = ent.dxf.layer
        ext = bbox.extents([ent], cache=cache)
        if not ext.has_data:
            continue
        ex1, ey1 = ext.extmin.x, ext.extmin.y
        ex2, ey2 = ext.extmax.x, ext.extmax.y
        ew = ex2 - ex1
        eh = ey2 - ey1
        
        is_ignored_type = dtype in ignored_types
        is_ignored_layer = any(il in layer.lower() for il in ignored_layers)
        
        print(f"Type: {dtype:10s} | Layer: {layer:15s} | Bbox: ({ex1:.1f}, {ey1:.1f}) to ({ex2:.1f}, {ey2:.1f}) | size: {ew:.1f}x{eh:.1f} | IgnType: {is_ignored_type} | IgnLayer: {is_ignored_layer}")

if __name__ == "__main__":
    dump_file(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
