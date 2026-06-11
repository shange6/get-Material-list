import os
import sys
import ezdxf
from ezdxf.addons import odafc

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def check_dims(filepath):
    print(f"\n=========================================")
    print(f"DIMENSIONS IN: {os.path.basename(filepath)}")
    doc = odafc.readfile(filepath)
    msp = doc.modelspace()
    for dim in msp.query("DIMENSION"):
        meas = dim.get_measurement()
        text = dim.dxf.text
        dp2 = dim.dxf.defpoint2
        dp3 = dim.dxf.defpoint3
        print(f"text={text!r}, meas={meas}, dp2=({dp2.x:.1f}, {dp2.y:.1f}), dp3=({dp3.x:.1f}, {dp3.y:.1f})")

if __name__ == "__main__":
    check_dims(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
