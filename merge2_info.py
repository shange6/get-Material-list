# -*- coding: utf-8 -*-
"""
@File        : merge2_info.py
@Description : 处理 merge1_info_result.xlsx 文件，并生成精简的 merge2_info_result.xlsx。
               只保留: 物料编码、物料名称、材质分类（合并值）、总数、单重（合并值）、总重、型号（合并值）
"""

import os
import sys
import re
import pandas as pd

# 把当前脚本所在的目录加入到 sys.path，确保能正确导入 cad_config
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import cad_config


def is_empty(val):
    """
    判定单元格值是否为空。
    """
    if val is None or pd.isna(val):
        return True
    s = str(val).strip()
    return s in ("", "-", "None", "null", "未标明")

def parse_float_safe(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if s in ("", "-", "None", "null", "未标明"):
        return None
    try:
        return float(s)
    except ValueError:
        pass
    m = re.search(r'([0-9]+(?:\.[0-9]+)?)', s)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    return None

def parse_thickness(model: str) -> float | None:
    return parse_float_safe(model)

def parse_square_tube_dims(model: str) -> tuple[float, float] | None:
    if not model:
        return None
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').strip()
    parts = s.split('×')
    if len(parts) == 3:
        try:
            return float(parts[0]), float(parts[2])
        except ValueError:
            pass
    elif len(parts) == 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            pass
    return None

def normalize_square_tube_model(model: str) -> str | None:
    if not model:
        return None
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').strip()
    parts = s.split('×')
    if len(parts) == 3:
        if parts[0] == parts[1]:
            return f"{parts[0]}×{parts[2]}"
    elif len(parts) == 2:
        return f"{parts[0]}×{parts[1]}"
    return None

def parse_rect_tube_dims(model: str) -> tuple[float, float, float] | None:
    if not model:
        return None
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').strip()
    parts = s.split('×')
    if len(parts) == 3:
        try:
            return float(parts[0]), float(parts[1]), float(parts[2])
        except ValueError:
            pass
    return None

def parse_pipe_dims(model: str) -> tuple[float, float] | None:
    if not model:
        return None
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').replace('φ', '').replace('∮', '').strip()
    parts = s.split('×')
    if len(parts) == 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            pass
    return None

def parse_round_steel_dia(model: str) -> float | None:
    if not model:
        return None
    s = str(model).replace('φ', '').replace('∮', '').strip()
    try:
        return float(s)
    except ValueError:
        return None

def parse_flat_steel_dims(model: str) -> tuple[float, float] | None:
    if not model:
        return None
    s = str(model).replace('*', '×').replace('x', '×').replace('X', '×').strip()
    parts = s.split('×')
    if len(parts) == 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            pass
    return None

def calculate_area_or_length(mat: str, model: str, weight: float) -> tuple[float | None, float | None]:
    try:
        weight_val = float(weight)
    except (ValueError, TypeError):
        return None, None
        
    if not mat or weight_val <= 0:
        return None, None

    mat_str = str(mat).strip()
    model_str = str(model).strip() if not is_empty(model) else ""
    if not model_str:
        return None, None

    # 1. 钢板 / 板材
    if "板" in mat_str or mat_str == "钢板":
        thick = parse_thickness(model_str)
        if thick is not None and thick > 0:
            try:
                area = cad_config.plate_calc_LW(weight_val, thick)
                return round(area, 4), None
            except Exception:
                pass

    # 2. 角钢
    elif "角钢" in mat_str:
        try:
            length = cad_config.angle_steel_calc_length(model_str, weight_val)
            return None, round(length, 3)
        except Exception:
            pass

    # 3. 槽钢
    elif "槽钢" in mat_str:
        try:
            length = cad_config.channel_steel_calc_length(model_str, weight_val)
            return None, round(length, 3)
        except Exception:
            pass

    # 4. H型钢 / H钢
    elif "H型钢" in mat_str or "H钢" in mat_str:
        try:
            length = cad_config.hbeam_calc_length(model_str, weight_val)
            return None, round(length, 3)
        except Exception:
            pass

    # 5. 方管
    elif mat_str == "方管":
        norm_model = normalize_square_tube_model(model_str)
        if norm_model and norm_model in getattr(cad_config, "SQUARE_TUBE", {}):
            try:
                length = cad_config.square_tube_length_by_weight(norm_model, weight_val)
                return None, round(length, 3)
            except Exception:
                pass
        else:
            # Fallback to manual calculation
            parsed = parse_square_tube_dims(model_str)
            if parsed:
                side, thick = parsed
                try:
                    per_m = cad_config.square_tube_calc_per_m(side, thick)
                    if per_m > 0:
                        length = weight_val / per_m
                        return None, round(length, 3)
                except Exception:
                    pass

    # 6. 矩管
    elif mat_str == "矩管":
        parsed = parse_rect_tube_dims(model_str)
        if parsed:
            A, B, t = parsed
            try:
                per_m = 0.00785 * 2 * t * (A + B - 2 * t)
                if per_m > 0:
                    length = weight_val / per_m
                    return None, round(length, 3)
            except Exception:
                pass

    # 7. 圆管 / 铜管 / 钢管
    elif mat_str in ("圆管", "铜管", "钢管"):
        parsed = parse_pipe_dims(model_str)
        if parsed:
            out_dia, thick = parsed
            try:
                length = cad_config.pipe_length_by_weight(out_dia, thick, weight_val)
                return None, round(length, 3)
            except Exception:
                pass

    # 8. 圆钢
    elif "圆钢" in mat_str:
        dia = parse_round_steel_dia(model_str)
        if dia is not None and dia > 0:
            try:
                length = cad_config.round_steel_calc_length(dia, weight_val)
                return None, round(length, 3)
            except Exception:
                pass

    # 9. 扁钢
    elif "扁钢" in mat_str:
        parsed = parse_flat_steel_dims(model_str)
        if parsed:
            thick, width = parsed
            try:
                length = cad_config.flat_calc_length(weight_val, thick, width)
                return None, round(length, 3)
            except Exception:
                pass

    # 10. 工字钢
    elif "工字钢" in mat_str:
        try:
            length = cad_config.ibeam_calc_length(model_str, weight_val)
            return None, round(length, 3)
        except Exception:
            pass

    # 11. 轻轨 / 重轨 / 钢轨
    elif any(x in mat_str for x in ("轻轨", "重轨", "钢轨")):
        try:
            length = cad_config.rail_calc_length(model_str, weight_val)
            return None, round(length, 3)
        except Exception:
            pass

    return None, None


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
    
    # 对数据进行排序后，根据cad_config.py的重量和面积（钢板），重量和长度（型材）的转换函数，根据材料分类，计算出材料的面积或者长度
    areas = []
    lengths = []
    for idx, row in df_out.iterrows():
        mat = row["材质分类"]
        model = row["型号"]
        weight = row["总重"]
        
        area, length = calculate_area_or_length(mat, model, weight)
        areas.append(area if area is not None else "")
        lengths.append(length if length is not None else "")
        
    df_out["计算面积(㎡)"] = areas
    df_out["计算长度(m)"] = lengths
    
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
