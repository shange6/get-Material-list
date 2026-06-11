import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

from get_t_l_w import DrawingContext

def debug_classify():
    doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.11.dwg")
    ctx = DrawingContext(doc, "WGWF36DH.3.11.dwg")
    
    print(f"part_name: {repr(ctx.part_name)}")
    try:
        part_name_gbk = ctx.part_name.encode('utf-8').decode('gbk', errors='ignore')
        print(f"part_name decoded GBK: {part_name_gbk}")
    except Exception as e:
        part_name_gbk = ctx.part_name
        print("GBK decode failed:", e)
        
    print(f"filename: {repr(ctx.filename)}")
    
    print("\n--- ALL RAW TEXTS ---")
    for raw, clean in ctx.raw_texts:
        print(f"  raw={raw!r}, clean={clean!r}")
        
    print("\n--- ALL INSERT ATTRIBUTES ---")
    for block_name, tag, raw, clean in ctx.insert_attributes:
        print(f"  block={block_name}, tag={tag}, raw={raw!r}, clean={clean!r}")
        
    print("\n--- ALL DIMENSIONS ---")
    for meas, override_val, clean_text, dimtype in ctx.dimension_data:
        print(f"  meas={meas}, override_val={override_val}, clean={clean_text!r}, dimtype={dimtype}")
        
    print(f"\nhas_diameter_info: {ctx.has_diameter_info}")

if __name__ == "__main__":
    debug_classify()
