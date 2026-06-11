import os
import sys
import ezdxf
from ezdxf.addons import odafc

sys.path.insert(0, r"c:\Users\panzheng\Desktop\check_cad\new")
import cad_analyzer
from cad_extractor import extract_drawing_data
from check_cad_info import _calculate_diameter

ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def test():
    filepath = r"C:\Users\panzheng\Desktop\check_cad\1\WGWF36DH.3.14-1.dwg"
    data = extract_drawing_data(filepath)
    
    thickness = cad_analyzer.extract_thickness(data)
    part_type = cad_analyzer.classify_part_type(data, thickness)
    length, width, shapes_count, fallback_thickness = cad_analyzer.analyze_dimensions(data, 0.0)
    dia = _calculate_diameter(data)
    
    fmt_num_fn = lambda v: str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")
    if dia > 0.0:
        spec_str = f"φ{fmt_num_fn(dia)}，L={fmt_num_fn(length)}"
    else:
        orig_spec = cad_analyzer.get_profile_specification(data, length, 0.0)
        spec_str = orig_spec.replace("∮", "φ")
        
    report = []
    report.append(f"Filename: {os.path.basename(filepath)}")
    report.append(f"Part Name: {data.part_name}")
    report.append(f"Part Type: {part_type}")
    report.append(f"Length: {length}")
    report.append(f"Width: {width}")
    report.append(f"Calculated Diameter: {dia}")
    report.append(f"Final Spec: {spec_str}")
    report.append("\n--- ALL DIMENSIONS ---")
    for meas, clean_text, dimtype, _, _, _ in data.dimension_data:
        report.append(f"  meas={meas}, clean_text={clean_text!r}, dimtype={dimtype}")
        
    report_path = r"c:\Users\panzheng\Desktop\check_cad\scratch\single_dwg_report.txt"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report))
        
    print(f"Report written to: {report_path}")

if __name__ == "__main__":
    test()
