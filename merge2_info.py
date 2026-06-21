# -*- coding: utf-8 -*-
"""
@File        : merge2_info.py
@Description : 处理 merge1_info_result.xlsx 文件，并生成精简的 merge2_info_result.xlsx。
               只保留: 物料编码、物料名称、材质分类（合并值）、总数、单重（合并值）、总重、型号（合并值）
"""

import os
import sys
import pandas as pd

def is_empty(val):
    """
    判定单元格值是否为空。
    """
    if val is None or pd.isna(val):
        return True
    s = str(val).strip()
    return s in ("", "-", "None", "null", "未标明")

def merge2_excel(input_path, output_path):
    print(f"开始读取: {input_path}")
    if not os.path.exists(input_path):
        print(f"错误: 文件不存在 {input_path}")
        return False

    # 读取 Excel 文件，由于有多列重名，pandas 会自动在重复列后加上 .1, .2
    df = pd.read_excel(input_path)
    print(f"已加载数据 {len(df)} 行。")

    # 定义重复列在 pandas 中的名称
    col_mat_spec = '材质分类'
    col_mat_cad = '材质分类.1'
    col_model_spec = '型号'
    col_model_cad = '型号.1'
    col_mass_spec = '单重'
    col_mass_cad = '单重.1'

    merged_map = {} # 键: (材质分类, 型号), 值: 总重 (float)
    unmerged_rows = [] # 存放不合并的行，即材质分类或型号为空的行，格式: [材质分类, 型号, 总重]
    
    for idx, row in df.iterrows():
        # 材质分类：两个材质分类取有值的那个
        mat_s = row.get(col_mat_spec, '')
        mat_c = row.get(col_mat_cad, '')
        mat = mat_s if not is_empty(mat_s) else (mat_c if not is_empty(mat_c) else "")
        mat = "" if is_empty(mat) else str(mat).strip()
        
        # 型号：两个型号取有值的那个
        model_s = row.get(col_model_spec, '')
        model_c = row.get(col_model_cad, '')
        model = model_s if not is_empty(model_s) else (model_c if not is_empty(model_c) else "")
        model = "" if is_empty(model) else str(model).strip()
        
        # 总重
        total_mass_val = row.get('总重', '')
        try:
            if not is_empty(total_mass_val):
                total_mass = float(total_mass_val)
            else:
                total_mass = 0.0
        except ValueError:
            total_mass = 0.0

        # 如果材质分类或型号为空，则不合并，直接加入 unmerged_rows
        if not mat or not model:
            unmerged_rows.append([mat, model, total_mass_val])
        else:
            key = (mat, model)
            if key in merged_map:
                merged_map[key] += total_mass
            else:
                merged_map[key] = total_mass

    # 构造最终合并后的行
    final_rows = []
    for (mat, model), total_mass in merged_map.items():
        if total_mass > 0:
            if total_mass.is_integer():
                mass_str = int(total_mass)
            else:
                mass_str = round(total_mass, 3)
        else:
            mass_str = ""
        final_rows.append([mat, model, mass_str])

    # 将不合并的行也处理加入
    for row in unmerged_rows:
        tm = row[2]
        try:
            if not is_empty(tm):
                tm_f = float(tm)
                if tm_f.is_integer():
                    tm = int(tm_f)
                else:
                    tm = round(tm_f, 3)
            else:
                tm = ""
        except ValueError:
            pass
        final_rows.append([row[0], row[1], tm])

    columns_list = ["材质分类", "型号", "总重"]
    df_out = pd.DataFrame(final_rows, columns=columns_list)
    
    # 按照材质分类和型号进行排序
    df_out = df_out.sort_values(by=["材质分类", "型号"], ascending=True, na_position='last')
    
    try:
        df_out.to_excel(output_path, index=False)
        print(f"[处理成功] 结果已保存至: {output_path}")
        print(f"总计输出 {len(df_out)} 行记录。")
        return True
    except PermissionError:
        print(f"错误: 写入失败，文件 '{output_path}' 被 Excel 或其他程序占用，请关闭后重试。", file=sys.stderr)
        return False
    except Exception as e:
        print(f"错误: 写入失败 {e}", file=sys.stderr)
        return False

if __name__ == "__main__":
    # 强制标准输出与错误输出使用 UTF-8 编码，防止 Windows 终端下中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
        
    workspace_dir = r"C:\Users\panzheng\Desktop\check_cad"
    input_file = os.path.join(workspace_dir, "merge1_info_result.xlsx")
    output_file = os.path.join(workspace_dir, "merge2_info_result.xlsx")
    
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    if len(sys.argv) > 2:
        output_file = sys.argv[2]
        
    merge2_excel(input_file, output_file)
