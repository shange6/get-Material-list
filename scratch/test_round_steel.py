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
    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    dwg_files = sorted([
        os.path.join(target_dir, f) for f in os.listdir(target_dir)
        if f.lower().endswith(".dwg")
    ])
    
    results = []
    print(f"Total dwg files found: {len(dwg_files)}")
    for idx, filepath in enumerate(dwg_files, 1):
        filename = os.path.basename(filepath)
        try:
            data = extract_drawing_data(filepath)
            thickness = cad_analyzer.extract_thickness(data)
            part_type = cad_analyzer.classify_part_type(data, thickness)
            
            if part_type == "圆钢":
                # Forced round steel logic
                t_val = 0.0
                length, width, shapes_count, fallback_thickness = cad_analyzer.analyze_dimensions(data, t_val)
                dia = _calculate_diameter(data)
                
                fmt_num_fn = lambda v: str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip("0").rstrip(".")
                if dia > 0.0:
                    spec_str = f"φ{fmt_num_fn(dia)}，L={fmt_num_fn(length)}"
                else:
                    orig_spec = cad_analyzer.get_profile_specification(data, length, t_val)
                    spec_str = orig_spec.replace("∮", "φ")
                
                results.append(
                    f"FILE: {filename}\n"
                    f"  Part Name: {data.part_name}\n"
                    f"  Part Type: {part_type}\n"
                    f"  Calculated Diameter: {dia}\n"
                    f"  Final Spec: {spec_str}\n"
                    f"  Thickness: -\n"
                    f"  Length: {length}\n"
                )
                print(f"Found round steel: {filename} - {data.part_name}")
        except Exception as e:
            print(f"Error processing {filename}: {e}")
            
    # Write report
    report_path = r"c:\Users\panzheng\Desktop\check_cad\scratch\round_steel_report.txt"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("=== Round Steel Test Report ===\n")
        f.write(f"Total round steel files found: {len(results)}\n\n")
        f.write("\n".join(results))
    print(f"Report written to: {report_path}")

if __name__ == "__main__":
    test()
