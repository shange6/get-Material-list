import os
import sys
sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad")
import ezdxf
from ezdxf.addons import odafc
import re

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def test_dim_dir_logic(filepath):
    doc = odafc.readfile(filepath)
    msp = doc.modelspace()
    
    horiz_dims = []
    vert_dims = []
    
    for dim in msp.query("DIMENSION"):
        if not hasattr(dim, 'get_measurement'):
            continue
        try:
            meas = dim.get_measurement()
            user_text = dim.dxf.text.strip() if hasattr(dim.dxf, 'text') else ""
            clean_text = re.sub(r'\\{[^}]*}', '', user_text)
            clean_text = re.sub(r'%%C|%%c', '∮', clean_text)
            if '<>' in clean_text:
                meas_str = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
                clean_text = clean_text.replace('<>', meas_str)
            clean_text = clean_text.strip()
            if not clean_text:
                clean_text = str(int(meas)) if isinstance(meas, float) and meas.is_integer() else f"{meas:.2f}".rstrip('0').rstrip('.')
            
            # Extract number
            m = re.search(r'([0-9]+(?:\.[0-9]+)?)', clean_text)
            val = float(m.group(1)) if m else 0.0
            if val <= 0:
                continue
                
            dp2 = dim.dxf.defpoint2
            dp3 = dim.dxf.defpoint3
            dx = abs(dp2.x - dp3.x)
            dy = abs(dp2.y - dp3.y)
            
            if dx >= dy:
                horiz_dims.append((meas, val, clean_text))
            else:
                vert_dims.append((meas, val, clean_text))
        except Exception as e:
            pass
            
    print(f"\nFile: {os.path.basename(filepath)}")
    if horiz_dims:
        max_h = max(horiz_dims, key=lambda x: x[0])
        print(f"  Max Horizontal (by meas): meas={max_h[0]:.1f}, val={max_h[1]}, text={max_h[2]}")
    if vert_dims:
        max_v = max(vert_dims, key=lambda x: x[0])
        print(f"  Max Vertical (by meas): meas={max_v[0]:.1f}, val={max_v[1]}, text={max_v[2]}")

if __name__ == "__main__":
    test_dim_dir_logic(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.12-1.dwg")
    test_dim_dir_logic(r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.1-3.dwg")
