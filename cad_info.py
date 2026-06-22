# check_dwg_info.py
import os
import sys
import shutil
from concurrent.futures import ThreadPoolExecutor

# 将当前子目录添加到 sys.path 中，确保本地导入正常
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ezdxf
from ezdxf.addons import odafc
import json

from cad_extractor import extract_drawing_data, batch_convert_to_dxf
import cad_analyzer

# ODA File Converter 配置
ezdxf.options.set("odafc-addon", "win_exec_path", r"C:\Program Files\ODA\ODAFileConverter 27.1.0\ODAFileConverter.exe")

def _analyze_single_file(filepath: str, dxf_map: dict) -> tuple:
    """
    单文件提取 + 分析，返回除序号外的完整数据元组，供线程池并行调用。
    返回格式: (filename, part_name, part_type, final_model, diameter_str,
               length_str, width_str, weight_val, shapes_count_str, status_str)
    发生异常时返回 (filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", "错误: ...")
    """
    import contextlib
    filename = os.path.basename(filepath)
    try:
        with open(os.devnull, 'w', encoding='utf-8') as fnull:
            with contextlib.redirect_stdout(fnull), contextlib.redirect_stderr(fnull):
                dxf_path = dxf_map.get(filepath)
                if dxf_path:
                    data = extract_drawing_data(dxf_path, already_dxf=True)
                    # 修正文件名为原始 DWG 文件名，保持下游分析逻辑一致
                    data.filename = filename
                    data.filename_lower = filename.lower()
                else:
                    # 容错回退：该文件并行转换失败，改为串行 ODA 转换
                    data = extract_drawing_data(filepath)

                part_name     = cad_analyzer.get_part_name(data)
                weight_val    = cad_analyzer.get_weight(data)
                initial_thickness = cad_analyzer.extract_thickness(data)
                part_type     = cad_analyzer.get_material_type(data, initial_thickness)

                if part_type == "外购件":
                    return (filename, part_name, "外购件", "-", "-", "-", "-", "-", weight_val, "-", "外购件")
                if part_type == "组合件":
                    return (filename, part_name, "组合件", "-", "-", "-", "-", "-", weight_val, "-", "组合件")

                length = cad_analyzer.get_length(data, initial_thickness)
                side_len, side_width = cad_analyzer.get_section_dimensions(data)

                if part_type == "圆钢":
                    initial_thickness = 0.0

                model       = cad_analyzer.get_specification(data, part_type, length, initial_thickness)
                thickness   = cad_analyzer.get_thickness(data, part_type, model)
                shapes_count = cad_analyzer.get_shape_count(data)
                diameter_val = cad_analyzer.get_diameter(data)
                diameter_str = str(diameter_val) if diameter_val > 0 else "-"

                status_str = ""
                if part_type in ("钢板", "不锈钢板", "花纹板", "锰板"):
                    if initial_thickness == 0.0 and thickness > 0.0:
                        status_str = "计算厚度"
                    thickness_str = str(thickness) if thickness > 0.0 else "未标明"
                    final_model = model if model else thickness_str
                else:
                    if part_type in ("圆钢", "方钢"):
                        final_model = model
                    else:
                        extracted_thickness = cad_analyzer.extract_thickness_from_spec(model)
                        if initial_thickness == 0.0 and extracted_thickness <= 0.0 and thickness > 0.0:
                            status_str = "计算厚度"
                        thickness_str = str(thickness) if thickness > 0.0 else ""
                        if thickness_str:
                            if model:
                                final_model = model
                                append_text = "δ" + thickness_str
                                status_str = status_str + append_text if status_str else append_text
                            else:
                                final_model = thickness_str
                        else:
                            final_model = model

                side_len_str = cad_analyzer.fmt_num(side_len) if side_len > 0 else "-"
                side_width_str = cad_analyzer.fmt_num(side_width) if side_width > 0 else "-"
                length_str = cad_analyzer.fmt_num(length) if length > 0 else "-"

                return (filename, part_name, part_type, final_model, diameter_str,
                        side_len_str, side_width_str, length_str, weight_val, str(shapes_count), status_str)

    except Exception as e:
        return (filename, "解析失败", "-", "-", "-", "-", "-", "-", "-", "-", f"错误: {str(e)}")


def process_dwgs_generator(directory: str, filter_name: str = None, limit: int = None):
    """
    遍历目录文件并驱动管线生成行数据的生成器。

    两阶段全并行执行策略：
      阶段 1：40 线程并行将全部 DWG 预转换为 DXF（I/O 密集）。
      阶段 2：40 线程并行读取 DXF 并提取/分析数据，结果按原始文件顺序输出。
    并行转换失败的文件自动回退串行 ODA 转换，保持健壮性。
    """
    if not os.path.exists(directory):
        print(f"警告：目录 '{directory}' 不存在。", file=sys.stderr)
        return

    all_dwg_files = sorted([
        os.path.join(directory, f) for f in os.listdir(directory)
        if f.lower().endswith(".dwg")
    ])
    if not all_dwg_files:
        print(f"警告：目录 '{directory}' 下未找到任何 .dwg 文件。", file=sys.stderr)
        return

    # 预先应用过滤条件，仅对需要处理的文件执行并行转换
    if filter_name:
        dwg_files = [f for f in all_dwg_files if filter_name in os.path.basename(f)]
    else:
        dwg_files = all_dwg_files

    # 预先应用数量限制
    if limit is not None:
        dwg_files = dwg_files[:limit]

    total = len(dwg_files)

    # ===== 阶段 1：并行 DWG → DXF 预转换 =====
    dxf_map, tmp_dir = batch_convert_to_dxf(dwg_files, max_workers=100)

    try:
        # ===== 阶段 2：串行逐文件解析 =====
        # 注意：ezdxf 内部字体表（glyf table）非线程安全，多线程并发 readfile()
        # 会导致 "'table__g_l_y_f' object has no attribute 'glyphs'" 错误。
        # 主要瓶颈（ODA 转换）已在阶段 1 并行处理，此处保持串行即可。
        print(f">>> [解析] 开始串行解析 {total} 个文件", file=sys.stderr)
        ok_count = 0
        for idx, filepath in enumerate(dwg_files, 1):
            filename = os.path.basename(filepath)
            result = _analyze_single_file(filepath, dxf_map)
            is_error = (result[1] == "解析失败")
            status = "解析 ✗" if is_error else "解析 ✓"
            if not is_error:
                ok_count += 1
            print(f"  [{status}] ({idx}/{total}) {filename}", file=sys.stderr)
            yield (str(idx),) + result
        fail_count = total - ok_count
        summary = f"成功 {ok_count}/{total} 个"
        if fail_count:
            summary += f"，失败 {fail_count} 个"
        print(f">>> [解析完成] {summary}", file=sys.stderr)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        print(f">>> [临时目录已清理] {tmp_dir}", file=sys.stderr)




def save_result_to_excel(directory: str, output_excel_path: str, filter_name: str = None, limit: int = None):
    """
    将处理结果保存到 Excel 文件中。
    """
    import pandas as pd
    rows = list(process_dwgs_generator(directory, filter_name, limit))
    # 过滤掉材质分类为组合件和外购件的记录（第4列，即索引3）
    filtered_rows = [r for r in rows if r[3] not in ("组合件", "外购件")]
    cols = [
        "序号",
        "图纸文件名",
        "零件名称",
        "材质分类",
        "规格型号",
        "最大直径",
        "边长",
        "边宽",
        "长度",
        "单重(kg)",
        "图形数",
        "备注"
    ]
    df = pd.DataFrame(filtered_rows, columns=cols)
    df.to_excel(output_excel_path, index=False)
    print(f"\n[Excel 导出成功] 结果已保存至: {output_excel_path}", file=sys.stderr)


def print_result_json(directory: str, filter_name: str = None, limit: int = None):
    """
    终端输出 JSON 格式的图纸提取结果。
    """
    results = []
    keys = [
        "seq",
        "filename",
        "spec",
        "true_material",
        "model",
        "diameter",
        "side_len",
        "side_width",
        "length",
        "unit_mass",
        "shapes_count",
        "remark"
    ]
    for row in process_dwgs_generator(directory, filter_name, limit):
        row_dict = dict(zip(keys, row))
        results.append(row_dict)
    
    print(json.dumps(results, indent=4, ensure_ascii=False))


if __name__ == "__main__":
    # 强制标准输出与错误输出使用 UTF-8 编码，防止 Windows 终端下中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    target_dir = r"C:\Users\panzheng\Desktop\check_cad\1"
    
    if len(sys.argv) > 1:
        target_dir = sys.argv[1]
    
    output_excel = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(target_dir), "cad_info_result.xlsx")
    
    # 可在此处限制处理的文件数量，设为 None 表示处理所有文件，设为正整数（例如 3）表示处理前几个文件
    limit_count = None

    if odafc.is_installed():
        print("ODAFileConverter 已成功连接！开始读取图纸...\n", file=sys.stderr)

        # 1. 运行提取（单次执行，避免多次调用）
        rows = list(process_dwgs_generator(target_dir, limit=limit_count))

        # 2. 写入 Excel 文件
        import pandas as pd
        cols = [
            "序号",
            "图纸文件名",
            "零件名称",
            "材质分类",
            "规格型号",
            "最大直径",
            "边长",
            "边宽",
            "长度",
            "单重(kg)",
            "图形数",
            "备注"
        ]
        # 过滤掉材质分类为组合件和外购件的记录
        filtered_rows = [r for r in rows if r[3] not in ("组合件", "外购件")]
        df = pd.DataFrame(filtered_rows, columns=cols)
        df.to_excel(output_excel, index=False)
        print(f"\n[Excel 导出成功] 结果已保存至: {output_excel}", file=sys.stderr)
    else:
        print("错误：ODAFileConverter 路径未正确配置，请核实路径。", file=sys.stderr)
