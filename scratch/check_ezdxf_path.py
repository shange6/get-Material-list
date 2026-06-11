import ezdxf
from ezdxf.addons import odafc
from ezdxf import path

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.1-3.dwg")
msp = doc.modelspace()

for ent in msp:
    if ent.dxftype() in ("LINE", "LWPOLYLINE", "POLYLINE", "CIRCLE", "ARC"):
        print(f"Type: {ent.dxftype()}, Layer: {ent.dxf.layer}")
        try:
            p = path.make_path(ent)
            print(f"  Path made: length={len(p)}, is_closed={p.is_closed}")
        except Exception as e:
            print(f"  Error making path: {e}")
