import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
from ezdxf import bbox

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def inspect_dimensions():
    doc = odafc.readfile(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
    msp = doc.modelspace()
    print("--- ALL DIMENSION ENTITIES ---")
    for idx, ent in enumerate(msp.query("DIMENSION")):
        meas = ent.get_measurement() if hasattr(ent, "get_measurement") else None
        text = ent.dxf.text if hasattr(ent.dxf, "text") else ""
        print(f"Dim {idx}: text={text!r}, measurement={meas}, type={ent.dxftype()}")

if __name__ == "__main__":
    inspect_dimensions()
