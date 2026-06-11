import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from get_t_l_w import DrawingContext, classify_part_type

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.11.dwg")
ctx = DrawingContext(doc, "WGWF36DH.3.11.dwg")
print("part_name code points:", [ord(c) for c in ctx.part_name])
print("part_name utf-8 bytes:", ctx.part_name.encode('utf-8'))
print("profile_type code points:", [ord(c) for c in ctx.profile_type])
print("profile_type utf-8 bytes:", ctx.profile_type.encode('utf-8'))
