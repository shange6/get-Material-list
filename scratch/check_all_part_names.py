import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from get_t_l_w import DrawingContext, classify_part_type

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
files = [os.path.join(target_dir, f) for f in os.listdir(target_dir) if f.lower().endswith(".dwg")]

print(f"Total files: {len(files)}")
for idx, filepath in enumerate(sorted(files), 1):
    try:
        doc = odafc.readfile(filepath)
        ctx = DrawingContext(doc, os.path.basename(filepath))
        pn = ctx.part_name
        pt = ctx.profile_type
        cpt = classify_part_type(ctx, 0.0)
        
        # We only print files containing 套, 轴, 销
        if any(w in pn or w in filepath for w in ["套", "轴", "销"]):
            print(f"[{idx}] File: {os.path.basename(filepath)} | Name: {pn} | profile_type: {pt} | classify: {cpt}")
    except Exception as e:
        print(f"[{idx}] File: {os.path.basename(filepath)} | Error: {e}")
