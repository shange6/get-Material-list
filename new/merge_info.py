# -*- coding: utf-8 -*-
"""
@File        : merge_info.py
@Description : 合并 spec_info_result.xlsx 和 cad_info_result.xlsx 两个 Excel 文件。
               并对不一致的数据（物料名称 vs 零件名称，单重 vs 单重，材质分类 vs 材质分类，
               厚度 vs 厚度，长 vs 长，宽 vs 宽）进行红字高亮标记。
"""

import os
import sys
import re
import math
import pandas as pd
import openpyxl
from openpyxl.styles import Font

def normalize_code(code):
    """
    归一化编码用于合并比对。
    统一将斜杠 /、反斜杠 \、连字符 -、点 . 替换为下划线 _，并转为大写。
    """
    if pd.isna(code):
        return ""
    s = str(code).strip()
    # 移除可能存在的扩展名如 .dwg 或 .dxf
    base, ext = os.path.splitext(s)
    if ext.lower() in ('.dwg', '.dxf', '.bak'):
        s = base
    return s.replace('/', '_').replace('\\', '_').replace('-', '_').replace('.', '_').upper()

def is_empty(val):
    """
    判定单元格值是否为空/无意义值。
    """
    if val is None:
        return True
    if pd.isna(val):
        return True
    s = str(val).strip()
    return s in ("", "-", "None", "null", "未标明")

def parse_float_safe(val):
    """
    安全转换为浮点数以进行数值比对。
    """
    if is_empty(val):
        return None
    try:
        return float(str(val).strip())
    except ValueError:
        pass
    # 尝试正则提取数字
    m = re.search(r'(\d+(?:\.\d+)?)', str(val))
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return None

def are_values_equal(val1, val2):
    """
    判断两个非空值在逻辑上是否相等。
    支持数值比对与字符串比对。
    """
    f1 = parse_float_safe(val1)
    f2 = parse_float_safe(val2)
    if f1 is not None and f2 is not None:
        return math.isclose(f1, f2, abs_tol=1e-2)
        
    s1 = str(val1).strip().lower()
    s2 = str(val2).strip().lower()
    return s1 == s2

def merge_excels(spec_path, cad_path, output_path):
    print(f"开始读取 spec 结果文件: {spec_path}")
    if not os.path.exists(spec_path):
        print(f"错误: 文件不存在 {spec_path}")
        return False
    
    print(f"开始读取 cad 结果文件: {cad_path}")
    if not os.path.exists(cad_path):
        print(f"错误: 文件不存在 {cad_path}")
        return False

    # 读取 excel 文件
    df_spec = pd.read_excel(spec_path)
    df_cad = pd.read_excel(cad_path)

    print(f"已加载 spec 数据 {len(df_spec)} 行，cad 数据 {len(df_cad)} 行。")

    # 在两个 dataframe 中添加用于比对的归一化 key 字段
    df_spec['_merge_key'] = df_spec['物料编码'].apply(normalize_code)
    # cad 的图纸文件名去掉扩展名
    df_cad['_merge_key'] = df_cad['图纸文件名'].apply(normalize_code)

    # 去除空 key
    df_spec = df_spec[df_spec['_merge_key'] != ""]
    df_cad = df_cad[df_cad['_merge_key'] != ""]

    merged_rows = []
    
    for idx, spec_row in df_spec.iterrows():
        key = spec_row['_merge_key']
        # 寻找匹配的 cad 记录
        cad_matches = df_cad[df_cad['_merge_key'] == key]
        
        if not cad_matches.empty:
            cad_row = cad_matches.iloc[0]
        else:
            cad_row = None
            
        # 提取各个字段的值
        code_val = spec_row.get('物料编码', '')
        spec_name = spec_row.get('物料名称/规格', '') # spec中的物料名称
        
        part_name = cad_row.get('零件名称', '') if cad_row is not None else ''
        total_count = spec_row.get('总数', '')
        unit_mass_spec = spec_row.get('单重', '')
        weight_cad = cad_row.get('单重(kg)', '') if cad_row is not None else ''
        
        # 计算总重 = 总数 * 单重
        total_mass = ""
        try:
            tc = float(total_count)
            um = float(unit_mass_spec)
            if not pd.isna(tc) and not pd.isna(um):
                total_mass = round(tc * um, 3)
                if total_mass.is_integer():
                    total_mass = int(total_mass)
        except Exception:
            pass
            
        mat_spec = spec_row.get('材质分类', '')
        mat_cad = cad_row.get('材质分类', '') if cad_row is not None else ''
        remark_spec = spec_row.get('备注', '')
        
        thick_spec = spec_row.get('厚度(mm)', '')
        thick_cad = cad_row.get('计算厚度', '') if cad_row is not None else ''
        
        len_spec = spec_row.get('长度(mm)', '')
        dia_cad = cad_row.get('最大直径', '') if cad_row is not None else ''
        model_spec = spec_row.get('型号', '')
        
        long_spec = spec_row.get('长(mm)', '')
        long_cad = cad_row.get('长(mm)', '') if cad_row is not None else ''
        
        width_spec = spec_row.get('宽(mm)', '')
        width_cad = cad_row.get('宽(mm)', '') if cad_row is not None else ''

        # 整理成一行数据 (20个元素，我们不再需要序号，共 19 列)
        row_data = [
            code_val,        # 1. 物料编码 (来自 spec)
            spec_name,       # 2. 物料名称 (来自 spec)
            part_name,       # 3. 零件名称 (来自 cad)
            total_count,     # 4. 总数 (来自 spec)
            unit_mass_spec,  # 5. 单重 (来自 spec)
            weight_cad,      # 6. 单重 (来自 cad) (原来叫重量)
            total_mass,      # 7. 总重 (计算得出)
            mat_spec,        # 8. 材质分类 (来自 spec)
            mat_cad,         # 9. 材质分类 (来自 cad)
            remark_spec,     # 10. 备注 (来自 spec)
            thick_spec,      # 11. 厚度 (来自 spec)
            thick_cad,       # 12. 厚度 (来自 cad)
            len_spec,        # 13. 长度 (来自 spec)
            dia_cad,         # 14. 最大直径 (来自 cad)
            model_spec,      # 15. 型号 (来自 spec)
            long_spec,       # 16. 长 (来自 spec)
            long_cad,        # 17. 长 (来自 cad)
            width_spec,      # 18. 宽 (来自 spec)
            width_cad        # 19. 宽 (来自 cad)
        ]
        merged_rows.append(row_data)

    # 构造新的 DataFrame
    columns_list = [
        "物料编码",
        "物料名称",
        "零件名称",
        "总数",
        "单重",
        "单重", # 原来的重量，改为单重
        "总重",
        "材质分类",
        "材质分类",
        "备注",
        "厚度",
        "厚度",
        "长度",
        "最大直径",
        "型号",
        "长",
        "长",
        "宽",
        "宽"
    ]
    
    df_merged = pd.DataFrame(merged_rows, columns=columns_list)

    # 1. 导出初始 DataFrame 到 Excel
    try:
        df_merged.to_excel(output_path, index=False)
    except PermissionError:
        print(f"\n[写入失败] 权限拒绝：文件 '{output_path}' 可能已在 Excel 中打开，请关闭后重试！", file=sys.stderr)
        return False
    except Exception as e:
        print(f"\n[写入失败] 发生未知错误: {e}", file=sys.stderr)
        return False

    # 2. 使用 openpyxl 载入工作簿，进行红字标记处理
    try:
        wb = openpyxl.load_workbook(output_path)
        ws = wb.active
        red_font = Font(color="FF0000")

        # 检查的列索引元组列表（1-based 索引，即 A=1, B=2 等）
        # (col_spec, col_cad)
        compare_pairs = [
            (2, 3),   # 物料名称 vs 零件名称
            (5, 6),   # 单重 vs 单重
            (8, 9),   # 材质分类 vs 材质分类
            (11, 12), # 厚度 vs 厚度
            (16, 17), # 长 vs 长
            (18, 19)  # 宽 vs 宽
        ]

        # 从第 2 行（跳过标题行）到最后一行
        for row_idx in range(2, ws.max_row + 1):
            for col_s, col_c in compare_pairs:
                cell_s = ws.cell(row=row_idx, column=col_s)
                cell_c = ws.cell(row=row_idx, column=col_c)
                
                v_s = cell_s.value
                v_c = cell_c.value
                
                # 只有当两个字段的值都不为空，且两个值不相等时，把字体变成红色
                if not is_empty(v_s) and not is_empty(v_c):
                    if not are_values_equal(v_s, v_c):
                        cell_s.font = red_font
                        cell_c.font = red_font

        # 保存带格式的 excel
        wb.save(output_path)
        print(f"\n[合并与标记成功] 结果已成功写入并且已标记冲突: {output_path}")
        print(f"总计合并输出 {len(df_merged)} 行记录。")
        return True

    except Exception as e:
        print(f"\n[标记失败] 应用格式时发生错误: {e}", file=sys.stderr)
        return False

if __name__ == "__main__":
    # 强制标准输出与错误输出使用 UTF-8 编码，防止 Windows 终端下中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
        
    # 默认路径配置
    workspace_dir = r"C:\Users\panzheng\Desktop\check_cad"
    spec_file = os.path.join(workspace_dir, "spec_info_result.xlsx")
    cad_file = os.path.join(workspace_dir, "cad_info_result.xlsx")
    output_file = os.path.join(workspace_dir, "merge_info_result.xlsx")
    
    # 支持命令行参数覆盖
    if len(sys.argv) > 1:
        spec_file = sys.argv[1]
    if len(sys.argv) > 2:
        cad_file = sys.argv[2]
    if len(sys.argv) > 3:
        output_file = sys.argv[3]
        
    merge_excels(spec_file, cad_file, output_file)
