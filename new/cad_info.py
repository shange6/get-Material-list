# check_dwg_info.py
import os
import sys

# 将当前子目录添加到 sys.path 中，确保本地导入正常
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ezdxf
from ezdxf.addons import odafc
import json

from cad_extractor import extract_drawing_data
import cad_analyzer

# ODA File Converter 配置
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def process_dwgs_generator(directory: str, filter_name: str = None, limit: int = None):
    """
    遍历目录文件并驱动管线生成行数据的生成器。
    """
    if not os.path.exists(directory):
        print(f"警告：目录 '{directory}' 不存在。", file=sys.stderr)
        return
    dwg_files = sorted([
        os.path.join(directory, f) for f in os.listdir(directory)
        if f.lower().endswith(".dwg")
    ])
    if not dwg_files:
        print(f"警告：目录 '{directory}' 下未找到任何 .dwg 文件。", file=sys.stderr)
        return

    processed_count = 0
    row_idx = 1
    for idx, filepath in enumerate(dwg_files, 1):
        filename = os.path.basename(filepath)
        if filter_name and filter_name not in filename:
            continue
        if limit is not None and processed_count >= limit:
            break
        processed_count += 1
        print(f"\n>>> [{idx}/{len(dwg_files)}] 正在处理文件: {filename}", file=sys.stderr)
        try:
            # 1. 抽取原始图纸特征
            data = extract_drawing_data(filepath)

            # 2. 提取各项内容的值 (使用 get_ 开头的独立函数)
            part_name = cad_analyzer.get_part_name(data)
            print(f"  [零件名称] {part_name}", file=sys.stderr)

            weight_val = cad_analyzer.get_weight(data)
            print(f"  [重量] {weight_val}", file=sys.stderr)

            # 初始设计厚度
            initial_thickness = cad_analyzer.extract_thickness(data)

            # 获取材料类型并根据外购/结合件单独截断处理
            part_type = cad_analyzer.get_material_type(data, initial_thickness)
            if part_type == "外购":
                print(f"  [外购记录] 文件 {filename} 是外购件。", file=sys.stderr)
                yield (str(row_idx), filename, part_name, "外购", "-", "-", "-", "-", weight_val, "-", "外购")
                row_idx += 1
                continue

            if part_type == "结合件":
                print(f"  [结合件记录] 文件 {filename} 是结合件。", file=sys.stderr)
                yield (str(row_idx), filename, part_name, "结合件", "-", "-", "-", "-", weight_val, "-", "结合件")
                row_idx += 1
                continue

            # 长度与宽度
            length = cad_analyzer.get_length(data, initial_thickness)
            width = cad_analyzer.get_width(data, initial_thickness)

            # 圆钢特殊逻辑：如果是圆钢，不展示初始厚度
            if part_type == "圆钢":
                initial_thickness = 0.0

            # 规格型号
            spec_str = cad_analyzer.get_specification(data, part_type, length, initial_thickness)

            # 最终计算厚度
            thickness = cad_analyzer.get_thickness(data, part_type, spec_str)

            # 图形数
            shapes_count = cad_analyzer.get_shape_count(data)

            # 备注列格式化输出 (备注如果没有可备注的，就不用填写了，这里赋空字符串 "")
            status_str = ""
            if part_type == "板材":
                if initial_thickness == 0.0 and thickness > 0.0:
                    status_str = "计算厚度"
                    print(f"  [厚度计算] 使用最小图形标注值作为厚度: {thickness}", file=sys.stderr)

                thickness_str = str(thickness) if thickness > 0.0 else "未标明"
                length_str = str(length)
                width_str = str(width)
            else:  # 型材
                if part_type == "圆钢":
                    thickness_str = "-"
                else:
                    extracted_thickness = cad_analyzer.extract_thickness_from_spec(spec_str)
                    if initial_thickness == 0.0 and extracted_thickness <= 0.0 and thickness > 0.0:
                        status_str = "计算厚度"
                        print(f"  [厚度计算] 型材使用最小图形标注值作为厚度: {thickness}", file=sys.stderr)
                    thickness_str = str(thickness) if thickness > 0.0 else "-"

                length_str = str(length)
                width_str = "-"

            yield (str(row_idx), filename, part_name, part_type,
                   spec_str, thickness_str, length_str, width_str, weight_val, str(shapes_count), status_str)
            row_idx += 1

        except Exception as e:
            yield (str(row_idx), filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", f"错误: {str(e)}")
            row_idx += 1

        except Exception as e:
            yield (str(row_idx), filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", f"错误: {str(e)}")
            row_idx += 1


def print_result_json(directory: str, filter_name: str = None, limit: int = None):
    """
    终端输出 JSON 格式的图纸提取结果。
    """
    results = []
    keys = [
        "seq",
        "filename",
        "spec",
        "material_type",
        "true_material",
        "thickness",
        "long_side",
        "short_side",
        "unit_mass",
        "shapes_count",
        "remark"
    ]
    for row in process_dwgs_generator(directory, filter_name, limit):
        row_dict = dict(zip(keys, row))
        ordered_dict = {}
        for k, v in row_dict.items():
            ordered_dict[k] = v
            if k == "thickness":
                ordered_dict["diameter"] = "-"
        results.append(ordered_dict)
    
    print(json.dumps(results, indent=4, ensure_ascii=False))


if __name__ == "__main__":
    # 强制标准输出与错误输出使用 UTF-8 编码，防止 Windows 终端下中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    # 可在此处限制处理的文件数量，设为 None 表示处理所有文件，设为正整数（例如 3）表示处理前几个文件
    limit_count = 5

    if odafc.is_installed():
        print("ODAFileConverter 已成功连接！开始读取图纸...\n", file=sys.stderr)
        print_result_json(target_dir, limit=limit_count)
    else:
        print("错误：ODAFileConverter 路径未正确配置，请核实路径。", file=sys.stderr)
