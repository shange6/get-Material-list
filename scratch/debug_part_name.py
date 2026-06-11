import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

from get_t_l_w import DrawingContext

def debug_part_name():
    doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.14-5.dwg")
    ctx = DrawingContext(doc, "WGWF36DH.3.14-5.dwg")
    print("part_name raw:", repr(ctx.part_name))
    try:
        gbk_name = ctx.part_name.encode('utf-8').decode('gbk', errors='ignore')
        print("part_name GBK:", repr(gbk_name))
    except Exception as e:
        print("GBK decode failed:", e)

if __name__ == "__main__":
    debug_part_name()
