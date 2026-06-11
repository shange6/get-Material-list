import ezdxf
from ezdxf.addons import odafc

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.1-3.dwg")
msp = doc.modelspace()

for ent in msp:
    dtype = ent.dxftype()
    if dtype == "LWPOLYLINE":
        print("LWPOLYLINE:")
        pts = list(ent)
        print("  list(ent) type:", type(pts[0]), pts[0])
        try:
            print("  get_points():", ent.get_points()[0])
        except Exception as e:
            print("  get_points() error:", e)
    elif dtype == "POLYLINE":
        print("POLYLINE:")
        try:
            pts = list(ent.vertices)
            print("  list(ent.vertices) type:", type(pts[0]), pts[0].dxf.location)
        except Exception as e:
            print("  vertices error:", e)
