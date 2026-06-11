# check_dwg_info.py
import os
import sys

# 将当前子目录添加到 sys.path 中，确保本地导入正常
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ezdxf
from ezdxf.addons import odafc
from rich.console import Console
from rich.table import Table
from rich.live import Live

from cad_extractor import extract_drawing_data
import cad_analyzer

# ODA File Converter 配置
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")


def _extract_thickness_from_spec(spec_str: str) -> float:
    """
    从规格/型号文本中提取型材厚度值（例如从 '50x50x5'、'∮50x5' 提取最小数值 5.0 作为厚度）。
    """
    import re
    if not spec_str or spec_str == "-":
        return 0.0
    # 提取标明长度前的型号部分
    cross_section = spec_str.split('，L=')[0].split(',L=')[0].split('，l=')[0].split(',l=')[0].strip()
    cross_norm = cross_section.lower().replace('×', 'x').replace('*', 'x')
    if 'x' in cross_norm:
        parts = cross_norm.split('x')
        nums = []
        for p in parts:
            m = re.search(r'(\d+(?:\.\d+)?)', p)
            if m:
                nums.append(float(m.group(1)))
        if nums:
            return min(nums)
    return 0.0


def _calculate_diameter(data) -> float:
    """
    计算直径：获取图中所有的标注，找到带有φ符号的所有标注，取最大的那个值，为直径。
    """
    import re
    dia_vals = []
    # ezdxf 把 %%c, φ 等符号在 clean_text 中统一规范化为了 '∮'
    for meas, clean_text, dimtype, _, _, _ in data.dimension_data:
        # 找到带有 φ 符号（在 clean_text 中表现为 '∮'，或者是直径标注类型）的标注
        if '∮' in clean_text or (dimtype & 7) == 3:
            # 优先提取紧跟在 ∮ 之后的数字
            m = re.search(r'∮\s*(\d+(?:\.\d+)?)', clean_text)
            if m:
                val = float(m.group(1))
            else:
                # 否则，如果 text 中有任何数字，提取所有的数字
                nums = [float(x) for x in re.findall(r'(\d+(?:\.\d+)?)', clean_text)]
                if nums:
                    val = max(nums)
                else:
                    # 否则使用几何测量值
                    val = meas
            dia_vals.append(val)
    if dia_vals:
        return max(dia_vals)
    return 0.0



def process_dwgs_generator(directory: str, filter_name: str = None):
    """
    遍历目录文件并驱动管线生成行数据的生成器。
    """
    if not os.path.exists(directory):
        print(f"警告：目录 '{directory}' 不存在。")
        return
    dwg_files = sorted([
        os.path.join(directory, f) for f in os.listdir(directory)
        if f.lower().endswith(".dwg")
    ])
    if not dwg_files:
        print(f"警告：目录 '{directory}' 下未找到任何 .dwg 文件。")
        return

    row_idx = 1
    for idx, filepath in enumerate(dwg_files, 1):
        filename = os.path.basename(filepath)
        if filter_name and filter_name not in filename:
            continue
        print(f"\n>>> [{idx}/{len(dwg_files)}] 正在处理文件: {filename}")
        try:
            # 1. 抽取原始图纸特征
            data = extract_drawing_data(filepath)
            print(f"  [零件名称] {data.part_name}")
            weight_val = cad_analyzer.extract_weight(data)
            print(f"  [重量] {weight_val}")

            # 2. 外购标记判定
            if cad_analyzer.check_if_purchased(data):
                print(f"  [外购记录] 文件 {filename} 是外购件。")
                yield (str(row_idx), filename, data.part_name, "外购", "-", "-", "-", "-", weight_val, "-", "外购")
                row_idx += 1
                continue

            # 3. 结合件判定
            if cad_analyzer.classify_assembly_or_part(data) == "结合件":
                print(f"  [结合件记录] 文件 {filename} 是结合件。")
                yield (str(row_idx), filename, data.part_name, "结合件", "-", "-", "-", "-", weight_val, "-", "结合件")
                row_idx += 1
                continue

            # 4. 分析厚度、类型、长宽和图形数
            thickness = cad_analyzer.extract_thickness(data)
            part_type = cad_analyzer.classify_part_type(data, thickness)
            
            # 圆钢特殊逻辑：如果是圆钢，首先将初始厚度置零
            if part_type == "圆钢":
                thickness = 0.0
                
            length, width, shapes_count, fallback_thickness = cad_analyzer.analyze_dimensions(data, thickness)

            # 圆钢特殊逻辑：如果是圆钢，不参与/废弃厚度后备计算
            if part_type == "圆钢":
                fallback_thickness = 0.0

            # 状态与厚度提取/展示处理
            status_str = ""
            if part_type == "板材":
                # 板材厚度逻辑保持正确，无需更改
                if thickness == 0.0 and fallback_thickness > 0.0:
                    thickness = fallback_thickness
                    status_str = "计算厚度"
                    print(f"  [厚度计算] 使用最小图形标注值作为厚度: {thickness}")

                thickness_str = f"{thickness:.1f}" if thickness > 0.0 else "未标明"
                spec_str = "-"
                length_str = f"{length:.2f}"
                width_str = f"{width:.2f}"
            else:  # 型材
                if part_type == "圆钢":
                    # 圆钢：不计算和展示厚度，厚度列显示为 "-"
                    thickness_str = "-"
                    
                    # 计算直径，并使用标准φ符号写入规格栏
                    dia = _calculate_diameter(data)
                    fmt_num_fn = lambda v: str(int(v)) if v.is_integer() else f"{v:.2f}".rstrip('0').rstrip('.')
                    if dia > 0.0:
                        spec_str = f"φ{fmt_num_fn(dia)}，L={fmt_num_fn(length)}"
                    else:
                        orig_spec = cad_analyzer.get_profile_specification(data, length, thickness)
                        spec_str = orig_spec.replace('∮', 'φ')
                else:
                    # 首先从型号中提取厚度
                    spec_str = cad_analyzer.get_profile_specification(data, length, thickness)
                    extracted_thickness = _extract_thickness_from_spec(spec_str)

                    if extracted_thickness > 0.0:
                        thickness = extracted_thickness
                    else:
                        # 其次如果没有型号或型号字符串不标准，则需要计算厚度
                        if fallback_thickness > 0.0:
                            thickness = fallback_thickness
                            status_str = "计算厚度"
                            print(f"  [厚度计算] 型材使用最小图形标注值作为厚度: {thickness}")
                        else:
                            thickness = 0.0

                    thickness_str = f"{thickness:.1f}" if thickness > 0.0 else "-"
                
                length_str = f"{length:.2f}"
                width_str = "-"

            yield (str(row_idx), filename, data.part_name, part_type,
                   spec_str, thickness_str, length_str, width_str, weight_val, str(shapes_count), status_str)
            row_idx += 1

        except Exception as e:
            yield (str(row_idx), filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", f"错误: {str(e)}")
            row_idx += 1


def print_result_table(directory: str, filter_name: str = None):
    """
    终端输出动态 Rich Table 展示。
    """
    console = Console(width=155)
    table = Table(title="[CAD 图纸零件尺寸与厚度提取结果]", show_header=True, header_style="bold magenta")

    table.add_column("序号",     width=6,  justify="center")
    table.add_column("图纸文件名", width=22, justify="left")
    table.add_column("零件名称",  width=18, justify="center")
    table.add_column("材料类型",  width=8,  justify="center")
    table.add_column("规格/型号", width=18, justify="left")
    table.add_column("厚度", width=10, justify="right")
    table.add_column("图面长度",  width=10, justify="right")
    table.add_column("图面宽度",  width=10, justify="right")
    table.add_column("单重", width=10, justify="right")
    table.add_column("图形数", width=8, justify="center")
    table.add_column("备注", width=10, justify="left")

    with Live(table, refresh_per_second=4, console=console):
        for row in process_dwgs_generator(directory, filter_name):
            table.add_row(*row)


if __name__ == "__main__":
    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"

    if odafc.is_installed():
        print("ODAFileConverter 已成功连接！开始读取图纸...\n")
        print_result_table(target_dir)
    else:
        print("错误：ODAFileConverter 路径未正确配置，请核实路径。")
